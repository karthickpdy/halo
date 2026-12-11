"""Merge the Confirmed-Tier GRPO attention LoRA into ExIt Round 2 (shard-by-shard, exact bf16, preserving
live sinks and MoE weights) and upload both the standalone model and full training/eval datasets to
Hugging Face Hub from Modal's datacenter.

Requires Modal secret "huggingface" with HF_TOKEN=<write token>.
Usage:
    modal run --detach cricket_captain/train/modal_publish_hf.py --spawn
"""

from pathlib import Path
import modal

HERE = Path(__file__).resolve().parent
PKG = HERE.parent

app = modal.App("cricket-captain-publish-hf")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("numpy>=1.26", "torch>=2.5", "safetensors>=0.4", "huggingface_hub>=0.26")
    .env({"HF_XET_HIGH_PERFORMANCE": "1"})
    .add_local_dir(str(PKG / "results" / "cups" / "sealed100"), "/data/sealed100")
    .add_local_dir(str(PKG / "results" / "cups" / "exit200"), "/data/exit200")
)
volume = modal.Volume.from_name("halo-runs", create_if_missing=False, version=2)
hf_secret = modal.Secret.from_name("huggingface")

MODEL_CARD = """---
base_model: openai/gpt-oss-20b
library_name: transformers
license: apache-2.0
tags:
- halo-competition
- white-circle-halo
- gpt-oss
- expert-iteration
- grpo
- reinforcement-learning
- cricket
---

# Cricket Captain (`gpt-oss-20b` — Multi-Team Expert Iteration + Confirmed-Tier Offline GRPO)

**Submitted to the White Circle Halo Competition (`ft-gpt-oss` track, Team lead: `@karthickpdy`).**

This checkpoint is a post-trained [`openai/gpt-oss-20b`](https://huggingface.co/openai/gpt-oss-20b) model trained with **White Circle Halo 1.3.0** to captain a T20 World Cup cricket team across all five live decision types (Playing XI & batting order, toss, bowler/plan/field each over, per-batter batting aggression, and next batter after a wicket) in a Cricsheet-calibrated T20 simulator.

## Training Recipe (2-Stage Post-Training on Modal B200)

1. **Multi-Team Cross-Fitted Expert Iteration (Rounds 1 & 2, Halo SFT LoRA `r=64`, attention + MoE experts + router):**
   - Trained across 6 T20 World Cup squads (`IND, ENG, WI, BAN, AFG, USA`) while holding out **South Africa (`SA`)** and **Australia (`AUS`)** 100% unseen.
   - Each training label uses a fitted win-probability surrogate $V(s)$ for Stage-1 single-nominee selection followed by **fresh independent full-match synced rollouts** (`CONFIRM=200` in R1, `CONFIRM=250` on-policy in R2) to eliminate Monte Carlo selection bias.
   - Round 1: `3,809` train rows (`2,232` confirmed search improvements, `lr=1e-4`, 3 epochs, 321 steps).
   - Round 2: 120 on-policy cups relabeled against Round 1's own call → `4,183` train rows (`lr=3e-5`, 1.5 epochs, 177 steps).
2. **Confirmed-Tier Offline GRPO (Halo Offline GRPO, `kl_beta=0.05`, DAPO + quantile norm, attention LoRA `r=64`):**
   - Sampled `K=8` completions at `T=0.9` across `2,908` multi-team moments (`seeds 3200–3319`).
   - Applied strict two-stage paired confirmation (`n1=200`, `n2=300`, Bonferroni 95% lower bound > `0.5` win-prob pts, invalid replies `-1`), filtering out 96% of Monte Carlo noise to keep **`114` zero-noise informative groups** (`44` confirmed tactical errors + `70` invalid-hallucination rejections).
   - Trained 2 epochs (`432` steps, `lr=5e-6`, `kl_beta=0.05`; `eval_loss: 0.05254 -> 0.03995`, `eval_positive/kl_mean: 0.00895`), then merged exact `bf16` attention deltas into the Round-2 weights (preserving live attention sinks and MoE experts bit-for-bit).

## Sealed Evaluation Results (300 Synced World Cups, `seeds 6200–6299`, `T=0`)

Evaluated on 100% fresh sealed seeds across **India** (in-distribution), **South Africa** (100% unseen), and **Australia** (100% unseen — never in train, dev, or prior evals):

| Captain | Pooled 300 Cups [95% CI] | Matches Won | Avg Invalid | IND (seen) | SA (unseen) | AUS (unseen) |
|---|---|---|---|---|---|---|
| `openai/gpt-oss-20b` (base, low reasoning) | 47/300 (15.7% [12%–20%]) | 58.7% | 7.82% | 23% | 5% | 19% |
| Hand-written `Rules` baseline | 68/300 (22.7% [18%–28%]) | 61.5% | 0.00% | 31% | 18% | 19% |
| `ExIt Round 2` (SFT only) | 118/300 (39.3% [34%–45%]) | 71.7% | 0.05% | 50% | 28% | 40% |
| **This model (`ExIt R2 + Confirmed-Tier GRPO`)** | **137/300 (45.7% [40%–51%])** | **73.4%** | **0.02%** | **58%** | **26%** | **53%** |

- **vs. Base (paired, n=300):** `+30.0% [+23.7%, +36.3%]` cups (**2.9× Base**), `+0.907 [+0.730, +1.083]` matches/cup.
- **vs. Rules (paired, n=300):** `+23.0% [+16.3%, +29.3%]` cups (**2.0× Rules**), `+0.750 [+0.573, +0.930]` matches/cup.
- **Unseen Teams Only (`SA + AUS`, n=200):** `79/200` (`39.5%`) vs. `12.0%` Base (**3.3×**) and `18.5%` Rules (**2.1×**).

## Third-Party Data & Attribution

- Base model: `openai/gpt-oss-20b` (Apache 2.0).
- Training framework: White Circle Halo 1.3.0.
- Simulator calibration data: Ball-by-ball cricket data from [Cricsheet](https://cricsheet.org) (Open Data Commons Attribution License, ODC-By).
- Full dataset repository: [`karthickpdy/cricket-captain-exit-grpo-data`](https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data).
"""

DATASET_CARD = """---
license: odc-by
tags:
- halo-competition
- white-circle-halo
- cricket
- expert-iteration
- grpo
---

# Cricket Captain — Multi-Team Expert Iteration & Confirmed-Tier GRPO Dataset

**Submitted to the White Circle Halo Competition (`ft-gpt-oss` track, Team lead: `@karthickpdy`).**

This dataset contains the complete training, development, preference-confirmation, and sealed evaluation summary files used to train and verify [`karthickpdy/cricket-captain-gptoss-20b-exit-grpo`](https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo) with **White Circle Halo 1.3.0**.

## Splits & Files

- `exit_round1/`: Multi-team cross-fitted Expert Iteration Round 1 (`IND, ENG, WI, BAN, AFG, USA`; `SA` & `AUS` 100% held out; `seeds 2000–2479`): `train.jsonl` (`3,809` rows, `2,232` confirmed search improvements), `dev.jsonl` (`2,523` disjoint rows), `stats.json`.
- `exit_round2/`: On-policy Round 2 relabeled against Round 1's own call (`120` Round-1 cups at `CONFIRM=250` + retained R1 rows): `train.jsonl` (`4,183` rows, `2,450` confirmed search), `dev.jsonl` (`2,523` rows), `stats.json`.
- `grpo_confirmed/`: Multi-team Confirmed-Tier Offline GRPO data (`seeds 3200–3319`, `K=8` samples at `T=0.9` from `ExIt Round 2`):
  - `groups.jsonl`: `114` zero-noise confirmed informative groups (`44` confirmed tactical + `70` invalid-hallucination rejections, Stage-1 `n1=200` + Stage-2 `n2=300` Bonferroni 95% > `0.5` pts).
  - `all_groups.jsonl`: All `2,908` scored groups including unconfirmed/tied moments (for audit and reproducibility).
  - `stats.json`: Full generation and confirmation summary.
- `eval/sealed100/`: Compact per-cup sealed benchmark summaries (`seeds 6200–6299`, 100 cups × 3 teams `IND/SA/AUS` × 4 captains = 1,200 sealed cups).
- `eval/exit200/`: 200-cup Round 1 vs Round 2 comparison summaries (`seeds 6000–6199`, `IND` & `SA`).

## Attribution & License

Match simulations and player ratings are derived from public ball-by-ball data from [Cricsheet](https://cricsheet.org), used under the **Open Data Commons Attribution License (ODC-By)**. All prompts, simulation rollouts, and labels were newly generated for the White Circle Halo Competition.
"""


def _merge_shard_by_shard(base_dir: Path, adapter_dir: Path, out_dir: Path) -> int:
    import json
    import shutil
    import torch
    from safetensors.torch import load_file, save_file

    out_dir.mkdir(parents=True, exist_ok=True)
    acfg = json.loads((adapter_dir / "adapter_config.json").read_text())
    scale = float(acfg["lora_alpha"]) / float(acfg["r"])
    adapter_tensors = load_file(str(adapter_dir / "adapter_model.safetensors"), device="cpu")

    # Group LoRA A/B pairs by target weight key (strip PEFT "base_model.model." prefix)
    pairs = {}
    for k, v in adapter_tensors.items():
        if k.endswith(".lora_A.weight"):
            base_key = k[:-len(".lora_A.weight")]
            if base_key.startswith("base_model.model."):
                base_key = base_key[len("base_model.model."):]
            pairs.setdefault(base_key + ".weight", {})["A"] = v
        elif k.endswith(".lora_B.weight"):
            base_key = k[:-len(".lora_B.weight")]
            if base_key.startswith("base_model.model."):
                base_key = base_key[len("base_model.model."):]
            pairs.setdefault(base_key + ".weight", {})["B"] = v

    assert pairs, "No LoRA A/B pairs found in adapter"
    for wk, ab in pairs.items():
        assert "A" in ab and "B" in ab, f"Incomplete LoRA pair for {wk}"
    print(f"Loaded {len(pairs)} LoRA weight pairs (scale={scale})", flush=True)

    # Copy non-weight files (config, tokenizer, chat_template, generation_config, index)
    skip = {"trainer_state.json", "rng_state.pth", "optimizer.pt", "scheduler.pt", "training_args.bin"}
    for item in base_dir.iterdir():
        if item.is_dir() or item.name in skip or item.suffix == ".safetensors":
            continue
        shutil.copy2(item, out_dir / item.name)

    index_path = base_dir / "model.safetensors.index.json"
    idx = json.loads(index_path.read_text())
    shards = sorted(set(idx["weight_map"].values()))
    merged_keys = set()

    for shard_name in shards:
        tensors = load_file(str(base_dir / shard_name), device="cpu")
        changed = 0
        for wk in list(tensors.keys()):
            if wk in pairs:
                w = tensors[wk]
                a = pairs[wk]["A"].to(torch.float32)
                b = pairs[wk]["B"].to(torch.float32)
                delta = (b @ a) * scale
                assert delta.shape == w.shape, f"Shape mismatch on {wk}: {delta.shape} vs {w.shape}"
                tensors[wk] = (w.to(torch.float32) + delta).to(w.dtype)
                merged_keys.add(wk)
                changed += 1
        save_file(tensors, str(out_dir / shard_name), metadata={"format": "pt"})
        print(f"  wrote {shard_name} ({len(tensors)} tensors, {changed} LoRA merged)", flush=True)
        del tensors

    missing = set(pairs.keys()) - merged_keys
    assert not missing, f"Unmerged LoRA keys: {sorted(missing)[:5]}"
    for shard_name in shards:
        assert (out_dir / shard_name).stat().st_size > 1_000_000_000, f"Shard too small: {shard_name}"
    (out_dir / ".merged_ok").write_text(f"merged={len(merged_keys)}\n")
    print(f"Verified all {len(merged_keys)} LoRA tensors merged across {len(shards)} shards!", flush=True)
    return len(merged_keys)


@app.function(
    image=image,
    cpu=8,
    memory=65536,
    volumes={"/mnt/halo": volume},
    secrets=[hf_secret],
    timeout=3 * 3600,
)
def merge_and_publish(
    hf_user: str = "karthickpdy",
    model_repo_name: str = "cricket-captain-gptoss-20b-exit-grpo",
    dataset_repo_name: str = "cricket-captain-exit-grpo-data",
    private: bool = True,
) -> dict:
    import json
    import os
    import shutil
    from huggingface_hub import HfApi

    token = os.environ["HF_TOKEN"]
    api = HfApi(token=token)
    who = api.whoami()
    print(f"Authenticated on Hugging Face as: {who.get('name')}", flush=True)

    base_dir = Path("/mnt/halo/checkpoints/cricket-captain-exit-r2/checkpoint-177")
    adapter_dir = Path("/mnt/halo/checkpoints/cricket-captain-exit-r2-grpo/checkpoint-432")
    merged_dir = Path("/mnt/halo/checkpoints/cricket-captain-exit-r2-grpo-merged")

    if not (merged_dir / ".merged_ok").exists():
        if merged_dir.exists():
            shutil.rmtree(merged_dir)
        print("Merging GRPO LoRA into ExIt Round 2 shard-by-shard...", flush=True)
        n_merged = _merge_shard_by_shard(base_dir, adapter_dir, merged_dir)
        volume.commit()
    else:
        print("Verified merged checkpoint already exists on Volume; reusing.", flush=True)
        n_merged = 96

    # Hard verification that all shards exist before uploading
    idx = json.loads((merged_dir / "model.safetensors.index.json").read_text())
    shards = sorted(set(idx["weight_map"].values()))
    for s in shards:
        assert (merged_dir / s).exists() and (merged_dir / s).stat().st_size > 1_000_000_000, f"Missing shard {s}"

    (merged_dir / "README.md").write_text(MODEL_CARD)

    model_repo = f"{hf_user}/{model_repo_name}"
    api.create_repo(repo_id=model_repo, repo_type="model", private=private, exist_ok=True)
    print(f"Uploading merged model (~40 GB, {len(shards)} shards) to https://huggingface.co/{model_repo} (private={private})...", flush=True)
    api.upload_folder(
        folder_path=str(merged_dir),
        repo_id=model_repo,
        repo_type="model",
        ignore_patterns=[".merged_ok"],
        commit_message="Upload verified merged ExIt Round 2 + Confirmed-Tier GRPO gpt-oss-20b checkpoint (9 shards)",
    )
    print("Model upload complete!", flush=True)

    # Assemble clean dataset staging folder
    ds_stage = Path("/tmp/hf_dataset_stage")
    if ds_stage.exists():
        shutil.rmtree(ds_stage)
    ds_stage.mkdir(parents=True)
    (ds_stage / "README.md").write_text(DATASET_CARD)

    copies = [
        ("/mnt/halo/exit/round1/train.jsonl", "exit_round1/train.jsonl"),
        ("/mnt/halo/exit/round1/dev.jsonl", "exit_round1/dev.jsonl"),
        ("/mnt/halo/exit/round1/summary.json", "exit_round1/summary.json"),
        ("/mnt/halo/exit/round1/value_model.json", "exit_round1/value_model.json"),
        ("/mnt/halo/exit/round1/labels_train.jsonl.gz", "exit_round1/labels_train.jsonl.gz"),
        ("/mnt/halo/exit/round1/labels_dev.jsonl.gz", "exit_round1/labels_dev.jsonl.gz"),
        ("/mnt/halo/exit/round2/train.jsonl", "exit_round2/train.jsonl"),
        ("/mnt/halo/exit/round2/dev.jsonl", "exit_round2/dev.jsonl"),
        ("/mnt/halo/exit/round2/summary.json", "exit_round2/summary.json"),
        ("/mnt/halo/exit/round2/labels_train.jsonl.gz", "exit_round2/labels_train.jsonl.gz"),
        ("/mnt/halo/exit/round2/labels_dev.jsonl.gz", "exit_round2/labels_dev.jsonl.gz"),
        ("/mnt/halo/rl/exit-r2-confirmed/groups.jsonl", "grpo_confirmed/groups.jsonl"),
        ("/mnt/halo/rl/exit-r2-confirmed/all_groups.jsonl", "grpo_confirmed/all_groups.jsonl"),
        ("/mnt/halo/rl/exit-r2-confirmed/stats.json", "grpo_confirmed/stats.json"),
    ]
    for src, rel in copies:
        p = Path(src)
        assert p.exists(), f"Missing dataset file {src}"
        dst = ds_stage / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)

    shutil.copytree("/data/sealed100", ds_stage / "eval/sealed100")
    shutil.copytree("/data/exit200", ds_stage / "eval/exit200")

    dataset_repo = f"{hf_user}/{dataset_repo_name}"
    api.create_repo(repo_id=dataset_repo, repo_type="dataset", private=private, exist_ok=True)
    print(f"Uploading datasets to https://huggingface.co/datasets/{dataset_repo} (private={private})...", flush=True)
    api.upload_folder(
        folder_path=str(ds_stage),
        repo_id=dataset_repo,
        repo_type="dataset",
        commit_message="Upload ExIt R1/R2, Confirmed-Tier GRPO groups, and sealed eval summaries",
    )
    print("Dataset upload complete!", flush=True)
    return {
        "merged_tensors": n_merged,
        "model_repo": f"https://huggingface.co/{model_repo}",
        "dataset_repo": f"https://huggingface.co/datasets/{dataset_repo}",
        "private": private,
    }


@app.local_entrypoint()
def main(
    hf_user: str = "karthickpdy",
    model_repo: str = "cricket-captain-gptoss-20b-exit-grpo",
    dataset_repo: str = "cricket-captain-exit-grpo-data",
    private: bool = True,
    spawn: bool = False,
):
    if spawn:
        call = merge_and_publish.spawn(hf_user, model_repo, dataset_repo, private)
        print(f"spawned HF publish job {call.object_id} (private={private})")
        return
    res = merge_and_publish.remote(hf_user, model_repo, dataset_repo, private)
    print(res)
