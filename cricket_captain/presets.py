"""Real matches as playable presets: teams, player cards and real decisions."""

from cricket_captain import cricsheet
from cricket_captain.ballmodel import model_for
from cricket_captain.engine import Match, ScriptedCaptain, Team

MIN_BOWLING_BALLS = 240      # an XI player with this many balls in the window is a bowling option
SHOWCASE = ("1254117", "1370353")


def _matches():
    if not hasattr(_matches, "cache"):
        _matches.cache = cricsheet.load_matches()
    return _matches.cache


def csk_finals():
    out = [m for m in _matches() if m.stage.lower() == "final" and "Chennai Super Kings" in m.teams]
    return sorted(out, key=lambda m: m.date, reverse=True)


def team_from_record(rec, team_name, model):
    short = cricsheet.TEAM_SHORT.get(team_name, team_name[:3].upper())
    squad = list(rec.players.get(team_name, []))
    bat_inn = next((i for i in rec.innings if i.team == team_name), None)
    bowl_inn = next((i for i in rec.innings if i.team != team_name), None)
    order = bat_inn.batting_order() if bat_inn else []
    players = order + [p for p in squad if p not in order]
    used = sorted(set(bowl_inn.bowler_by_over().values()), key=lambda n: min(
        o for o, b in bowl_inn.bowler_by_over().items() if b == n)) if bowl_inn else []
    extra = [p for p in players if p not in used and model.balls_bowled.get(p, 0) >= MIN_BOWLING_BALLS]
    keeper = max(players, key=lambda p: model.keepers.get(p, 0))
    if not model.keepers.get(keeper):
        keeper = None
    return Team(team_name, short, players, used + extra, keeper)


def real_captains(rec, teams):
    """ScriptedCaptain per team that repeats the real bowling changes and order."""
    out = {}
    for team in teams.values():
        bat_inn = next((i for i in rec.innings if i.team == team.name), None)
        bowl_inn = next((i for i in rec.innings if i.team != team.name), None)
        out[team.short] = ScriptedCaptain(bowl_inn.bowler_by_over() if bowl_inn else {},
                                          bat_inn.batting_order() if bat_inn else [])
    return out


def describe(rec):
    first, second = rec.innings[0], rec.innings[1]
    s = lambda n: cricsheet.TEAM_SHORT.get(n, n)
    margin = rec.outcome.get("by", {})
    how = " ".join(f"{v} {k[:-1] if v == 1 else k}" for k, v in margin.items())
    method = f" ({rec.outcome['method']})" if rec.outcome.get("method") else ""
    return (f"{s(first.team)} {first.runs}/{first.wickets}, {s(second.team)} {second.runs}/{second.wickets}"
            f". {s(rec.winner) if rec.winner else 'No result'} won by {how}{method}")


def preset_list():
    return [{"id": m.id, "title": m.title(), "date": m.date, "venue": m.venue,
             "result": describe(m), "showcase": m.id in SHOWCASE,
             "teams": [cricsheet.TEAM_SHORT.get(t, t) for t in (m.innings[0].team, m.innings[1].team)]}
            for m in sorted(csk_finals(), key=lambda m: (m.id not in SHOWCASE,
                                                         SHOWCASE.index(m.id) if m.id in SHOWCASE else 0))]


def build(match_id, seed=None):
    """(Match, real-decision captains, record) for a real match, with player cards
    fitted only on matches before it."""
    rec = cricsheet.find(_matches(), match_id)
    model = model_for(_matches(), rec.date)
    first, second = rec.innings[0], rec.innings[1]
    t1 = team_from_record(rec, first.team, model)
    t2 = team_from_record(rec, second.team, model)
    overs_second = int(second.target_overs) if second.target_overs else rec.overs
    target = second.target_runs if overs_second != rec.overs else None
    match = Match(model, t1, t2, overs=rec.overs, overs_second=overs_second, target=target,
                  seed=seed, title=rec.title(), venue=rec.venue)
    return match, real_captains(rec, match.teams), rec
