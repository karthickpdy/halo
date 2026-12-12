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

from huggingface_hub import HfApi

HERE = pathlib.Path(__file__).resolve().parent
PKG = HERE.parent
SPACE_SRC = PKG / "space"

EXCLUDE_DIRS = {"__pycache__", "runs", "data", "train", "tests", "docs", "results", ".pytest_cache"}

STATIC_README = """---
title: Captain's Call — Post-Training gpt-oss-20b with Halo
emoji: 🏏
colorFrom: green
colorTo: gray
sdk: static
pinned: true
license: apache-2.0
---

# Captain's Call: Teaching `gpt-oss-20b` to Captain a T20 World Cup

Interactive writeup, 300-tournament benchmark explorer, and same-luck India match replays for the **White Circle Halo Competition (`ft-gpt-oss`, Team lead: `@karthickpdy`)**.

- **Merged Model:** [`karthickpdy/cricket-captain-gptoss-20b-exit-grpo`](https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo)
- **Dataset:** [`karthickpdy/cricket-captain-exit-grpo-data`](https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data)
- **Data Attribution:** Ball-by-ball cricket data from [Cricsheet](https://cricsheet.org) (ODC-By).
"""

STATIC_PLAY_REPLACEMENT = """    <!-- TAB 4: PLAY LIVE -->
    <section id="tab-play" class="tab-panel">
      <article class="article">
        <header class="article-header">
          <h1>Play Captain's Call locally in 10 seconds</h1>
          <div class="article-byline">100% Python standard library &middot; zero pip installs &middot; runs on macOS, Linux, or Windows</div>
        </header>
        <section>
          <p>
            The live playable T20 World Cup game runs on our Cricsheet-calibrated Python engine with zero third-party
            dependencies. Clone the repository and start the local server to play a 2-minute World Cup Final or a full
            8-team tournament right in your browser:
          </p>
          <pre class="code">git clone -b work https://github.com/karthickpdy/halo.git
cd halo
python3 -m cricket_captain.space.server --host 127.0.0.1 --port 7860
# Then open http://127.0.0.1:7860/play in your browser</pre>
          <div class="note-box" style="margin-top:20px;">
            <strong>What happens on first launch:</strong> The engine downloads public Cricsheet T20I/IPL ball-by-ball
            JSON files (~20 MB, ODC-By) and fits player ratings in a few seconds. You then pick your Starting XI, call
            the coin toss, and manage every over (batting aggression, bowler selection, bowling plan, and field setting)
            using the exact same interface our fine-tuned <code>gpt-oss-20b</code> model plays.
          </div>
        </section>
      </article>
    </section>"""


def stage_static(dest: pathlib.Path) -> int:
    (dest / "README.md").write_text(STATIC_README)
    shutil.copy2(SPACE_SRC / "style.css", dest / "style.css")
    shutil.copy2(SPACE_SRC / "hawkeye.js", dest / "hawkeye.js")

    html = (SPACE_SRC / "index.html").read_text()
    html = html.replace('href="/space/style.css"', 'href="./style.css"')
    html = html.replace('src="/space/hawkeye.js"', 'src="./hawkeye.js"')
    html = html.replace('src="/space/app.js"', 'src="./app.js"')
    # Replace the localhost iframe Play tab with clean zero-dep local play instructions
    start_marker = "    <!-- TAB 4: PLAY LIVE -->"
    end_marker = "    </section>\n  </main>"
    assert start_marker in html and end_marker in html, "Could not locate Play Live tab markers"
    s_idx = html.index(start_marker)
    e_idx = html.index(end_marker) + len("    </section>")
    html = html[:s_idx] + STATIC_PLAY_REPLACEMENT + html[e_idx:]
    (dest / "index.html").write_text(html)

    js = (SPACE_SRC / "app.js").read_text()
    js = js.replace('fetch("/space/data/replays.json")', 'fetch("./data/replays.json")')
    (dest / "app.js").write_text(js)

    (dest / "data").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SPACE_SRC / "data" / "replays.json", dest / "data" / "replays.json")
    return 6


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
    args = ap.parse_args()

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
            commit_message=f"Publish Captain's Call interactive showcase ({args.sdk} Space)",
        )
    print(f"Done! Live Space URL: https://huggingface.co/spaces/{args.repo}")


if __name__ == "__main__":
    main()
