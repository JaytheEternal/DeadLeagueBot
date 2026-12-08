import pathlib
import riot
import lp_tracker
import personality
import deadleaguebot

DOT = " \u00b7 "
first = lambda xs: xs[0]
LP = pathlib.Path(__file__).resolve().with_name("tmp_batchb_lp.json")
deadleaguebot.LP_FILE = LP
riot.get_puuid = lambda: "me"

def new_bot(rare=None):
    bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer", rank_wait=0)
    bot.picker = personality.LinePicker(choose=first, rare=rare)
    return bot

def s(k, d, a, win=True, **more):
    base = {"match_id": "NA1_1", "win": win, "remake": False, "surrender": False, "queue_id": 400,
            "champion": "Ezreal", "kills": k, "deaths": d, "assists": a, "kill_participation": 55,
            "team_kills": 20, "duration": 1800, "cs": 240, "cs_per_min": 8.0, "damage": 22000,
            "vision_score": 25, "penta_kills": 0}
    base.update(more)
    return base

# 1. hello uses the HELLO pool, no repeat
bot = new_bot()
bot.handle_chat("viewer", "!hello", now=100.0, msg_id="m1")
assert bot.out_queue.get_nowait() == (personality.HELLO[0], "m1")
bot.handle_chat("viewer", "!hello", now=200.0)
assert bot.out_queue.get_nowait() == (personality.HELLO[1], None)

# 2. stat tails only on clearly high or low values
bot = new_bot()
high = s(7, 3, 4, vision_score=45)
bot.remember(high)
bot.handle_chat("viewer", "!vision", now=100.0).join(5)
assert bot.out_queue.get_nowait() == (riot.format_stat(high, "vision") + DOT + personality.VISION_HIGH[0], None)
middle = s(7, 3, 4)
bot.remember(middle)
bot.handle_chat("viewer", "!vision", now=200.0).join(5)
assert bot.out_queue.get_nowait() == (riot.format_stat(middle, "vision"), None)
low = s(1, 8, 3)
bot.remember(low)
bot.handle_chat("viewer", "!kda", now=300.0).join(5)
assert bot.out_queue.get_nowait() == (riot.format_stat(low, "kda") + DOT + personality.KDA_LOW[0], None)
remade = s(7, 3, 4, remake=True, vision_score=45)
bot.remember(remade)
bot.handle_chat("viewer", "!vision", now=400.0).join(5)
assert bot.out_queue.get_nowait() == (riot.format_stat(remade, "vision"), None)

# 3. ranked game with a division promotion gets the rank-change line
bot = new_bot()
old = {"tier": "GOLD", "division": "III", "lp": 85}
new = {"tier": "GOLD", "division": "II", "lp": 5}
LP.unlink(missing_ok=True)
lp_tracker.save_last_rank(str(LP), old)
riot.get_ranked_solo = lambda puuid: new
g = s(7, 3, 4, queue_id=420)
bot.announce(g, wait_for_rank=True)
LP.unlink(missing_ok=True)
msg = bot.out_queue.get_nowait()[0]
want = personality.STREAMER_WIN[0].replace("{s}", "@examplestreamer") + DOT + riot.format_post_game(g, new) + DOT + "+20 LP (promoted to Gold II)" + DOT + personality.DIVISION_UP[0] + DOT + personality.WIN_DEFAULT[0]
assert msg == want, msg

# 4. PENTAKILL and PERFECT replace the normal reaction; a perfect loss is still DEATHLESS
bot = new_bot()
g = s(22, 4, 9, penta_kills=1)
bot.announce(g, wait_for_rank=False)
assert bot.out_queue.get_nowait() == (personality.STREAMER_WIN[0].replace("{s}", "@examplestreamer") + DOT + riot.format_post_game(g) + DOT + personality.PENTAKILL[0], None)
g = s(9, 0, 12)
bot.announce(g, wait_for_rank=False)
assert bot.out_queue.get_nowait() == (personality.STREAMER_WIN[1].replace("{s}", "@examplestreamer") + DOT + riot.format_post_game(g) + DOT + personality.PERFECT[0], None)
g = s(9, 0, 12, win=False)
bot.announce(g, wait_for_rank=False)
assert bot.out_queue.get_nowait() == (personality.STREAMER_LOSS[0].replace("{s}", "@examplestreamer") + DOT + riot.format_post_game(g) + DOT + personality.DEATHLESS[0], None)

# 5. rare egg at the very end when forced, never on a remake, never by default
bot = new_bot(rare=lambda: True)
g = s(7, 3, 4)
bot.announce(g, wait_for_rank=False)
assert bot.out_queue.get_nowait() == (personality.STREAMER_WIN[0].replace("{s}", "@examplestreamer") + DOT + riot.format_post_game(g) + DOT + personality.WIN_DEFAULT[0] + DOT + personality.RARE_EGG[0], None)
bot.announce(s(0, 0, 0, remake=True, duration=185), wait_for_rank=False)
msg = bot.out_queue.get_nowait()[0]
assert msg.startswith("\U0001F504 REMAKE") and "RARE" not in msg, msg
bot = new_bot()
for i in range(100):
    bot.announce(s(7, 3, 4), wait_for_rank=False)
    assert "RARE" not in bot.out_queue.get_nowait()[0]

# 6. a remake during a loss streak adds no streak line
bot = new_bot()
bot.record_session(s(4, 2, 5, win=False, match_id="NA1_51"))
bot.record_session(s(4, 2, 5, win=False, match_id="NA1_52"))
text = bot.record_session(s(4, 2, 5, win=False, match_id="NA1_53"))
assert text == riot.format_session_record(0, 3, 0) + DOT + personality.LOSS_STREAK[0].replace("{n}", "3"), text
text = bot.record_session(s(0, 0, 0, remake=True, match_id="NA1_54"))
assert text == riot.format_session_record(0, 3, 1), text
text = bot.record_session(s(4, 2, 5, win=False, match_id="NA1_55"))
assert text == riot.format_session_record(0, 4, 1) + DOT + personality.LOSS_STREAK[1].replace("{n}", "4"), text

# 7. the longest possible post-game message stays under 500 characters
big = s(99, 99, 99, champion="Nunu & Willump", kill_participation=100, duration=1499, surrender=True,
        cs=999, cs_per_min=19.9, damage=999999, queue_id=420)
top = {"tier": "GRANDMASTER", "division": "I", "lp": 1999}
rank_lines = (personality.TIER_UP + personality.DIVISION_UP + personality.DEMOTED + personality.MASTER_PROMO
              + personality.GRANDMASTER_PROMO + personality.CHALLENGER_PROMO)
react_lines = (personality.PENTAKILL + personality.PERFECT + personality.DEATHLESS + personality.BIG_KDA
               + personality.ROUGH + personality.WIN_DEFAULT + personality.LOSS_COMFORT)
longest = (riot.format_post_game(big, top) + DOT + "+999 LP (promoted to Grandmaster)" + DOT
           + max(rank_lines, key=len) + DOT + max(react_lines, key=len) + DOT + max(personality.RARE_EGG, key=len))
assert len(longest) < deadleaguebot.MAX_CHAT_LENGTH, len(longest)
print("ALL TESTS PASSED")
