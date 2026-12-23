import urllib.request

import alltime
import deadleaguebot
import riot

DOT = " " + chr(0xB7) + " "


def check_eq(got, want):
    if got != want:
        raise AssertionError("%r vs %r" % (got, want))


def check_true(ok, got, want):
    if not ok:
        raise AssertionError("%r vs %r" % (got, want))


def arena3_match(queue_id=1750):
    participants = []
    for i in range(18):
        kills = 10
        if i == 10:
            kills = 13
        if i == 11:
            kills = 7
        participants.append(dict(
            puuid="P" + str(i),
            championName="Sett",
            deaths=7,
            assists=9,
            teamId=100 if i < 9 else 200,
            playerSubteamId=i // 3 + 1,
            placement=i // 3 + 1,
            win=i < 9,
            totalDamageDealtToChampions=28110,
            kills=kills,
        ))
    return dict(
        metadata=dict(matchId="NA1_1750"),
        info=dict(queueId=queue_id, gameDuration=1413, participants=participants),
    )


def test_o1_new_queue():
    check_eq(riot.game_mode(1750), "arena")


def test_o1_old_queues():
    check_eq(riot.game_mode(1700), "arena")
    check_eq(riot.game_mode(1710), "arena")


def test_o1_others():
    for queue_id in (420, 400, 440, 1749, 1751, 99999, None):
        check_eq(riot.game_mode(queue_id), "league")
    check_eq(riot.game_mode(450), "aram")
    check_eq(riot.game_mode(2400), "mayhem")


def test_o2_summary():
    summary = riot.summarize_match(arena3_match(), "P10")
    check_eq(summary.get("mode"), "arena")
    check_eq(summary.get("placement"), 4)
    check_eq(summary.get("win"), False)
    check_eq(summary.get("team_kills"), 30)
    check_eq(summary.get("kill_participation"), 73)
    check_eq(summary.get("queue_id"), 1750)


def test_o2_post():
    summary = riot.summarize_match(arena3_match(), "P10")
    text = riot.format_post_game(summary)
    want = chr(0x1F3C5) + " 4th place" + DOT + "Arena as Sett" + DOT + "13/7/9" + DOT + "23m 33s" + DOT + "28,110 dmg"
    check_eq(text, want)


def make_bot():
    return deadleaguebot.Bot("deadleaguebot", "chan", alltime_state=dict())


def test_o3_tally():
    bot = make_bot()
    summary = riot.summarize_match(arena3_match(), "P10")
    line = bot.record_session(summary)
    check_eq(bot.session_wins, 0)
    check_eq(bot.session_losses, 0)
    check_eq(bot.session_remakes, 0)
    check_eq(bot.session_streak, 0)
    arena = bot.mode_sessions.get("arena", dict())
    check_eq(arena.get("wins"), 0)
    check_eq(arena.get("losses"), 1)
    check_eq(arena.get("remakes"), 0)
    check_true(isinstance(line, str) and line.startswith(riot.format_session_record(0, 1, 0, "arena")), line, riot.format_session_record(0, 1, 0, "arena"))


def test_o3_alltime():
    bot = make_bot()
    summary = riot.summarize_match(arena3_match(), "P10")
    bot.record_session(summary)
    check_eq(alltime.totals(bot.alltime, bot.channel, "arena"), (0, 1))
    check_eq(alltime.totals(bot.alltime, bot.channel, "league"), (0, 0))


def run_end_to_end(queue_id):
    match = arena3_match(queue_id)
    bot = deadleaguebot.Bot("deadleaguebot", "chan", alltime_state=dict())
    bot.seen_match_id = "OLD"
    orig_get_puuid = riot.get_puuid
    orig_get_latest = riot.get_latest_match_id
    orig_get_json = riot._get_json
    orig_urlopen = urllib.request.urlopen

    def fake_puuid(*args, **kwargs):
        return "P10"

    def fake_latest(*args, **kwargs):
        return "NA1_1750"

    def fake_json(*args, **kwargs):
        return match

    def fake_urlopen(*args, **kwargs):
        raise Exception("network disabled")

    riot.get_puuid = fake_puuid
    riot.get_latest_match_id = fake_latest
    riot._get_json = fake_json
    urllib.request.urlopen = fake_urlopen
    try:
        result = bot.check_for_new_match()
    finally:
        riot.get_puuid = orig_get_puuid
        riot.get_latest_match_id = orig_get_latest
        riot._get_json = orig_get_json
        urllib.request.urlopen = orig_urlopen
    items = []
    while True:
        try:
            items.append(bot.out_queue.get_nowait())
        except Exception:
            break
    return bot, result, items


def test_o4_end_to_end():
    bot, result, items = run_end_to_end(1750)
    check_eq(result, True)
    check_eq(len(items), 2)
    first = items[0][0]
    second = items[1][0]
    check_true("4th place" in first, first, "4th place")
    check_true("Arena as Sett" in first, first, "Arena as Sett")
    check_true("KP " not in first, first, "no KP")
    check_true(second.startswith(riot.format_session_record(0, 1, 0, "arena")), second, riot.format_session_record(0, 1, 0, "arena"))
    check_eq(bot.session_losses, 0)
    arena = bot.mode_sessions.get("arena", dict())
    check_eq(arena.get("losses"), 1)


def test_o4_ranked_control():
    bot, result, items = run_end_to_end(400)
    check_eq(bot.session_losses, 1)
    check_true("arena" not in bot.mode_sessions, bot.mode_sessions, "no arena")


TESTS = [
    test_o1_new_queue,
    test_o1_old_queues,
    test_o1_others,
    test_o2_summary,
    test_o2_post,
    test_o3_tally,
    test_o3_alltime,
    test_o4_end_to_end,
    test_o4_ranked_control,
]


def main():
    fails = []
    for fn in TESTS:
        try:
            fn()
        except BaseException as error:
            print("FAIL: %s %s" % (fn.__name__, error))
            fails.append(fn.__name__)
    if not fails:
        print("BATCH O OK")
    else:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
