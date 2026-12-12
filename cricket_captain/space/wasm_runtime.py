"""In-browser (Pyodide WebAssembly) runtime adapter for Captain's Call.

Reconstructs the pre-fitted Cricsheet BallModels from wc_models.json, wires up
tournament real XIs without needing Cricsheet downloads or OS threads, and
routes /api/* calls straight into cricket_captain.server.api().
"""

import json
import pathlib
import sys
import types

# Pyodide unvendors `ssl`; cricsheet downloads are never used in the browser because
# pre-fitted World Cup ratings and real XIs are loaded directly from wc_models.json.
try:
    import ssl  # noqa: F401
except ImportError:
    sys.modules.setdefault("cricket_captain.cricsheet", types.ModuleType("cricket_captain.cricsheet"))

from cricket_captain import game as G
from cricket_captain import server as S
from cricket_captain import tournament as T
from cricket_captain.ballmodel import BallModel

_ORIG_BUILD_REPORT = G.Game.build_report


def _rebuild_model(d):
    bm = object.__new__(BallModel)
    bm.before = d["before"]
    bm.window_start = d["window_start"]
    bm.n_matches = d["n_matches"]
    bm.n_balls = d["n_balls"]
    bm.environment = d["environment"]
    bm.environment_seasons = None
    bm.league = [[tuple(p) for p in inn] for inn in d["league"]]
    bm.pos = {(int(k.split("|")[0]), int(k.split("|")[1])): tuple(v) for k, v in d["pos"].items()}
    bm.settle = {(int(k.split("|")[0]), int(k.split("|")[1])): tuple(v) for k, v in d["settle"].items()}
    bm.bat = {k: tuple(v) for k, v in d["bat"].items()}
    bm.bowl = {k: tuple(v) for k, v in d["bowl"].items()}
    bm.bowl_phase = {
        (k.rsplit("|", 1)[0], int(k.rsplit("|", 1)[1])): tuple(v)
        for k, v in d["bowl_phase"].items()
    }
    bm.bat_style = {
        (k.rsplit("|", 1)[0], bool(int(k.rsplit("|", 1)[1]))): tuple(v)
        for k, v in d["bat_style"].items()
    }
    bm.extras_rate = [tuple(x) for x in d["extras_rate"]]
    bm.bowler_extras = {k: tuple(v) for k, v in d["bowler_extras"].items()}
    bm.wicket_kinds = [(k, float(p)) for k, p in d["wicket_kinds"]]
    bm.keepers = dict(d["keepers"])
    bm.balls_batted = dict(d["balls_batted"])
    bm.balls_bowled = dict(d["balls_bowled"])
    bm.usual_pos = dict(d["usual_pos"])
    bm.country = {}
    bm.side_bat = {}
    bm.side_bowl = {}
    bm._cache = {}
    bm._base = {}
    return bm


def init(models_path):
    raw = json.loads(pathlib.Path(models_path).read_text())
    models = {k: _rebuild_model(v) for k, v in raw["models"].items()}
    real_xis = raw["real_xis"]

    # Pre-populate caches so cricsheet downloads are never triggered in browser.
    for sid, bm in models.items():
        if sid != "cup":
            G._MODELS[sid] = bm
    if "cup" in models:
        T._MODEL = models["cup"]

    def _wasm_real_xi(squad, date, opponent=None):
        if opponent:
            xi = real_xis.get(f"{squad.short}|{date}|{opponent}")
            if xi:
                return list(xi)
        xi = real_xis.get(f"{squad.short}|{date}|")
        return list(xi) if xi else None

    T.real_xi = _wasm_real_xi

    # Browser-friendly rollout counts (fast single-threaded WASM, no disk writes or OS threads).
    G.ARCHIVE_DIR = None
    G.WINPROB_ROLLOUTS = 40
    G.RANK_ROLLOUTS = 16
    G.CONFIRM_ROLLOUTS = 36
    G.Game.start_grading = lambda self: None

    def _wasm_build_report(self, wait=True):
        if self.report is not None:
            return self.report
        if not wait and any("grade" not in e for e in self._gradable()):
            # Grade one decision per poll so the browser UI stays responsive.
            self._grade_next()
            if any("grade" not in e for e in self._gradable()):
                return {"ready": False, "progress": round(self.report_progress(), 2)}
        return _ORIG_BUILD_REPORT(self, wait=True)

    G.Game.build_report = _wasm_build_report
    return {"loaded_models": sorted(models.keys()), "real_xis": len(real_xis)}


def dispatch(path, body_json="{}"):
    try:
        body = json.loads(body_json) if body_json else {}
        payload = S.api(path, body)
        return json.dumps({"status": 200, "body": payload})
    except LookupError as e:
        return json.dumps({"status": 404, "body": {"error": str(e)}})
    except (ValueError, KeyError, TypeError) as e:
        return json.dumps({"status": 400, "body": {"error": str(e)}})
    except Exception as e:
        return json.dumps({"status": 500, "body": {"error": f"{type(e).__name__}: {e}"}})
