import json
import os
import queue
import shutil
import sys
import tempfile
import time

try:
    import deadleaguebot
except BaseException as e:
    print("FAIL import")
    print(repr(e))
    sys.exit(1)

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


BROADCASTER = {"broadcaster", "subscriber"}
MOD = {"moderator"}


def replies(bot):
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
    data = {
        chan: {"riot_id": "Old#NA1", "streamer": "Chan", "links": {}},
        "other": {"riot_id": "Xcc#NA1", "deadlock": {"steam_id": "1"}},
    }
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


class FakeSock:
    def __init__(self, chunks, clock=None):
        self.chunks = list(chunks)
        self.sent = []
        self.clock = clock

    def settimeout(self, t):
        pass

    def sendall(self, data):
        self.sent.append((self.clock() if self.clock is not None else 0, data))

    def recv(self, n):
        return self.chunks.pop(0) if self.chunks else b""


def t1():
    pb = getattr(deadleaguebot, "privmsg_badges", None)
    check("T1 privmsg_badges exists", pb is not None)
    if pb is not None:
        check(
            "T1 broadcaster line",
            pb("@badges=broadcaster/1,subscriber/12;id=aaaa-1111 :chan!chan@chan.tmi.twitch.tv PRIVMSG #chan :hi")
            == {"broadcaster", "subscriber"},
        )
        check("T1 no-tag line", pb(":chan!chan@chan.tmi.twitch.tv PRIVMSG #chan :hi") == set())
        check("T1 USERSTATE line", pb("@badges=broadcaster/1 :tmi.twitch.tv USERSTATE #chan") == set())
        check("T1 garbage", pb("garbage") == set())
    rsm = getattr(deadleaguebot, "run_session_multi", None)
    check("T1 run_session_multi exists", rsm is not None)
    if rsm is None:
        return
    bot, path, _ = make_bot("chan")
    line = b"@badges=broadcaster/1;id=aaaa-1111 :chan!chan@chan.tmi.twitch.tv PRIVMSG #chan :!dlb show\r\n"
    sock = FakeSock([line])
    rsm(sock, {"chan": bot})
    sent = b"".join(
        d if isinstance(d, bytes) else str(d).encode("utf-8", "replace") for _, d in sock.sent
    ).decode("utf-8", "replace")
    check("T1 session reply", "PRIVMSG #chan :" in sent and "Settings:" in sent)


def t2():
    bot, path, _ = make_bot("c2")
    before = file_bytes(path)
    bot.handle_chat("viewer", "!dlb show", now=100.0, badges=MOD)
    rs = replies(bot)
    check("T2 moderator denied", rs == [])
    bot.handle_chat("viewer", "!dlb show", now=104.0)
    rs = replies(bot)
    check("T2 no badges denied", rs == [])
    check("T2 file unchanged", file_bytes(path) == before)


def t3():
    bot, path, _ = make_bot("c3")
    url = "https://op.gg/summoner/name/Chan"
    bot.handle_chat("viewer", "!dlb link opgg " + url, now=200.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T3 link saved reply", len(rs) == 1 and rs[0].startswith("Saved: !opgg now links"))
    check("T3 file link", file_data(path)["c3"].get("links", {}).get("opgg") == url)
    check("T3 live link", bot.channel_settings.get("links", {}).get("opgg") == url)
    bot.handle_chat("viewer", "!opgg", now=206.0)
    rs = replies(bot)
    check("T3 opgg answers", rs == [url])
    bot.handle_chat("viewer", "!dlb link opgg off", now=210.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T3 removed reply", len(rs) == 1 and rs[0].startswith("Removed !opgg"))
    check("T3 file removed", "opgg" not in file_data(path)["c3"].get("links", {}))
    check("T3 live removed", "opgg" not in bot.channel_settings.get("links", {}))
    bot.handle_chat("viewer", "!opgg", now=216.0)
    rs = replies(bot)
    check("T3 opgg silent", rs == [])


def t4():
    bot, path, _ = make_bot("c4")
    before = file_bytes(path)
    long_url = "https://op.gg/" + "a" * 187  # 201 chars
    check("T4 long url is 201", len(long_url) == 201)
    cases = [
        ("opgg", "http://op.gg/x"),
        ("opgg", "https://op.gg.evil.com/x"),
        ("opgg", "https://evil.com/op.gg"),
        ("deeplol", "https://op.gg/x"),
        ("opgg", long_url),
        ("opgg", "https://op.gg/a b"),
    ]
    t = 300.0
    for i, (name, url) in enumerate(cases):
        bot.handle_chat("viewer", "!dlb link " + name + " " + url, now=t, badges=BROADCASTER)
        rs = replies(bot)
        check("T4 case %d refused" % (i + 1), len(rs) == 1 and rs[0].startswith("Not saved:"))
        check("T4 case %d file unchanged" % (i + 1), file_bytes(path) == before)
        t += 4.0
    check("T4 live links empty", bot.channel_settings.get("links", {}) == {})


def t5():
    bot, path, _ = make_bot("c5")
    restarts = []
    bot.request_restart = lambda: restarts.append(1)
    t = 400.0

    def dlb(text):
        nonlocal t
        bot.handle_chat("viewer", text, now=t, badges=BROADCASTER)
        t += 4.0
        return replies(bot)

    rs = dlb("!dlb account add New#EUW")
    check("T5 add reply", len(rs) == 1 and rs[0].startswith("Saved.") and "Restarting" in rs[0])
    check("T5 add restart once", len(restarts) == 1)
    check("T5 file [old,new]", file_data(path)["c5"].get("riot_ids") == ["Old#NA1", "New#EUW"])
    before = file_bytes(path)
    rs = dlb("!dlb account add new#euw")
    check("T5 dup refused", len(rs) == 1 and file_bytes(path) == before and len(restarts) == 1)
    rs = dlb("!dlb account add Acc1#NA1")
    check("T5 add A1", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 2)
    rs = dlb("!dlb account add Acc2#NA1")
    check("T5 add A2", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 3)
    rs = dlb("!dlb account add Acc3#NA1")
    check("T5 add A3", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 4)
    check("T5 file 5 accounts", file_data(path)["c5"].get("riot_ids") == ["Old#NA1", "New#EUW", "Acc1#NA1", "Acc2#NA1", "Acc3#NA1"])
    before = file_bytes(path)
    rs = dlb("!dlb account add Acc4#NA1")
    check("T5 6th refused", len(rs) == 1 and rs[0].startswith("Not saved:") and file_bytes(path) == before and len(restarts) == 4)
    rs = dlb("!dlb account remove Acc3#NA1")
    check("T5 remove A3", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 5)
    rs = dlb("!dlb account remove Acc2#NA1")
    check("T5 remove A2", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 6)
    rs = dlb("!dlb account remove Acc1#NA1")
    check("T5 remove A1", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 7)
    rs = dlb("!dlb account remove New#EUW")
    check("T5 remove New", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 8)
    check("T5 file [old]", file_data(path)["c5"].get("riot_ids") == ["Old#NA1"])
    before = file_bytes(path)
    rs = dlb("!dlb account remove Old#NA1")
    check("T5 last refused", len(rs) == 1 and rs[0].startswith("Can't remove the last account."))
    check("T5 last file unchanged", file_bytes(path) == before and len(restarts) == 8)
    rs = dlb("!dlb account add Bcc1#EUW")
    check("T5 add B1", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 9)
    rs = dlb("!dlb account remove Old#NA1")
    check("T5 remove current riot_id", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 10)
    entry = file_data(path)["c5"]
    check("T5 riot_id moved", entry.get("riot_ids") == ["Bcc1#EUW"] and entry.get("riot_id") == "Bcc1#EUW")

    fresh, path2, _ = make_bot("c5r")
    calls = []
    real_exit = deadleaguebot.os._exit
    old_wait = getattr(deadleaguebot, "RESTART_AFTER_SAVE_SECONDS", 5)
    try:
        deadleaguebot.os._exit = lambda code: calls.append(code)
        deadleaguebot.RESTART_AFTER_SAVE_SECONDS = 0
        fresh.request_restart()
        fresh.request_restart()
        deadline = time.time() + 3.0
        while not calls and time.time() < deadline:
            time.sleep(0.05)
    finally:
        deadleaguebot.os._exit = real_exit
        deadleaguebot.RESTART_AFTER_SAVE_SECONDS = old_wait
    check("T5 restart_pending one exit(4)", calls == [4])


def t6():
    bot, path, _ = make_bot("c6")
    url = "https://discord.gg/chan"
    bot.handle_chat("viewer", "!dlb link discord " + url, now=500.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T6 link saved", len(rs) == 1 and rs[0].startswith("Saved: !discord now links"))
    data = file_data(path)
    check("T6 other entry intact", data.get("other") == {"riot_id": "Xcc#NA1", "deadlock": {"steam_id": "1"}})
    check("T6 streamer kept", data["c6"].get("streamer") == "Chan")
    check("T6 riot_id kept", data["c6"].get("riot_id") == "Old#NA1")
    check("T6 link in file", data["c6"].get("links", {}).get("discord") == url)
    with open(path, "w", encoding="utf-8") as f:
        f.write("not json")
    bot.handle_chat("viewer", "!dlb link opgg https://op.gg/x", now=504.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T6 damaged reply", len(rs) == 1 and rs[0].startswith("Not saved: settings file is damaged"))
    check("T6 damaged bytes", file_bytes(path) == b"not json")
    check("T6 no tmp left", not os.path.exists(path + ".tmp"))
    check("T6 live unchanged", "opgg" not in bot.channel_settings.get("links", {}))


def t7():
    bot, path, _ = make_bot("c7")
    restarts = []
    bot.request_restart = lambda: restarts.append(1)
    before = file_bytes(path)
    bot.handle_chat("viewer", "!dlb account add ab#NA1", now=600.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T7 short name rejected", len(rs) == 1 and "Riot ID must look like Name#TAG" in rs[0] and file_bytes(path) == before)
    bot.handle_chat("viewer", "!dlb account add Name#TAG", now=604.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T7 valid added", len(rs) == 1 and rs[0].startswith("Saved.") and len(restarts) == 1)
    check("T7 file has valid", file_data(path)["c7"].get("riot_ids") == ["Old#NA1", "Name#TAG"])
    bot.handle_chat("viewer", "!dlb account add Na me#NA1", now=608.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T7 space rejected", len(rs) == 1 and rs[0].startswith("Not saved:") and len(restarts) == 1)
    bot.handle_chat("viewer", "!dlb account add Name#TOOLONG", now=612.0, badges=BROADCASTER)
    rs = replies(bot)
    check(
        "T7 long tag rejected",
        len(rs) == 1
        and rs[0].startswith("Not saved:")
        and "Riot ID must look like Name#TAG" in rs[0]
        and len(restarts) == 1
        and file_data(path)["c7"].get("riot_ids") == ["Old#NA1", "Name#TAG"],
    )


def t8():
    bot, path, _ = make_bot("c8")
    bot._command_worker = lambda name, msg_id=None: bot.say("R:" + name)
    bot.handle_chat("viewer", "!dlb show", now=700.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T8 dlb show ok", len(rs) == 1 and rs[0].startswith("Settings:"))
    bot.handle_chat("viewer", "!dlb show", now=701.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T8 dlb blocked at 1s", rs == [])
    bot.handle_chat("viewer", "!dlb show", now=704.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T8 dlb ok after 4s", len(rs) == 1 and rs[0].startswith("Settings:"))
    bot2, _, _ = make_bot("c8b")
    bot2.handle_chat("viewer", "!dlb show", now=701.0, badges=BROADCASTER)
    rs = replies(bot2)
    check("T8 per-channel cooldown", len(rs) == 1 and rs[0].startswith("Settings:"))
    bot.handle_chat("viewer", "!help", now=708.0)
    rs = replies(bot)
    check("T8 help has no dlb", len(rs) == 1 and "dlb" not in rs[0])
    bot.handle_chat("viewer", "!session", now=712.0)
    rs = replies(bot)
    check("T8 session runs", rs == ["R:session"])
    bot.handle_chat("viewer", "!dlb show", now=714.0, badges=BROADCASTER)
    rs = replies(bot)
    check("T8 dlb independent table", len(rs) == 1 and rs[0].startswith("Settings:"))
    bot.handle_chat("viewer", "!session", now=715.0)
    rs = replies(bot)
    check("T8 session still cooling", rs == [])


PARTS = [("T1", t1), ("T2", t2), ("T3", t3), ("T4", t4), ("T5", t5), ("T6", t6), ("T7", t7), ("T8", t8)]


def main():
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: %d" % len(fails))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
