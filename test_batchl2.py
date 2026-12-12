# test_batchl2.py - spec-BL2.txt checks T9-T15 (batch L: full !rank + crash guard)
import glob
import json
import os
import queue
import sys
import tempfile


def _import(name):
    try:
        return __import__(name)
    except BaseException:
        return None


deadleaguebot = _import("deadleaguebot")
riot = _import("riot")
lp_tracker = _import("lp_tracker")

fails = []
TOTAL = [0]
PASSED = [0]


def check(name, ok):
    TOTAL[0] += 1
    if ok:
        PASSED[0] += 1
        print("PASS " + name)
    else:
        print("FAIL " + name)
        fails.append(name)


def run_part(fn, label):
    try:
        fn()
    except BaseException as e:
        check(label + " crashed: " + repr(e), False)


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
    data = dict(
        **dict(),
    )
    data[chan] = dict(riot_id="Body#NA1", streamer="Chan", links=dict())
    data["other"] = dict(riot_id="Xcc#NA1", deadlock=dict(steam_id="1"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    bot = deadleaguebot.Bot(
        "deadleaguebot",
        chan,
        dry_run=False,
        channel_settings=deadleaguebot.load_channel_settings(path, chan),
        riot_id="Body#NA1",
        channels_path=path,
        lp_path=os.path.join(d, "lp_state.json"),
        rank_wait=1,
    )
    return bot, path, d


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


def clear_apex_cache():
    try:
        getattr(riot, "_APEX_CACHE", dict()).clear()
    except BaseException:
        pass


MASTER_ENTRY = [
    dict(
        queueType="RANKED_SOLO_5x5",
        tier="MASTER",
        rank="I",
        leaguePoints=428,
        wins=1480,
        losses=1487,
    )
]


def t9():
    nt = getattr(riot, "next_target", None)
    check("T9 next_target exists", nt is not None)
    if nt is None:
        return
    cut = dict(GRANDMASTER=1402, CHALLENGER=1500)
    check(
        "T9 Gold IV 30 -> Gold III 70",
        nt(dict(tier="GOLD", division="IV", lp=30), cut) == ("Gold III", 70),
    )
    check(
        "T9 Gold I 90 -> Platinum IV 10",
        nt(dict(tier="GOLD", division="I", lp=90), cut) == ("Platinum IV", 10),
    )
    check(
        "T9 Diamond I 99 -> Master 1",
        nt(dict(tier="DIAMOND", division="I", lp=99), cut) == ("Master", 1),
    )
    check(
        "T9 Master 428 -> Grandmaster (1402LP) 975",
        nt(dict(tier="MASTER", division="I", lp=428), cut)
        == ("Grandmaster (1402LP)", 975),
    )
    check(
        "T9 Challenger -> None",
        nt(dict(tier="CHALLENGER", lp=100), cut) is None,
    )
    check(
        "T9 Master no cutoff -> None",
        nt(dict(tier="MASTER", division="I", lp=428), dict()) is None,
    )


def t10():
    ffr = getattr(riot, "format_full_rank", None)
    check("T10 format_full_rank exists", ffr is not None)
    if ffr is None:
        return
    rank = dict(tier="MASTER", division="I", lp=428, wins=1480, losses=1487)
    check(
        "T10 spec example",
        ffr(rank, ("Grandmaster (1402LP)", 975), 29, 5415)
        == "Master 428LP (Rank#5415) | 34 wins to Grandmaster (1402LP) (+29/game) | 1480W/1487L (50% WR)",
    )
    g = dict(tier="GOLD", division="II", lp=56, wins=10, losses=10)
    check(
        "T10 non-apex without gain",
        ffr(g, ("Gold I", 44), None, None) == "Gold II 56LP | 44 LP to Gold I | 10W/10L (50% WR)",
    )
    z = dict(tier="GOLD", division="II", lp=56, wins=0, losses=0)
    check(
        "T10 zero games -> no record piece",
        ffr(z, ("Gold I", 44), None, None) == "Gold II 56LP | 44 LP to Gold I",
    )
    check("T10 None rank", ffr(None, None, None, None) == "No ranked solo rank found.")


def t11():
    clear_apex_cache()
    gl = getattr(riot, "get_apex_ladder", None)
    check("T11 get_apex_ladder exists", gl is not None)
    check("T11 APEX_CACHE_SECONDS is 900", getattr(riot, "APEX_CACHE_SECONDS", None) == 900)
    check("T11 _APEX_CACHE is a dict", isinstance(getattr(riot, "_APEX_CACHE", None), dict))
    if gl is None:
        return
    calls = []

    def fake(url, *a, **kw):
        calls.append(url)
        if "challengerleagues" in url:
            return dict(entries=[dict(puuid="PC1", leaguePoints=1600), dict(puuid="PC2", leaguePoints=1550)])
        if "grandmasterleagues" in url:
            return dict(entries=[dict(puuid="PG1", leaguePoints=1450), dict(puuid="P1", leaguePoints=1402)])
        if "masterleagues" in url:
            return dict(entries=[dict(puuid="PM1", leaguePoints=1300), dict(puuid="PM2", leaguePoints=900)])
        raise AssertionError("unexpected url: " + str(url))

    orig = getattr(riot, "_get_json", None)
    try:
        riot._get_json = fake
        ladder = gl()
        check("T11 GM cutoff is 1402", ladder.get("GRANDMASTER") == 1402)
        check("T11 CH cutoff is 1550", ladder.get("CHALLENGER") == 1550)
        entries = ladder.get("entries") or []
        lps = [e[0] for e in entries]
        check("T11 six entries sorted desc", len(entries) == 6 and lps == sorted(lps, reverse=True))
        puids = [e[1] for e in entries]
        pos = (puids.index("P1") + 1) if "P1" in puids else -1
        check("T11 P1 is Rank#4", pos == 4)
        check("T11 first call fetched 3 lists", len(calls) == 3)
        gl()
        check("T11 cached call made no new fetch", len(calls) == 3)
    finally:
        riot._get_json = orig

    bot, _path, _d = make_bot("chan")
    bot._puuid = lambda: "PUUID-ME"

    def flaky(url, *a, **kw):
        if "challengerleagues" in url or "grandmasterleagues" in url or "masterleagues" in url:
            raise getattr(riot, "RiotError", RuntimeError)("boom")
        if "entries/by-puuid" in url:
            return MASTER_ENTRY
        raise AssertionError("unexpected url: " + str(url))

    clear_apex_cache()
    try:
        riot._get_json = flaky
        bot.handle_chat("viewer", "!rank")
        out = " ".join(replies(bot))
        check("T11 !rank answers despite RiotError, no Rank#", len(out) > 0 and "Rank#" not in out)
    finally:
        riot._get_json = orig


def t12():
    rg = getattr(lp_tracker, "record_gain", None)
    ag = getattr(lp_tracker, "average_gain", None)
    check("T12 record_gain/average_gain exist", rg is not None and ag is not None)
    if rg is not None and ag is not None:
        d = tempfile.mkdtemp()
        p = os.path.join(d, "lp_state.json")
        for g in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 14]:
            rg(p, g)
        gf = p[: -len(".json")] + ".gains.json"
        try:
            vals = file_data(gf)
        except BaseException:
            vals = None
        check(
            "T12 12 gains -> file keeps last 10",
            isinstance(vals, list) and len(vals) == 10 and vals[0] == 3 and vals[-1] == 14,
        )
        check("T12 average rounds (7.7 -> 8)", ag(p) == 8)
        with open(gf, "w", encoding="utf-8") as f:
            f.write(chr(123) + "not json")
        check("T12 damaged file -> None", ag(p) is None)
        check("T12 missing file -> None", ag(os.path.join(d, "other.json")) is None)

    bot, _p, d = make_bot("chan")
    rgm = getattr(bot, "_record_gain", None)
    check("T12 bot._record_gain exists", rgm is not None)
    if rgm is not None:

        def gvals():
            fs = glob.glob(os.path.join(d, "*.gains.json"))
            if not fs:
                return None
            try:
                return file_data(fs[0])
            except BaseException:
                return None

        low = dict(tier="GOLD", division="II", lp=10)
        high = dict(tier="GOLD", division="II", lp=30)
        rgm(low, high, True)
        check("T12 win gain 20 recorded", gvals() == [20])
        rgm(dict(tier="GOLD", division="II", lp=20), dict(tier="GOLD", division="II", lp=90), True)
        check("T12 win gain 70 not recorded", gvals() == [20])
        rgm(low, high, False)
        check("T12 loss not recorded", gvals() == [20])
        rgm(None, high, True)
        check("T12 old rank None not recorded", gvals() == [20])


def t13():
    sr = getattr(lp_tracker, "same_rank", None)
    check("T13 same_rank exists", sr is not None)
    if sr is not None:
        a = dict(tier="GOLD", division="II", lp=50)
        b = dict(tier="GOLD", division="II", lp=50, wins=5, losses=4)
        c = dict(tier="GOLD", division="II", lp=50, wins=6, losses=4)
        check("T13 one side lacks W/L -> True", sr(a, b) is True)
        check("T13 W/L differ -> False", sr(b, c) is False)
        check("T13 all equal -> True", sr(b, b) is True)

    sl = getattr(lp_tracker, "save_last_rank", None)
    ll = getattr(lp_tracker, "load_last_rank", None)
    check("T13 save/load_last_rank exist", sl is not None and ll is not None)
    if sl is not None and ll is not None:
        d = tempfile.mkdtemp()
        p = os.path.join(d, "lp_state.json")
        new = dict(tier="GOLD", division="II", lp=50, wins=5, losses=4)
        sl(p, new)
        check("T13 save/load roundtrip", ll(p) == new)
        old = dict(tier="GOLD", division="II", lp=50)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(old, f)
        check("T13 old file without W/L loads", ll(p) == old)
        if sr is not None:
            check("T13 loaded old file same_rank vs new", sr(ll(p), new) is True)

    bot, _p, _d = make_bot("chan")
    rrag = getattr(bot, "_read_rank_after_game", None)
    check("T13 _read_rank_after_game exists", rrag is not None)
    if rrag is not None:
        bot._puuid = lambda: "PUUID-ME"
        seq = [
            dict(tier="GOLD", division="II", lp=50, wins=5, losses=4),
            dict(tier="GOLD", division="II", lp=55, wins=6, losses=4),
        ]
        state = dict(i=0)

        def fake_gs(puuid):
            i = min(state["i"], len(seq) - 1)
            state["i"] += 1
            return seq[i]

        orig_gs = getattr(riot, "get_ranked_solo", None)
        try:
            riot.get_ranked_solo = fake_gs
            old = dict(tier="GOLD", division="II", lp=50)
            new_rank = bot._read_rank_after_game(old, step=0.01)
            check(
                "T13 wait stops on LP change (not on W/L only)",
                state["i"] >= 2 and new_rank is not None and new_rank.get("lp") == 55,
            )
        finally:
            riot.get_ranked_solo = orig_gs


def t14():
    check("T14 riot module importable", riot is not None)
    if riot is None or deadleaguebot is None:
        return
    clear_apex_cache()
    bot, path, _d = make_bot("chan")
    bot._puuid = lambda: "PUUID-ME"

    def fake(url, *a, **kw):
        if "challengerleagues" in url:
            return dict(entries=[dict(puuid="C1", leaguePoints=1600), dict(puuid="C2", leaguePoints=1500)])
        if "grandmasterleagues" in url:
            return dict(entries=[dict(puuid="G1", leaguePoints=1480), dict(puuid="PUUID-ME", leaguePoints=1420)])
        if "masterleagues" in url:
            return dict(entries=[dict(puuid="M1", leaguePoints=1200), dict(puuid="M2", leaguePoints=999)])
        if "entries/by-puuid" in url:
            return MASTER_ENTRY
        raise AssertionError("unexpected url: " + str(url))

    orig = getattr(riot, "_get_json", None)
    try:
        riot._get_json = fake
        bot.handle_chat("chan", "!dlb link opgg https://op.gg/x", badges=set(["broadcaster"]))
        replies(bot)
        data = file_data(path)
        chan = data.get("chan") or dict()
        links = chan.get("links") or dict()
        check("T14 link saved to channels.json", links.get("opgg") == "https://op.gg/x")
        bot.handle_chat("viewer", "!opgg")
        out = " ".join(replies(bot))
        check("T14 !opgg replies with the link", "https://op.gg/x" in out)
        bot.handle_chat("viewer", "!rank")
        out = " ".join(replies(bot))
        check("T14 !rank has Rank#", "Rank#" in out)
        check(
            "T14 !rank has target piece",
            ("wins to Grandmaster" in out) or ("LP to Grandmaster" in out),
        )
        check("T14 !rank has WR piece", "% WR" in out)
    finally:
        riot._get_json = orig


def t15():
    rsm = getattr(deadleaguebot, "run_session_multi", None)
    check("T15 run_session_multi exists", rsm is not None)
    if rsm is None or deadleaguebot is None:
        return
    d = tempfile.mkdtemp()
    path = os.path.join(d, "channels.json")
    bad = dict(chan=dict(links="op.gg/x"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(bad, f)
    bot = deadleaguebot.Bot(
        "deadleaguebot",
        "chan",
        dry_run=False,
        channel_settings=deadleaguebot.load_channel_settings(path, "chan"),
        riot_id="Body#NA1",
        channels_path=path,
        lp_path=os.path.join(d, "lp_state.json"),
        rank_wait=1,
    )
    chunks = [
        b":viewer!viewer@viewer.tmi.twitch.tv PRIVMSG #chan :!opgg\r\n",
        b"@badges=broadcaster/1;id=m3 :chan!chan@chan.tmi.twitch.tv PRIVMSG #chan :!dlb link opgg https://op.gg/x\r\n",
        b"PING :tmi.twitch.tv\r\n",
    ]
    sock = FakeSock(chunks)
    err = None
    try:
        rsm(sock, dict(chan=bot))
    except BaseException as e:
        err = e
    check("T15 session did not raise", err is None)
    sent = b"".join(data for _ts, data in sock.sent)
    check("T15 PONG answered", b"PONG" in sent)
    try:
        after = file_data(path)
    except BaseException:
        after = None
    chan = after.get("chan") if isinstance(after, dict) else None
    links = chan.get("links") if isinstance(chan, dict) else None
    check("T15 links repaired in channels.json", links == dict(opgg="https://op.gg/x"))


PARTS = [
    ("T9", t9),
    ("T10", t10),
    ("T11", t11),
    ("T12", t12),
    ("T13", t13),
    ("T14", t14),
    ("T15", t15),
]

for label, fn in PARTS:
    run_part(fn, label)

print("RESULT: %d/%d" % (PASSED[0], TOTAL[0]))
sys.exit(0 if not fails else 1)
