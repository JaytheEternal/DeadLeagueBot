def mod():
    import custom_chat
    return custom_chat


def check(got, want):
    if got != want:
        raise AssertionError(repr(got)[:200] + " vs " + repr(want)[:200])


def timer(**changes):
    base = dict(name="Socials", on=True, messages=["hi"], every=10, offline=None, lines=10)
    base.update(changes)
    return base


def command(**changes):
    base = dict(name="hug", reply="hi", cooldown=10, who="everyone")
    base.update(changes)
    return base


def test_c1_clean():
    m = mod()
    check(m.clean_text("a" + chr(10) + "b", 10), "a b")
    check(m.clean_text("a" + chr(9) + "b", 10), "a b")
    check(m.clean_text("a" + chr(0) + "b", 10), "a b")
    check(m.clean_text("a" + chr(127) + "b", 10), "a b")
    check(m.clean_text("a" + chr(10) + chr(10) + "b", 10), "a b")
    check(m.clean_text(5, 10), None)
    check(m.clean_text("", 10), None)
    check(m.clean_text("  ", 10), None)
    check(m.clean_text("abcdefghijk", 10), None)
    check(m.clean_text("abcdefghij", 10), "abcdefghij")


def test_c2_message():
    m = mod()
    check(m.message_ok("hi"), "hi")
    check(m.message_ok("/ban x"), None)
    check(m.message_ok(".me x"), None)
    check(m.message_ok("!rank"), None)
    check(m.message_ok(" /ban x"), None)
    s1 = "{Rank} now"
    check(m.message_ok(s1), s1)
    s2 = "{foo}"
    check(m.message_ok(s2), None)
    s3 = "{ rank } {1}"
    check(m.message_ok(s3), s3)
    check(m.message_ok("a" * 450), "a" * 450)
    check(m.message_ok("a" * 451), None)


def test_c3_links():
    m = mod()
    check(m.link_ok("https://x.com/a") is True, True)
    check(m.link_ok("https://x.com/" + "a" * 186) is True, True)
    bad = []
    bad.append("http://x.com")
    bad.append("https://localhost")
    bad.append("https://a:b@x.com")
    bad.append("https://x.com/a b")
    bad.append("https://x.com/" + chr(123) + "rank" + chr(125))
    bad.append(5)
    bad.append(None)
    bad.append("https://x.com/" + "a" * 187)
    bad.append("https://[x")
    bad.append("https://x.com/a" + chr(160) + "b")
    for u in bad:
        check(m.link_ok(u) is False, True)
    check(m.is_discord("https://discord.gg/a") is True, True)
    check(m.is_discord("https://discord.com/a") is True, True)
    check(m.is_discord("https://www.discord.com/a") is True, True)
    check(m.is_discord("https://notdiscord.gg/a") is False, True)


def test_c4_socials():
    m = mod()
    good = []
    good.append(dict(name="TikTok", url="https://tiktok.com/@a", extra=1))
    good.append(dict(name="X", url="https://x.com/a"))
    want = []
    want.append(dict(name="TikTok", url="https://tiktok.com/@a"))
    want.append(dict(name="X", url="https://x.com/a"))
    check(m.check_socials(good), want)
    check(m.check_socials([]), [])
    check(m.check_socials("hi"), None)
    many = []
    for i in range(9):
        many.append(dict(name="N" + str(i), url="https://x.com/a"))
    check(m.check_socials(many), None)
    check(m.check_socials(["hi"]), None)
    check(m.check_socials([dict(name="A")]), None)
    check(m.check_socials([dict(name="a" * 21, url="https://x.com/a")]), None)
    check(m.check_socials([dict(name="/a", url="https://x.com/a")]), None)
    n1 = "{rank}"
    check(m.check_socials([dict(name=n1, url="https://x.com/a")]), None)
    check(m.check_socials([dict(name="a" + chr(123), url="https://x.com/a")]), None)
    check(m.check_socials([dict(name="a" + chr(125), url="https://x.com/a")]), None)
    dup = []
    dup.append(dict(name="TikTok", url="https://a.com/1"))
    dup.append(dict(name="tiktok", url="https://b.com/2"))
    check(m.check_socials(dup), None)
    two_d = []
    two_d.append(dict(name="Discord", url="https://discord.gg/a"))
    two_d.append(dict(name="Discord2", url="https://discord.com/b"))
    check(m.check_socials(two_d), None)
    ok_items = []
    ok_want = []
    for letter in ["A", "B", "C", "D"]:
        link = "https://x.com/" + "a" * 80
        ok_items.append(dict(name=letter, url=link))
        ok_want.append(dict(name=letter, url=link))
    check(m.check_socials(ok_items), ok_want)
    for i in range(3):
        ok_items[i]["url"] = ok_items[i]["url"] + "a"
        ok_want[i]["url"] = ok_want[i]["url"] + "a"
    check(len(m.socials_line(ok_items)), 400)
    check(m.check_socials(ok_items), ok_want)
    long_items = []
    for letter in ["A", "B", "C", "D"]:
        link = "https://x.com/" + "a" * 81
        long_items.append(dict(name=letter, url=link))
    check(m.check_socials(long_items), None)


def test_c5_line():
    m = mod()
    items = []
    items.append(dict(name="TikTok", url="https://tiktok.com/@a"))
    items.append(dict(name="X", url="https://x.com/a"))
    want = "TikTok: https://tiktok.com/@a " + chr(183) + " X: https://x.com/a"
    check(m.socials_line(items), want)
    check(m.socials_line([]), "")


def test_c6_of():
    m = mod()
    entry = dict(socials=[dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/old")], links=dict(discord="https://discord.gg/new"))
    want = []
    want.append(dict(name="TikTok", url="https://tiktok.com/@a"))
    want.append(dict(name="Discord", url="https://discord.gg/new"))
    check(m.socials_of(entry), want)
    entry2 = dict(socials=[dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/old")])
    check(m.socials_of(entry2), [dict(name="TikTok", url="https://tiktok.com/@a")])
    entry3 = dict(socials=[dict(name="TikTok", url="https://tiktok.com/@a")], links=dict(discord="https://discord.gg/new"))
    want3 = []
    want3.append(dict(name="TikTok", url="https://tiktok.com/@a"))
    want3.append(dict(name="Discord", url="https://discord.gg/new"))
    check(m.socials_of(entry3), want3)
    entry4 = dict(links=dict(discord="https://discord.gg/new"))
    check(m.socials_of(entry4), [dict(name="Discord", url="https://discord.gg/new")])
    entry5 = dict(socials=[dict(name="Bad", url="http://bad")], links=dict(discord="https://discord.gg/new"))
    check(m.socials_of(entry5), [dict(name="Discord", url="https://discord.gg/new")])
    entry6 = dict(socials=[dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/old")], links="https://discord.gg/new")
    check(m.socials_of(entry6), [dict(name="TikTok", url="https://tiktok.com/@a")])
    check(m.socials_of(None), [])
    entry7 = dict(socials=[dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/old")], links=dict(discord="https://discord.gg/new"))
    m.socials_of(entry7)
    want7 = dict(socials=[dict(name="TikTok", url="https://tiktok.com/@a"), dict(name="Discord", url="https://discord.gg/old")], links=dict(discord="https://discord.gg/new"))
    check(entry7, want7)


def test_c7_timers():
    m = mod()
    good = timer(messages=["hi" + chr(10) + "there"], extra=1)
    want = dict(name="Socials", on=True, messages=["hi there"], every=10, offline=None, lines=10)
    check(m.check_timers([good]), [want])
    check(m.check_timers([]), [])
    bad = []
    bad.append(dict(on=1))
    bad.append(dict(messages=[]))
    bad.append(dict(messages=["a", "b", "c", "d"]))
    bad.append(dict(messages=["!x"]))
    bad.append(dict(every=4))
    bad.append(dict(every=241))
    bad.append(dict(every=True))
    bad.append(dict(every="10"))
    bad.append(dict(offline=14))
    bad.append(dict(offline=1441))
    bad.append(dict(lines=0))
    bad.append(dict(lines=101))
    for changes in bad:
        check(m.check_timers([timer(**changes)]), None)
    six = []
    for i in range(6):
        six.append(timer(name="T" + str(i)))
    check(m.check_timers(six), None)
    check(m.check_timers([timer(name="Socials"), timer(name="socials")]), None)
    missing = timer()
    del missing["lines"]
    check(m.check_timers([missing]), None)
    ok = []
    ok.append(dict(every=5))
    ok.append(dict(every=240))
    ok.append(dict(offline=None))
    ok.append(dict(offline=15))
    ok.append(dict(offline=1440))
    ok.append(dict(lines=1))
    ok.append(dict(lines=100))
    for changes in ok:
        check(m.check_timers([timer(**changes)]), [timer(**changes)])


def test_c8_commands():
    m = mod()
    check(m.check_commands([command(name=" !Discord ")]), [dict(name="discord", reply="hi", cooldown=10, who="everyone")])
    bad = []
    bad.append(dict(name="!!a"))
    bad.append(dict(name="dlb"))
    bad.append(dict(name="a b"))
    bad.append(dict(name=""))
    bad.append(dict(name="a" * 26))
    bad.append(dict(name="ab" + chr(10) + "c"))
    bad.append(dict(cooldown=4))
    bad.append(dict(cooldown=3601))
    bad.append(dict(cooldown=True))
    bad.append(dict(who="vips"))
    bad.append(dict(reply="!x"))
    for changes in bad:
        check(m.check_commands([command(**changes)]), None)
    check(m.check_commands([command(name="hug"), command(name="HUG")]), None)
    many = []
    for i in range(21):
        many.append(command(name="c" + str(i)))
    check(m.check_commands(many), None)
    twenty = []
    for i in range(20):
        twenty.append(command(name="c" + str(i)))
    check(m.check_commands(twenty), twenty)
    ok = []
    ok.append(dict(cooldown=5))
    ok.append(dict(cooldown=3600))
    for changes in ok:
        check(m.check_commands([command(**changes)]), [command(**changes)])


def test_c9_fill():
    m = mod()
    s = "{Rank} {rank} {socials} {x}"
    check(m.needs(s), set(["rank", "socials"]))
    t1 = "{Rank}!"
    check(m.fill(t1, dict(rank="Gold")), "Gold!")
    check(m.fill(t1, dict()), None)
    check(m.fill(t1, dict(rank=None)), None)
    check(m.fill(t1, dict(rank="")), None)
    v = "{session}"
    check(m.fill(t1, dict(rank=v)), v + "!")
    check(m.fill("hello", dict()), "hello")
    t2 = "{Rank}"
    check(m.fill(t2, dict(rank="a" * 500)), "a" * 450)
    check(m.fill(t2, dict(rank="word " * 120)), "word " * 89 + "word")
    check(m.fill(t2, dict(rank="a" * 450 + " b")), "a" * 450)
    check(m.fill(t2, dict(rank="a" * 440 + " " + "b" * 20)), "a" * 440)


def test_c10_who():
    m = mod()
    cases = []
    for who in ["everyone", "subs", "mods"]:
        cases.append((who, set(), who == "everyone"))
    cases.append(("everyone", set(["subscriber"]), True))
    cases.append(("subs", set(["subscriber"]), True))
    cases.append(("mods", set(["subscriber"]), False))
    cases.append(("everyone", set(["founder"]), True))
    cases.append(("subs", set(["founder"]), True))
    cases.append(("mods", set(["founder"]), False))
    cases.append(("everyone", set(["vip"]), True))
    cases.append(("subs", set(["vip"]), True))
    cases.append(("mods", set(["vip"]), False))
    cases.append(("everyone", set(["moderator"]), True))
    cases.append(("subs", set(["moderator"]), True))
    cases.append(("mods", set(["moderator"]), True))
    cases.append(("everyone", set(["lead_moderator"]), True))
    cases.append(("subs", set(["lead_moderator"]), True))
    cases.append(("mods", set(["lead_moderator"]), True))
    cases.append(("everyone", set(["broadcaster"]), True))
    cases.append(("subs", set(["broadcaster"]), True))
    cases.append(("mods", set(["broadcaster"]), True))
    for who, badges, want in cases:
        check(m.may_use(who, badges) is want, True)
    check(m.may_use("x", set(["broadcaster"])) is True, True)
    check(m.may_use("x", set(["moderator"])) is False, True)


def test_c11_texts():
    m = mod()
    check(m.rank_text(None), "unranked")
    check(m.rank_text({}), "unranked")
    check(m.rank_text(dict(tier="GOLD", division="IV", lp=56)), "Gold IV 56 LP")
    check(m.rank_text(dict(tier="MASTER", lp=120)), "Master 120 LP")
    check(m.rank_text(dict(tier="MASTER", division="I", lp=120)), "Master 120 LP")
    check(m.rank_text(dict(tier="GRANDMASTER", division="I", lp=120)), "Grandmaster 120 LP")
    check(m.rank_text(dict(tier="CHALLENGER", division="I", lp=120)), "Challenger 120 LP")
    check(m.rank_text(dict(tier="GRANDMASTER", lp=120)), "Grandmaster 120 LP")
    check(m.rank_text(dict(tier="CHALLENGER", lp=120)), "Challenger 120 LP")
    check(m.rank_text(dict(tier="GOLD", lp=120)), "Gold 120 LP")
    tiers = {}
    tiers[9] = "Phantom"
    check(m.deadlock_rank_text(dict(rank=9, subrank=3), tiers), "Phantom 3")
    check(m.deadlock_rank_text(dict(rank=9, subrank=0), tiers), "Phantom")
    check(m.deadlock_rank_text(dict(rank=9), tiers), "Phantom")
    check(m.deadlock_rank_text(dict(rank=9, subrank=True), tiers), "Phantom")
    check(m.deadlock_rank_text(dict(rank=9, subrank="3"), tiers), "Phantom")
    check(m.deadlock_rank_text(dict(rank=8, subrank=3), tiers), "unranked")
    check(m.session_text(7, 1), "7W 1L")
    check(m.session_text(0, 0), "no games yet")
    check(m.session_text(0, 1), "0W 1L")
    check(m.lastgame_text(dict(win=True, kills=7, deaths=2, assists=9, champion="Ahri")), "win as Ahri (7/2/9)")
    check(m.lastgame_text(dict(win=False, kills=1, deaths=8, assists=3, hero="Haze")), "loss as Haze (1/8/3)")
    check(m.lastgame_text(dict(win=True, kills=7, deaths=2, assists=9, champion="Ahri", remake=True)), "remake as Ahri")
    check(m.lastgame_text(dict(win=True, kills=7, deaths=2, assists=9, champion="Ahri", not_scored=True)), None)
    check(m.lastgame_text(None), None)
    check(m.lastgame_text(dict(win=True, kills=7, deaths=2, assists=9)), None)


def test_c12_lines():
    m = mod()
    cl = m.ChatLines()
    cl.add(0.0)
    cl.add(100.0)
    cl.add(299.0)
    check(cl.count(299.0), 3)
    check(cl.count(300.0), 2)
    check(cl.count(700.0), 0)
    cl2 = m.ChatLines()
    for i in range(1500):
        cl2.add(0.0)
    check(cl2.count(0.0), 1000)


def test_c13_first():
    m = mod()
    timers = m.check_timers([timer(every=10, lines=10)])
    state = m.TimerState()
    check(state.due(timers, True, 0.0, 10), None)
    check(state.due(timers, True, 599.0, 10), None)
    r = state.due(timers, True, 600.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    r = state.due(timers, True, 600.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    state2 = m.TimerState()
    check(state2.due(timers, True, 0.0, 10), None)
    check(state2.due(timers, True, 600.0, 9), None)
    r = state2.due(timers, True, 700.0, 10)
    check(r["name"] if r is not None else None, "Socials")


def test_c13_posted():
    m = mod()
    timers = m.check_timers([timer(every=10, lines=10)])
    state = m.TimerState()
    check(state.due(timers, True, 0.0, 10), None)
    r = state.due(timers, True, 600.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    state.posted(r, 0, 600.0)
    check(state.due(timers, True, 1199.0, 10), None)
    r = state.due(timers, True, 1200.0, 10)
    check(r["name"] if r is not None else None, "Socials")


def test_c13_live_change():
    m = mod()
    timers = m.check_timers([timer(every=10, offline=None, lines=10)])
    state = m.TimerState()
    check(state.due(timers, False, 0.0, 10), None)
    check(state.due(timers, False, 10000.0, 10), None)
    state2 = m.TimerState()
    check(state2.due(timers, False, 0.0, 10), None)
    check(state2.due(timers, True, 5000.0, 10), None)
    check(state2.due(timers, True, 5599.0, 10), None)
    r = state2.due(timers, True, 5600.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    timers_off = m.check_timers([timer(every=10, offline=60, lines=10)])
    state3 = m.TimerState()
    check(state3.due(timers_off, True, 0.0, 10), None)
    check(state3.due(timers_off, False, 1000.0, 10), None)
    check(state3.due(timers_off, False, 4599.0, 10), None)
    r = state3.due(timers_off, False, 4600.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    state4 = m.TimerState()
    check(state4.due(timers, True, 0.0, 10), None)
    check(state4.due(timers, None, 600.0, 10), None)
    r = state4.due(timers, True, 600.0, 10)
    check(r["name"] if r is not None else None, "Socials")


def test_c13_forget():
    m = mod()
    timers = m.check_timers([timer(every=10, lines=10)])
    off = m.check_timers([timer(on=False, every=10, lines=10)])
    state = m.TimerState()
    check(state.due(timers, True, 0.0, 10), None)
    r = state.due(timers, True, 600.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    check(state.due(off, True, 600.0, 10), None)
    check(state.due(timers, True, 700.0, 10), None)
    check(state.due(timers, True, 1299.0, 10), None)
    r = state.due(timers, True, 1300.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    first_only = m.check_timers([timer(name="First", every=10, lines=10)])
    both = m.check_timers([timer(name="First", every=10, lines=10), timer(name="Second", every=10, lines=10)])
    state2 = m.TimerState()
    check(state2.due(first_only, True, 0.0, 10), None)
    check(state2.due(both, True, 500.0, 10), None)
    r = state2.due(both, True, 600.0, 10)
    check(r["name"] if r is not None else None, "First")
    state2.posted(r, 0, 600.0)
    check(state2.due(both, True, 1099.0, 10), None)
    r = state2.due(both, True, 1100.0, 10)
    check(r["name"] if r is not None else None, "Second")


def test_c13_gap():
    m = mod()
    both = m.check_timers([timer(name="First", every=10, lines=10), timer(name="Second", every=10, lines=10)])
    state = m.TimerState()
    check(state.due(both, True, 0.0, 10), None)
    check(state.due(both, True, 599.0, 10), None)
    r = state.due(both, True, 600.0, 10)
    check(r["name"] if r is not None else None, "First")
    state.posted(r, 0, 600.0)
    check(state.due(both, True, 659.0, 10), None)
    r = state.due(both, True, 660.0, 10)
    check(r["name"] if r is not None else None, "Second")
    only_second = m.check_timers([timer(name="Second", every=10, lines=10)])
    state2 = m.TimerState()
    check(state2.due(only_second, True, 0.0, 10), None)
    check(state2.due(both, True, 200.0, 10), None)
    r = state2.due(both, True, 800.0, 10)
    check(r["name"] if r is not None else None, "Second")


def test_c13_skipped():
    m = mod()
    timers = m.check_timers([timer(every=10, lines=10)])
    state = m.TimerState()
    check(state.due(timers, True, 0.0, 10), None)
    r = state.due(timers, True, 600.0, 10)
    check(r["name"] if r is not None else None, "Socials")
    state.skipped(r, 600.0)
    check(state.due(timers, True, 899.0, 10), None)
    r = state.due(timers, True, 900.0, 10)
    check(r["name"] if r is not None else None, "Socials")


def test_c13_turns():
    m = mod()
    t = m.check_timers([timer(messages=["a", "b", "c"])])[0]
    state = m.TimerState()
    check(state.texts(t), [(0, "a"), (1, "b"), (2, "c")])
    state.posted(t, 0, 0.0)
    check(state.texts(t), [(1, "b"), (2, "c"), (0, "a")])
    state2 = m.TimerState()
    state2.posted(t, 2, 0.0)
    check(state2.texts(t), [(0, "a"), (1, "b"), (2, "c")])
    state3 = m.TimerState()
    state3.posted(t, 1, 0.0)
    one = m.check_timers([timer(messages=["only"])])[0]
    check(state3.texts(one), [(0, "only")])


if __name__ == "__main__":
    tests = []
    tests.append(test_c1_clean)
    tests.append(test_c2_message)
    tests.append(test_c3_links)
    tests.append(test_c4_socials)
    tests.append(test_c5_line)
    tests.append(test_c6_of)
    tests.append(test_c7_timers)
    tests.append(test_c8_commands)
    tests.append(test_c9_fill)
    tests.append(test_c10_who)
    tests.append(test_c11_texts)
    tests.append(test_c12_lines)
    tests.append(test_c13_first)
    tests.append(test_c13_posted)
    tests.append(test_c13_live_change)
    tests.append(test_c13_forget)
    tests.append(test_c13_gap)
    tests.append(test_c13_skipped)
    tests.append(test_c13_turns)
    fails = 0
    for fn in tests:
        try:
            fn()
        except Exception as exc:
            fails = fails + 1
            print("FAIL: " + fn.__name__ + " " + str(exc))
    if fails == 0:
        print("CUSTOMCHAT OK")
    else:
        raise SystemExit(1)
