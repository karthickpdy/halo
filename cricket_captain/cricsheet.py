"""Load Cricsheet IPL ball-by-ball JSON into compact records.

Data: https://cricsheet.org (Open Data Commons Attribution License, ODC-By).
`fetch()` downloads the IPL archive once into data/cricsheet/ipl_json/.
"""

import io
import json
import pathlib
import pickle
import ssl
import urllib.request
import zipfile
from dataclasses import dataclass, field
from typing import NamedTuple, Optional

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE / "data" / "cricsheet"
JSON_DIR = DATA / "ipl_json"
CACHE = DATA / "matches.pkl"
URL = "https://cricsheet.org/downloads/ipl_json.zip"

TEAM_SHORT = {
    "Chennai Super Kings": "CSK", "Mumbai Indians": "MI", "Kolkata Knight Riders": "KKR",
    "Royal Challengers Bangalore": "RCB", "Royal Challengers Bengaluru": "RCB",
    "Sunrisers Hyderabad": "SRH", "Rajasthan Royals": "RR", "Delhi Capitals": "DC",
    "Delhi Daredevils": "DC", "Punjab Kings": "PBKS", "Kings XI Punjab": "PBKS",
    "Gujarat Titans": "GT", "Lucknow Super Giants": "LSG", "Deccan Chargers": "DCH",
    "Pune Warriors": "PWI", "Rising Pune Supergiant": "RPS", "Rising Pune Supergiants": "RPS",
    "Gujarat Lions": "GL", "Kochi Tuskers Kerala": "KTK",
}


class Ball(NamedTuple):
    over: int              # 0-based over index
    batter: str
    bowler: str
    non_striker: str
    batter_runs: int
    extras: int
    wide: bool
    noball: bool
    bye: bool              # byes or leg byes
    wicket_kind: Optional[str]
    player_out: Optional[str]
    fielder: Optional[str]


@dataclass
class InningsRecord:
    team: str
    balls: list
    target_runs: Optional[int] = None
    target_overs: Optional[float] = None

    @property
    def runs(self):
        return sum(b.batter_runs + b.extras for b in self.balls)

    @property
    def wickets(self):
        return sum(1 for b in self.balls if b.player_out)

    def batting_order(self):
        """Players in order of first appearance at the crease."""
        order = []
        for b in self.balls:
            for name in (b.batter, b.non_striker):
                if name not in order:
                    order.append(name)
        return order

    def bowler_by_over(self):
        out = {}
        for b in self.balls:
            out.setdefault(b.over, b.bowler)
        return out


@dataclass
class Match:
    id: str
    date: str
    season: str
    venue: str
    stage: str
    teams: list
    players: dict
    toss: dict
    outcome: dict
    overs: int
    innings: list = field(default_factory=list)

    @property
    def winner(self):
        return self.outcome.get("winner")

    def title(self):
        a, b = (TEAM_SHORT.get(t, t) for t in self.teams)
        return f"IPL {self.date[:4]} {self.stage or 'match'}: {a} v {b}"


def parse_match(match_id, raw):
    info = raw["info"]
    m = Match(
        id=match_id, date=info["dates"][0], season=str(info.get("season")),
        venue=info.get("venue", ""), stage=info.get("event", {}).get("stage", ""),
        teams=list(info["teams"]), players=info.get("players", {}), toss=info.get("toss", {}),
        outcome=info.get("outcome", {}), overs=int(info.get("overs", 20)),
    )
    for inn in raw.get("innings", []):
        if inn.get("super_over"):
            continue
        balls = []
        for o in inn.get("overs", []):
            for d in o["deliveries"]:
                ex = d.get("extras", {})
                wk = (d.get("wickets") or [None])[0]
                fielders = (wk or {}).get("fielders") or []
                balls.append(Ball(
                    over=o["over"], batter=d["batter"], bowler=d["bowler"],
                    non_striker=d["non_striker"], batter_runs=d["runs"]["batter"],
                    extras=d["runs"]["extras"], wide="wides" in ex, noball="noballs" in ex,
                    bye=("byes" in ex or "legbyes" in ex),
                    wicket_kind=wk["kind"] if wk else None,
                    player_out=wk["player_out"] if wk else None,
                    fielder=fielders[0].get("name") if fielders else None,
                ))
        target = inn.get("target") or {}
        m.innings.append(InningsRecord(inn["team"], balls, target.get("runs"), target.get("overs")))
    return m


def _ssl_context():
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and pathlib.Path("/etc/ssl/cert.pem").exists():
        ctx = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    return ctx


def fetch(force=False):
    """Download and unpack the Cricsheet IPL archive (about 5 MB)."""
    if JSON_DIR.exists() and any(JSON_DIR.glob("*.json")) and not force:
        return JSON_DIR
    JSON_DIR.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, context=_ssl_context(), timeout=120) as r:
        payload = r.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        for name in z.namelist():
            safe = pathlib.PurePosixPath(name).name  # never write outside JSON_DIR
            if safe and (safe.endswith(".json") or safe.endswith(".txt")):
                (JSON_DIR / safe).write_bytes(z.read(name))
    return JSON_DIR


def load_matches(refresh=False):
    """All IPL matches, oldest first. Parsed once, then cached."""
    if CACHE.exists() and not refresh:
        with CACHE.open("rb") as f:
            return pickle.load(f)
    fetch()
    matches = [parse_match(p.stem, json.loads(p.read_text())) for p in JSON_DIR.glob("*.json")]
    matches.sort(key=lambda m: (m.date, m.id))
    with CACHE.open("wb") as f:
        pickle.dump(matches, f)
    return matches


def find(matches, match_id):
    for m in matches:
        if m.id == str(match_id):
            return m
    raise KeyError(f"match {match_id} not found")
