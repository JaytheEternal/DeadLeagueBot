import riot
import deadleaguebot
import personality

UP = chr(0x1F409)
DOT = chr(0xB7)
first = lambda xs: xs[0]


def game(match_id, win, remake=False):
    return {"match_id": match_id, "win": win, "remake": remake}


def full_game(match_id, win):
    return {"match_id": match_id, "win": win, "remake": False, "surrender": False, "queue_id": 400,
            "champion": "Ezreal", "kills": 5, "deaths": 1, "assists": 9, "kill_participation": 32,
            "duration": 1722, "cs": 237, "cs_per_min": 8.3, "damage": 25183}


def fake_riot(match_id, summary):
    riot.get_puuid = lambda: "me"
    riot.get_latest_match_id = lambda puuid: match_id
    riot.get_match_summary = lambda m, puuid: summary
    riot.get_ranked_solo = lambda puuid: None


# 1. deathless reaction
bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer")
bot.picker = personality.LinePicker(choose=first)
g = full_game("NA1_20", True)
g["kills"], g["deaths"], g["assists"] = 5, 0, 2
fake_riot("NA1_20", g)
assert bot.check_for_new_match() is True, "check_for_new_match should return True for new match"
msg = bot.out_queue.get_nowait()[0]
assert msg.endswith(" " + DOT + " " + personality.DEATHLESS[0]), f"deathless reaction incorrect: {msg}"

# 2. remake line
bot_r = deadleaguebot.Bot("deadleaguebot", "examplestreamer")
bot_r.picker = personality.LinePicker(choose=first)
r = full_game("NA1_21", True)
r["remake"] = True
fake_riot("NA1_21", r)
assert bot_r.check_for_new_match() is True, "check_for_new_match should return True for remake"
msg = bot_r.out_queue.get_nowait()[0]
assert msg.startswith(chr(0x1F504) + " REMAKE as Ezreal"), f"remake line start incorrect: {msg}"
assert msg.endswith(" " + DOT + " " + personality.REMAKE[0]), f"remake line end incorrect: {msg}"

# 3. win streak on the Session Record line
bot2 = deadleaguebot.Bot("deadleaguebot", "examplestreamer")
bot2.picker = personality.LinePicker(choose=first)
assert bot2.record_session(game("NA1_30", True)) == UP + " Session Record: \U0001F4511W \U0001F4800L"
assert bot2.record_session(game("NA1_31", True)) == UP + " Session Record: \U0001F4512W \U0001F4800L"
assert bot2.record_session(game("NA1_32", True)) == UP + " Session Record: \U0001F4513W \U0001F4800L " + DOT + " " + personality.WIN_STREAK[0].replace("{n}", "3")
assert bot2.record_session(game("NA1_33", True)) == UP + " Session Record: \U0001F4514W \U0001F4800L " + DOT + " " + personality.WIN_STREAK[1].replace("{n}", "4")

# 4. same bot as 3: a match counted twice changes nothing
assert bot2.record_session(game("NA1_33", True)) is None, "record_session should return None for duplicate match"
assert bot2.session_streak == 4, f"session_streak should be 4 after duplicate count but is {bot2.session_streak}"

print("ALL TESTS PASSED")
