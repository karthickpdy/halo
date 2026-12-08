"""Squads, player attributes and match conditions for playable scenarios.

Cricsheet has no batting hand or bowling style, so these attributes are
hand-written (public knowledge) and should be checked by a person. `name` is the
player's Cricsheet name, which links them to their fitted ratings.

bowl styles: pace_r (right-arm pace), pace_l (left-arm pace), off (off-spin),
leg (leg-spin), slo (left-arm orthodox), lwr (left-arm wrist spin), None.
"""

from dataclasses import dataclass, field
from typing import Optional

BAT_ROLES = ("opener", "anchor", "floater", "finisher", "tail")
BOWL_ROLES = ("powerplay", "middle", "death")
SPIN = {"off", "leg", "slo", "lwr"}
STYLE_TEXT = {"pace_r": "Right-arm pace", "pace_l": "Left-arm pace", "off": "Off-spin",
              "leg": "Leg-spin", "slo": "Left-arm orthodox", "lwr": "Left-arm wrist spin"}
ROLE_TEXT = {
    "opener": "Faces the new ball. Attacks in the powerplay",
    "anchor": "Holds the innings together, then accelerates",
    "floater": "Sent in when the matchup suits. Attacks from ball one",
    "finisher": "Comes in late and hits from the start",
    "tail": "Bowler who bats. Blocks and rotates",
}


@dataclass
class Player:
    name: str                       # Cricsheet name
    full: str                       # display name
    bat: str                        # "R" or "L"
    bowl: Optional[str] = None
    keeper: bool = False
    role: str = "tail"              # default batting role
    bowl_roles: tuple = ()          # phases this bowler is best in

    @property
    def spinner(self):
        return self.bowl in SPIN

    short_name: str = ""            # set by Squad so clashing surnames get an initial

    @property
    def short(self):
        if self.short_name:
            return self.short_name
        parts = self.full.split()
        return parts[-1] if len(parts) > 1 else self.full


@dataclass
class Squad:
    country: str
    short: str
    color: str
    ink: str
    players: list = field(default_factory=list)

    def __post_init__(self):
        surnames = [p.full.split()[-1] for p in self.players]
        for p, last in zip(self.players, surnames):
            if surnames.count(last) > 1 and not p.short_name:
                p.short_name = f"{p.full.split()[0][0]} {last}"

    def get(self, name):
        for p in self.players:
            if p.name == name:
                return p
        raise KeyError(name)


P = Player
INDIA_2024 = Squad("India", "IND", "#1F5FBF", "#FFFFFF", [
    P("RG Sharma", "Rohit Sharma", "R", None, False, "opener"),
    P("V Kohli", "Virat Kohli", "R", None, False, "opener"),
    P("YBK Jaiswal", "Yashasvi Jaiswal", "L", None, False, "opener"),
    P("RR Pant", "Rishabh Pant", "L", None, True, "floater"),
    P("SA Yadav", "Suryakumar Yadav", "R", None, False, "anchor", short_name="Suryakumar"),
    P("SV Samson", "Sanju Samson", "R", None, True, "floater"),
    P("S Dube", "Shivam Dube", "L", "pace_r", False, "floater"),
    P("HH Pandya", "Hardik Pandya", "R", "pace_r", False, "finisher", ("middle", "death")),
    P("RA Jadeja", "Ravindra Jadeja", "L", "slo", False, "finisher", ("middle",)),
    P("AR Patel", "Axar Patel", "L", "slo", False, "floater", ("powerplay", "middle")),
    P("Kuldeep Yadav", "Kuldeep Yadav", "L", "lwr", False, "tail", ("middle",), short_name="Kuldeep"),
    P("YS Chahal", "Yuzvendra Chahal", "R", "leg", False, "tail", ("middle",)),
    P("Arshdeep Singh", "Arshdeep Singh", "L", "pace_l", False, "tail", ("powerplay", "death"), short_name="Arshdeep"),
    P("JJ Bumrah", "Jasprit Bumrah", "R", "pace_r", False, "tail", ("powerplay", "death")),
    P("Mohammed Siraj", "Mohammed Siraj", "R", "pace_r", False, "tail", ("powerplay",)),
])

SOUTH_AFRICA_2024 = Squad("South Africa", "SA", "#0B6E4F", "#FFFFFF", [
    P("Q de Kock", "Quinton de Kock", "L", None, True, "opener", short_name="de Kock"),
    P("RR Hendricks", "Reeza Hendricks", "R", None, False, "opener"),
    P("RD Rickelton", "Ryan Rickelton", "L", None, True, "opener"),
    P("AK Markram", "Aiden Markram", "R", "off", False, "anchor", ("powerplay",)),
    P("T Stubbs", "Tristan Stubbs", "R", None, False, "floater"),
    P("H Klaasen", "Heinrich Klaasen", "R", None, True, "floater"),
    P("DA Miller", "David Miller", "L", None, False, "finisher"),
    P("M Jansen", "Marco Jansen", "L", "pace_l", False, "finisher", ("powerplay", "death")),
    P("BC Fortuin", "Bjorn Fortuin", "L", "slo", False, "tail", ("powerplay", "middle")),
    P("KA Maharaj", "Keshav Maharaj", "R", "slo", False, "tail", ("powerplay", "middle")),
    P("K Rabada", "Kagiso Rabada", "L", "pace_r", False, "tail", ("powerplay", "death")),
    P("A Nortje", "Anrich Nortje", "R", "pace_r", False, "tail", ("middle", "death")),
    P("T Shamsi", "Tabraiz Shamsi", "R", "lwr", False, "tail", ("middle",)),
    P("G Coetzee", "Gerald Coetzee", "R", "pace_r", False, "tail", ("middle", "death")),
    P("OEG Baartman", "Ottniel Baartman", "R", "pace_r", False, "tail", ("powerplay", "death")),
])

PITCHES = {
    "flat": "Flat and true. Boundaries come easily for everyone",
    "slow": "Slow and gripping. Spinners and cutters hard to hit",
    "turning": "Dry and turning. Spinners take wickets",
    "green": "Green and seaming. Fast bowlers dangerous early",
}
DEW = {"none": "No dew expected", "heavy": "Heavy dew in the second innings: the ball gets wet, spin grips less"}


@dataclass
class Conditions:
    venue: str
    pitch: str = "slow"
    dew: str = "none"
    note: str = ""

    def describe(self):
        return {"venue": self.venue, "pitch": self.pitch, "pitch_text": PITCHES[self.pitch],
                "dew": self.dew, "dew_text": DEW[self.dew], "note": self.note}


@dataclass
class Scenario:
    id: str
    title: str
    subtitle: str
    match_id: str                   # Cricsheet id of the real match (date = ratings cutoff)
    human: Squad
    opponent: Squad
    conditions: Conditions
    real_result: str
    real_xi: dict = field(default_factory=dict)   # country -> real XI in batting order


SCENARIOS = {
    "wc24-final": Scenario(
        "wc24-final", "India v South Africa", "T20 World Cup final 2024, Bridgetown",
        "1415755", INDIA_2024, SOUTH_AFRICA_2024,
        Conditions("Kensington Oval, Bridgetown", "slow", "none",
                   "Morning start. Used surface, par about 160"),
        "India 176/7 beat South Africa 169/8 by 7 runs",
        {"India": ["RG Sharma", "V Kohli", "RR Pant", "SA Yadav", "AR Patel", "S Dube", "HH Pandya",
                   "RA Jadeja", "Kuldeep Yadav", "Arshdeep Singh", "JJ Bumrah"],
         "South Africa": ["RR Hendricks", "Q de Kock", "AK Markram", "T Stubbs", "H Klaasen", "DA Miller",
                          "M Jansen", "KA Maharaj", "K Rabada", "A Nortje", "T Shamsi"]},
    ),
}


def validate_xi(squad, xi):
    """List of problems with an XI (empty when it is legal and playable)."""
    problems = []
    names = {p.name for p in squad.players}
    if len(xi) != 11:
        problems.append(f"Pick exactly 11 players ({len(xi)} picked)")
    if len(set(xi)) != len(xi):
        problems.append("A player is picked twice")
    unknown = [n for n in xi if n not in names]
    if unknown:
        problems.append(f"Not in the squad: {', '.join(unknown)}")
    picked = [squad.get(n) for n in xi if n in names]
    if not any(p.keeper for p in picked):
        problems.append("Pick a wicketkeeper")
    bowlers = [p for p in picked if p.bowl]
    if len(bowlers) < 5:
        problems.append(f"Pick at least 5 bowlers to cover 20 overs ({len(bowlers)} picked)")
    return problems
