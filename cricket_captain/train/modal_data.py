"""Generate more SFT moments on Modal CPUs (no GPU): sft_data.py on fresh training seeds.

    modal run --detach cricket_captain/train/modal_data.py --seed0 2150 --cups 400 --tag sft-more

Output on the Volume "halo-runs" under sftdata/<tag>/ (train.jsonl, dev.jsonl, labels_*.jsonl.gz,
summary.json); progress in sftdata/<tag>.log.
"""

from pathlib import Path

import modal

PKG = Path(__file__).resolve().parents[1]          # cricket_captain/
app = modal.App("cricket-captain-data")
image = (                                          # the eval image (cached), used here for CPU only
    modal.Image.from_registry(
        "public.ecr.aws/whitecircle/halo:vllm-0.32.0-1.3.0",
        setup_dockerfile_commands=["RUN ln -sf \"$(command -v python3)\" /usr/local/bin/python"])
    .entrypoint([])
    .run_commands(f"python3 -m pip install --no-cache-dir 'modal=={modal.__version__}'")
    .add_local_dir(str(PKG), "/opt/cricket/cricket_captain",
                   ignore=["runs/**", "results/baseline/**", "results/decision_quality/**", "results/sft/**",
                           "results/cups/**", "results/selfplay/**",
                           "data/cricsheet/ipl_json/**", "data/cricsheet/t20s_json/**", "data/cricsheet/*.zip",
                           "**/__pycache__/**", "train/**"])
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


@app.function(image=image, cpu=64, memory=131072, volumes={"/mnt/halo": volume}, timeout=6 * 3600)
def generate(seed0: int, cups: int, workers: int, tag: str) -> dict:
    import json, os, subprocess
    out = f"/mnt/halo/sftdata/{tag}"
    env = {**os.environ, "PYTHONPATH": "/opt/cricket"}
    os.makedirs(out, exist_ok=True)
    proc = subprocess.Popen(["python3", "-u", "-m", "cricket_captain.sft_data", "--seed0", str(seed0),
                             "--cups", str(cups), "--workers", str(workers), "--out", out],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    with open(f"{out}.log", "w") as log:
        for line in proc.stdout:                   # to the Volume and to the app logs
            log.write(line)
            print(line, end="", flush=True)
    rc = proc.wait()
    volume.commit()
    if rc:
        raise RuntimeError(f"sft_data exited {rc}; see sftdata/{tag}.log")
    return json.load(open(f"{out}/summary.json"))


@app.local_entrypoint()
def main(seed0: int = 2150, cups: int = 400, workers: int = 64, tag: str = "sft-more"):
    call = generate.spawn(seed0, cups, workers, tag)
    print(f"spawned data job {call.object_id} (tag {tag})")
