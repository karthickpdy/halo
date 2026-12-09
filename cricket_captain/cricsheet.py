"""Load Cricsheet ball-by-ball JSON (IPL and men's T20 internationals).

Data: https://cricsheet.org (Open Data Commons Attribution License, ODC-By).
`fetch(source)` downloads an archive once into data/cricsheet/<source>_json/.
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
SOURCES = {   # source -> (archive URL, folder, competition label)
    "ipl": ("https://cricsheet.org/downloads/ipl_json.zip", "ipl_json", "IPL"),
    "t20i": ("https://cricsheet.org/downloads/t20s_male_json.zip", "t20s_json", "T20I"),
}
# T20Is between these sides only: associate cricket plays at a different level.
FULL_MEMBERS = {"India", "Australia", "England", "Pakistan", "South Africa", "New Zealand",
                "West Indies", "Sri Lanka", "Bangladesh", "Afghanistan", "Ireland", "Zimbabwe"}
# T20Is kept: between full members, plus the USA's against them (World Cup 2024 Super 8 side).
# Cricsheet publishes no Afghanistan matches; their players are rated from the IPL where they play.
ELIGIBLE = FULL_MEMBERS | {"United States of America"}
CACHE_VERSION = 2               # bump when the filter changes, so cached pickles are rebuilt

TEAM_SHORT = {
    "Chennai Super Kings": "CSK", "Mumbai Indians": "MI", "Kolkata Knight Riders": "KKR",
    "Royal Challengers Bangalore": "RCB", "Royal Challengers Bengaluru": "RCB",
    "Sunrisers Hyderabad": "SRH", "Rajasthan Royals": "RR", "Delhi Capitals": "DC",
    "Delhi Daredevils": "DC", "Punjab Kings": "PBKS", "Kings XI Punjab": "PBKS",
    "Gujarat Titans": "GT", "Lucknow Super Giants": "LSG", "Deccan Chargers": "DCH",
    "Pune Warriors": "PWI", "Rising Pune Supergiant": "RPS", "Rising Pune Supergiants": "RPS",
    "Gujarat Lions": "GL", "Kochi Tuskers Kerala": "KTK",
    "India": "IND", "South Africa": "SA", "Australia": "AUS", "England": "ENG", "Pakistan": "PAK",
    "New Zealand": "NZ", "West Indies": "WI", "Sri Lanka": "SL", "Bangladesh": "BAN",
    "Afghanistan": "AFG", "Ireland": "IRE", "Zimbabwe": "ZIM", "United States of America": "USA",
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
    competition: str = "IPL"
    event: str = ""
    innings: list = field(default_factory=list)

    @property
    def winner(self):
        return self.outcome.get("winner")

    def title(self):
        a, b = (TEAM_SHORT.get(t, t) for t in self.teams)
        name = "IPL" if self.competition == "IPL" else (self.event or "T20I")
        return f"{name} {self.date[:4]} {self.stage or 'match'}: {a} v {b}"


def parse_match(match_id, raw, competition="IPL"):
    info = raw["info"]
    m = Match(
        id=match_id, date=info["dates"][0], season=str(info.get("season")),
        venue=info.get("venue", ""), stage=info.get("event", {}).get("stage", ""),
        teams=list(info["teams"]), players=info.get("players", {}), toss=info.get("toss", {}),
        outcome=info.get("outcome", {}), overs=int(info.get("overs", 20)),
        competition=competition, event=info.get("event", {}).get("name", ""),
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


def fetch(source="ipl", force=False):
    """Download and unpack a Cricsheet archive."""
    url, folder, _ = SOURCES[source]
    out = DATA / folder
    if out.exists() and any(out.glob("*.json")) and not force:
        return out
    out.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, context=_ssl_context(), timeout=300) as r:
        payload = r.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        for name in z.namelist():
            safe = pathlib.PurePosixPath(name).name  # never write outside the folder
            if safe and (safe.endswith(".json") or safe.endswith(".txt")):
                (out / safe).write_bytes(z.read(name))
    return out


def load_matches(source="ipl", refresh=False):
    """All matches of one source, oldest first. Parsed once, then cached."""
    cache = DATA / f"{source}-v{CACHE_VERSION}.pkl"
    if cache.exists() and not refresh:
        with cache.open("rb") as f:
            return pickle.load(f)
    folder = fetch(source)
    label = SOURCES[source][2]
    matches = []
    for p in folder.glob("*.json"):
        raw = json.loads(p.read_text())
        info = raw["info"]
        if info.get("gender", "male") != "male" or info.get("match_type") not in (None, "T20", "IT20"):
            continue
        teams = set(info.get("teams", []))
        if label == "T20I" and not (teams <= ELIGIBLE and teams & FULL_MEMBERS):
            continue
        matches.append(parse_match(p.stem, raw, label))
    matches.sort(key=lambda m: (m.date, m.id))
    with cache.open("wb") as f:
        pickle.dump(matches, f)
    return matches


def load_all(refresh=False):
    """IPL and eligible T20Is together, oldest first."""
    out = load_matches("ipl", refresh) + load_matches("t20i", refresh)
    return sorted(out, key=lambda m: (m.date, m.id))


def find(matches, match_id):
    for m in matches:
        if m.id == str(match_id):
            return m
    raise KeyError(f"match {match_id} not found")
