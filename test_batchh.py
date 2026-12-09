import contextlib
import io
import os
import sys
import urllib.error

try:
    import deadleaguebot
    import game_watcher
    import log_filter
except Exception as e:
    print("FAIL import", repr(e))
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


SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "deadleaguebot.py"), encoding="utf-8").read()
GW_SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_watcher.py"), encoding="utf-8").read()

B = deadleaguebot.Bot


def part_tag():
    b = B("deadleaguebot", "beta", dry_run=True)
    check("tag", b._tag() == " [#beta]")
    check("tag no channel", object.__new__(B)._tag() == "")


def part_deadlock_off_line():
    b = B("deadleaguebot", "beta", dry_run=True, channel_settings={})
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        b.deadlock_poll_loop()
    check("deadlock off suffix",
          "Deadlock poller off: no steam_id in channels.json [#beta]" in out.getvalue())


def part_no_key_line():
    import riot
    saved = riot._setting
    riot._setting = lambda name, default=None: None if name == "RIOT_API_KEY" else saved(name, default)
    try:
        b = B("deadleaguebot", "beta", dry_run=True, riot_api_key=None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            b.watch_live_game()
        check("no key suffix",
              "No RIOT_API_KEY: spectator watcher disabled, using 60s polling only. [#beta]" in out.getvalue())
    finally:
        riot._setting = saved


LINES = [
    "Command !%s failed",
    "Could not read rank",
    "All-time save error",
    "Deadlock setup error",
    "finished; waiting for match details",
    "details never loaded; skipping",
    "Session record error",
    "Post failed for Deadlock match",
    "Giving up on posting Deadlock match",
    "Deadlock poll error",
    "Deadlock poller off: no steam_id",
    "Deadlock setup failed; retrying",
    "No recent matches found yet.",
    "Could not save starting rank",
    "Post failed for match",
    "Giving up on posting match",
    "No RIOT_API_KEY",
    "Spectator watcher could not get puuid",
    "Watcher: started",
    "Watcher: in game, waiting",
    "Watcher: game detected",
    "Watcher: game end result",
    "Watcher: game ended, polling",
    "Watcher: Match-V5 poll error",
    "Watcher: new match announced.",
    "Watcher: no new match in 45s",
    "Spectator watcher error",
    "Startup match check failed",
    "Poller: new match announced.",
    "Match check failed",
]


def part_source_lines():
    src_lines = SRC.splitlines()
    for t in LINES:
        lines = [x for x in src_lines if t in x]
        check("has " + t, len(lines) >= 1)
        check("tagged " + t, all("self._tag()" in x for x in lines))
    check("two session record lines",
          len([x for x in src_lines if "Session record error" in x]) == 2)
    check("two deadlock off lines",
          len([x for x in src_lines if "Deadlock poller off: no steam_id" in x]) == 2)
    check("watcher label line", "watcher.label = self.channel" in SRC)
    check("chat sent line", "Chat: sent message, %d [#%s]" in SRC)
    i = SRC.index("def say(")
    j = SRC.index("\n    def ", i)
    check("dry run untouched", "_tag" not in SRC[i:j])
    check("heartbeat untouched",
          all("_tag" not in x for x in src_lines if "HEARTBEAT watcher alive" in x))


def part_watcher_label():
    old_urlopen = game_watcher.urllib.request.urlopen

    def fake(*a, **k):
        raise urllib.error.HTTPError("http://x", 404, "nf", None, None)

    game_watcher.urllib.request.urlopen = fake
    try:
        gw = game_watcher.GameWatcher("p", "na1", "k")
        check("label default", gw.label is None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            gw.is_in_game()
        check("no label line", out.getvalue().strip().endswith("Spectator check: HTTP 404"))
        gw.label = "beta"
        gw._last_spectator_kind = None
        out2 = io.StringIO()
        with contextlib.redirect_stdout(out2):
            gw.is_in_game()
        check("label line", out2.getvalue().strip().endswith("Spectator check: HTTP 404 [#beta]"))
    finally:
        game_watcher.urllib.request.urlopen = old_urlopen

    check("constructor unchanged",
          "def __init__(self, puuid, platform, api_key, poll_seconds=3, retries=5, retry_delay=1.0):" in GW_SRC)


def part_log_filter():
    r = log_filter.summarize([
        "19:02:10 Spectator check: HTTP 404 [#beta]",
        "19:03:12 Spectator check: HTTP 429 [#beta]",
        "19:02:10 Watcher: started [#beta]",
        "19:31:58 Watcher: new match announced. [#beta]",
        "19:40:00 Poller: new match announced. [#beta]",
        "19:31:58 Chat: sent message, 78 [#beta]",
        "19:02:10 Spectator check: HTTP 404",
        "19:02:10 Watcher: started",
    ])
    check("404 count", r["http_404"] == 2)
    check("429 count", r["http_429"] == 1)
    check("spectator count", r["spectator_checks"] == 3)
    check("sessions", r["sessions"] == 2)
    check("watcher announced", r["announced_watcher"] == 1)
    check("poller announced", r["announced_poller"] == 1)
    check("chat sent", r["chat_sent"] == 1)
    check("routine stripped",
          not any("Spectator check: HTTP 404" in line for _, line in r["non_routine"]))
    check("original kept",
          any(line == "19:02:10 Watcher: started [#beta]" for _, line in r["non_routine"]))


PARTS = [
    ("tag", part_tag),
    ("deadlock_off_line", part_deadlock_off_line),
    ("no_key_line", part_no_key_line),
    ("source_lines", part_source_lines),
    ("watcher_label", part_watcher_label),
    ("log_filter", part_log_filter),
]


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
