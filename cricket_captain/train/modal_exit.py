"""Generate Expert Iteration (cross-fitted search distillation) data on Modal CPUs (no GPU).

Round 1 (multi-team, holding out SA and AUS for fresh-team generalization):
    modal run --detach cricket_captain/train/modal_exit.py --tag round1 --cups 480 --seed0 2000

Round 2 (on-policy relabeling of Round-1 trajectories from Volume):
    modal run --detach cricket_captain/train/modal_exit.py --tag round2 \
        --from-traces /mnt/halo/cups/exit-r1-onpolicy --value-model /mnt/halo/exit/round1/value_model.json \
        --retain-from /mnt/halo/exit/round1 --retain-max 2500

Output on Volume "halo-runs" under exit/<tag>/ (train.jsonl, dev.jsonl, labels_*.jsonl.gz,
value_model.json, summary.json); live log in exit/<tag>.log.
"""

from pathlib import Path

import modal

PKG = Path(__file__).resolve().parents[1]
app = modal.App("cricket-captain-exit-data")
image = (
    modal.Image.from_registry(
        "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0",
        setup_dockerfile_commands=["RUN ln -sf \"$(command -v python3)\" /usr/local/bin/python"])
    .entrypoint([])
    .run_commands(f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}'")
    .add_local_dir(str(PKG), "/opt/cricket/cricket_captain",
                   ignore=["runs/**", "results/baseline/**", "results/decision_quality/**", "results/sft/**",
                           "results/cups/**", "results/selfplay/**", "results/focus/**", "results/rl/**",
                           "results/exit/**",
                           "data/cricsheet/ipl_json/**", "data/cricsheet/t20s_json/**", "data/cricsheet/*.zip",
                           "**/__pycache__/**", "train/**"])
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


@app.function(image=image, cpu=32, memory=65536, volumes={"/mnt/halo": volume}, timeout=6 * 3600)
def generate(tag: str, cups: int, seed0: int, workers: int, sample_rate: float, rank_v: int,
             confirm: int, search_share: float, teams: str, from_traces: str, value_model: str,
             retain_from: str, retain_max: int) -> dict:
    import json
    import os
    import subprocess
    import time

    out = f"/mnt/halo/exit/{tag}"
    os.makedirs(out, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": "/opt/cricket"}
    cmd = [
        "python3", "-u", "-m", "cricket_captain.exit_data",
        "--workers", str(workers),
        "--sample-rate", str(sample_rate),
        "--rank-v", str(rank_v),
        "--confirm", str(confirm),
        "--search-share", str(search_share),
        "--out", out,
    ]
    if from_traces:
        cmd += ["--from-traces", from_traces]
    else:
        cmd += ["--cups", str(cups), "--seed0", str(seed0), "--teams", *teams.split(",")]
    if value_model:
        cmd += ["--value-model", value_model]
    if retain_from:
        cmd += ["--retain-from", retain_from, "--retain-max", str(retain_max)]

    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    last_commit = time.time()
    with open(f"{out}.log", "w") as log:
        for line in proc.stdout:
            log.write(line)
            log.flush()
            print(line, end="", flush=True)
            if time.time() - last_commit > 120:
                volume.commit()
                last_commit = time.time()
    rc = proc.wait()
    volume.commit()
    if rc:
        raise RuntimeError(f"exit_data exited {rc}; see exit/{tag}.log")
    return json.load(open(f"{out}/summary.json"))


@app.local_entrypoint()
def main(tag: str = "round1", cups: int = 480, seed0: int = 2000, workers: int = 32,
         sample_rate: float = 0.45, rank_v: int = 24, confirm: int = 200, search_share: float = 0.60,
         teams: str = "IND,ENG,WI,BAN,AFG,USA", from_traces: str = "", value_model: str = "",
         retain_from: str = "", retain_max: int = 2500):
    call = generate.spawn(tag, cups, seed0, workers, sample_rate, rank_v, confirm, search_share,
                          teams, from_traces, value_model, retain_from, retain_max)
    print(f"spawned exit_data job {call.object_id} (tag {tag})")
