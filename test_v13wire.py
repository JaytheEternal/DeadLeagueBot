import contextlib
import inspect
import io
import json
import queue
import threading
import time

import deadleaguebot
import web_settings


def fail(got, want):
    raise AssertionError(str(got) + " vs " + str(want))


def expect_eq(got, want):
    if got != want:
        fail(got, want)


def expect_true(ok, got, want):
    if not ok:
        fail(got, want)


def drain(bot):
    texts = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except queue.Empty:
            break
        texts.append(item[0] if isinstance(item, tuple) else item)
    return texts


def wait_chat(bot, user, text, **kwargs):
    worker = bot.handle_chat(user, text, **kwargs)
    if worker is not None:
        worker.join(5)
    return worker


def drain_items(bot):
    items = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except queue.Empty:
            break
        items.append(item)
    return items


def make_bot(chan):
    import os
    import tempfile
    d = tempfile.mkdtemp()
    path = os.path.join(d, "channels.json")
    data = dict()
    data[chan] = dict(riot_id="Old#NA1", streamer="Chan", links=dict())
    data["other"] = dict(riot_id="Xcc#NA1", deadlock=dict(steam_id="1"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    bot = deadleaguebot.Bot(
        "deadleaguebot",
        chan,
        dry_run=False,
        channel_settings=deadleaguebot.load_channel_settings(path, chan),
        riot_id="Old#NA1",
        channels_path=path,
    )
    return bot, path, d


def file_data(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def count_restarts(bot):
    calls = []

    def fake_restart():
        calls.append(1)

    bot.request_restart = fake_restart
    return calls


def url_ok(name, url):
    return True


def do_plan(entry, field, value):
    return web_settings.plan_edit(entry, ["Old#NA1"], "Old#NA1", field, value, url_ok)


def apply_ok(bot, field, value):
    result = bot.apply_web_edit(field, value)
    if not result[0]:
        fail(result, "ok True for " + field)
    return result


def add_commands(bot, commands):
    apply_ok(bot, "commands", commands)


def send_lines(bot, user, now, prefix, count):
    for i in range(count):
        bot.handle_chat(user, "hello", now=now, msg_id=prefix + str(i), badges=set())


def test_a1_socials():
    entry = dict(links=dict(opgg="https://www.op.gg/x", discord="https://discord.gg/old"))
    before = json.loads(json.dumps(entry))
    value = [dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/abc")]
    ok, reason, new_entry, restart = do_plan(entry, "socials", value)
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_eq(entry, before)
    expect_eq(new_entry["socials"], value)
    expect_eq(new_entry["links"]["discord"], "https://discord.gg/abc")
    expect_eq(new_entry["links"]["opgg"], "https://www.op.gg/x")
    entry2 = dict(links=dict(opgg="https://www.op.gg/x", discord="https://discord.gg/old"))
    before2 = json.loads(json.dumps(entry2))
    value2 = [dict(name="TikTok", url="https://tiktok.com/@a")]
    ok, reason, new_entry, restart = do_plan(entry2, "socials", value2)
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_eq(entry2, before2)
    expect_eq(new_entry["socials"], value2)
    expect_true("discord" not in new_entry["links"], new_entry["links"], "no discord")
    expect_eq(new_entry["links"]["opgg"], "https://www.op.gg/x")
    entry3 = dict(socials=[dict(name="TikTok", url="https://tiktok.com/@a")], links=dict(discord="https://discord.gg/old"))
    ok, reason, new_entry, restart = do_plan(entry3, "socials", [])
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_true("socials" not in new_entry, new_entry, "no socials")
    expect_true("discord" not in new_entry["links"], new_entry["links"], "no discord")
    entry4 = dict()
    ok, reason, new_entry, restart = do_plan(entry4, "socials", [dict(name="Discord", url="https://discord.gg/abc")])
    expect_eq(ok, True)
    expect_eq(new_entry["links"]["discord"], "https://discord.gg/abc")
    entry5 = dict(links=dict())
    before5 = json.loads(json.dumps(entry5))
    ok, reason, new_entry, restart = do_plan(entry5, "socials", [dict(name="Bad", url="http://x.com/a")])
    expect_eq(ok, False)
    expect_eq(reason, "bad_socials")
    expect_eq(restart, False)
    expect_eq(entry5, before5)


def test_a1_discordall():
    ok, reason, new_entry, restart = do_plan(dict(), "discordall", True)
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_eq(new_entry.get("discordall"), True)
    ok, reason, new_entry, restart = do_plan(dict(discordall=True), "discordall", False)
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_true("discordall" not in new_entry, new_entry, "no discordall")
    ok, reason, new_entry, restart = do_plan(dict(), "discordall", 1)
    expect_eq(ok, False)
    expect_eq(reason, "bad_switch")
    expect_eq(restart, False)


def test_a1_lists():
    timer = dict(name="Socials", on=True, messages=["hi"], every=10, offline=None, lines=10)
    ok, reason, new_entry, restart = do_plan(dict(), "timers", [timer])
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_eq(new_entry["timers"], [timer])
    ok, reason, new_entry, restart = do_plan(dict(timers=[timer]), "timers", [])
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_true("timers" not in new_entry, new_entry, "no timers")
    bad_timer = dict(name="X", on=1, messages=["hi"], every=10, offline=None, lines=10)
    ok, reason, new_entry, restart = do_plan(dict(), "timers", [bad_timer])
    expect_eq(ok, False)
    expect_eq(reason, "bad_timers")
    expect_eq(restart, False)
    ok, reason, new_entry, restart = do_plan(dict(), "commands", [dict(name="!Hug", reply="hug back", cooldown=30, who="everyone")])
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_eq(new_entry["commands"][0]["name"], "hug")
    expect_eq(new_entry["commands"][0]["reply"], "hug back")
    expect_eq(new_entry["commands"][0]["cooldown"], 30)
    expect_eq(new_entry["commands"][0]["who"], "everyone")
    ok, reason, new_entry, restart = do_plan(dict(commands=[dict(name="hug", reply="hug back", cooldown=30, who="everyone")]), "commands", [])
    expect_eq(ok, True)
    expect_eq(restart, False)
    expect_true("commands" not in new_entry, new_entry, "no commands")
    ok, reason, new_entry, restart = do_plan(dict(), "commands", [dict(name="dlb", reply="hi", cooldown=10, who="everyone")])
    expect_eq(ok, False)
    expect_eq(reason, "bad_commands")
    expect_eq(restart, False)


def test_a2_report():
    timer = dict(name="Socials", on=True, messages=["hi"], every=10, offline=None, lines=10)
    command = dict(name="hug", reply="hug back", cooldown=30, who="everyone")
    entry = dict(
        socials=[dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/old")],
        discordall=True,
        timers=[timer],
        commands=[command],
        links=dict(discord="https://discord.gg/new"),
    )
    report = web_settings.report(entry, ["Old#NA1"], "Old#NA1")
    expect_eq(report["socials"], [dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/new")])
    expect_eq(report["discordall"], True)
    expect_eq(report["timers"], [timer])
    expect_eq(report["commands"], [command])
    report = web_settings.report(dict(), ["Old#NA1"], "Old#NA1")
    expect_eq(report["socials"], [])
    expect_eq(report["discordall"], False)
    expect_eq(report["timers"], [])
    expect_eq(report["commands"], [])
    report = web_settings.report(dict(socials=123, discordall="yes", timers="bad", commands="bad"), ["Old#NA1"], "Old#NA1")
    expect_eq(report["socials"], [])
    expect_eq(report["discordall"], False)
    expect_eq(report["timers"], [])
    expect_eq(report["commands"], [])
    report = web_settings.report(dict(links=dict(discord="https://discord.gg/abc")), ["Old#NA1"], "Old#NA1")
    expect_eq(report["socials"], [dict(name="Discord", url="https://discord.gg/abc")])
    expect_eq(report["discordall"], False)
    expect_eq(report["timers"], [])
    expect_eq(report["commands"], [])


def test_b3_custom():
    bot, path, folder = make_bot("chan")
    calls = count_restarts(bot)
    add_commands(bot, [dict(name="hug", reply="hug back", cooldown=5, who="everyone")])
    bot.handle_chat("viewer", "!hug", now=1000.0, msg_id="m1", badges=set())
    items = drain_items(bot)
    expect_eq(len(items), 1)
    expect_eq(items[0][0], "hug back")
    expect_eq(items[0][1], "m1")
    expect_eq(len(calls), 0)
    bot.handle_chat("viewer", "!HUG", now=1020.0, msg_id="m2", badges=set())
    items = drain_items(bot)
    expect_eq(len(items), 1)
    expect_eq(items[0][0], "hug back")
    expect_eq(items[0][1], "m2")


def test_b3_who():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [dict(name="modonly", reply="mod hug", cooldown=5, who="mods")])
    bot.handle_chat("viewer", "!modonly", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), [])
    bot.handle_chat("viewer", "!modonly", now=1001.0, msg_id="m2", badges=set(["moderator"]))
    expect_eq(drain(bot), ["mod hug"])
    bot.handle_chat("viewer", "!modonly", now=1010.0, msg_id="m3", badges=set(["broadcaster"]))
    expect_eq(drain(bot), ["mod hug"])


def test_b3_cooldown():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [dict(name="hug", reply="hug back", cooldown=30, who="everyone"), dict(name="wave", reply="wave back", cooldown=30, who="everyone")])
    bot.handle_chat("viewer", "!hug", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["hug back"])
    bot.handle_chat("viewer", "!wave", now=1001.0, msg_id="m2", badges=set())
    expect_eq(drain(bot), ["wave back"])
    bot.handle_chat("viewer", "!hug", now=1029.0, msg_id="m3", badges=set())
    expect_eq(drain(bot), [])
    bot.handle_chat("viewer", "!hug", now=1030.0, msg_id="m4", badges=set())
    expect_eq(drain(bot), ["hug back"])


def test_b3_replaces():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [dict(name="discord", reply="custom discord", cooldown=5, who="everyone"), dict(name="rank", reply="custom rank", cooldown=5, who="everyone")])
    bot.league_enabled = False
    bot.deadlock_enabled = False
    bot.handle_chat("viewer", "!discord", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["custom discord"])
    bot.handle_chat("viewer", "!rank", now=1020.0, msg_id="m2", badges=set())
    expect_eq(drain(bot), ["custom rank"])
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    add_commands(bot2, [dict(name="hug", reply="hug back", cooldown=5, who="everyone")])
    bot2.handle_chat("chan", "!dlb link discord https://discord.gg/new", now=1000.0, badges=set(["broadcaster"]))
    drain(bot2)
    stored = (bot2.channel_settings.get("links") or dict()).get("discord")
    file_link = ((file_data(path2).get("chan") or dict()).get("links") or dict()).get("discord")
    expect_true(stored == "https://discord.gg/new" or file_link == "https://discord.gg/new", stored, "https://discord.gg/new")
    ok, reason = bot2.apply_web_edit("commands", [dict(name="dlb", reply="x", cooldown=5, who="everyone")])
    expect_eq(ok, False)


def test_b3_other_bot():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [dict(name="hug", reply="hug back", cooldown=5, who="everyone")])
    bot.handle_chat("streamelements", "!hug", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), [])


def test_b3_thread():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [
        dict(name="r", reply="{rank}", cooldown=5, who="everyone"),
        dict(name="hug", reply="hug back", cooldown=5, who="everyone"),
    ])
    bot.league_enabled = True
    bot.deadlock_enabled = False
    gate = threading.Event()

    def fake_get(puuid):
        gate.wait(5)
        return dict(tier="GOLD", division="IV", lp=56, wins=1, losses=1)

    old_get = deadleaguebot.riot.get_ranked_solo
    old_puuid = bot._puuid
    try:
        deadleaguebot.riot.get_ranked_solo = fake_get
        bot._puuid = lambda: "PUUID-1"
        worker = bot.handle_chat("viewer", "!r", now=1000.0, msg_id="m1", badges=set())
        expect_true(isinstance(worker, threading.Thread), worker, "a Thread")
        expect_eq(worker.daemon, True)
        expect_eq(drain(bot), [])
        gate.set()
        worker.join(5)
        items = drain_items(bot)
        expect_eq(len(items), 1)
        expect_eq(items[0][0], "Gold IV 56 LP")
        expect_eq(items[0][1], "m1")
        expect_eq(bot.handle_chat("viewer", "!hug", now=1010.0, msg_id="m2", badges=set()), None)
        expect_eq(drain(bot), ["hug back"])
    finally:
        gate.set()
        deadleaguebot.riot.get_ranked_solo = old_get
        bot._puuid = old_puuid


def test_b4_session():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [dict(name="sess", reply="{session}", cooldown=5, who="everyone")])
    bot.session_wins = 3
    bot.session_losses = 1
    bot.mode_sessions["aram"] = dict(wins=2, losses=1, remakes=0, streak=0)
    bot.handle_chat("viewer", "!sess", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["5W 2L"])
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    add_commands(bot2, [dict(name="sess", reply="{session}", cooldown=5, who="everyone")])
    bot2.session_wins = 0
    bot2.session_losses = 0
    bot2.mode_sessions = dict()
    bot2.handle_chat("viewer", "!sess", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot2), ["no games yet"])
    bot3, path3, folder3 = make_bot("chan")
    count_restarts(bot3)
    add_commands(bot3, [dict(name="sess", reply="{session}", cooldown=5, who="everyone")])
    bot3.session_wins = 3
    bot3.session_losses = 1
    bot3.session_last_game = time.time() - 4 * 3600
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bot3.handle_chat("viewer", "!sess", now=1000.0, msg_id="m1", badges=set())
    expect_true("Session reset" in buf.getvalue(), buf.getvalue(), "Session reset")
    expect_eq(drain(bot3), ["no games yet"])


def test_b4_rank():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [dict(name="r", reply="{rank}", cooldown=5, who="everyone")])
    bot.league_enabled = True
    bot.deadlock_enabled = False
    calls = []
    clock = [1000.0]

    def fake_get(puuid):
        calls.append(1)
        return dict(tier="GOLD", division="IV", lp=56, wins=1, losses=1)

    def fake_puuid():
        return "PUUID-1"

    old_get = deadleaguebot.riot.get_ranked_solo
    old_puuid = bot._puuid
    old_mono = deadleaguebot.time.monotonic
    old_dl = deadleaguebot.deadlock.get_rank
    try:
        deadleaguebot.riot.get_ranked_solo = fake_get
        bot._puuid = fake_puuid
        deadleaguebot.time.monotonic = lambda: clock[0]
        clock[0] = 1000.0
        wait_chat(bot, "viewer", "!r", now=1000.0, msg_id="m1", badges=set())
        expect_eq(drain(bot), ["Gold IV 56 LP"])
        expect_eq(len(calls), 1)
        clock[0] = 1100.0
        wait_chat(bot, "viewer", "!r", now=1020.0, msg_id="m2", badges=set())
        expect_eq(drain(bot), ["Gold IV 56 LP"])
        expect_eq(len(calls), 1)
        clock[0] = 1121.0
        wait_chat(bot, "viewer", "!r", now=1040.0, msg_id="m3", badges=set())
        expect_eq(drain(bot), ["Gold IV 56 LP"])
        expect_eq(len(calls), 2)
        bot.channel_settings["deadlock"] = dict(steam_id="12345")
        bot.league_enabled = False
        bot.deadlock_enabled = True
        deadleaguebot.deadlock.get_rank = lambda account: dict(rank=9, subrank=3)
        wait_chat(bot, "viewer", "!r", now=1060.0, msg_id="m4", badges=set())
        expect_eq(drain(bot), [deadleaguebot.deadlock.DEADLOCK_TIERS[9] + " 3"])
    finally:
        deadleaguebot.deadlock.get_rank = old_dl
        deadleaguebot.riot.get_ranked_solo = old_get
        bot._puuid = old_puuid
        deadleaguebot.time.monotonic = old_mono
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    add_commands(bot2, [dict(name="r", reply="{rank}", cooldown=5, who="everyone")])
    bot2.league_enabled = True
    bot2.deadlock_enabled = False
    calls2 = []

    def bad_get(puuid):
        calls2.append(1)
        raise RuntimeError("boom")

    def fake_puuid2():
        return "PUUID-1"

    old_get2 = deadleaguebot.riot.get_ranked_solo
    old_puuid2 = bot2._puuid
    try:
        deadleaguebot.riot.get_ranked_solo = bad_get
        bot2._puuid = fake_puuid2
        wait_chat(bot2, "viewer", "!r", now=1000.0, msg_id="m1", badges=set())
        expect_eq(drain(bot2), ["Couldn't fetch that right now."])
        expect_eq(len(calls2), 1)
        wait_chat(bot2, "viewer", "!r", now=1010.0, msg_id="m2", badges=set())
        expect_eq(drain(bot2), ["Couldn't fetch that right now."])
        expect_eq(len(calls2), 2)
    finally:
        deadleaguebot.riot.get_ranked_solo = old_get2
        bot2._puuid = old_puuid2


def test_b4_lastgame():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    add_commands(bot, [dict(name="last", reply="{lastgame}", cooldown=5, who="everyone")])
    bot.remember(dict(match_id="NA1_1", win=True, remake=False, champion="Ahri", kills=7, deaths=2, assists=9, queue_id=420))
    wait_chat(bot, "viewer", "!last", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["win as Ahri (7/2/9)"])
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    add_commands(bot2, [dict(name="last", reply="{lastgame}", cooldown=5, who="everyone")])
    bot2.last_deadlock_summary = dict(win=False, hero="Haze", kills=1, deaths=8, assists=3, not_scored=False)
    bot2.deadlock_enabled = True
    bot2.league_enabled = False
    wait_chat(bot2, "viewer", "!last", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot2), ["loss as Haze (1/8/3)"])


def test_b5_socials():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    apply_ok(bot, "socials", [dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/abc")])
    bot.handle_chat("viewer", "!socials", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["TikTok: https://tiktok.com/@a " + chr(183) + " Discord: https://discord.gg/abc"])
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    bot2.handle_chat("viewer", "!socials", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot2), [])
    bot3, path3, folder3 = make_bot("chan")
    count_restarts(bot3)
    bot3.handle_chat("chan", "!dlb link discord https://discord.gg/abc", now=1000.0, badges=set(["broadcaster"]))
    drain(bot3)
    bot3.handle_chat("viewer", "!socials", now=1020.0, msg_id="m1", badges=set())
    expect_eq(drain(bot3), [])


def test_b5_discord():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    apply_ok(bot, "socials", [dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/abc")])
    bot.handle_chat("viewer", "!discord", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["https://discord.gg/abc"])
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    apply_ok(bot2, "socials", [dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/abc")])
    apply_ok(bot2, "discordall", True)
    bot2.handle_chat("viewer", "!discord", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot2), ["TikTok: https://tiktok.com/@a " + chr(183) + " Discord: https://discord.gg/abc"])
    bot3, path3, folder3 = make_bot("chan")
    count_restarts(bot3)
    apply_ok(bot3, "socials", [dict(name="TikTok", url="https://tiktok.com/@a")])
    apply_ok(bot3, "discordall", True)
    bot3.handle_chat("viewer", "!discord", now=1000.0, msg_id="m1", badges=set())
    expect_eq(drain(bot3), ["TikTok: https://tiktok.com/@a"])
    bot4, path4, folder4 = make_bot("chan")
    count_restarts(bot4)
    apply_ok(bot4, "discordall", True)
    bot4.handle_chat("chan", "!dlb link discord https://discord.gg/abc", now=1000.0, badges=set(["broadcaster"]))
    drain(bot4)
    bot4.handle_chat("viewer", "!discord", now=1020.0, msg_id="m1", badges=set())
    expect_eq(drain(bot4), ["https://discord.gg/abc"])


def test_b5_dlb():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    apply_ok(bot, "socials", [dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/old")])
    bot.handle_chat("chan", "!dlb link discord https://discord.gg/new", now=1000.0, badges=set(["broadcaster"]))
    drain(bot)
    bot.handle_chat("viewer", "!socials", now=1020.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["TikTok: https://tiktok.com/@a " + chr(183) + " Discord: https://discord.gg/new"])


def test_b6_help():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    bot.handle_chat("chan", "!dlb link discord https://discord.gg/abc", now=1000.0, badges=set(["broadcaster"]))
    drain(bot)
    bot.handle_chat("viewer", "!help", now=1020.0, msg_id="m1", badges=set())
    expect_eq(drain(bot), ["Commands: !hello !hi !gm !gn !lurk !unlurk !rank !session !record !damage !cs !kp !vision !kda !stats !discord"])
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    bot2.handle_chat("chan", "!dlb link discord https://discord.gg/abc", now=1000.0, badges=set(["broadcaster"]))
    drain(bot2)
    apply_ok(bot2, "socials", [dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/abc")])
    add_commands(bot2, [dict(name="hug", reply="hug back", cooldown=5, who="everyone"), dict(name="modonly", reply="mod hug", cooldown=5, who="mods")])
    bot2.handle_chat("viewer", "!help", now=1020.0, msg_id="m1", badges=set())
    texts = drain(bot2)
    expect_eq(len(texts), 1)
    expect_true(texts[0].endswith("!discord !socials !hug"), texts[0], "!discord !socials !hug")
    expect_true("!modonly" not in texts[0], texts[0], "no modonly")
    bot3, path3, folder3 = make_bot("chan")
    count_restarts(bot3)
    bot3.handle_chat("chan", "!dlb link discord https://discord.gg/abc", now=1000.0, badges=set(["broadcaster"]))
    drain(bot3)
    apply_ok(bot3, "socials", [dict(name="TikTok", url="https://tiktok.com/@a")])
    apply_ok(bot3, "discordall", True)
    add_commands(bot3, [dict(name="rank", reply="my rank", cooldown=5, who="everyone")])
    bot3.handle_chat("viewer", "!help", now=1020.0, msg_id="m1", badges=set())
    texts3 = drain(bot3)
    expect_eq(len(texts3), 1)
    expect_true(texts3[0].endswith("!discord !socials"), texts3[0], "!discord !socials")
    expect_eq(texts3[0].split(" ").count("!rank"), 1)


def test_b6_help_long():
    commands = []
    names = []
    for i in range(20):
        name = "a" * 24 + chr(97 + i)
        names.append(name)
        commands.append(dict(name=name, reply="hi", cooldown=5, who="everyone"))
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    bot.handle_chat("chan", "!dlb link discord https://discord.gg/abc", now=1000.0, badges=set(["broadcaster"]))
    drain(bot)
    add_commands(bot, commands)
    bot.handle_chat("viewer", "!help", now=1020.0, msg_id="m1", badges=set())
    texts = drain(bot)
    expect_eq(len(texts), 1)
    text = texts[0]
    expect_true(len(text) <= 450, len(text), "at most 450")
    shown = [n for n in names if "!" + n in text.split(" ")]
    expect_eq(shown, names[:len(shown)])
    expect_true(len(shown) > 0, len(shown), "some names")
    expect_true(len(text) + 27 > 450, len(text), "as many names as fit")
    base = ["hello", "hi", "gm", "gn", "lurk", "unlurk", "rank", "session", "record", "damage", "cs", "kp", "vision", "kda", "stats", "discord", "socials"]
    for token in text.split(" "):
        if token.startswith("!"):
            stripped = token[1:]
            expect_true(stripped in base or stripped in names, stripped, "whole name")


def test_b7_has_timers():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    expect_eq(bot.has_timers(), False)
    apply_ok(bot, "timers", [dict(name="Socials", on=False, messages=["hi"], every=10, offline=None, lines=10)])
    expect_eq(bot.has_timers(), False)
    apply_ok(bot, "timers", [dict(name="Socials", on=True, messages=["hi"], every=10, offline=None, lines=10)])
    expect_eq(bot.has_timers(), True)
    bot.channel_settings["timers"] = "bad"
    expect_eq(bot.has_timers(), False)
    bot.channel_settings["timers"] = [dict(name="X", on=1, messages=["hi"], every=10, offline=None, lines=10)]
    expect_eq(bot.has_timers(), False)


def test_b7_post():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    apply_ok(bot, "timers", [dict(name="Socials", on=True, messages=["hi"], every=10, offline=None, lines=10)])
    bot.run_timers(True, 0.0)
    drain(bot)
    send_lines(bot, "streamelements", 590.0, "s", 10)
    send_lines(bot, "deadleaguebot", 590.0, "b", 10)
    bot.run_timers(True, 600.0)
    expect_eq(drain(bot), [])
    send_lines(bot, "viewer", 595.0, "v", 10)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bot.run_timers(True, 600.0)
    printed = buf.getvalue()
    expect_true("Timed message posted: Socials" in printed, printed, "Timed message posted: Socials")
    items = drain_items(bot)
    expect_eq(len(items), 1)
    expect_eq(items[0][0], "hi")
    expect_eq(items[0][1], None)


def test_b7_turns():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    apply_ok(bot, "timers", [dict(name="Socials", on=True, messages=["first", "second"], every=10, offline=None, lines=10)])
    bot.run_timers(True, 0.0)
    drain(bot)
    send_lines(bot, "viewer", 590.0, "v", 10)
    bot.run_timers(True, 600.0)
    expect_eq(drain(bot), ["first"])
    send_lines(bot, "viewer", 1190.0, "w", 10)
    bot.run_timers(True, 1200.0)
    expect_eq(drain(bot), ["second"])


def test_b7_skip():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    bot.league_enabled = True
    bot.deadlock_enabled = False
    apply_ok(bot, "timers", [dict(name="Socials", on=True, messages=["{rank} now", "fallback"], every=10, offline=None, lines=10)])
    calls = []

    def bad_get(puuid):
        calls.append(1)
        raise RuntimeError("boom")

    def fake_puuid():
        return "PUUID-1"

    old_get = deadleaguebot.riot.get_ranked_solo
    old_puuid = bot._puuid
    try:
        deadleaguebot.riot.get_ranked_solo = bad_get
        bot._puuid = fake_puuid
        bot.run_timers(True, 0.0)
        drain(bot)
        send_lines(bot, "viewer", 590.0, "v", 10)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            bot.run_timers(True, 600.0)
        expect_eq(drain(bot), ["fallback"])
        expect_eq(len(calls), 1)
        send_lines(bot, "viewer", 1190.0, "x", 10)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            bot.run_timers(True, 1200.0)
        expect_eq(drain(bot), ["fallback"])
        expect_eq(len(calls), 2)
    finally:
        deadleaguebot.riot.get_ranked_solo = old_get
        bot._puuid = old_puuid
    bot2, path2, folder2 = make_bot("chan")
    count_restarts(bot2)
    bot2.league_enabled = True
    bot2.deadlock_enabled = False
    apply_ok(bot2, "timers", [dict(name="Socials", on=True, messages=["{rank} now"], every=10, offline=None, lines=10)])
    calls2 = []

    def bad_get2(puuid):
        calls2.append(1)
        raise RuntimeError("boom")

    def fake_puuid2():
        return "PUUID-1"

    old_get2 = deadleaguebot.riot.get_ranked_solo
    old_puuid2 = bot2._puuid
    try:
        deadleaguebot.riot.get_ranked_solo = bad_get2
        bot2._puuid = fake_puuid2
        bot2.run_timers(True, 0.0)
        drain(bot2)
        send_lines(bot2, "viewer", 590.0, "v", 10)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            bot2.run_timers(True, 600.0)
        expect_eq(drain(bot2), [])
        expect_eq(len(calls2), 1)
        send_lines(bot2, "viewer", 690.0, "w", 10)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            bot2.run_timers(True, 700.0)
        expect_eq(drain(bot2), [])
        expect_eq(len(calls2), 1)
    finally:
        deadleaguebot.riot.get_ranked_solo = old_get2
        bot2._puuid = old_puuid2


def test_b7_live():
    bot, path, folder = make_bot("chan")
    count_restarts(bot)
    apply_ok(bot, "timers", [dict(name="Socials", on=True, messages=["hi"], every=10, offline=60, lines=10)])
    bot.run_timers(None, 0.0)
    expect_eq(drain(bot), [])
    bot.run_timers(False, 0.0)
    expect_eq(drain(bot), [])
    send_lines(bot, "viewer", 590.0, "v", 10)
    bot.run_timers(False, 600.0)
    expect_eq(drain(bot), [])
    bot.run_timers(None, 600.0)
    expect_eq(drain(bot), [])
    send_lines(bot, "viewer", 3590.0, "w", 10)
    bot.run_timers(False, 3600.0)
    expect_eq(drain(bot), ["hi"])


def test_b8_wired():
    source = inspect.getsource(deadleaguebot.main)
    expect_eq(source.count("timed_messages.start(bots, tm, stop_event)"), 1)


def run_all():
    tests = [
        test_a1_socials,
        test_a1_discordall,
        test_a1_lists,
        test_a2_report,
        test_b3_custom,
        test_b3_who,
        test_b3_cooldown,
        test_b3_replaces,
        test_b3_other_bot,
        test_b3_thread,
        test_b4_session,
        test_b4_rank,
        test_b4_lastgame,
        test_b5_socials,
        test_b5_discord,
        test_b5_dlb,
        test_b6_help,
        test_b6_help_long,
        test_b7_has_timers,
        test_b7_post,
        test_b7_turns,
        test_b7_skip,
        test_b7_live,
        test_b8_wired,
    ]
    failures = 0
    for test in tests:
        try:
            test()
        except Exception as exc:
            failures += 1
            print("FAIL: " + test.__name__ + " " + str(exc))
    if failures:
        raise SystemExit(1)
    print("V13WIRE OK")


if __name__ == "__main__":
    run_all()
