"""Generate Confirmed-Tier Offline GRPO groups on Modal (H100 sampling -> 32-CPU confirmation).

    modal run --detach cricket_captain/train/modal_exit_rl.py \
        --model /mnt/halo/checkpoints/cricket-captain-exit-r2/checkpoint-177 \
        --name exit-r2-confirmed --cups 90 --seed0 3200 --k 8 --temperature 0.85

Outputs on Volume "halo-runs" under rl/<name>/:
  - all_groups.jsonl      (every sampled group with raw & confirmed rewards)
  - groups.jsonl          (only informative groups with confirmed tactical/validity tiers)
  - stats.json            (full diagnostics: distinct calls, tactical confirmed groups, by kind)
"""

from pathlib import Path

import modal

PKG = Path(__file__).resolve().parents[1]
app = modal.App("cricket-captain-exit-rl-data")
image = (
    modal.Image.from_registry(
        "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0",
        setup_dockerfile_commands=["RUN ln -sf \"$(command -v python3)\" /usr/local/bin/python"])
    .entrypoint([])
    .run_commands(f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}'")
    .env({"VLLM_SERVER_DEV_MODE": "0", "HF_HOME": "/mnt/halo/hf"})
    .add_local_dir(str(PKG), "/opt/cricket/cricket_captain",
                   ignore=["runs/**", "results/baseline/**", "results/decision_quality/**", "results/sft/**",
                           "results/cups/**", "results/selfplay/**", "results/focus/**", "results/rl/**",
                           "results/exit/**", "results/eval/scores/**",
                           "data/cricsheet/ipl_json/**", "data/cricsheet/t20s_json/**", "data/cricsheet/*.zip",
                           "**/__pycache__/**", "train/**"])
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


@app.function(image=image, gpu="H100", cpu=8, memory=65536, volumes={"/mnt/halo": volume}, timeout=3 * 3600)
def build_and_sample(model: str, name: str, cups: int, seed0: int, rate: float, k: int, temperature: float) -> dict:
    import json
    import subprocess
    import sys
    import time
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor

    sys.path.insert(0, "/opt/cricket")
    from cricket_captain import exit_rl_data as ER

    t0 = time.time()
    exclude = [
        "/opt/cricket/cricket_captain/results/eval/moments.jsonl",
        "/mnt/halo/exit/round1/dev.jsonl",
    ]
    moments = ER.build_moments(cups=cups, seed0=seed0, rate=rate, exclude_files=exclude)
    print(f"built {len(moments)} multi-team RL moments across {cups} cups in {time.time() - t0:.1f}s", flush=True)

    log = open("/tmp/vllm.log", "w")
    server = subprocess.Popen(
        ["vllm", "serve", model, "--served-model-name", "policy", "--port", "8000",
         "--max-model-len", "8192", "--gpu-memory-utilization", "0.85"],
        stdout=log, stderr=subprocess.STDOUT,
    )
    ts = time.time()
    while True:
        try:
            if urllib.request.urlopen("http://localhost:8000/health", timeout=5).status == 200:
                break
        except Exception:
            pass
        if server.poll() is not None or time.time() - ts > 1800:
            print(open("/tmp/vllm.log").read()[-6000:])
            raise RuntimeError("vLLM did not start")
        time.sleep(5)
    print(f"vLLM ready after {time.time() - ts:.0f}s", flush=True)

    def ask(m):
        body = {"model": "policy", "messages": m["messages"], "n": k, "temperature": temperature,
                "max_tokens": 160, "seed": m["cup_seed"] * 1000 + m["call"]}
        req = urllib.request.Request("http://localhost:8000/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                data = json.loads(urllib.request.urlopen(req, timeout=180).read())
                return (m["cup_seed"], m["team"], m["call"]), [c["message"].get("content") or "" for c in data["choices"]]
            except Exception:
                time.sleep(2 ** attempt)
        return (m["cup_seed"], m["team"], m["call"]), [""] * k

    t1 = time.time()
    with ThreadPoolExecutor(32) as pool:
        replies = dict(pool.map(ask, moments))
    print(f"sampled K={k} replies for {len(moments)} moments in {time.time() - t1:.0f}s", flush=True)
    server.terminate()

    out = Path(f"/mnt/halo/rl/{name}")
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "moments.jsonl", "w") as f:
        for m in moments:
            f.write(json.dumps(m) + "\n")
    with open(out / "replies.json", "w") as f:
        json.dump({f"{c}:{t}:{n}": v for (c, t, n), v in replies.items()}, f)
    volume.commit()
    return {"moments": len(moments), "name": name}


@app.function(image=image, cpu=32, memory=65536, volumes={"/mnt/halo": volume}, timeout=4 * 3600)
def confirm_groups(model: str, name: str, k: int, temperature: float, n1: int, n2: int, margin: float) -> dict:
    from collections import Counter
    import json
    import sys
    import time

    sys.path.insert(0, "/opt/cricket")
    from cricket_captain import exit_rl_data as ER
    from cricket_captain import records

    out = Path(f"/mnt/halo/rl/{name}")
    moments = [json.loads(line) for line in open(out / "moments.jsonl")]
    raw_reps = json.load(open(out / "replies.json"))
    replies = {(int(k_str.split(":")[0]), k_str.split(":")[1], int(k_str.split(":")[2])): v
               for k_str, v in raw_reps.items()}

    t0 = time.time()
    all_rows = ER.score_confirmed_groups(moments, replies, workers=30, n1=n1, n2=n2, margin=margin)
    print(f"confirmed {len(all_rows)} groups in {time.time() - t0:.0f}s", flush=True)

    informative = [r for r in all_rows if len(set(r["rewards"])) > 1]
    tactical = [r for r in all_rows if r["meta"]["legal_tiers"] > 1]
    with open(out / "all_groups.jsonl", "w") as f:
        for r in all_rows:
            f.write(json.dumps(r) + "\n")
    with open(out / "groups.jsonl", "w") as f:
        for r in informative:
            f.write(json.dumps(r) + "\n")

    stats = {
        "created_at": records.now(),
        "model": model,
        "k": k,
        "temperature": temperature,
        "n1": n1,
        "n2": n2,
        "margin_points": margin,
        "total_groups": len(all_rows),
        "groups_with_ge2_distinct_legal": sum(r["meta"]["n_distinct_legal"] >= 2 for r in all_rows),
        "stage2_confirmed_checked": sum(r["meta"]["stage2_ran"] for r in all_rows),
        "tactical_confirmed_groups": len(tactical),
        "informative_groups": len(informative),
        "tactical_by_kind": dict(Counter(r["meta"]["kind"] for r in tactical)),
        "tactical_by_team": dict(Counter(r["meta"]["team"] for r in tactical)),
        "invalid_replies": sum(x == -1 for r in all_rows for x in r["rewards"]),
        "seconds": round(time.time() - t0, 1),
        "simulator_version": records.simulator_version(),
    }
    json.dump(stats, open(out / "stats.json", "w"), indent=2)
    volume.commit()
    print(json.dumps(stats, indent=2), flush=True)
    return stats


@app.function(image=image, cpu=2, memory=4096, volumes={"/mnt/halo": volume}, timeout=5 * 3600)
def pipeline(model: str, name: str, cups: int, seed0: int, rate: float, k: int, temperature: float,
             n1: int, n2: int, margin: float) -> dict:
    """Orchestrator running in the cloud so sampling -> confirmation finishes end-to-end."""
    build_and_sample.remote(model, name, cups, seed0, rate, k, temperature)
    return confirm_groups.remote(model, name, k, temperature, n1, n2, margin)


@app.local_entrypoint()
def main(model: str = "/mnt/halo/checkpoints/cricket-captain-exit-r2/checkpoint-177",
         name: str = "exit-r2-confirmed", cups: int = 90, seed0: int = 3200, rate: float = 0.16,
         k: int = 8, temperature: float = 0.85, n1: int = 200, n2: int = 300, margin: float = 1.0):
    call = pipeline.spawn(model, name, cups, seed0, rate, k, temperature, n1, n2, margin)
    print(f"spawned confirmed RL data pipeline {call.object_id} (name {name})")
