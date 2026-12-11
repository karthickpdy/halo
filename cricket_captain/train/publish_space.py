"""Stage and publish the Cricket Captain interactive Hugging Face Space (Docker SDK).

Uploads only the lean runtime files needed by the Space (cricket_captain Python package +
web/ + space/ + Dockerfile + README.md — zero large runs/ or training logs).

Usage:
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 cricket_captain/train/publish_space.py \
        --repo karthickpdy/cricket-captain-halo
"""

import argparse
import pathlib
import shutil
import tempfile

from huggingface_hub import HfApi

HERE = pathlib.Path(__file__).resolve().parent
PKG = HERE.parent
SPACE_SRC = PKG / "space"

EXCLUDE_DIRS = {"__pycache__", "runs", "data", "train", "tests", "docs", "results", ".pytest_cache"}


def stage_space(dest: pathlib.Path) -> int:
    shutil.copy2(SPACE_SRC / "Dockerfile", dest / "Dockerfile")
    shutil.copy2(SPACE_SRC / "README.md", dest / "README.md")

    pkg_dst = dest / "cricket_captain"
    pkg_dst.mkdir(parents=True, exist_ok=True)
    count = 2
    for item in PKG.iterdir():
        if item.name in EXCLUDE_DIRS or item.name.startswith("."):
            continue
        if item.is_dir():
            shutil.copytree(
                item,
                pkg_dst / item.name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
            )
            count += sum(1 for p in (pkg_dst / item.name).rglob("*") if p.is_file())
        elif item.is_file() and item.suffix in (".py", ".json", ".md"):
            shutil.copy2(item, pkg_dst / item.name)
            count += 1
    return count


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default="karthickpdy/cricket-captain-halo")
    ap.add_argument("--private", action="store_true", help="create private Space (default: public for competition writeup)")
    args = ap.parse_args()

    api = HfApi()
    who = api.whoami()
    print(f"Authenticated on Hugging Face as: {who.get('name')}")
    api.create_repo(repo_id=args.repo, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = pathlib.Path(tmp)
        n = stage_space(stage)
        print(f"Staged {n} files; uploading to https://huggingface.co/spaces/{args.repo} ...")
        api.upload_folder(
            folder_path=str(stage),
            repo_id=args.repo,
            repo_type="space",
            commit_message="Publish Captain's Call interactive writeup, sealed replays & live game",
        )
    print(f"Done! Space URL: https://huggingface.co/spaces/{args.repo}")


if __name__ == "__main__":
    main()
