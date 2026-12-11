"""SFT of gpt-oss-20b on Modal (one B200), following Halo's human-docs/modal.md.

    modal run cricket_captain/train/modal_sft.py                    # LoRA on attention + expert MLPs
    modal run cricket_captain/train/modal_sft.py --attention-only   # fallback if expert LoRA is refused at ep1
    modal run cricket_captain/train/modal_sft.py --max-steps 20     # smoke test: loads, trains 20 steps, saves
    CRICKET_SFT_TRAIN=<file> CRICKET_SFT_DEV=<file> modal run ...   # other files (e.g. a smoke-test set)
    # a self-play round: the kept calls (selfplay_data.py), continuing from the previous round's checkpoint
    CRICKET_SFT_TRAIN=cricket_captain/results/selfplay/round1/train.jsonl modal run cricket_captain/train/modal_sft.py \
        --run-name cricket-captain-selfplay-r1 --epochs 1 --learning-rate 2e-5 \
        --base-model /mnt/halo/checkpoints/cricket-captain-gptoss-20b-sft-lora/checkpoint-414

The data (cricket_captain/results/sft/train.jsonl) is copied into the image; checkpoints go to the
Modal Volume "halo-runs" under checkpoints/<run name>. Runs Halo 1.3.0 from the published image.
Spends Modal credits: launch only when approved.
"""
import os
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "sft-gptoss-20b-lora.yaml"
DATA = HERE.parent / "results" / "sft"
# CRICKET_SFT_TRAIN overrides the training file (e.g. a small smoke-test file)
TRAIN = Path(os.environ.get("CRICKET_SFT_TRAIN", DATA / "train.jsonl"))
DEV = Path(os.environ.get("CRICKET_SFT_DEV", DATA / "dev.jsonl"))

app = modal.App("cricket-captain-sft")
image = (
    modal.Image.from_registry("public.ecr.aws/whitecircle/halo:blackwell-1.3.0")
    .entrypoint([])
    .run_commands("pip install --upgrade 'typing_extensions>=4.14' 'aiohttp>=3.12' 'whitehalo==1.3.0'")
    .env({"PYTHONPATH": "/workspace", "CUDA_DEVICE_MAX_CONNECTIONS": "1",
          "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", "HF_HOME": "/mnt/halo/hf",
          "HF_DATASETS_CACHE": "/mnt/halo/hf/datasets", "TMPDIR": "/mnt/halo/tmp", "HALO_DATA_ROOT": "/mnt/halo",
          "HALO_IN_CONTAINER": "1"})
    .add_local_file(str(TRAIN), "/data/cricket/train.jsonl")
    .add_local_file(str(DEV), "/data/cricket/dev.jsonl")
    .add_local_file(str(CONFIG), "/data/cricket/sft.yaml")
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=True, version=2)


@app.function(image=image, gpu="B200", memory=131072, volumes={"/mnt/halo": volume}, timeout=4 * 3600)
# gpt-oss-20b is public, so no Hugging Face token is needed to download it.
def train(run_name: str, attention_only: bool, max_steps: int, base_model: str = "", epochs: float = 0.0,
          learning_rate: float = 0.0, volume_data_dir: str = "") -> int:
    import os
    import subprocess

    import yaml

    for sub in ("hf", "hf/datasets", "tmp", "checkpoints"):
        (Path("/mnt/halo") / sub).mkdir(parents=True, exist_ok=True)
    cfg = yaml.safe_load(open("/data/cricket/sft.yaml"))
    # train and test splits from our files (test = the dev cups), so Halo evaluates on held-out cups
    from datasets import DatasetDict, load_dataset
    data_dir = f"/mnt/halo/data/{run_name}"
    train_file = f"{volume_data_dir}/train.jsonl" if volume_data_dir else "/data/cricket/train.jsonl"
    dev_file = f"{volume_data_dir}/dev.jsonl" if volume_data_dir else "/data/cricket/dev.jsonl"
    DatasetDict({"train": load_dataset("json", data_files=train_file, split="train"),
                 "test": load_dataset("json", data_files=dev_file, split="train")}).save_to_disk(data_dir)
    cfg["dataset"] = data_dir
    cfg["chat_template"] = "/workspace/jinja-templates/gpt-oss/gpt-oss-multiturn.jinja"
    cfg["output_dir"] = f"/mnt/halo/checkpoints/{run_name}"
    if base_model:              # self-play rounds continue from the previous round's checkpoint on the Volume
        cfg["model_name_or_path"] = base_model
    if epochs:
        cfg["num_train_epochs"] = epochs
    if learning_rate:
        cfg["learning_rate"] = learning_rate
    if attention_only:
        cfg["lora_target_modules"] = "q_proj,k_proj,v_proj,o_proj"
        cfg.pop("merge_expert_lora_on_save", None)
    if max_steps:
        cfg["max_steps"] = max_steps
        cfg["save_steps"] = max_steps
    path = Path(f"/mnt/halo/tmp/{run_name}.yaml")
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    print(path.read_text(), flush=True)
    os.chdir("/workspace")
    rc = subprocess.run(["halo", "launch", "sft", str(path), "-n", "1"]).returncode
    volume.commit()
    return rc


@app.local_entrypoint()
def main(run_name: str = "cricket-captain-gptoss-20b-sft-lora", attention_only: bool = False, max_steps: int = 0,
         base_model: str = "", epochs: float = 0.0, learning_rate: float = 0.0, spawn: bool = False,
         volume_data_dir: str = ""):
    if spawn:       # with `modal run --detach`: the run finishes in the cloud even if this client drops
        call = train.spawn(run_name, attention_only, max_steps, base_model, epochs, learning_rate, volume_data_dir)
        print(f"spawned training {call.object_id} ({run_name})")
        return
    rc = train.remote(run_name, attention_only, max_steps, base_model, epochs, learning_rate, volume_data_dir)
    if rc != 0:
        raise SystemExit(rc)
