import contextlib
import inspect
import io
import json
import os
import queue
import sys
import tempfile
import threading

import deadleaguebot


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


def make_bot(chan):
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


def file_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def file_data(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def count_restarts(bot):
    calls = []

    def fake_restart():
        calls.append(1)

    bot.request_restart = fake_restart
    return calls


def snapshot_settings(bot):
    return json.loads(json.dumps(bot.channel_settings))


def test_r1_lock():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    done = []

    def worker():
        bot.handle_chat(
            "chan",
            "!dlb link discord https://discord.gg/abc",
            now=200.0,
            badges=set(["broadcaster"]),
        )
        done.append(1)

    with deadleaguebot.SETTINGS_LOCK:
        t = threading.Thread(target=worker)
        t.start()
        t.join(0.5)
        expect_true(t.is_alive(), "thread finished while lock held", "thread still alive")
    t.join(5)
    expect_true(not t.is_alive(), "thread still alive after release", "thread finished")
    expect_eq(done, [1])
    data = file_data(path)
    expect_eq(data["chan"]["links"]["discord"], "https://discord.gg/abc")
    expect_eq(len(calls), 0)


def test_r2_report():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    bot.channel_settings = dict(
        riot_id="Main#NA1",
        streamer="Chan",
        links=dict(
            opgg="https://op.gg/x",
            deeplol="https://deeplol.gg/x",
            discord="https://discord.gg/x",
        ),
        riot_ids=["Main#NA1", "Alt#NA1"],
        deadlock=dict(steam_id="12345"),
        switches=dict(greetings=False),
    )
    bot.riot_ids = ["Main#NA1", "Alt#NA1"]
    bot.riot_id = "Main#NA1"
    got = bot.web_report()
    want = dict(
        accounts=["Main#NA1", "Alt#NA1"],
        links=dict(
            opgg="https://op.gg/x",
            deeplol="https://deeplol.gg/x",
            discord="https://discord.gg/x",
        ),
        steam="12345",
        switches=dict(
            lolrecaps=True,
            lolrank=True,
            lolkda=True,
            lolstats=True,
            dlrecaps=True,
            dlstats=True,
            session=True,
            greetings=False,
            help=True,
        ),
        socials=[dict(name="Discord", url="https://discord.gg/x")],
        discordall=False,
        timers=[],
        commands=[],
        ads=dict(start=dict(on=True, text="Ads are running for {length}, back soon!"), end=dict(on=True, text="Ads are over, welcome back!")),
    )
    expect_eq(got, want)
    expect_eq(sorted(list(got.keys())), sorted(list(want.keys())))
    expect_eq(len(calls), 0)


def test_r3_link_live():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    result = bot.apply_web_edit("link.opgg", "https://op.gg/x")
    expect_eq(result, (True, None))
    expect_eq(drain(bot), [])
    data = file_data(path)
    expect_eq(data["chan"]["links"]["opgg"], "https://op.gg/x")
    expect_eq(
        data["other"],
        dict(riot_id="Xcc#NA1", deadlock=dict(steam_id="1")),
    )
    expect_eq(len(calls), 0)
    bot.handle_chat("viewer", "!opgg", now=100.0)
    out = drain(bot)
    expect_true(
        any("https://op.gg/x" in text for text in out),
        out,
        "reply containing https://op.gg/x",
    )


def test_r3_switch_live():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    bot.handle_chat("hello1", "!hello", now=100.0)
    first = drain(bot)
    expect_true(len(first) > 0, first, "hello reply")
    result = bot.apply_web_edit("switch.greetings", False)
    expect_eq(result, (True, None))
    bot.handle_chat("hello2", "!hello", now=101.0)
    expect_eq(drain(bot), [])
    result = bot.apply_web_edit("switch.greetings", True)
    expect_eq(result, (True, None))
    bot.handle_chat("hello3", "!hello", now=102.0)
    second = drain(bot)
    expect_true(len(second) > 0, second, "hello reply again")
    data = file_data(path)
    expect_true("switches" not in data["chan"], data["chan"], "no switches key")
    expect_eq(len(calls), 0)


def test_r3_accounts():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    result = bot.apply_web_edit("accounts", ["New#NA1", "Second#NA1"])
    expect_eq(result, (True, None))
    expect_eq(len(calls), 1)
    expect_eq(bot.riot_id, "New#NA1")
    expect_eq(bot.riot_ids, ["New#NA1", "Second#NA1"])
    data = file_data(path)
    expect_eq(data["chan"]["riot_id"], "New#NA1")
    expect_eq(data["chan"]["riot_ids"], ["New#NA1", "Second#NA1"])


def test_r3_steam():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    result = bot.apply_web_edit("steam", "76561197960278073")
    expect_eq(result, (True, None))
    expect_eq(len(calls), 1)
    data = file_data(path)
    expect_eq(data["chan"]["deadlock"], dict(steam_id="12345"))
    bot2, path2, d2 = make_bot("chan")
    calls2 = count_restarts(bot2)
    bot2.channel_settings = dict(
        riot_id="Old#NA1",
        streamer="Chan",
        links=dict(),
        deadlock=dict(steam_id="12345"),
    )
    result2 = bot2.apply_web_edit("steam", None)
    expect_eq(result2, (True, None))
    expect_eq(len(calls2), 1)
    data2 = file_data(path2)
    expect_true("deadlock" not in data2["chan"], data2["chan"], "no deadlock key")


def test_r3_same_again():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    first = bot.apply_web_edit("accounts", ["New#NA1", "Second#NA1"])
    expect_eq(first, (True, None))
    expect_eq(len(calls), 1)
    before_bytes = file_bytes(path)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        second = bot.apply_web_edit("accounts", ["New#NA1", "Second#NA1"])
    expect_eq(second, (True, None))
    expect_eq(len(calls), 1)
    expect_eq(file_bytes(path), before_bytes)
    expect_eq(buf.getvalue(), "")


def test_r3_then_dlb():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    expect_eq(bot.apply_web_edit("link.opgg", "https://op.gg/x"), (True, None))
    expect_eq(bot.apply_web_edit("switch.greetings", False), (True, None))
    bot.handle_chat(
        "chan",
        "!dlb link discord https://discord.gg/abc",
        now=200.0,
        badges=set(["broadcaster"]),
    )
    drain(bot)
    data = file_data(path)
    expect_eq(data["chan"]["links"]["opgg"], "https://op.gg/x")
    expect_eq(data["chan"]["links"]["discord"], "https://discord.gg/abc")
    expect_eq(data["chan"]["switches"]["greetings"], False)


def test_r3_other_order():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    bot.handle_chat(
        "chan",
        "!dlb link discord https://discord.gg/abc",
        now=200.0,
        badges=set(["broadcaster"]),
    )
    drain(bot)
    expect_eq(bot.apply_web_edit("switch.greetings", False), (True, None))
    data = file_data(path)
    expect_eq(data["chan"]["links"]["discord"], "https://discord.gg/abc")
    expect_eq(data["chan"]["switches"]["greetings"], False)


def test_r3_refused():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    before_bytes = file_bytes(path)
    before_settings = snapshot_settings(bot)
    result = bot.apply_web_edit("link.opgg", "https://example.com/x")
    expect_eq(result, (False, "bad_link"))
    expect_eq(file_bytes(path), before_bytes)
    expect_eq(bot.channel_settings, before_settings)
    expect_eq(len(calls), 0)


def test_r3_damaged_file():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    bot.riot_ids = ["Old#NA1"]
    before_settings = snapshot_settings(bot)
    with open(path, "w", encoding="utf-8") as f:
        f.write("not json")
    result = bot.apply_web_edit("link.opgg", "https://op.gg/x")
    expect_eq(result, (False, "not_saved"))
    expect_eq(file_bytes(path), b"not json")
    expect_eq(bot.channel_settings, before_settings)
    expect_eq(bot.riot_ids, ["Old#NA1"])
    expect_eq(bot.riot_id, "Old#NA1")
    expect_eq(len(calls), 0)


def test_r3_no_path():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    bot.channels_path = None
    result = bot.apply_web_edit("link.opgg", "https://op.gg/x")
    expect_eq(result, (False, "not_saved"))
    expect_eq(len(calls), 0)


def test_r3_print():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = bot.apply_web_edit("link.opgg", "https://op.gg/x")
    expect_eq(result, (True, None))
    printed = buf.getvalue()
    want = "Settings changed on the page: link.opgg [#chan]" + chr(10)
    expect_eq(printed, want)
    expect_true("https://op.gg/x" not in printed, printed, "value not printed")
    expect_eq(len(calls), 0)


def test_r4_wired():
    source = inspect.getsource(deadleaguebot.main)
    if "web_settings.start(" not in source:
        fail("no web_settings.start(", "web_settings.start(")
    if "SETTINGS_URL" not in source:
        fail("no SETTINGS_URL", "SETTINGS_URL")
    if "SETTINGS_SYNC_KEY" not in source:
        fail("no SETTINGS_SYNC_KEY", "SETTINGS_SYNC_KEY")
    if "stop_event" not in source:
        fail("no stop_event", "stop_event")


def main():
    tests = [
        test_r1_lock,
        test_r2_report,
        test_r3_link_live,
        test_r3_switch_live,
        test_r3_accounts,
        test_r3_steam,
        test_r3_same_again,
        test_r3_then_dlb,
        test_r3_other_order,
        test_r3_refused,
        test_r3_damaged_file,
        test_r3_no_path,
        test_r3_print,
        test_r4_wired,
    ]
    failed = []
    for fn in tests:
        try:
            fn()
        except BaseException as e:
            print("FAIL: " + fn.__name__ + " " + str(e))
            failed.append(fn.__name__)
    if not failed:
        print("WEBWIRE OK")
    else:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
