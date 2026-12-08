import contextlib, io, json, os, sys, tempfile, threading, time

try:
    import alltime, deadleaguebot, personality, riot
except BaseException as e:
    print("FAIL import")
    print(repr(e))
    sys.exit(1)

DOT = " " + chr(0xB7) + " "
W = "\U0001F3C6 WIN"

fails = []


def check(name, ok):
    if not ok:
        print("FAIL " + name)
        fails.append(name)


def run_part(fn, label):
    try:
        fn()
    except BaseException as e:
        check(label + " crashed: " + repr(e), False)


def make_bot():
    return deadleaguebot.Bot("deadleaguebot", "chan", alltime_state={})


def run_cmd(bot, cmd):
    bot._command_worker(cmd)
    text, _ = bot.out_queue.get_nowait()
    return text


base = {"match_id": "M1", "win": True, "champion": "Jinx", "kills": 12, "deaths": 5,
        "assists": 20, "duration": 1083, "queue_id": 450, "remake": False,
        "surrender": False, "cs": 61, "cs_per_min": 3.4, "damage": 31204,
        "kill_participation": 64, "team_kills": 50, "vision_score": 9, "penta_kills": 0}
league = dict(base)
aram = dict(base, mode="aram")
mayhem = dict(base, mode="mayhem")
arena = dict(base, mode="arena", champion="Sett", kills=9, deaths=4, assists=6,
             duration=842, damage=28110, placement=2)


def t1():
    gm = riot.game_mode
    for q in (450, 65, 100, 720):
        check("T1 aram " + str(q), gm(q) == "aram")
    check("T1 mayhem 2400", gm(2400) == "mayhem")
    for q in (1700, 1710):
        check("T1 arena " + str(q), gm(q) == "arena")
    for q in (420, 400, None, 99999):
        check("T1 league " + str(q), gm(q) == "league")


def _arena_match():
    parts = []
    for i in range(16):
        if i == 2:
            kills = 9
        elif i == 3:
            kills = 5
        else:
            kills = 10
        parts.append({"puuid": "P%d" % i, "teamId": 100 if i < 8 else 200,
                      "playerSubteamId": i // 2 + 1, "placement": i // 2 + 1,
                      "win": i < 8, "championName": "Sett",
                      "kills": kills, "deaths": 1, "assists": 0})
    return {"metadata": {"matchId": "NA1_9"},
            "info": {"queueId": 1700, "gameDuration": 842, "participants": parts}}


def t2():
    m = riot.summarize_match(_arena_match(), "P2")
    check("T2 mode", m.get("mode") == "arena")
    check("T2 placement", m.get("placement") == 2)
    check("T2 win", m["win"] is True)
    check("T2 team_kills duo only", m["team_kills"] == 14)
    check("T2 kp", m["kill_participation"] == round(100 * 9 / 14))


def t3():
    parts = []
    for i in range(10):
        parts.append({"puuid": "P%d" % i, "teamId": 100 if i < 5 else 200,
                      "playerSubteamId": 0, "placement": 0,
                      "win": i < 5, "championName": "Jinx",
                      "kills": 4, "deaths": 1, "assists": 0})
    m = riot.summarize_match({"metadata": {"matchId": "NA1_8"},
                              "info": {"queueId": 450, "gameDuration": 900,
                                       "participants": parts}}, "P0")
    check("T3 mode", m.get("mode") == "aram")
    check("T3 placement", m.get("placement") == 0)
    check("T3 team_kills", m["team_kills"] == 20)


def t4():
    check("T4 league post",
          riot.format_post_game(league) ==
          W + " as Jinx" + DOT + "12/5/20" + DOT + "KP 64%" + DOT + "18m 3s" +
          DOT + "61 CS (3.4/min)" + DOT + "31,204 dmg")
    check("T4 aram post",
          riot.format_post_game(aram) ==
          W + DOT + "ARAM as Jinx" + DOT + "12/5/20" + DOT + "KP 64%" + DOT +
          "18m 3s" + DOT + "61 CS (3.4/min)" + DOT + "31,204 dmg")
    check("T4 mayhem post",
          DOT + "ARAM: Mayhem as Jinx" + DOT in riot.format_post_game(mayhem))
    check("T4 arena post",
          riot.format_post_game(arena) ==
          "\U0001F948 2nd place" + DOT + "Arena as Sett" + DOT + "9/4/6" +
          DOT + "14m 2s" + DOT + "28,110 dmg")
    heads = [(1, "\U0001F947 1st place"), (3, "\U0001F949 3rd place"),
             (4, "\U0001F3C5 4th place"), (5, "\U0001F480 5th place"),
             (8, "\U0001F480 8th place")]
    for p, head in heads:
        check("T4 head " + str(p), riot.format_post_game(dict(arena, placement=p)).startswith(head))
    check("T4 arena placement 0",
          riot.format_post_game(dict(arena, placement=0)).startswith(W + DOT + "Arena as Sett"))


def t5():
    check("T5 aram remake",
          riot.format_remake(aram, "x") ==
          "\U0001F504 REMAKE" + DOT + "ARAM as Jinx" + DOT + "18m 3s" + DOT + "x")
    check("T5 league remake",
          riot.format_remake(league, "x") ==
          "\U0001F504 REMAKE as Jinx" + DOT + "18m 3s" + DOT + "x")


def t6():
    check("T6 aram record",
          riot.format_session_record(3, 1, 0, "aram") ==
          "\U0001F409 ARAM Session Record: \U0001F451" + "3W \U0001F480" + "1L")
    check("T6 deadlock record",
          riot.format_session_record(2, 2, 1, "deadlock") ==
          "\U0001F432 Deadlock Session Record: \U0001F451" + "2W \U0001F480" + "2L \U0001F504" + "1R")
    check("T6 league record",
          riot.format_session_record(3, 1, 0) ==
          "\U0001F409 Session Record: \U0001F451" + "3W \U0001F480" + "1L")


def t7():
    check("T7 aram cs", riot.format_stat(aram, "cs") == "Last ARAM game (Jinx): 61 CS (3.4 per min).")
    check("T7 league cs", riot.format_stat(league, "cs") == "Last game (Jinx): 61 CS (3.4 per min).")
    check("T7 arena cs", riot.format_stat(arena, "cs") == "Last Arena game (Sett): CS isn't tracked in Arena.")
    check("T7 arena kp", riot.format_stat(arena, "kp") == "Last Arena game (Sett): kill participation isn't tracked in Arena.")


def t8():
    check("T8 aram cs None", personality.stat_tail_pool(dict(aram, cs_per_min=1.0), "cs") is None)
    check("T8 aram vision None", personality.stat_tail_pool(dict(aram, vision_score=2), "vision") is None)
    check("T8 arena kp None", personality.stat_tail_pool(dict(arena, kill_participation=10), "kp") is None)
    check("T8 league cs", personality.stat_tail_pool(dict(league, cs_per_min=1.0), "cs") == "CS_LOW")


def t9():
    check("T9 alltime aram",
          alltime.format_alltime(3, 1, "aram") ==
          "\U0001F3C6 All-time (ARAM): \U0001F451" + "3W \U0001F480" + "1L")


def t10():
    bot = make_bot()
    line = bot.record_session({"match_id": "L1", "win": True, "remake": False})
    check("T10 league counted", bot.session_wins == 1)
    check("T10 no mode entry", "aram" not in bot.mode_sessions)
    check("T10 league line", "Session Record" in line and "ARAM" not in line)
    line = bot.record_session({"match_id": "A1", "win": True, "remake": False, "mode": "aram"})
    check("T10 main untouched", bot.session_wins == 1)
    check("T10 aram tally", bot.mode_sessions["aram"]["wins"] == 1)
    check("T10 aram line", line.startswith(riot.format_session_record(1, 0, 0, "aram")))
    check("T10 alltime aram", alltime.totals(bot.alltime, bot.channel, "aram") == (1, 0))
    check("T10 alltime league", alltime.totals(bot.alltime, bot.channel, "league") == (1, 0))
    dup = bot.record_session({"match_id": "A1", "win": True, "remake": False, "mode": "aram"})
    check("T10 dedupe", dup is None)
    check("T10 dedupe tally", bot.mode_sessions["aram"]["wins"] == 1)
    bot.record_session({"match_id": "D1", "win": True, "remake": False}, game="deadlock")
    check("T10 deadlock tally", bot.mode_sessions["deadlock"]["wins"] == 1)
    check("T10 main still 1", bot.session_wins == 1)
    check("T10 alltime deadlock", alltime.totals(bot.alltime, bot.channel, "deadlock") == (1, 0))
    bot2 = make_bot()
    line3 = None
    for mid in ("A1", "A2", "A3"):
        line3 = bot2.record_session({"match_id": mid, "win": True, "remake": False, "mode": "aram"})
    check("T10 streak text", any(s.replace("{n}", "3") in line3 for s in personality.WIN_STREAK))
    check("T10 main streak untouched", bot2.session_streak == 0)


def t11():
    bot = make_bot()
    bot.record_session({"match_id": "L1", "win": True, "remake": False})
    bot.record_session({"match_id": "A1", "win": True, "remake": False, "mode": "aram"})
    text = run_cmd(bot, "session")
    i = text.find("Session Record: ")
    j = text.find(" ARAM Session Record:")
    k = text.find("All-time (League)")
    check("T11 order", i != -1 and j > i and k > j)
    fresh = make_bot()
    t = run_cmd(fresh, "session")
    check("T11 fresh",
          t == "\U0001F432 Session Record: \U0001F451" + "0W \U0001F480" + "0L" + DOT +
               "no games yet" + DOT + alltime.format_alltime(0, 0, "league"))


def t12():
    bot = make_bot()
    bot.record_session({"match_id": "L1", "win": True, "remake": False})
    bot.record_session({"match_id": "A1", "win": False, "remake": False, "mode": "aram"})
    text = run_cmd(bot, "record")
    check("T12 record text",
          text == alltime.format_alltime(1, 0, "league") + DOT + alltime.format_alltime(0, 1, "aram"))
    check("T12 no arena", "Arena" not in text)


PARTS = [
    ("T1 game_mode", t1),
    ("T2 arena summarize", t2),
    ("T3 aram summarize", t3),
    ("T4 format_post_game", t4),
    ("T5 format_remake", t5),
    ("T6 format_session_record", t6),
    ("T7 format_stat", t7),
    ("T8 stat_tail_pool", t8),
    ("T9 alltime format", t9),
    ("T10 bot record_session", t10),
    ("T11 !session", t11),
    ("T12 !record", t12),
]


def main():
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: %d" % len(fails))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


main()
