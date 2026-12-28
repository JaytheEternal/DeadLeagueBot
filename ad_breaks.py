"""ad_breaks.py - chat messages when a Twitch ad break starts and when it ends."""

import json
import re
import threading
import time
import urllib.request

import custom_chat
import web_settings

ASK_SECONDS = 5
IDLE_SECONDS = 60
FAIL_SECONDS = 60
FAIL_MAX_SECONDS = 600
FIRST_WAIT = 15
START_LATE = 30
END_LATE = 30
MAX_ANSWER = 65536
MAX_LENGTH = 3600
DEFAULT_START = "Ads are running for {length}, back soon!"
DEFAULT_END = "Ads are over, welcome back!"
KNOWN_SECONDS = 7200
MAX_BREAKS = 100

LENGTH_WORD = re.compile(r"\{length\}", re.IGNORECASE)


def _whole(value):
    """True for an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def length_text(seconds):
    """The length as words: whole minutes as minutes, everything else as seconds."""
    if seconds % 60 == 0:
        if seconds == 60:
            return "1 minute"
        return str(seconds // 60) + " minutes"
    if seconds == 1:
        return "1 second"
    return str(seconds) + " seconds"


def text_ok(value):
    """Cleaned text, or None when the word length is not allowed or the text is not ok."""
    if not isinstance(value, str):
        return None
    replaced = LENGTH_WORD.sub("150 seconds", value)
    if custom_chat.message_ok(replaced) is None:
        return None
    return custom_chat.clean_text(value, custom_chat.MAX_TEXT)


def check_ads(value):
    """A new dict with cleaned texts, or None when the shape or texts are not right."""
    if not isinstance(value, dict) or set(value) != set(("start", "end")):
        return None
    result = dict()
    for name in ("start", "end"):
        item = value[name]
        if not isinstance(item, dict) or set(item) != set(("on", "text")):
            return None
        if not isinstance(item["on"], bool):
            return None
        text = text_ok(item["text"])
        if text is None:
            return None
        result[name] = dict(on=item["on"], text=text)
    return result


def ads_of(entry):
    """The cleaned ads setting of entry, or the default when entry has none."""
    if isinstance(entry, dict):
        result = check_ads(entry.get("ads"))
        if result is not None:
            return result
    return dict(start=dict(on=True, text=DEFAULT_START), end=dict(on=True, text=DEFAULT_END))


def with_length(text, seconds):
    """Text with every length word replaced by the length as words."""
    return LENGTH_WORD.sub(length_text(seconds), text)


class AdTracker:
    """Decides which ad break messages are due; one object for all channels, one thread only."""

    def __init__(self):
        self.breaks = []
        self.known = dict()

    def note(self, breaks, now):
        """Record new breaks, replacing an older break in the same channel when later."""
        self.known = dict((bid, t) for bid, t in self.known.items() if now - t < KNOWN_SECONDS)
        for item in breaks:
            break_id = item["id"]
            noted = self.known.get(break_id)
            if noted is not None and now - noted < KNOWN_SECONDS:
                continue
            start = now - item["age"]
            end = start + item["duration"]
            same = [held for held in self.breaks if held["channel"] == item["channel"]]
            if any(start <= held["start"] for held in same):
                self.known[break_id] = now
                continue
            self.breaks = [held for held in self.breaks if held["channel"] != item["channel"]] + [
                dict(channel=item["channel"], start=start, end=end, duration=item["duration"],
                     start_done=False, end_done=False)]
            self.known[break_id] = now

    def due(self, now):
        """(channel, kind, seconds) items due now, in the order the breaks were noted; taking."""
        result = []
        for held in self.breaks:
            if not held["end_done"] and now > held["end"] + END_LATE:
                held["end_done"] = True
            if not held["start_done"] and now < held["end"] and now - held["start"] <= START_LATE:
                held["start_done"] = True
                result.append((held["channel"], "start", held["duration"]))
            elif not held["end_done"] and held["end"] <= now <= held["end"] + END_LATE:
                held["end_done"] = True
                result.append((held["channel"], "end", held["duration"]))
        return result

    def next_wait(self, now, normal):
        """Smaller of normal and the time until the nearest end still to be posted, at least 0.5."""
        upcoming = [held["end"] - now for held in self.breaks if not held["end_done"]]
        if not upcoming:
            return normal
        return max(min(normal, min(upcoming)), 0.5)


def _age_ok(value):
    """True for a number that is not a bool and a possible age."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return 0 <= value <= KNOWN_SECONDS


def fetch(url, key, opener=None):
    """GET the page's /bot/ads; returns (connected, breaks); ValueError on bad answers."""
    if opener is None:
        opener = web_settings._open_no_redirect
    request = urllib.request.Request(url.rstrip("/") + "/bot/ads", method="GET")
    request.add_header("Authorization", "Bearer " + key)
    request.add_header("User-Agent", "DeadLeagueBot")
    with opener(request, timeout=10) as response:
        status = response.status
        if status != 200:
            raise ValueError("bad status: " + str(status))
        answer_bytes = response.read(MAX_ANSWER + 1)
    if len(answer_bytes) > MAX_ANSWER:
        raise ValueError("answer too large")
    try:
        answer = json.loads(answer_bytes.decode("utf-8"))
    except Exception:
        raise ValueError("answer is not JSON")
    if not isinstance(answer, dict):
        raise ValueError("answer is not an object")
    if answer.get("v") != 1:
        raise ValueError("bad version")
    connected = answer.get("connected")
    if not _whole(connected):
        raise ValueError("connected is not a whole number")
    breaks = answer.get("breaks")
    if not isinstance(breaks, list):
        raise ValueError("breaks is not a list")
    good = []
    for item in breaks:
        if len(good) == MAX_BREAKS:
            break
        if (
            isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and isinstance(item.get("channel"), str)
            and _age_ok(item.get("age"))
            and _whole(item.get("duration"))
            and 1 <= item["duration"] <= MAX_LENGTH
        ):
            good.append(item)
    return connected, good


def run(bots, url, key, stop_event, opener=None, clock=time.monotonic, wait=None):
    """Ask the page and post ad break messages until stop_event is set; never raises."""
    if wait is None:
        wait = stop_event.wait
    tracker = AdTracker()
    fail_count = 0
    if wait(FIRST_WAIT):
        return
    next_ask = clock()
    while True:
        if clock() >= next_ask:
            try:
                connected, breaks = fetch(url, key, opener=opener)
            except Exception as exc:
                fail_count += 1
                if fail_count == 1:
                    print("Ad break check failed: " + type(exc).__name__)
                next_ask = clock() + min(FAIL_SECONDS * (2 ** (fail_count - 1)), FAIL_MAX_SECONDS)
            else:
                if fail_count > 0:
                    fail_count = 0
                    print("Ad break check works again")
                for br in breaks:
                    if br["channel"] in bots:
                        tracker.note([br], clock())
                next_ask = clock() + (ASK_SECONDS if connected > 0 else IDLE_SECONDS)
        for channel, kind, seconds in tracker.due(clock()):
            try:
                bots[channel].post_ad(kind, seconds)
            except Exception as exc:
                print("Ad break message error: %s [#%s]" % (type(exc).__name__, channel))
        now = clock()
        if wait(tracker.next_wait(now, max(next_ask - now, 0.0))):
            return


def start(bots, url, key, stop_event):
    """Started daemon Thread that runs run, or None for a bad url or short key."""
    if not web_settings.valid_url(url) or not isinstance(key, str) or len(key) < 32:
        return None
    thread = threading.Thread(target=run, args=(bots, url, key, stop_event), daemon=True)
    thread.start()
    return thread
