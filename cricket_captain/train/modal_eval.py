"""Score a model with the eval command on Modal: vLLM serves it on the GPU inside the container,
cricket_captain.evaluate runs against it on localhost (no public endpoint), playouts use the
container's CPUs. Follows Halo's human-docs/modal.md ("Serving with vLLM").

    # base model, in its own mode (harmony template, low reasoning, reasoning parser)
    modal run cricket_captain/train/modal_eval.py --model openai/gpt-oss-20b --name gpt-oss-20b-base --reasoning
    # the SFT checkpoint on the Volume, in its trained mode (its saved template: direct answer)
    modal run cricket_captain/train/modal_eval.py \
        --model /mnt/halo/checkpoints/cricket-captain-gptoss-20b-sft-lora/checkpoint-414 --name gpt-oss-20b-sft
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


@app.function(image=image, gpu="H100", cpu=16, memory=65536, volumes={"/mnt/halo": volume}, timeout=3 * 3600)
def evaluate(model: str, name: str, seeds: list, reasoning: bool, limit: int, workers: int,
             temperature: float = 1.0) -> list:
    import os
    import subprocess
    import time
    import urllib.request

    log = open(f"/tmp/vllm-{name}.log", "w")
    cmd = ["vllm", "serve", model, "--served-model-name", name, "--port", "8000",
           "--max-model-len", "8192", "--gpu-memory-utilization", "0.85"]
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
    env = {**os.environ, "PYTHONPATH": "/opt/cricket:" + os.environ.get("PYTHONPATH", "")}
    out = []
    for seed in seeds:
        dest = f"/mnt/halo/eval/{name}-seed{seed}"
        args = ["python3", "-m", "cricket_captain.evaluate", "--base-url", "http://localhost:8000/v1",
                "--model", name, "--seed", str(seed), "--workers", str(workers), "--out", dest,
                "--effort", "low" if reasoning else "", "--temperature", str(temperature)]
        if limit:
            args += ["--limit", str(limit)]
        rc = subprocess.run(args, cwd="/opt/cricket", env=env).returncode
        if rc != 0:
            raise RuntimeError(f"evaluate failed for seed {seed}")
        s = json.load(open(f"{dest}/summary.json"))
        s["served"] = {"model": model, "command": cmd, "vllm_image": "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0"}
        json.dump(s, open(f"{dest}/summary.json", "w"), indent=2)
        out.append(s)
        volume.commit()
    server.terminate()
    return out


@app.local_entrypoint()
def main(model: str, name: str, seeds: str = "0,1,2", reasoning: bool = False, limit: int = 0, workers: int = 12,
         temperature: float = 1.0):
    results = evaluate.remote(model, name, [int(x) for x in seeds.split(",")], reasoning, limit, workers, temperature)
    for s in results:
        p = s["points_gained_per_decision"]
        print(f"{name} seed {s['seed']}: {p['mean']:+.3f} +- {p['se']:.3f} points per decision over the AI captain "
              f"(n {p['n']}, invalid {s['invalid_rate']:.1%}, same call as AI captain {s['same_as_rules']:.0%})")
    local = PKG / "results" / "eval" / "scores"
    local.mkdir(parents=True, exist_ok=True)
    for s in results:
        json.dump(s, open(local / f"{name}-seed{s['seed']}{'-limit' + str(s['limit']) if s.get('limit') else ''}.json", "w"),
                  indent=2)
