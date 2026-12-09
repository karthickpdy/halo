"""Publishable records: full match records, run manifests and version stamps.

A run folder (written by llm_captain.run_cups(out_dir=...)) holds:

    manifest.json        who captained, which model and settings, code and simulator versions,
                         seeds, totals (calls, tokens, cost) and the headline metrics
    decisions.jsonl.gz   one line per decision: run, captain, match, position and score, the
                         exact prompt, the raw reply, the parsed action, validity, fallback,
                         and the API call's id, token usage, reasoning text (when the model
                         returns it) and time
    matches.jsonl.gz     one line per match (every match of every cup, including AI v AI):
                         captains, XIs, toss, scorecards, fall of wickets, overs, every
                         delivery with its commentary, and India's win chance at the start of
                         every over (when the run measured it)
    cups.jsonl           one line per cup: final tables, knockout results, champion

Matches are fully determined by the cup seed and the replies, so a run can be rebuilt from
decisions.jsonl.gz with llm_captain.replay (every prompt is checked against the recording).
"""

import datetime as dt
import gzip
import hashlib
import json
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
SIMULATOR_FILES = ("ballmodel.py", "cricsheet.py", "engine.py", "mechanics.py", "squads.py", "tournament.py",
                   "llm_captain.py")
RULES_CAPTAIN = "AI captain (hand-written rules: cricket_captain.engine.DefaultCaptain)"
DATA_CREDIT = "Ball-by-ball data from Cricsheet (cricsheet.org), Open Data Commons Attribution License"


def simulator_version():
    """Hash of the simulator's source files: two runs with the same hash play the same game."""
    h = hashlib.sha256()
    for name in SIMULATOR_FILES:
        h.update(name.encode())
        h.update((HERE / name).read_bytes())
    return h.hexdigest()[:16]


def code_version():
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    return {"commit": git("rev-parse", "HEAD") or None,
            "dirty": bool(git("status", "--porcelain", "--", "."))}


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ---------- one match ----------

def innings_record(inn):
    bat, bowl = inn.batting, inn.bowling
    full = lambda team, n: team.attrs[n].full if n in team.attrs else n
    batted = [inn.cards[n] for n in inn.cards]
    card = [{"name": c.name, "full": full(bat, c.name), "position": c.position, "runs": c.runs, "balls": c.balls,
             "fours": c.fours, "sixes": c.sixes, "dismissal": c.dismissal or "not out"} for c in batted]
    card += [{"name": n, "full": full(bat, n), "position": None, "dismissal": "did not bat"} for n in inn.yet_to_bat]
    bowling = [{"name": b.name, "full": full(bowl, b.name), "overs": b.overs, "balls": b.balls, "maidens": b.maidens,
                "runs": b.runs, "wickets": b.wickets, "wides": b.wides, "noballs": b.noballs, "dots": b.dots}
               for b in inn.bowl_cards.values() if b.balls or b.wides or b.noballs]
    return {"number": inn.number, "batting": bat.short, "bowling": bowl.short, "runs": inn.runs,
            "wickets": inn.wickets, "overs": inn.overs_str, "legal_balls": inn.legal, "extras": inn.extras,
            "target": inn.target, "batting_card": card, "bowling_card": bowling,
            "fall_of_wickets": list(inn.fow), "overs_log": list(inn.overs_log)}


def match_record(m, **meta):
    """Everything that happened in a match, ready to publish. `meta` adds ids, stage, captains."""
    teams = {t.short: {"name": t.name, "xi": list(t.players), "xi_full": [t.attrs[n].full if n in t.attrs else n
                                                                           for n in t.players],
                       "keeper": t.keeper} for t in m.teams.values()}
    return {**meta, "title": m.title, "venue": m.venue, "pitch": m.pitch, "dew": m.dew, "teams": teams,
            "innings": [innings_record(inn) for inn in m.innings], "result": m.result, "winner": m.winner,
            "deliveries": [{"innings": e.innings, "over": e.over, "ball": e.ball, "bowler": e.bowler,
                            "batter": e.batter, "outcome": e.outcome, "runs": e.runs, "score": e.score,
                            "wickets": e.wickets, "player_out": e.player_out, "free_hit": e.free_hit,
                            "tags": list(e.tags), "text": e.text} for e in m.events]}


# ---------- a run folder ----------

def write_jsonl_gz(path, rows):
    with gzip.open(path, "wt") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def read_jsonl_gz(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f]


def write_run(out_dir, manifest, decisions, matches, cups):
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl_gz(out / "decisions.jsonl.gz", decisions)
    write_jsonl_gz(out / "matches.jsonl.gz", matches)
    with open(out / "cups.jsonl", "w") as f:
        for c in cups:
            f.write(json.dumps(c) + "\n")
    manifest = {**manifest, "files": {"decisions": "decisions.jsonl.gz", "matches": "matches.jsonl.gz",
                                      "cups": "cups.jsonl"},
                "counts": {"decisions": len(decisions), "matches": len(matches), "cups": len(cups)}}
    with open(out / "manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)
    return out
