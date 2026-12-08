import pathlib
import riot
import lp_tracker
import personality
import deadleaguebot

def r(tier, division, lp):
    return {"tier": tier, "division": division, "lp": lp}

RANK_CASES = [
    ({"tier": "MASTER", "lp": 15}, "Ranked Solo: Master (15 LP)"),
    (r("MASTER", None, 15), "Ranked Solo: Master (15 LP)"),
    (r("MASTER", "I", 15), "Ranked Solo: Master (15 LP)"),
    (r("GRANDMASTER", "I", 510), "Ranked Solo: Grandmaster (510 LP)"),
    (r("CHALLENGER", "I", 760), "Ranked Solo: Challenger (760 LP)"),
    (r("GOLD", "IV", 56), "Ranked Solo: Gold IV (56 LP)"),
    (None, "No ranked solo rank found."),
]
for rank, want in RANK_CASES:
    got = riot.format_rank(rank)
    assert got == want, (rank, want, got)

CHANGE_CASES = [
    (r("DIAMOND", "I", 90), r("MASTER", "I", 15), "+25 LP (promoted to Master)"),
    (r("DIAMOND", "I", 90), {"tier": "MASTER", "lp": 15}, "+25 LP (promoted to Master)"),
    (r("DIAMOND", "I", 90), r("MASTER", None, 15), "+25 LP (promoted to Master)"),
    (r("MASTER", "I", 480), r("GRANDMASTER", "I", 510), "+30 LP (promoted to Grandmaster)"),
    (r("GRANDMASTER", "I", 700), r("CHALLENGER", "I", 760), "+60 LP (promoted to Challenger)"),
    (r("MASTER", "I", 100), r("MASTER", "I", 120), "+20 LP"),
    ({"tier": "MASTER", "lp": 100}, r("MASTER", None, 120), "+20 LP"),
    (r("MASTER", "I", 100), {"tier": "MASTER", "lp": 80}, "-20 LP"),
    (r("GRANDMASTER", "I", 500), r("MASTER", "I", 480), "-20 LP (demoted to Master)"),
    (r("MASTER", "I", 0), r("DIAMOND", "I", 75), "-25 LP (demoted to Diamond I)"),
    (r("GOLD", "III", 85), r("GOLD", "II", 5), "+20 LP (promoted to Gold II)"),
    (None, r("GOLD", "II", 5), ""),
]
for old, new, want in CHANGE_CASES:
    got = lp_tracker.describe_change(old, new)
    assert got == want, (old, new, want, got)

LP = pathlib.Path(__file__).resolve().with_name("tmp_apex_lp.json")
deadleaguebot.LP_FILE = LP
riot.get_puuid = lambda: "me"
bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer", rank_wait=0)
bot.picker = personality.LinePicker(choose=lambda xs: xs[0])
LP.unlink(missing_ok=True)
lp_tracker.save_last_rank(str(LP), r("DIAMOND", "I", 90))
riot.get_ranked_solo = lambda puuid: {"tier": "MASTER", "lp": 15}
game = {"match_id": "NA1_9", "win": True, "remake": False, "surrender": False, "queue_id": 420,
        "champion": "Ezreal", "kills": 7, "deaths": 3, "assists": 4, "kill_participation": 55,
        "team_kills": 20, "duration": 1800, "cs": 240, "cs_per_min": 8.0, "damage": 22000,
        "vision_score": 25, "penta_kills": 0}
bot.announce(game, wait_for_rank=True)
LP.unlink(missing_ok=True)
msg, _ = bot.out_queue.get_nowait()
assert "Ranked Solo: Master (15 LP)" in msg, msg
assert "+25 LP (promoted to Master)" in msg, msg
assert personality.MASTER_PROMO[0] in msg, msg
assert "None" not in msg, msg
print("ALL TESTS PASSED")
