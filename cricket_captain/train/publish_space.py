"""Stage and publish the Cricket Captain interactive Hugging Face Space.

Defaults to a 100% free Hugging Face Static Space (`--sdk static`), which loads instantaneously
with zero cold starts and serves the full interactive Overview, 300-Tournament Benchmark Explorer,
India Turning-Point Match Replays, and Complete Competition Writeup.

Usage:
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 cricket_captain/train/publish_space.py \
        --repo karthickpdy/cricket-captain-halo
"""

import argparse
import pathlib
import shutil
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PKG = HERE.parent
SPACE_SRC = PKG / "space"
WEB_SRC = PKG / "web"

WASM_PKG_FILES = (
    "__init__.py",
    "ballmodel.py",
    "cricsheet.py",
    "mechanics.py",
    "squads.py",
    "engine.py",
    "records.py",
    "game.py",
    "tournament.py",
    "server.py",
)

EXCLUDE_DIRS = {"__pycache__", "runs", "data", "train", "tests", "docs", "results", ".pytest_cache"}

STATIC_README = """---
title: CrickSim — Post-Training gpt-oss-20b with Halo
emoji: 🏏
colorFrom: green
colorTo: gray
sdk: static
pinned: true
license: apache-2.0
---

# CrickSim: Teaching `gpt-oss-20b` to Captain a T20 World Cup

Live playable in-browser T20 cricket simulator (Pyodide WebAssembly), 300 held-out T20 World Cup benchmark explorer, and side-by-side 3D Hawk-Eye India match replays for the **White Circle Halo Competition (`ft-gpt-oss`, Team lead: `@karthickpdy`)**.

- **Merged Model:** [`karthickpdy/cricket-captain-gptoss-20b-exit-grpo`](https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo)
- **Dataset:** [`karthickpdy/cricket-captain-exit-grpo-data`](https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data)
- **Data Attribution:** Ball-by-ball cricket data from [Cricsheet](https://cricsheet.org) (ODC-By).
"""

def stage_static(dest: pathlib.Path) -> int:
    (dest / "README.md").write_text(STATIC_README)
    shutil.copy2(SPACE_SRC / "style.css", dest / "style.css")
    shutil.copy2(SPACE_SRC / "hawkeye.js", dest / "hawkeye.js")

    html = (SPACE_SRC / "index.html").read_text()
    html = html.replace('href="/space/style.css"', 'href="./style.css"')
    html = html.replace('src="/space/hawkeye.js"', 'src="./hawkeye.js"')
    html = html.replace('src="/space/app.js"', 'src="./app.js"')
    html = html.replace('href="/play"', 'href="./play.html"')
    html = html.replace('data-src="/play"', 'data-src="./play.html"')
    (dest / "index.html").write_text(html)

    js = (SPACE_SRC / "app.js").read_text()
    js = js.replace('fetch("/space/data/replays.json")', 'fetch("./data/replays.json")')
    (dest / "app.js").write_text(js)

    # Live in-browser playable game powered by Pyodide WebAssembly + exact Python engine
    shutil.copy2(WEB_SRC / "style.css", dest / "play_style.css")
    shutil.copy2(WEB_SRC / "app.js", dest / "play_app.js")
    shutil.copy2(SPACE_SRC / "pyodide_bridge.js", dest / "pyodide_bridge.js")

    play_html = (WEB_SRC / "index.html").read_text()
    play_html = play_html.replace('href="/style.css"', 'href="./play_style.css"')
    play_html = play_html.replace('src="/hawkeye.js"', 'src="./hawkeye.js"')
    play_html = play_html.replace(
        '<script src="/app.js"></script>',
        '<script src="./pyodide_bridge.js"></script>\n<script src="./play_app.js"></script>',
    )
    (dest / "play.html").write_text(play_html)

    (dest / "data").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SPACE_SRC / "data" / "replays.json", dest / "data" / "replays.json")
    shutil.copy2(SPACE_SRC / "data" / "wc_models.json", dest / "data" / "wc_models.json")

    py_dst = dest / "py"
    py_dst.mkdir(parents=True, exist_ok=True)
    for name in WASM_PKG_FILES:
        shutil.copy2(PKG / name, py_dst / name)
    shutil.copy2(SPACE_SRC / "wasm_runtime.py", py_dst / "wasm_runtime.py")

    return sum(1 for p in dest.rglob("*") if p.is_file())


def stage_docker(dest: pathlib.Path) -> int:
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
    ap.add_argument("--sdk", choices=("static", "docker"), default="static")
    ap.add_argument("--private", action="store_true")
    ap.add_argument("--stage-only", help="Stage the Space into this local directory without uploading")
    args = ap.parse_args()

    if args.stage_only:
        dest = pathlib.Path(args.stage_only)
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        n = stage_static(dest) if args.sdk == "static" else stage_docker(dest)
        print(f"Staged {n} files ({args.sdk}) into {dest}")
        return

    from huggingface_hub import HfApi

    api = HfApi()
    who = api.whoami()
    print(f"Authenticated on Hugging Face as: {who.get('name')}")
    api.create_repo(repo_id=args.repo, repo_type="space", space_sdk=args.sdk, private=args.private, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = pathlib.Path(tmp)
        n = stage_static(stage) if args.sdk == "static" else stage_docker(stage)
        print(f"Staged {n} files ({args.sdk}); uploading to https://huggingface.co/spaces/{args.repo} ...")
        api.upload_folder(
            folder_path=str(stage),
            repo_id=args.repo,
            repo_type="space",
            commit_message=f"Publish Captain's Call interactive showcase with live Pyodide play ({args.sdk} Space)",
        )
    print(f"Done! Live Space URL: https://huggingface.co/spaces/{args.repo}")


if __name__ == "__main__":
    main()
