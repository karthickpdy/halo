"""Unified server for the Cricket Captain Hugging Face Space & local showcase.

Serves:
  - /                 Interactive Writeup, Sealed 300-Cup Explorer, & Side-by-Side Replay Studio
  - /space/*          Static assets & replay data for the showcase
  - /play             Full live playable "Captain's Call" T20 game (embedded or standalone)
  - /api/*            Existing playable game API (pure Python stdlib, zero external deps)

Usage:
    python3 -m cricket_captain.space.server --host 0.0.0.0 --port 7860
"""

import argparse
import pathlib
from http.server import ThreadingHTTPServer

from cricket_captain import game as G
from cricket_captain import server as game_server
from cricket_captain import squads

SPACE_DIR = pathlib.Path(__file__).resolve().parent
WEB_DIR = SPACE_DIR.parent / "web"

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


class SpaceHandler(game_server.Handler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/scenarios":
            return self._send(200, game_server.api(path, {}))
        if path in ("/", "/index.html"):
            return self._send(200, (SPACE_DIR / "index.html").read_bytes(), MIME[".html"])
        if path == "/play" or path == "/play/":
            return self._send(200, (WEB_DIR / "index.html").read_bytes(), MIME[".html"])
        if path in ("/app.js", "/hawkeye.js", "/style.css"):
            ext = pathlib.Path(path).suffix
            return self._send(200, (WEB_DIR / path.lstrip("/")).read_bytes(), MIME[ext])
        if path.startswith("/space/"):
            rel = path[len("/space/"):]
            target = (SPACE_DIR / rel).resolve()
            if SPACE_DIR in target.parents and target.is_file():
                ext = target.suffix
                return self._send(200, target.read_bytes(), MIME.get(ext, "application/octet-stream"))
        self._send(404, {"error": "not found"})


def serve(host="0.0.0.0", port=7860):
    return ThreadingHTTPServer((host, port), SpaceHandler)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Captain's Call — Halo Competition Interactive Space")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--archive", default="", help="optional directory to archive web games")
    args = ap.parse_args(argv)
    G.ARCHIVE_DIR = args.archive or None
    for sc in squads.SCENARIOS.values():
        G.model_for(sc)
    srv = serve(args.host, args.port)
    print(f"Cricket Captain Space running at http://{args.host}:{srv.server_address[1]}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
