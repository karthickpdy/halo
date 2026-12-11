"""Offline GRPO of the SFT captain on Modal (one B200), following Halo's human-docs/modal.md.

    modal run cricket_captain/train/modal_rl_train.py --groups rl/sft-k8/groups.jsonl
    modal run cricket_captain/train/modal_rl_train.py --groups ... --max-steps 10    # smoke test
    modal run cricket_captain/train/modal_rl_train.py --config offline-grpo-gptoss-20b-lora-kl.yaml \
        --run-name cricket-captain-gptoss-20b-grpo-kl                              # attempt 2: KL to SFT

The groups file is on the Volume (written by modal_rl_data.py). Spends Modal credits: launch only when approved.
"""
_SFT_DOC = """SFT of gpt-oss-20b on Modal (one B200), following Halo's human-docs/modal.md.

    modal run cricket_captain/train/modal_sft.py                    # LoRA on attention + expert MLPs
    modal run cricket_captain/train/modal_sft.py --attention-only   # fallback if expert LoRA is refused at ep1
    modal run cricket_captain/train/modal_sft.py --max-steps 20     # smoke test: loads, trains 20 steps, saves
    CRICKET_SFT_TRAIN=<file> CRICKET_SFT_DEV=<file> modal run ...   # other files (e.g. a smoke-test set)

The data (cricket_captain/results/sft/train.jsonl) is copied into the image; checkpoints go to the
Modal Volume "halo-runs" under checkpoints/<run name>. Runs Halo 1.3.0 from the published image.
Spends Modal credits: launch only when approved.
"""
import os
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
CONFIGS = ("offline-grpo-gptoss-20b-lora.yaml", "offline-grpo-gptoss-20b-lora-kl.yaml")
DATA = HERE.parent / "results" / "sft"


app = modal.App("cricket-captain-grpo")
image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:blackwell-1.3.0")
    .entrypoint([])
    .run_commands("pip install --upgrade 'typing_extensions>=4.14' 'aiohttp>=3.12' 'whitehalo==1.3.0'")
    .env({"PYTHONPATH": "/workspace", "CUDA_DEVICE_MAX_CONNECTIONS": "1",
          "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", "HF_HOME": "/mnt/halo/hf",
          "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets", "TMPDIR": "/mnt/halo/tmp", "HALO_DATA_ROOT": "/mnt/halo",
          "HALO_IN_CONTAINER": "1"})
    .add_local_dir(str(HERE), "/data/cricket", ignore=lambda p: p.name not in CONFIGS)
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


@app.function(image=image, gpu="B200", memory=131072, volumes={"/mnt/halo": volume}, timeout=4 * 3600)
# gpt-oss-20b is public, so no Hugging Face token is needed to download it.
def train(run_name: str, groups: str, max_steps: int, config: str, base_model: str = "",
          learning_rate: float = 0.0, kl_beta: float = -1.0, epochs: float = 0.0,
          grad_accum: int = 0, warmup_steps: int = -1, save_steps: int = 0) -> int:
    import json
    import os
    import subprocess

    import yaml

    for sub in ("hf", "hf/datasets", "tmp", "checkpoints", "data"):
        (Path("/mnt/halo") / sub).mkdir(parents=True, exist_ok=True)
    cfg = yaml.safe_load(open(f"/data/cricket/{config}"))
    rows = [json.loads(line) for line in open(f"/mnt/halo/{groups}")]
    data = Path(f"/mnt/halo/data/{run_name}.jsonl")
    with open(data, "w") as f:           # Halo's three columns only
        for r in rows:
            f.write(json.dumps({k: r[k] for k in ("prompt", "completions", "rewards")}) + "\n")
    cfg["dataset"] = str(data)
    cfg["chat_template"] = "/workspace/jinja-templates/gpt-oss/gpt-oss-multiturn.jinja"
    cfg["output_dir"] = f"/mnt/halo/checkpoints/{run_name}"
    if base_model:
        cfg["model_name_or_path"] = base_model
    if learning_rate:
        cfg["learning_rate"] = learning_rate
    if kl_beta >= 0.0:
        cfg["kl_beta"] = kl_beta
    if epochs:
        cfg["num_train_epochs"] = epochs
    if grad_accum:
        cfg["gradient_accumulation_steps"] = grad_accum
    if warmup_steps >= 0:
        cfg["warmup_steps"] = warmup_steps
    if save_steps:
        cfg["save_steps"] = save_steps
        cfg["eval_steps"] = save_steps
    if max_steps:
        cfg["max_steps"] = max_steps
        cfg["save_steps"] = max_steps
        cfg["eval_steps"] = max_steps
    path = Path(f"/mnt/halo/tmp/{run_name}.yaml")
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    print(path.read_text(), flush=True)
    os.chdir("/workspace")
    rc = subprocess.run(["halo", "launch", "grpo/offline", str(path), "-n", "1"]).returncode
    volume.commit()
    return rc


@app.local_entrypoint()
def main(groups: str = "rl/sft-k8/groups.jsonl", run_name: str = "cricket-captain-gptoss-20b-grpo-lora",
         max_steps: int = 0, config: str = CONFIGS[0], base_model: str = "", learning_rate: float = 0.0,
         kl_beta: float = -1.0, epochs: float = 0.0, grad_accum: int = 0, warmup_steps: int = -1,
         save_steps: int = 0, spawn: bool = False):
    if config not in CONFIGS:
        raise SystemExit(f"--config must be one of {CONFIGS}")
    if spawn:
        call = train.spawn(run_name, groups, max_steps, config, base_model, learning_rate, kl_beta, epochs,
                           grad_accum, warmup_steps, save_steps)
        print(f"spawned GRPO training {call.object_id} ({run_name})")
        return
    rc = train.remote(run_name, groups, max_steps, config, base_model, learning_rate, kl_beta, epochs,
                      grad_accum, warmup_steps, save_steps)
    if rc != 0:
        raise SystemExit(rc)
