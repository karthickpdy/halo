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

AUSTRALIA_2024 = Squad("Australia", "AUS", "#FFCD00", "#0B3D2E", [
    P("DA Warner", "David Warner", "L", None, False, "opener"),
    P("TM Head", "Travis Head", "L", "off", False, "opener"),
    P("MR Marsh", "Mitchell Marsh", "R", "pace_r", False, "anchor", ("middle",)),
    P("GJ Maxwell", "Glenn Maxwell", "R", "off", False, "floater", ("powerplay", "middle")),
    P("JP Inglis", "Josh Inglis", "R", None, True, "floater"),
    P("C Green", "Cameron Green", "R", "pace_r", False, "floater", ("middle",)),
    P("MP Stoinis", "Marcus Stoinis", "R", "pace_r", False, "finisher", ("middle",)),
    P("TH David", "Tim David", "R", None, False, "finisher"),
    P("MS Wade", "Matthew Wade", "L", None, True, "finisher"),
    P("AC Agar", "Ashton Agar", "L", "slo", False, "tail", ("powerplay", "middle")),
    P("PJ Cummins", "Pat Cummins", "R", "pace_r", False, "tail", ("powerplay", "death")),
    P("MA Starc", "Mitchell Starc", "L", "pace_l", False, "tail", ("powerplay", "death")),
    P("JR Hazlewood", "Josh Hazlewood", "L", "pace_r", False, "tail", ("powerplay",)),
    P("NT Ellis", "Nathan Ellis", "R", "pace_r", False, "tail", ("death",)),
    P("A Zampa", "Adam Zampa", "R", "leg", False, "tail", ("middle",)),
])

# Cricsheet publishes no Afghanistan matches: players with IPL careers are rated from the IPL,
# the rest are treated as average international players.
AFGHANISTAN_2024 = Squad("Afghanistan", "AFG", "#C8102E", "#FFFFFF", [
    P("Rahmanullah Gurbaz", "Rahmanullah Gurbaz", "R", None, True, "opener"),
    P("Ibrahim Zadran", "Ibrahim Zadran", "R", None, False, "opener"),
    P("Azmatullah Omarzai", "Azmatullah Omarzai", "R", "pace_r", False, "floater", ("powerplay", "middle")),
    P("Gulbadin Naib", "Gulbadin Naib", "R", "pace_r", False, "floater", ("middle",)),
    P("Mohammad Ishaq", "Mohammad Ishaq", "R", None, True, "floater"),
    P("Najibullah Zadran", "Najibullah Zadran", "L", None, False, "finisher"),
    P("Mohammad Nabi", "Mohammad Nabi", "R", "off", False, "finisher", ("powerplay", "middle")),
    P("Karim Janat", "Karim Janat", "R", "pace_r", False, "finisher", ("middle",)),
    P("Rashid Khan", "Rashid Khan", "R", "leg", False, "finisher", ("middle", "death")),
    P("Nangeyalia Kharote", "Nangeyalia Kharote", "L", "slo", False, "tail", ("middle",)),
    P("Mujeeb Ur Rahman", "Mujeeb Ur Rahman", "R", "off", False, "tail", ("powerplay", "middle")),
    P("Noor Ahmad", "Noor Ahmad", "R", "lwr", False, "tail", ("middle",)),
    P("Naveen-ul-Haq", "Naveen-ul-Haq", "R", "pace_r", False, "tail", ("powerplay", "death")),
    P("Fazalhaq Farooqi", "Fazalhaq Farooqi", "R", "pace_l", False, "tail", ("powerplay", "death")),
    P("Fareed Ahmad", "Fareed Ahmad Malik", "L", "pace_l", False, "tail", ("powerplay",)),
])

BANGLADESH_2024 = Squad("Bangladesh", "BAN", "#006A4E", "#FFFFFF", [
    P("Liton Das", "Litton Das", "R", None, True, "opener"),
    P("Tanzid Hasan", "Tanzid Hasan", "L", None, False, "opener"),
    P("Soumya Sarkar", "Soumya Sarkar", "L", "pace_r", False, "opener", ("middle",)),
    P("Nazmul Hossain Shanto", "Najmul Hossain Shanto", "L", None, False, "anchor", short_name="Shanto"),
    P("Towhid Hridoy", "Towhid Hridoy", "R", None, False, "anchor"),
    P("Shakib Al Hasan", "Shakib Al Hasan", "L", "slo", False, "floater", ("powerplay", "middle"), short_name="Shakib"),
    P("Mahmudullah", "Mahmudullah", "R", "off", False, "finisher", ("middle",)),
    P("Jaker Ali", "Jaker Ali", "R", None, True, "finisher"),
    P("Rishad Hossain", "Rishad Hossain", "R", "leg", False, "tail", ("middle",)),
    P("Mahedi Hasan", "Mahedi Hasan", "R", "off", False, "tail", ("powerplay", "middle")),
    P("Tanvir Islam", "Tanvir Islam", "L", "slo", False, "tail", ("middle",)),
    P("Taskin Ahmed", "Taskin Ahmed", "L", "pace_r", False, "tail", ("powerplay", "death")),
    P("Mustafizur Rahman", "Mustafizur Rahman", "L", "pace_l", False, "tail", ("death",), short_name="Mustafizur"),
    P("Shoriful Islam", "Shoriful Islam", "L", "pace_l", False, "tail", ("powerplay",)),
    P("Tanzim Hasan Sakib", "Tanzim Hasan Sakib", "R", "pace_r", False, "tail", ("powerplay", "middle")),
])

ENGLAND_2024 = Squad("England", "ENG", "#13294B", "#FFFFFF", [
    P("PD Salt", "Phil Salt", "R", None, True, "opener"),
    P("JC Buttler", "Jos Buttler", "R", None, True, "opener"),
    P("WG Jacks", "Will Jacks", "R", "off", False, "anchor", ("powerplay", "middle")),
    P("JM Bairstow", "Jonny Bairstow", "R", None, True, "anchor"),
    P("BM Duckett", "Ben Duckett", "L", None, False, "anchor"),
    P("HC Brook", "Harry Brook", "R", None, False, "floater"),
    P("MM Ali", "Moeen Ali", "L", "off", False, "floater", ("powerplay", "middle")),
    P("LS Livingstone", "Liam Livingstone", "R", "leg", False, "finisher", ("middle",)),
    P("SM Curran", "Sam Curran", "L", "pace_l", False, "finisher", ("powerplay", "death")),
    P("CJ Jordan", "Chris Jordan", "R", "pace_r", False, "tail", ("death",)),
    P("JC Archer", "Jofra Archer", "R", "pace_r", False, "tail", ("powerplay", "death")),
    P("AU Rashid", "Adil Rashid", "R", "leg", False, "tail", ("middle",)),
    P("MA Wood", "Mark Wood", "R", "pace_r", False, "tail", ("middle",)),
    P("RJW Topley", "Reece Topley", "R", "pace_l", False, "tail", ("powerplay",)),
    P("TW Hartley", "Tom Hartley", "L", "slo", False, "tail", ("middle",)),
])

WEST_INDIES_2024 = Squad("West Indies", "WI", "#7B0041", "#FFC72C", [
    P("BA King", "Brandon King", "R", None, False, "opener"),
    P("J Charles", "Johnson Charles", "R", None, True, "opener"),
    P("SD Hope", "Shai Hope", "R", None, True, "anchor"),
    P("N Pooran", "Nicholas Pooran", "L", None, True, "floater"),
    P("RL Chase", "Roston Chase", "R", "off", False, "floater", ("powerplay", "middle")),
    P("R Powell", "Rovman Powell", "R", None, False, "finisher"),
    P("SO Hetmyer", "Shimron Hetmyer", "L", None, False, "finisher"),
    P("SE Rutherford", "Sherfane Rutherford", "L", "pace_r", False, "finisher", ("middle",)),
    P("AD Russell", "Andre Russell", "R", "pace_r", False, "finisher", ("middle", "death")),
    P("R Shepherd", "Romario Shepherd", "R", "pace_r", False, "tail", ("death",)),
    P("AJ Hosein", "Akeal Hosein", "L", "slo", False, "tail", ("powerplay", "middle")),
    P("G Motie", "Gudakesh Motie", "L", "slo", False, "tail", ("middle",)),
    P("AS Joseph", "Alzarri Joseph", "R", "pace_r", False, "tail", ("powerplay", "death")),
    P("S Joseph", "Shamar Joseph", "L", "pace_r", False, "tail", ("powerplay",)),
    P("OC McCoy", "Obed McCoy", "L", "pace_l", False, "tail", ("death",)),
])

USA_2024 = Squad("USA", "USA", "#B22234", "#FFFFFF", [
    P("SR Taylor", "Steven Taylor", "L", "off", False, "opener", ("powerplay",)),
    P("MD Patel", "Monank Patel", "R", None, True, "opener"),
    P("AGS Gous", "Andries Gous", "R", None, True, "opener"),
    P("Aaron Jones", "Aaron Jones", "R", None, False, "anchor"),
    P("NR Kumar", "Nitish Kumar", "R", None, False, "floater"),
    P("Milind Kumar", "Milind Kumar", "R", None, False, "floater"),
    P("Shayan Jahangir", "Shayan Jahangir", "R", None, True, "floater"),
    P("CJ Anderson", "Corey Anderson", "L", "pace_l", False, "finisher", ("middle",)),
    P("Harmeet Singh", "Harmeet Singh", "L", "slo", False, "floater", ("middle",)),
    P("SC van Schalkwyk", "Shadley van Schalkwyk", "L", "pace_r", False, "tail", ("middle",), short_name="van Schalkwyk"),
    P("NK Patel", "Nisarg Patel", "L", "slo", False, "tail", ("middle",)),
    P("NP Kenjige", "Nosthush Kenjige", "R", "slo", False, "tail", ("powerplay", "middle")),
    P("SN Netravalkar", "Saurabh Netravalkar", "R", "pace_l", False, "tail", ("powerplay", "death")),
    P("Ali Khan", "Ali Khan", "R", "pace_r", False, "tail", ("powerplay", "death")),
    P("Jasdeep Singh", "Jasdeep Singh", "R", "pace_r", False, "tail", ("death",)),
])

SQUADS_2024 = {s.short: s for s in (INDIA_2024, SOUTH_AFRICA_2024, AUSTRALIA_2024, AFGHANISTAN_2024,
                                    BANGLADESH_2024, ENGLAND_2024, WEST_INDIES_2024, USA_2024)}

# Hand-written attributes I am least sure of: please check.
TO_CHECK = {
    "SA": ["Marco Jansen bats left?", "Bjorn Fortuin bats left?"],
    "AFG": ["Usual XI in tournament.AFGHANISTAN_XI (written from memory)", "Fazalhaq Farooqi bats right?", "Fareed Ahmad bats left?", "Nangeyalia Kharote bats left?",
            "Noor Ahmad bats right?", "Mohammad Ishaq bats right?"],
    "WI": ["Shamar Joseph bats left?"],
    "USA": ["Shadley van Schalkwyk bats left?", "Nisarg Patel bats left?", "Nosthush Kenjige bats right?"],
}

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


# Super 8 and knockout grounds of the 2024 World Cup. Pitches are a judgement from how the
# matches played (scores, who took wickets), relative to the tournament's usual slow surfaces.
VENUES = {
    "ANT": Conditions("Sir Vivian Richards Stadium, Antigua", "flat", "none", "Good batting surface, par about 170"),
    "STL": Conditions("Daren Sammy Stadium, Gros Islet", "flat", "none", "Small ground, fast outfield, par about 180"),
    "BAR": Conditions("Kensington Oval, Bridgetown", "slow", "none", "Used surfaces, par about 160"),
    "STV": Conditions("Arnos Vale, Kingstown", "slow", "none", "Low and slow, par about 130"),
    "GUY": Conditions("Providence Stadium, Guyana", "turning", "none", "Dry surface that turns, par about 150"),
    "TRI": Conditions("Brian Lara Stadium, Tarouba", "green", "none", "Seam movement and uneven bounce"),
}


@dataclass
class Scenario:
    id: str
    title: str
    subtitle: str
    match_id: Optional[str]         # Cricsheet id of the real match (date = ratings cutoff)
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
