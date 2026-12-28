import contextlib
import inspect
import io
import json
import os
import queue
import subprocess
import sys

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


def test_a1_ads():
    good = dict(start=dict(on=True, text="Ads for you"), end=dict(on=True, text="Back again"))
    entry = dict(riot_id="Old#NA1", streamer="Chan", links=dict())
    original = dict(riot_id="Old#NA1", streamer="Chan", links=dict())
    result = do_plan(entry, "ads", good)
    expect_eq(result[0], True)
    expect_eq(result[1], None)
    expect_eq(result[3], False)
    expect_true(result[2] is not entry, result[2], "a new entry")
    expect_eq(result[2]["ads"], good)
    expect_eq(result[2]["riot_id"], "Old#NA1")
    expect_eq(result[2]["streamer"], "Chan")
    expect_eq(result[2]["links"], dict())
    expect_eq(entry, original)
    default = dict(start=dict(on=True, text="Ads are running for {length}, back soon!"), end=dict(on=True, text="Ads are over, welcome back!"))
    entry2 = dict(riot_id="Old#NA1", streamer="Chan", links=dict())
    result2 = do_plan(entry2, "ads", default)
    expect_eq(result2[0], True)
    expect_eq(result2[3], False)
    expect_eq(result2[2]["ads"], default)
    bad = dict(start=dict(on=True, text="Ads for you"))
    entry3 = dict(riot_id="Old#NA1", streamer="Chan", links=dict())
    result3 = do_plan(entry3, "ads", bad)
    expect_eq(result3[0], False)
    expect_eq(result3[1], "bad_ads")
    expect_eq(entry3, dict(riot_id="Old#NA1", streamer="Chan", links=dict()))
    spaced = dict(start=dict(on=True, text="Ads  for   you"), end=dict(on=True, text="Back again"))
    cleaned = do_plan(entry3, "ads", spaced)
    expect_eq(cleaned[2]["ads"], good)


def test_a2_report():
    default = dict(start=dict(on=True, text="Ads are running for {length}, back soon!"), end=dict(on=True, text="Ads are over, welcome back!"))
    entry = dict(riot_id="Old#NA1", streamer="Chan", links=dict())
    expect_eq(web_settings.report(entry, ["Old#NA1"], "Old#NA1")["ads"], default)
    good = dict(start=dict(on=True, text="Ads for you"), end=dict(on=True, text="Back again"))
    entry2 = dict(riot_id="Old#NA1", streamer="Chan", links=dict(), ads=good)
    expect_eq(web_settings.report(entry2, ["Old#NA1"], "Old#NA1")["ads"], good)
    damaged = dict(start=dict(on=True, text="Ads for you"))
    entry3 = dict(riot_id="Old#NA1", streamer="Chan", links=dict(), ads=damaged)
    expect_eq(web_settings.report(entry3, ["Old#NA1"], "Old#NA1")["ads"], default)


def test_b1_start():
    bot, path, d = make_bot("chan")
    count_restarts(bot)
    drain_items(bot)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bot.post_ad("start", 90)
    printed = buf.getvalue()
    expect_eq(drain_items(bot), [("Ads are running for 90 seconds, back soon!", None)])
    expect_true("Ad break message posted: start [#chan]" in printed, printed, "Ad break message posted: start [#chan]")


def test_b1_end():
    bot, path, d = make_bot("chan")
    count_restarts(bot)
    drain_items(bot)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bot.post_ad("end", 90)
    expect_eq(drain_items(bot), [("Ads are over, welcome back!", None)])


def test_b1_off():
    bot, path, d = make_bot("chan")
    count_restarts(bot)
    bot.channel_settings["ads"] = dict(start=dict(on=False, text="Ads for you"), end=dict(on=True, text="Back again"))
    drain_items(bot)
    bot.post_ad("start", 90)
    expect_eq(drain_items(bot), [])
    bot.post_ad("end", 90)
    expect_eq(drain_items(bot), [("Back again", None)])
    bot2, path2, d2 = make_bot("chan")
    count_restarts(bot2)
    bot2.channel_settings["ads"] = dict(start=dict(on=True, text="Ads for you"), end=dict(on=False, text="Back again"))
    drain_items(bot2)
    bot2.post_ad("end", 90)
    expect_eq(drain_items(bot2), [])
    bot2.post_ad("start", 90)
    expect_eq(drain_items(bot2), [("Ads for you", None)])


def test_b1_edit():
    bot, path, d = make_bot("chan")
    calls = count_restarts(bot)
    good = dict(start=dict(on=True, text="Ads for you"), end=dict(on=True, text="Back again"))
    result = bot.apply_web_edit("ads", good)
    expect_eq(result[0], True)
    expect_eq(calls, [])
    expect_eq(bot.channel_settings["ads"], good)
    expect_eq(file_data(path)["chan"]["ads"], good)
    drain_items(bot)
    bot.post_ad("start", 90)
    expect_eq(drain_items(bot), [("Ads for you", None)])
    bot.post_ad("end", 90)
    expect_eq(drain_items(bot), [("Back again", None)])


def test_b1_info():
    bot, path, d = make_bot("chan")
    count_restarts(bot)
    bot.channel_settings["ads"] = dict(start=dict(on=True, text="Ads for {length}. {socials}"), end=dict(on=True, text="Back again"))
    social = dict(name="TikTok", url="https://www.tiktok.com/@chan")
    bot.channel_settings["links"] = [social]
    bot.channel_settings["socials"] = [social]
    drain_items(bot)
    bot.post_ad("start", 90)
    expect_eq(drain_items(bot), [("Ads for 90 seconds. TikTok: https://www.tiktok.com/@chan", None)])
    bot2, path2, d2 = make_bot("chan")
    count_restarts(bot2)
    bot2.league_enabled = True

    def fake_puuid():
        return "p"

    bot2._puuid = fake_puuid
    bot2.channel_settings["ads"] = dict(start=dict(on=True, text="{rank}"), end=dict(on=True, text="Back again"))

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    old = deadleaguebot.riot.get_ranked_solo
    buf = io.StringIO()
    try:
        deadleaguebot.riot.get_ranked_solo = boom
        with contextlib.redirect_stdout(buf):
            bot2.post_ad("start", 90)
    finally:
        deadleaguebot.riot.get_ranked_solo = old
    printed = buf.getvalue()
    expect_eq(drain_items(bot2), [])
    expect_true("Ad break message skipped: info missing" in printed, printed, "Ad break message skipped: info missing")


def test_b1_kind():
    bot, path, d = make_bot("chan")
    count_restarts(bot)
    drain_items(bot)
    bot.post_ad("middle", 90)
    expect_eq(drain_items(bot), [])


def test_b2_wired():
    source = inspect.getsource(deadleaguebot.main)
    expect_eq(source.count("ad_breaks.start("), 1)
    ad_index = source.index("ad_breaks.start(")
    web_index = source.index("web_settings.start(")
    expect_true(ad_index > web_index, ad_index, web_index)
    expect_true("ad_breaks.start(bots, settings_url, settings_key, stop_event)" in source, "other arguments", "the same url and key")


def test_import():
    folder = os.path.dirname(os.path.abspath(__file__))
    result = subprocess.run([sys.executable, "-B", "-c", "import web_settings"], cwd=folder, timeout=60)
    expect_eq(result.returncode, 0)
    result2 = subprocess.run([sys.executable, "-B", "-c", "import ad_breaks"], cwd=folder, timeout=60)
    expect_eq(result2.returncode, 0)


if __name__ == "__main__":
    tests = [test_a1_ads, test_a2_report, test_b1_start, test_b1_end, test_b1_off, test_b1_edit, test_b1_info, test_b1_kind, test_b2_wired, test_import]
    failed = 0
    for test in tests:
        try:
            test()
        except Exception as exc:
            failed = failed + 1
            print("FAIL: " + test.__name__ + " " + str(exc))
    if failed:
        raise SystemExit(1)
    print("ADWIRE OK")
