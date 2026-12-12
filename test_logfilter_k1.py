import sys

try:
    import log_filter
except ImportError:
    log_filter = None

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


EXAMPLE = [
    "2026-12-10 01:59:58 01:59:58 Poller: new match announced (other account). [#body_those_fools]",
    "2026-12-10 01:59:59 01:59:59 Chat: sent message, 197 [#body_those_fools]",
    "2026-12-10 03:05:45 Deadlock poll error: <urlopen error [Errno 11001] getaddrinfo failed> [#lolvaping]",
    "2026-12-10 04:00:00 HEARTBEAT watcher alive · channel #lolvaping04:00:01 HEARTBEAT watcher alive · channel #jaytheeternal",
    "2026-12-10 04:10:00 Twitch token OK for deadleaguebot (expires in 60 min)",
]


def part_example():
    r = log_filter.summarize(EXAMPLE)
    check("example.announced_poller", r["announced_poller"] == 1)
    check("example.chat_sent", r["chat_sent"] == 1)
    check("example.errors", r["errors"] == 1)
    check("example.heartbeats", r["heartbeats"] == 1)
    check("example.glued_lines", r.get("glued_lines") == 1)
    body_chan = dict(games=1, chat=1, errors=0)
    lolv_chan = dict(games=0, chat=0, errors=1)
    expected_channels = dict(body_those_fools=body_chan, lolvaping=lolv_chan)
    check("example.channels", r.get("channels") == expected_channels)
    check("example.non_routine", [n for n, _ in r["non_routine"]] == [1, 3, 4])


def part_old_format():
    lines = [
        "19:31:58 Watcher: new match announced. [#beta]",
        "19:31:59 Chat: sent message, 78 [#beta]",
    ]
    r = log_filter.summarize(lines)
    check("old_format.announced_watcher", r["announced_watcher"] == 1)
    check("old_format.chat_sent", r["chat_sent"] == 1)
    beta_chan = dict(games=1, chat=1, errors=0)
    expected = dict(beta=beta_chan)
    check("old_format.channels", r.get("channels") == expected)


def part_failed():
    r = log_filter.summarize(["2026-12-10 05:00:00 Command !rank failed: boom [#beta]"])
    check("failed.errors", r["errors"] == 1)
    beta = r.get("channels")
    beta = beta.get("beta") if isinstance(beta, dict) else None
    check("failed.channel_errors", beta is not None and beta.get("errors") == 1)


def part_no_false_glue():
    lines = [
        "2026-12-10 04:00:00 HEARTBEAT watcher alive - last match poll: 02:24:11 - channel #beta",
    ]
    r = log_filter.summarize(lines)
    check("no_false_glue.glued_lines", r.get("glued_lines") == 0)
    check("no_false_glue.heartbeats", r["heartbeats"] == 1)
    check("no_false_glue.non_routine", r["non_routine"] == [])


def part_report():
    r = log_filter.summarize(EXAMPLE)
    report = log_filter.format_report(r)
    out_lines = report.splitlines()
    check("report.glued_line", "Glued lines (two entries on one line): 1" in out_lines)
    check("report.per_channel_header", "Per channel:" in out_lines)
    body = "  #body_those_fools: games 1, chat 1, errors 0"
    lolv = "  #lolvaping: games 0, chat 0, errors 1"
    check("report.body_those_fools_line", body in out_lines)
    check("report.lolvaping_line", lolv in out_lines)
    check(
        "report.order_body_before_lolvaping",
        body in out_lines
        and lolv in out_lines
        and out_lines.index(body) < out_lines.index(lolv),
    )
    empty_report = log_filter.format_report(log_filter.summarize([]))
    check("report.empty_has_no_per_channel", "Per channel:" not in empty_report)


def main():
    run_part(part_example, "part_example")
    run_part(part_old_format, "part_old_format")
    run_part(part_failed, "part_failed")
    run_part(part_no_false_glue, "part_no_false_glue")
    run_part(part_report, "part_report")
    if fails:
        print("FAILS: %d" % len(fails))
        raise SystemExit(1)
    print("ALL TESTS PASSED")

main()
