"""Score a model with the eval command on Modal: vLLM serves it on the GPU inside the container,
cricket_captain.evaluate runs against it on localhost (no public endpoint), playouts use the
container's CPUs. Follows Halo's human-docs/modal.md ("Serving with vLLM").

    # base model, in its own mode (harmony template, low reasoning, reasoning parser)
    modal run cricket_captain/train/modal_eval.py --model openai/gpt-oss-20b --name gpt-oss-20b-base --reasoning
    # the SFT checkpoint on the Volume, in its trained mode (its saved template: direct answer)
    modal run cricket_captain/train/modal_eval.py \
        --model /mnt/halo/checkpoints/cricket-captain-gptoss-20b-sft-lora/checkpoint-414 --name gpt-oss-20b-sft
    # LoRA adapters (GRPO attempt 2) over the SFT checkpoint, one server, each adapter scored in turn
    modal run cricket_captain/train/modal_eval.py --model <sft checkpoint> --name gpt-oss-20b-sft \
        --lora grpo-kl-200=/mnt/halo/checkpoints/cricket-captain-gptoss-20b-grpo-kl/checkpoint-200,...
    # --seeds 0,1,2 (default), --limit N for a quick check, --temperature 0 for deterministic replies

Results: Volume "halo-runs" under eval/<name>-seed<s>/ (summary.json, scores.jsonl.gz), and printed.
Spends Modal credits: launch only when approved.
"""
import json
from pathlib import Path

import modal

PKG = Path(__file__).resolve().parents[1]          # cricket_captain/
app = modal.App("cricket-captain-eval")
image = (
    modal.Image.from_registry(
        "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0",
        # Modal looks for `python` to find the image's Python version; the image ships python3 only
        setup_dockerfile_commands=["RUN ln -sf \"$(command -v python3)\" /usr/local/bin/python"])
    .entrypoint([])
    .run_commands(f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}'")
    .env({"VLLM_SERVER_DEV_MODE": "0", "HF_HOME": "/mnt/halo/hf"})
    .add_local_dir(str(PKG), "/opt/cricket/cricket_captain",
                   ignore=["runs/**", "results/baseline/**", "results/decision_quality/**", "results/sft/**",
                           "data/cricsheet/ipl_json/**", "data/cricsheet/t20s_json/**", "data/cricsheet/*.zip",
                           "**/__pycache__/**", "train/**"])
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


VLLM_IMAGE = "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0"


def _serve(model: str, name: str, reasoning: bool, loras: dict | None):
    """Start vLLM on localhost:8000 and wait for /health; returns (process, command)."""
    import subprocess
    import time
    import urllib.request

    log = open(f"/tmp/vllm-{name}.log", "w")
    cmd = ["vllm", "serve", model, "--served-model-name", name, "--port", "8000",
           "--max-model-len", "8192", "--gpu-memory-utilization", "0.85"]
    if loras:
        # vLLM renders adapter requests with the base's template: the SFT checkpoint's, which GRPO trained on
        cmd += ["--enable-lora", "--max-lora-rank", "64",
                "--lora-modules", *[f"{k}={v}" for k, v in loras.items()]]
    if reasoning:
        # as the gpt-oss cookbook serves it: Halo's harmony template and its gpt-oss reasoning parser plugin
        template = "/jinja-templates/gpt-oss/gpt-oss-harmony.jinja"
        if Path(template).exists():
            cmd += ["--chat-template", template]
        plugin = "/opt/gpt_oss_reasoning_parser.py"
        if not Path(plugin).exists():
            raise RuntimeError(f"{plugin} is not in the image")
        cmd += ["--reasoning-parser-plugin", plugin, "--reasoning-parser", "openai_gptoss"]
    server = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while True:
        try:
            if urllib.request.urlopen("http://localhost:8000/health", timeout=5).status == 200:
                break
        except Exception:
            pass
        if server.poll() is not None or time.time() - t0 > 1800:
            log.flush()
            print(open(f"/tmp/vllm-{name}.log").read()[-6000:])
            raise RuntimeError("vLLM did not start")
        time.sleep(5)
    print(f"vLLM ready after {time.time() - t0:.0f}s", flush=True)
    return server, cmd


def _cricket_env() -> dict:
    import os
    return {**os.environ, "PYTHONPATH": "/opt/cricket:" + os.environ.get("PYTHONPATH", "")}


@app.function(image=image, gpu="H100", cpu=16, memory=65536, volumes={"/mnt/halo": volume}, timeout=3 * 3600)
def evaluate(model: str, name: str, seeds: list, reasoning: bool, limit: int, workers: int,
             temperature: float = 1.0, loras: dict | None = None) -> list:
    import subprocess

    server, cmd = _serve(model, name, reasoning, loras)
    env = _cricket_env()
    out = []
    for served, seed in [(m, s) for m in (list(loras) if loras else [name]) for s in seeds]:
        dest = f"/mnt/halo/eval/{served}-seed{seed}"
        args = ["python3", "-m", "cricket_captain.evaluate", "--base-url", "http://localhost:8000/v1",
                "--model", served, "--seed", str(seed), "--workers", str(workers), "--out", dest,
                "--effort", "low" if reasoning else "", "--temperature", str(temperature)]
        if limit:
            args += ["--limit", str(limit)]
        rc = subprocess.run(args, cwd="/opt/cricket", env=env).returncode
        if rc != 0:
            raise RuntimeError(f"evaluate failed for seed {seed}")
        s = json.load(open(f"{dest}/summary.json"))
        s["served"] = {"name": served, "model": model, "adapter": (loras or {}).get(served), "command": cmd, "vllm_image": VLLM_IMAGE}
        json.dump(s, open(f"{dest}/summary.json", "w"), indent=2)
        out.append(s)
        volume.commit()
    server.terminate()
    return out


@app.function(image=image, gpu="H100", cpu=32, memory=65536, volumes={"/mnt/halo": volume}, timeout=6 * 3600)
def cups(model: str, name: str, reasoning: bool, seed: int, n_cups: int, workers: int, temperature: float,
         loras: dict | None = None, tag: str = "", plays: int = 1, humans: str = "IND") -> dict:
    """Every served captain plays the same World Cups (seeds seed..seed+n_cups-1, synced dice), each `plays`
    times with request seed 0..plays-1 (self-play: temperature 1, plays > 1), across one or more `humans`
    (comma-separated team codes, e.g. 'IND,SA'), split into `workers` processes per captain, all against one server.
    Cups already on the Volume are skipped, so a rerun resumes. Run it with `modal run --detach`: results stay
    on the Volume (cups/<tag>/) if the local client drops. Returns {served key: [run manifests]}."""
    import shlex
    import subprocess
    import time

    server, cmd = _serve(model, name, reasoning, loras)
    env = _cricket_env()
    served = [name] + list(loras or {})          # the served model itself, then each adapter over it
    human_list = [h.strip() for h in humans.split(",") if h.strip()] or ["IND"]
    multi_human = len(human_list) > 1 or human_list[0] != "IND"
    root = Path("/mnt/halo/cups") / (tag or "run")
    seeds = list(range(seed, seed + n_cups))
    units = [(k, s) for k in range(plays) for s in seeds]

    def slot_name(m, h):
        return f"{m}-{h}" if multi_human else m

    def folder(m, h, k, s):
        return root / slot_name(m, h) / (f"play{k}" if plays > 1 else "") / f"cup{s}"

    procs, t0 = [], time.time()
    slots = [(m, h) for m in served for h in human_list]
    per_slot_workers = max(1, workers // max(1, len(human_list)))
    for m, h in slots:
        for k in range(plays):
            folder(m, h, k, seed).parent.mkdir(parents=True, exist_ok=True)
        todo = [(k, s) for k, s in units if not (folder(m, h, k, s) / "manifest.json").exists()]   # resume
        print(f"{slot_name(m, h)}: {len(units) - len(todo)} of {len(units)} cups already played", flush=True)
        for chunk in filter(None, (todo[i::per_slot_workers] for i in range(per_slot_workers))):
            script = "; ".join(
                shlex.join(["python3", "-m", "cricket_captain.llm_captain", "--policy", "chat", "--confirm-spend",
                            "--model", m, "--base-url", "http://localhost:8000/v1", "--key-env", "NO_KEY",
                            "--effort", "low" if reasoning else "", "--temperature", str(temperature),
                            "--request-seed", str(k), "--cups", "1", "--seed", str(s), "--human", h,
                            "--win-chance", "0", "--out-dir", str(folder(m, h, k, s))]) + f" > {folder(m, h, k, s)}.log 2>&1"
                for k, s in chunk)
            procs.append(subprocess.Popen(["bash", "-c", script], cwd="/opt/cricket", env=env))
    for p in procs:
        p.wait()
    print(f"cups done after {time.time() - t0:.0f}s", flush=True)
    server.terminate()
    volume.commit()
    out = {}
    for m, h in slots:
        key = slot_name(m, h)
        out[key] = []
        for k, s in units:
            path = folder(m, h, k, s) / "manifest.json"
            if not path.exists():
                print(f"{key} play {k} cup {s} failed:\n" + Path(f"{folder(m, h, k, s)}.log").read_text()[-2000:],
                      flush=True)
            else:
                man = json.load(open(path))
                man["play"] = k
                man["served"] = {"name": m, "human": h, "model": model, "adapter": (loras or {}).get(m), "command": cmd,
                                 "vllm_image": VLLM_IMAGE}
                out[key].append(man)
    return out


@app.local_entrypoint()
def main(model: str, name: str, seeds: str = "0,1,2", reasoning: bool = False, limit: int = 0, workers: int = 12,
         temperature: float = 1.0, lora: str = ""):
    loras = dict(item.split("=", 1) for item in lora.split(",")) if lora else None
    results = evaluate.remote(model, name, [int(x) for x in seeds.split(",")], reasoning, limit, workers, temperature,
                              loras)
    for s in results:
        p = s["points_gained_per_decision"]
        print(f"{s['served']['name']} seed {s['seed']}: {p['mean']:+.3f} +- {p['se']:.3f} points per decision over the AI captain "
              f"(n {p['n']}, invalid {s['invalid_rate']:.1%}, same call as AI captain {s['same_as_rules']:.0%})")
    local = PKG / "results" / "eval" / "scores"
    local.mkdir(parents=True, exist_ok=True)
    for s in results:
        json.dump(s, open(local / f"{s['served']['name']}-seed{s['seed']}{'-limit' + str(s['limit']) if s.get('limit') else ''}.json", "w"),
                  indent=2)


@app.local_entrypoint()
def cups_main(model: str, name: str, seed: int = 6000, n_cups: int = 100, reasoning: bool = False, workers: int = 16,
              temperature: float = 0.0, lora: str = "", tag: str = "cups", plays: int = 1, humans: str = "IND"):
    """modal run cricket_captain/train/modal_eval.py::cups_main --model ... --name ... [--lora a=dir,b=dir]"""
    loras = dict(item.split("=", 1) for item in lora.split(",")) if lora else None
    results = cups.remote(model, name, reasoning, seed, n_cups, workers, temperature, loras, tag, plays, humans)
    local = PKG / "results" / "cups" / tag
    local.mkdir(parents=True, exist_ok=True)
    for m, mans in results.items():
        per_cup = []
        for man in mans:
            s = man["summary"]
            per_cup.append({"seed": man["seeds"][0], "play": man.get("play", 0), "run_id": man["run_id"], "cup_win": s["cup_wins"],
                            "reached": next(iter(s["stage_reached"])), "matches": s["matches"],
                            "won": round(s["match_win_rate"] * s["matches"]),
                            "decisions": sum(s["decisions"].values()), "invalid": sum(s["invalid"].values())})
        played, won = sum(c["matches"] for c in per_cup), sum(c["won"] for c in per_cup)
        dec, bad = sum(c["decisions"] for c in per_cup), sum(c["invalid"] for c in per_cup)
        summary = {"captain": m, "served": mans[0]["served"] if mans else None, "temperature": temperature,
                   "seeds": [seed, seed + n_cups - 1], "plays": plays, "cups": len(per_cup), "cups_failed": n_cups * plays - len(per_cup),
                   "cup_wins": sum(c["cup_win"] for c in per_cup), "matches": played, "matches_won": won,
                   "invalid_rate": round(bad / max(1, dec), 4), "per_cup": per_cup}
        json.dump(summary, open(local / f"{m}.json", "w"), indent=2)
        print(f"{m}: {summary['cup_wins']}/{len(per_cup)} cups, {won}/{played} matches "
              f"({won / max(1, played):.1%}), invalid {summary['invalid_rate']:.1%}, failed cups {summary['cups_failed']}")


@app.local_entrypoint()
def cups_spawn(model: str, name: str, seed: int = 6000, n_cups: int = 100, reasoning: bool = False, workers: int = 16,
               temperature: float = 0.0, lora: str = "", tag: str = "cups", plays: int = 1, humans: str = "IND"):
    """Start the cups job and return at once; with `modal run --detach` it runs to the end in the cloud whatever
    happens to this client. Results are read from the Volume (cups/<tag>/) afterwards (cup_compare.py)."""
    loras = dict(item.split("=", 1) for item in lora.split(",")) if lora else None
    call = cups.spawn(model, name, reasoning, seed, n_cups, workers, temperature, loras, tag, plays, humans)
    print(f"spawned cups job {call.object_id} (tag {tag}, humans {humans})")
