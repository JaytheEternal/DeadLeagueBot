import json
import os
import tempfile

import alltime
import deadlock
import deadleaguebot
import lp_tracker
import personality
import riot


def _save(obj, name):
    return (obj, name, getattr(obj, name))


def _restore(saved):
    for item in reversed(saved):
        setattr(item[0], item[1], item[2])


def drain(bot):
    texts = []
    while not bot.out_queue.empty():
        item = bot.out_queue.get_nowait()
        texts.append(item[0])
    return texts


def make_bot(settings=None, league_enabled=True):
    if settings is None:
        settings = dict()
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "channels.json")
    with open(path, "w") as handle:
        json.dump(dict(ch=settings, other=dict(riot_id="Zed#NA1")), handle)
    bot = deadleaguebot.Bot("deadleaguebot", "ch", dry_run=False, channels_path=path, channel_settings=dict(settings), riot_id="Acc1#NA1", streamer="ch", league_enabled=league_enabled)
    bot.test_channels_path = path
    bot.picker.pick = lambda *a, **k: "x"
    bot.picker.rare = lambda *a, **k: False
    bot._command_worker = lambda name, msg_id=None: bot.say("W " + name)
    return bot


def off_settings(*names):
    switches = dict()
    for name in names:
        switches[name] = False
    return dict(switches=switches)


def do_chat(bot, text, now, broadcaster=False):
    if broadcaster:
        badges = set(["broadcaster"])
    else:
        badges = set()
    bot.handle_chat("chan", text, badges=badges, now=now)
    return drain(bot)


def read_settings_file(bot):
    with open(bot.test_channels_path, "r") as handle:
        return json.load(handle)


def recap_setup():
    saved = []
    saved.append(_save(riot, "format_post_game"))
    riot.format_post_game = lambda s, r, **k: "BASE"
    saved.append(_save(riot, "format_remake"))
    riot.format_remake = lambda s, tail=None, **k: "REMAKE"
    saved.append(_save(riot, "format_post_game_with_length_rule"))
    riot.format_post_game_with_length_rule = lambda *a, **k: "LINE"
    saved.append(_save(personality, "egg_pool"))
    personality.egg_pool = lambda s, **k: "STREAMER_WIN"
    saved.append(_save(deadlock, "format_deadlock_post_game"))
    deadlock.format_deadlock_post_game = lambda s, **k: "DLBASE"
    return saved


def league_followup_setup(bot):
    saved = []
    saved.append(_save(riot, "get_latest_match_id"))
    riot.get_latest_match_id = lambda p, **k: "M2"
    saved.append(_save(riot, "get_match_summary"))
    riot.get_match_summary = lambda m, p, **k: dict(match_id="M2")
    bot._puuid = lambda: "p"
    bot.remember = lambda s, **k: None
    bot.record_session = lambda s, **k: "RECORD"
    bot.announce = lambda s, wait_for_rank=True, **k: bot.say("GAME")
    return saved


def deadlock_followup_setup(bot):
    saved = []
    saved.append(_save(deadlock, "get_match_history"))
    deadlock.get_match_history = lambda a, **k: []
    saved.append(_save(deadlock, "newest_match_id"))
    deadlock.newest_match_id = lambda h, **k: 2
    saved.append(_save(deadlock, "get_metadata"))
    deadlock.get_metadata = lambda m, **k: dict()
    saved.append(_save(deadlock, "summarize_metadata"))
    deadlock.summarize_metadata = lambda *a, **k: dict(match_id=2)
    bot.seen_deadlock_match_id = 1
    heroes = dict()
    heroes[1] = "H"
    bot.deadlock_heroes = heroes
    bot.record_session = lambda s, **k: "RECORD"
    bot.announce_deadlock = lambda s, **k: bot.say("DLGAME")
    return saved


def deadlock_bot_settings():
    return dict(deadlock=dict(steam_id="109306856"))


def t01_switch_on():
    bot = make_bot()
    assert bot.switch_on("session") is True
    assert bot.switch_on("lolrank") is True
    switches = dict()
    switches["session"] = "nope"
    bot = make_bot(dict(switches=switches))
    assert bot.switch_on("session") is True
    bot = make_bot(dict(switches=dict(session="false")))
    assert bot.switch_on("session") is True
    bot = make_bot(dict(switches=dict(session=False)))
    assert bot.switch_on("session") is False
    assert bot.switch_on("lolrank") is True


def t02_default_recaps():
    bot = make_bot()
    saved = recap_setup()
    try:
        bot.announce(dict(remake=True), wait_for_rank=False)
        assert drain(bot) == ["REMAKE"]
        bot.announce(dict(remake=False, queue_id=450, win=True), wait_for_rank=False)
        out = drain(bot)
        assert len(out) == 1
        assert "BASE" in out[0]
        bot.announce_deadlock(dict(not_scored=True))
        assert len(drain(bot)) >= 1
        bot.announce_deadlock(dict(win=True))
        assert len(drain(bot)) >= 1
    finally:
        _restore(saved)
    bot = make_bot()
    saved = league_followup_setup(bot)
    try:
        bot.check_for_new_match()
        assert drain(bot) == ["GAME", "RECORD"]
    finally:
        _restore(saved)
    bot = make_bot(deadlock_bot_settings())
    saved = deadlock_followup_setup(bot)
    try:
        bot.deadlock_poll_once(109306856)
        assert drain(bot) == ["DLGAME", "RECORD"]
    finally:
        _restore(saved)


def t03_lolrecaps_off():
    bot = make_bot(off_settings("lolrecaps"))
    saved = recap_setup()
    lp_saved = []
    try:
        lp_saved.append(_save(lp_tracker, "load_last_rank"))
        lp_tracker.load_last_rank = lambda *a, **k: None
        lp_saved.append(_save(lp_tracker, "save_last_rank"))
        lp_tracker.save_last_rank = lambda *a, **k: None
        lp_saved.append(_save(lp_tracker, "describe_change"))
        lp_tracker.describe_change = lambda *a, **k: ""
        lp_saved.append(_save(lp_tracker, "rank_change_kind"))
        lp_tracker.rank_change_kind = lambda *a, **k: ""
        bot.announce(dict(remake=True), wait_for_rank=False)
        assert drain(bot) == []
        bot.announce(dict(remake=False, queue_id=450, win=True), wait_for_rank=False)
        assert drain(bot) == []
        calls = []
        bot._read_rank_after_game = lambda old, **k: dict(tier="GOLD")
        bot._record_gain = lambda *a, **k: calls.append(a)
        bot.announce(dict(remake=False, queue_id=420, win=True), wait_for_rank=True)
        assert drain(bot) == []
        assert len(calls) == 1
    finally:
        _restore(lp_saved)
        _restore(saved)


def t04_dlrecaps_off():
    bot = make_bot(off_settings("dlrecaps"))
    saved = recap_setup()
    try:
        bot.announce_deadlock(dict(not_scored=True))
        assert drain(bot) == []
        bot.announce_deadlock(dict(win=True))
        assert drain(bot) == []
    finally:
        _restore(saved)


def t05_record_line():
    bot = make_bot(off_settings("session"))
    saved = league_followup_setup(bot)
    try:
        bot.check_for_new_match()
        assert drain(bot) == ["GAME"]
    finally:
        _restore(saved)
    bot = make_bot(deadlock_bot_settings())
    bot.channel_settings = dict(deadlock=dict(steam_id="109306856"), switches=dict(session=False))
    saved = deadlock_followup_setup(bot)
    try:
        bot.deadlock_poll_once(109306856)
        assert drain(bot) == ["DLGAME"]
    finally:
        _restore(saved)
    bot = make_bot(off_settings("lolrecaps"))
    saved = league_followup_setup(bot)
    try:
        bot.check_for_new_match()
        assert drain(bot) == ["GAME"]
    finally:
        _restore(saved)
    bot = make_bot(deadlock_bot_settings())
    bot.channel_settings = dict(deadlock=dict(steam_id="109306856"), switches=dict(dlrecaps=False))
    saved = deadlock_followup_setup(bot)
    try:
        bot.deadlock_poll_once(109306856)
        assert drain(bot) == ["DLGAME"]
    finally:
        _restore(saved)


def t06_greetings_off():
    bot = make_bot(off_settings("greetings"))
    assert do_chat(bot, "!hi", 0) == []
    assert do_chat(bot, "!hello", 100) == []


def t07_session_off():
    bot = make_bot(off_settings("session"))
    assert do_chat(bot, "!session", 0) == []
    assert do_chat(bot, "!record", 100) == []


def t08_stats_off():
    bot = make_bot(off_settings("lolrank"))
    assert do_chat(bot, "!rank", 0) == []
    assert do_chat(bot, "!cs", 100) == ["W cs"]
    bot = make_bot(off_settings("lolkda"))
    assert do_chat(bot, "!kda", 0) == []
    assert do_chat(bot, "!rank", 100) == ["W rank"]
    bot = make_bot(off_settings("lolstats"))
    assert do_chat(bot, "!stats", 0) == []
    assert do_chat(bot, "!cs", 100) == []
    assert do_chat(bot, "!kp", 200) == []
    assert do_chat(bot, "!damage", 300) == []
    assert do_chat(bot, "!vision", 400) == []
    assert do_chat(bot, "!rank", 500) == ["W rank"]
    assert do_chat(bot, "!kda", 600) == ["W kda"]
    bot = make_bot(deadlock_bot_settings())
    bot.channel_settings = dict(deadlock=dict(steam_id="109306856"), switches=dict(dlstats=False))
    bot.last_game_kind = "deadlock"
    assert do_chat(bot, "!rank", 0) == []
    bot = make_bot(deadlock_bot_settings())
    bot.channel_settings = dict(deadlock=dict(steam_id="109306856"), switches=dict(lolrank=False))
    bot.last_game_kind = "deadlock"
    assert do_chat(bot, "!rank", 0) == ["W rank"]


def t09_routing():
    bot = make_bot(deadlock_bot_settings())
    bot.channel_settings = dict(deadlock=dict(steam_id="109306856"), switches=dict(lolrank=False))
    bot.last_game_kind = None
    assert bot._use_deadlock("rank") is True
    assert bot._use_deadlock("kda") is False
    bot.last_game_kind = "league"
    assert do_chat(bot, "!rank", 0) == []


def t10_help():
    bot = make_bot(off_settings("greetings", "session"))
    out = do_chat(bot, "!help", 0)
    assert len(out) == 1
    words = out[0].split()
    assert "!hi" not in words
    assert "!session" not in words
    assert "!rank" in words
    bot = make_bot(off_settings("lolrank", "lolkda"))
    out = do_chat(bot, "!help", 0)
    assert len(out) == 1
    words = out[0].split()
    assert "!rank" not in words
    assert "!kda" not in words
    assert "!cs" in words
    bot = make_bot(off_settings("help"))
    assert do_chat(bot, "!help", 0) == []
    assert do_chat(bot, "!commands", 100) == []
    bot = make_bot()
    out = do_chat(bot, "!help", 0)
    assert len(out) == 1
    expected = set("Commands: !hello !hi !gm !gn !lurk !unlurk !rank !session !record !damage !cs !kp !vision !kda !stats".split())
    assert set(out[0].split()) == expected


def t11_dlb_off_on():
    bot = make_bot()
    assert do_chat(bot, "!dlb off session", 0, broadcaster=True) == ["Saved: session is now off."]
    data = read_settings_file(bot)
    assert data["ch"]["switches"]["session"] is False
    assert data["other"] == dict(riot_id="Zed#NA1")
    assert bot.channel_settings["switches"]["session"] is False
    assert do_chat(bot, "!dlb on session", 100, broadcaster=True) == ["Saved: session is now on."]
    data = read_settings_file(bot)
    assert "switches" not in data["ch"]
    assert "switches" not in bot.channel_settings
    assert do_chat(bot, "!dlb OFF LolStats", 200, broadcaster=True) == ["Saved: lolstats is now off."]
    data = read_settings_file(bot)
    assert data["ch"]["switches"]["lolstats"] is False
    assert bot.channel_settings["switches"]["lolstats"] is False


def t12_dlb_bad():
    line = "Switches: lolrecaps, lolrank, lolkda, lolstats, dlrecaps, dlstats, session, greetings, help. Use !dlb on|off <switch>"
    bot = make_bot()
    assert do_chat(bot, "!dlb off nope", 0, broadcaster=True) == [line]
    assert do_chat(bot, "!dlb on", 100, broadcaster=True) == [line]
    bot = make_bot()
    assert do_chat(bot, "!dlb off session", 0) == []
    assert "switches" not in bot.channel_settings
    data = read_settings_file(bot)
    assert "switches" not in data["ch"]


def t13_dlb_damaged():
    bot = make_bot()
    with open(bot.test_channels_path, "w") as handle:
        handle.write(chr(123) + "bad")
    assert do_chat(bot, "!dlb off session", 0, broadcaster=True) == ["Not saved: settings file is damaged"]
    assert "switches" not in bot.channel_settings


def t14_preset():
    had = hasattr(deadleaguebot, "DLB_PRESETS")
    original = getattr(deadleaguebot, "DLB_PRESETS", None)
    try:
        deadleaguebot.DLB_PRESETS = dict(louis=("lolrank", "lolkda"))
        bot = make_bot()
        assert do_chat(bot, "!dlb preset louis", 0, broadcaster=True) == ["Saved: louis preset turned off lolrank, lolkda."]
        data = read_settings_file(bot)
        assert data["ch"]["switches"]["lolrank"] is False
        assert data["ch"]["switches"]["lolkda"] is False
        assert bot.channel_settings["switches"]["lolrank"] is False
        assert bot.channel_settings["switches"]["lolkda"] is False
        deadleaguebot.DLB_PRESETS = dict(louis=())
        bot = make_bot()
        out = do_chat(bot, "!dlb preset louis", 0, broadcaster=True)
        assert len(out) == 1
        assert out[0].startswith("Usage: !dlb")
        deadleaguebot.DLB_PRESETS = dict(louis=("lolrank", "lolkda"))
        bot = make_bot()
        out = do_chat(bot, "!dlb preset nope", 0, broadcaster=True)
        assert len(out) == 1
        assert out[0].startswith("Usage: !dlb")
    finally:
        if had:
            deadleaguebot.DLB_PRESETS = original
        elif hasattr(deadleaguebot, "DLB_PRESETS"):
            delattr(deadleaguebot, "DLB_PRESETS")


def t15_show():
    bot = make_bot()
    out = do_chat(bot, "!dlb show", 0, broadcaster=True)
    assert len(out) == 1
    assert "off:" not in out[0]
    bot = make_bot(off_settings("session", "lolrecaps"))
    out = do_chat(bot, "!dlb show", 0, broadcaster=True)
    assert len(out) == 1
    assert out[0].endswith(" | off: lolrecaps, session")


def t16_usage():
    bot = make_bot()
    line = "Usage: !dlb show | !dlb on|off <switch> | !dlb preset louis | !dlb link opgg|deeplol|discord <url>|off | !dlb account add|remove Name#TAG | !dlb steam <SteamID64 or profile link>|off"
    assert do_chat(bot, "!dlb", 0, broadcaster=True) == [line]


def t17_preset_list():
    assert deadleaguebot.DLB_PRESETS == dict(louis=("lolrank", "lolkda", "help"))


def main():
    tests = [t01_switch_on, t02_default_recaps, t03_lolrecaps_off, t04_dlrecaps_off, t05_record_line, t06_greetings_off, t07_session_off, t08_stats_off, t09_routing, t10_help, t11_dlb_off_on, t12_dlb_bad, t13_dlb_damaged, t14_preset, t15_show, t16_usage, t17_preset_list]
    failed = 0
    for test in tests:
        try:
            test()
        except Exception as error:
            failed = failed + 1
            message = str(error)
            if not message:
                message = repr(error)
            print("FAIL: " + test.__name__ + " " + message)
    if failed:
        raise SystemExit(1)
    print("BATCH P OK")


if __name__ == "__main__":
    main()
