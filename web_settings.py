"""Settings page, the bot's side: fetch a streamer's changes, check them, apply them, report back."""

import copy
import json
import re
import threading
import urllib.request
from urllib.parse import urlsplit

import deadlock
import custom_chat

LINK_NAMES = ("opgg", "deeplol", "discord")
SWITCH_NAMES = ("lolrecaps", "lolrank", "lolkda", "lolstats", "dlrecaps", "dlstats", "session", "greetings", "help")
RIOT_ID_RE = re.compile(r"^(?=[^#]{3,16}#)[^#\s]+(?: [^#\s]+)*#[A-Za-z0-9]{2,5}$")
FIRST_WAIT = 10
SYNC_SECONDS = 30
CONFIRM_SECONDS = 1
FAIL_SECONDS = 60
FAIL_MAX_SECONDS = 600
MAX_ANSWER = 1048576
MAX_EDITS = 200
START_LINE = "Settings page off: check SETTINGS_URL and SETTINGS_SYNC_KEY"


def plan_edit(entry, riot_ids, riot_id, field, value, url_ok):
    """Deep-copy edit on entry; returns (ok, reason, new_entry, restart). Never raises."""
    if not isinstance(field, str):
        return (False, "unknown_field", None, False)
    if field == "accounts":
        return _plan_accounts(entry, riot_ids, riot_id, value)
    if field == "steam":
        return _plan_steam(entry, value)
    if field.startswith("link."):
        name = field[5:]
        if name in LINK_NAMES:
            return _plan_link(entry, name, value, url_ok)
    if field.startswith("switch."):
        name = field[7:]
        if name in SWITCH_NAMES:
            return _plan_switch(entry, name, value)
    if field == "socials":
        return _plan_socials(entry, value)
    if field == "ads":
        return _plan_ads(entry, value)
    if field == "discordall":
        return _plan_discordall(entry, value)
    if field in ("timers", "commands"):
        return _plan_list(entry, field, value)
    return (False, "unknown_field", None, False)


def _plan_link(entry, name, value, url_ok):
    new_entry = copy.deepcopy(entry)
    links = new_entry.get("links")
    if not isinstance(links, dict):
        links = {}
    if value is None:
        links.pop(name, None)
    elif isinstance(value, str) and url_ok(name, value):
        links[name] = value
    else:
        return (False, "bad_link", None, False)
    new_entry["links"] = links
    return (True, None, new_entry, False)


def _plan_switch(entry, name, value):
    if not isinstance(value, bool):
        return (False, "bad_switch", None, False)
    new_entry = copy.deepcopy(entry)
    switches = new_entry.get("switches")
    if not isinstance(switches, dict):
        switches = {}
    if value:
        switches.pop(name, None)
    else:
        switches[name] = False
    if switches:
        new_entry["switches"] = switches
    else:
        new_entry.pop("switches", None)
    return (True, None, new_entry, False)


def _plan_socials(entry, value):
    items = custom_chat.check_socials(value)
    if items is None:
        return (False, "bad_socials", None, False)
    new_entry = copy.deepcopy(entry)
    if items:
        new_entry["socials"] = items
    else:
        new_entry.pop("socials", None)
    links = new_entry.get("links")
    if not isinstance(links, dict):
        links = {}
    address = None
    for item in items:
        if custom_chat.is_discord(item["url"]):
            address = item["url"]
            break
    if address is None:
        links.pop("discord", None)
    else:
        links["discord"] = address
    new_entry["links"] = links
    return (True, None, new_entry, False)


def _plan_discordall(entry, value):
    if not isinstance(value, bool):
        return (False, "bad_switch", None, False)
    new_entry = copy.deepcopy(entry)
    if value:
        new_entry["discordall"] = True
    else:
        new_entry.pop("discordall", None)
    return (True, None, new_entry, False)


def _plan_list(entry, field, value):
    if field == "timers":
        items = custom_chat.check_timers(value)
        reason = "bad_timers"
    else:
        items = custom_chat.check_commands(value)
        reason = "bad_commands"
    if items is None:
        return (False, reason, None, False)
    new_entry = copy.deepcopy(entry)
    if items:
        new_entry[field] = items
    else:
        new_entry.pop(field, None)
    return (True, None, new_entry, False)


def _plan_ads(entry, value):
    import ad_breaks
    items = ad_breaks.check_ads(value)
    if items is None:
        return (False, "bad_ads", None, False)
    new_entry = copy.deepcopy(entry)
    new_entry["ads"] = items
    return (True, None, new_entry, False)


def _plan_accounts(entry, riot_ids, riot_id, value):
    if not isinstance(value, list) or len(value) < 1 or len(value) > 5:
        return (False, "bad_accounts", None, False)
    seen = set()
    for item in value:
        if not isinstance(item, str) or RIOT_ID_RE.fullmatch(item) is None:
            return (False, "bad_accounts", None, False)
        low = item.lower()
        if low in seen:
            return (False, "bad_accounts", None, False)
        seen.add(low)
    chosen = value[0]
    if riot_id is not None:
        for item in value:
            if item.lower() == str(riot_id).lower():
                chosen = item
                break
    if value == riot_ids and chosen == riot_id:
        return (True, None, copy.deepcopy(entry), False)
    new_entry = copy.deepcopy(entry)
    new_entry["riot_ids"] = list(value)
    new_entry["riot_id"] = chosen
    return (True, None, new_entry, True)


def _plan_steam(entry, value):
    new_entry = copy.deepcopy(entry)
    if value is None:
        had = "deadlock" in entry
        new_entry.pop("deadlock", None)
        return (True, None, new_entry, had)
    if not isinstance(value, str):
        return (False, "bad_steam", None, False)
    account = deadlock.parse_steam_input(value)
    if account is None:
        return (False, "bad_steam", None, False)
    old = entry.get("deadlock")
    if isinstance(old, dict) and "steam_id" in old:
        try:
            if deadlock.to_account_id(old["steam_id"]) == account:
                return (True, None, new_entry, False)
        except Exception:
            pass
    new_entry["deadlock"] = dict(steam_id=str(account))
    return (True, None, new_entry, True)


def report(entry, riot_ids, riot_id):
    """Four-key report of the entry; never raises, nothing else appears."""
    import ad_breaks
    result = {}
    if riot_ids:
        result["accounts"] = list(riot_ids)
    elif isinstance(riot_id, str) and riot_id:
        result["accounts"] = [riot_id]
    else:
        result["accounts"] = []
    links = entry.get("links")
    if not isinstance(links, dict):
        links = {}
    link_map = {}
    for name in LINK_NAMES:
        val = links.get(name)
        link_map[name] = val if isinstance(val, str) and val else None
    result["links"] = link_map
    steam = None
    dl = entry.get("deadlock")
    if isinstance(dl, dict) and "steam_id" in dl:
        try:
            steam = str(deadlock.to_account_id(dl["steam_id"]))
        except Exception:
            steam = None
    result["steam"] = steam
    switches = entry.get("switches")
    switch_map = {}
    for name in SWITCH_NAMES:
        switch_map[name] = False if isinstance(switches, dict) and switches.get(name) is False else True
    result["switches"] = switch_map
    result["socials"] = custom_chat.socials_of(entry)
    result["discordall"] = (entry.get("discordall") is True)
    timers = custom_chat.check_timers(entry.get("timers"))
    result["timers"] = timers or []
    commands = custom_chat.check_commands(entry.get("commands"))
    result["commands"] = commands or []
    result["ads"] = ad_breaks.ads_of(entry)
    return result


def valid_url(url):
    """True only for https:// with a host, no credentials, no query or fragment."""
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "https" or not parts.hostname:
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.query or parts.fragment:
        return False
    return True


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses every redirect so the key never travels to another address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_no_redirect(request, timeout=None):
    opener = urllib.request.OpenerDirector()
    opener.add_handler(NoRedirect())
    opener.add_handler(urllib.request.HTTPHandler())
    opener.add_handler(urllib.request.HTTPSHandler())
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    return opener.open(request, timeout=timeout)


def exchange(url, key, channels, results, opener=None):
    """One POST to <url>/bot/sync; returns up to 200 well-formed edits. Raises on bad answers."""
    if opener is None:
        opener = _open_no_redirect
    body = json.dumps(dict(v=1, channels=channels, results=results)).encode("utf-8")
    request = urllib.request.Request(url.rstrip("/") + "/bot/sync", data=body, method="POST")
    request.add_header("Authorization", "Bearer " + key)
    request.add_header("Content-Type", "application/json")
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
    edits = answer.get("edits")
    if not isinstance(edits, list):
        raise ValueError("edits is not a list")
    return _filter_edits(edits)[:MAX_EDITS]


def _filter_edits(edits):
    good = []
    for edit in edits:
        if (
            isinstance(edit, dict)
            and isinstance(edit.get("channel"), str)
            and isinstance(edit.get("field"), str)
            and isinstance(edit.get("id"), str)
            and "value" in edit
        ):
            good.append(edit)
    return good


def sync_once(bots, url, key, results, opener=None):
    """Send one sync; apply every edit for a known channel; returns the result list."""
    channels = {}
    for channel, bot in bots.items():
        channels[channel] = bot.web_report()
    edits = exchange(url, key, channels, results, opener=opener)
    out = []
    for edit in edits:
        channel = edit["channel"]
        if channel not in bots:
            continue
        try:
            ok, reason = bots[channel].apply_web_edit(edit["field"], edit.get("value"))
        except Exception:
            ok, reason = False, "not_saved"
        out.append(dict(channel=channel, field=edit["field"], id=edit["id"], ok=bool(ok), reason=reason))
    return out


def sync_loop(bots, url, key, stop_event, opener=None, wait=None):
    """Forever-ish: first wait, then sync, with confirm/failure pacing. Never raises."""
    if wait is None:
        wait = stop_event.wait
    unconfirmed = []
    fail_count = 0
    failed = False
    if wait(FIRST_WAIT):
        return
    last = FIRST_WAIT
    while True:
        try:
            unconfirmed = sync_once(bots, url, key, unconfirmed, opener=opener)
            fail_count = 0
            if failed:
                failed = False
                print("Settings page sync works again")
            if unconfirmed and last != CONFIRM_SECONDS:
                last = CONFIRM_SECONDS
            else:
                last = SYNC_SECONDS
        except Exception as exc:
            fail_count = fail_count + 1
            failed = True
            if fail_count == 1:
                print("Settings page sync failed: " + type(exc).__name__)
            last = min(FAIL_SECONDS * (2 ** (fail_count - 1)), FAIL_MAX_SECONDS)
        if wait(last):
            return


def start(bots, url, key, stop_event):
    """Start the sync thread when url and key look usable; else None. Returns the Thread."""
    if not url and not key:
        return None
    if not valid_url(url) or not isinstance(key, str) or len(key) < 32:
        print(START_LINE)
        return None

    def run():
        sync_loop(bots, url, key, stop_event)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread
