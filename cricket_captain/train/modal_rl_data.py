"""Offline GRPO data on Modal: vLLM serves the SFT model, K replies are sampled per RL moment, and
every reply is scored by the simulator (win chance gained over the AI captain's call, same synced
playouts within a moment). Writes Halo's offline GRPO rows to the Volume.

    modal run cricket_captain/train/modal_rl_data.py --limit 40          # a quick check
    modal run cricket_captain/train/modal_rl_data.py                     # all RL moments

Output: Volume "halo-runs" rl/<name>/groups.jsonl (+ stats.json), and a local copy in results/rl/.
Spends Modal credits: launch only when approved.
"""
import json
from pathlib import Path

import modal

PKG = Path(__file__).resolve().parents[1]
app = modal.App("cricket-captain-rl-data")
image = (   # the same image as modal_eval.py: Halo's vLLM image plus the simulator
    modal.Image.from_registry(
        "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0",
        setup_dockerfile_commands=["RUN ln -sf \"$(command -v python3)\" /usr/local/bin/python"])
    .entrypoint([])
    .run_commands(f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}'")
    .env({"VLLM_SERVER_DEV_MODE": "0", "HF_HOME": "/mnt/halo/hf"})
    .add_local_dir(str(PKG), "/opt/cricket/cricket_captain",
                   ignore=["runs/**", "results/baseline/**", "results/decision_quality/**", "results/sft/**",
                           "results/eval/scores/**", "data/cricsheet/ipl_json/**", "data/cricsheet/t20s_json/**",
                           "data/cricsheet/*.zip", "**/__pycache__/**", "train/**"])
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)
SFT = "/mnt/halo/checkpoints/cricket-captain-gptoss-20b-sft-lora/checkpoint-414"


@app.function(image=image, gpu="H100", cpu=8, memory=65536, volumes={"/mnt/halo": volume}, timeout=3 * 3600)
def sample(model: str, k: int, temperature: float, limit: int) -> dict:
    """GPU: serve the model and sample k replies per RL moment."""
    import subprocess
    import sys
    import time
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor

    sys.path.insert(0, "/opt/cricket")
    from cricket_captain import rl_data as R

    log = open("/tmp/vllm.log", "w")
    server = subprocess.Popen(["vllm", "serve", model, "--served-model-name", "policy", "--port", "8000",
                               "--max-model-len", "8192", "--gpu-memory-utilization", "0.85"],
                              stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while True:
        try:
            if urllib.request.urlopen("http://localhost:8000/health", timeout=5).status == 200:
                break
        except Exception:
            pass
        if server.poll() is not None or time.time() - t0 > 1800:
            print(open("/tmp/vllm.log").read()[-6000:])
            raise RuntimeError("vLLM did not start")
        time.sleep(5)
    print(f"vLLM ready after {time.time() - t0:.0f}s", flush=True)

    moments = [json.loads(line) for line in open("/opt/cricket/cricket_captain/results/rl/moments.jsonl")]
    if limit:
        moments = moments[:limit]

    def ask(m):
        body = {"model": "policy", "messages": m["messages"], "n": k, "temperature": temperature, "max_tokens": 200,
                "seed": m["cup_seed"] * 1000 + m["call"]}
        req = urllib.request.Request("http://localhost:8000/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                data = json.loads(urllib.request.urlopen(req, timeout=300).read())
                return (m["cup_seed"], m["call"]), [c["message"].get("content") or "" for c in data["choices"]]
            except Exception:
                time.sleep(2 ** attempt)
        return (m["cup_seed"], m["call"]), [""] * k

    t1 = time.time()
    with ThreadPoolExecutor(32) as pool:
        replies = dict(pool.map(ask, moments))
    print(f"sampled {k} replies for {len(moments)} moments in {time.time() - t1:.0f}s", flush=True)
    server.terminate()
    return {f"{c}:{n}": v for (c, n), v in replies.items()}


@app.function(image=image, cpu=32, memory=32768, volumes={"/mnt/halo": volume}, timeout=4 * 3600)
def score(model: str, name: str, k: int, temperature: float, limit: int, samples: int, replies: dict) -> dict:
    """CPU only: score every sampled reply with the simulator."""
    import sys
    import time

    sys.path.insert(0, "/opt/cricket")
    from cricket_captain import rl_data as R

    moments = [json.loads(line) for line in open("/opt/cricket/cricket_captain/results/rl/moments.jsonl")]
    if limit:
        moments = moments[:limit]
    reps = {tuple(int(x) for x in key.split(":")): v for key, v in replies.items()}
    t2 = time.time()
    rows = R.score_groups(moments, reps, workers=30, samples=samples)
    print(f"scored in {time.time() - t2:.0f}s", flush=True)
    out = Path(f"/mnt/halo/rl/{name}")
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "groups.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    rewards = [x for r in rows for x in r["rewards"]]
    distinct = [len({json.dumps(a) for a in r["meta"]["actions"]}) for r in rows]
    stats = {"model": model, "k": k, "temperature": temperature, "moments": len(rows),
             "replies": len(rewards), "invalid": sum(x == R.INVALID_REWARD for x in rewards),
             "groups_with_one_distinct_call": sum(d <= 1 for d in distinct),
             "mean_distinct_calls_per_group": round(sum(distinct) / max(1, len(distinct)), 2),
             "mean_reward_valid": round(sum(x for x in rewards if x != R.INVALID_REWARD) /
                                        max(1, sum(x != R.INVALID_REWARD for x in rewards)), 3),
             "samples_per_call": samples}
    json.dump(stats, open(out / "stats.json", "w"), indent=2)
    volume.commit()
    return {"stats": stats, "rows": rows}


@app.local_entrypoint()
def main(model: str = SFT, name: str = "sft-k8", k: int = 8, temperature: float = 1.0, limit: int = 0,
         samples: int = 600):
    replies = sample.remote(model, k, temperature, limit)
    res = score.remote(model, name, k, temperature, limit, samples, replies)
    print(json.dumps(res["stats"], indent=2))
    local = PKG / "results" / "rl"
    local.mkdir(parents=True, exist_ok=True)
    fname = f"groups-{name}{'-limit' + str(limit) if limit else ''}.jsonl"
    with open(local / fname, "w") as f:
        for r in res["rows"]:
            f.write(json.dumps(r) + "\n")
    print(f"local copy: {local / fname}")
