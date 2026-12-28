"""twitch_auth.py - Twitch token validation and refresh (spec-BF.txt PART A).

Never prints or raises with token / refresh token / client secret values.
"""
import http.client
import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request

VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
NEEDED_SCOPES = ("chat:read", "chat:edit")


class TwitchAuthError(Exception):
    """Network trouble, Twitch 5xx, bad JSON. NOT proof the token is bad."""


class TwitchAuthInvalid(TwitchAuthError):
    """Twitch said the token / refresh token is not valid."""


def _reason(error):
    """Short safe reason text (status code / type name / URLError.reason)."""
    if isinstance(error, urllib.error.HTTPError):
        return "HTTP " + str(error.code)
    if isinstance(error, urllib.error.URLError):
        reason = getattr(error, "reason", None)
        return str(reason) if reason is not None else type(error).__name__
    return type(error).__name__


def strip_prefix(token):
    """Remove a leading 'oauth:' (any case) and surrounding spaces."""
    text = str(token).strip()
    if text[:6].lower() == "oauth:":
        text = text[6:]
    return text.strip()


def validate(access_token):
    """GET VALIDATE_URL with 'Authorization: OAuth <token>'. Returns JSON dict or raises."""
    tok = strip_prefix(access_token)
    req = urllib.request.Request(
        VALIDATE_URL, headers={"Authorization": "OAuth " + tok})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise TwitchAuthInvalid("access token invalid")
        raise TwitchAuthError("validate failed: HTTP " + str(e.code))
    except urllib.error.URLError as e:
        raise TwitchAuthError("validate failed: " + _reason(e))
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise TwitchAuthError("validate failed: " + type(e).__name__)
    if not isinstance(data, dict):
        raise TwitchAuthError("validate failed: response is not a JSON object")
    return data


def refresh(client_id, client_secret, refresh_token):
    """POST TOKEN_URL with a refresh_token grant. Returns (new_access, new_refresh)."""
    body = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }).encode()
    req = urllib.request.Request(
        TOKEN_URL, data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            raise TwitchAuthInvalid("refresh token rejected; run get_twitch_token.py")
        raise TwitchAuthError("refresh failed: HTTP " + str(e.code))
    except urllib.error.URLError as e:
        raise TwitchAuthError("refresh failed: " + _reason(e))
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise TwitchAuthError("refresh failed: " + type(e).__name__)
    if not isinstance(data, dict):
        raise TwitchAuthError("refresh failed: response is not a JSON object")
    new_access = data.get("access_token")
    if not isinstance(new_access, str) or not new_access:
        raise TwitchAuthError("refresh failed: no access token in response")
    return new_access, data.get("refresh_token") or refresh_token


def load_token_file(path):
    """Return {"access_token", "refresh_token"} from a JSON file, or None."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    access = data.get("access_token")
    refresh = data.get("refresh_token")
    if not (isinstance(access, str) and access and isinstance(refresh, str) and refresh):
        return None
    return {"access_token": access, "refresh_token": refresh}


def save_token_file(path, access_token, refresh_token):
    """Atomically write the token file (via path + '.tmp' then os.replace)."""
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"access_token": access_token, "refresh_token": refresh_token}, fh)
    os.replace(tmp, path)


class TokenManager:
    """Holds the current Twitch tokens; validates and refreshes them safely."""

    def __init__(self, access_token, refresh_token=None, client_id=None,
                 client_secret=None, token_file=None):
        self.access_token = strip_prefix(access_token)
        self.refresh_token = refresh_token
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_file = token_file
        self.login = None
        self.token_client_id = None
        self.lock = threading.Lock()
        if token_file:
            data = load_token_file(token_file)
            if data:
                self.access_token = strip_prefix(data["access_token"])
                self.refresh_token = data["refresh_token"]

    def can_refresh(self):
        return bool(self.refresh_token and self.client_id and self.client_secret)

    def irc_password(self):
        with self.lock:
            return "oauth:" + self.access_token

    def check(self):
        with self.lock:
            token = self.access_token
        try:
            data = validate(token)
        except TwitchAuthInvalid:
            return self.refresh_now()
        except TwitchAuthError as e:
            print("Twitch token check failed (network?): " + str(e))
            return "error"
        login = data.get("login")
        scopes = data.get("scopes") or []
        missing = [s for s in NEEDED_SCOPES if s not in scopes]
        if missing:
            print("Twitch token is missing scope(s): " + ", ".join(missing))
        try:
            expires_in = int(data.get("expires_in") or 0)
        except (TypeError, ValueError):
            expires_in = 0
        with self.lock:
            self.login = login
            data_client_id = data.get("client_id")
            if isinstance(data_client_id, str) and data_client_id:
                self.token_client_id = data_client_id
        print("Twitch token OK for " + str(login) +
              " (expires in " + str(expires_in // 60) + " min)")
        return "ok"

    def refresh_now(self):
        with self.lock:
            if not self.can_refresh():
                print("Twitch token invalid and cannot refresh: set "
                      "TWITCH_CLIENT_ID, TWITCH_CLIENT_SECRET and "
                      "TWITCH_REFRESH_TOKEN, or run get_twitch_token.py")
                return "invalid"
            try:
                new_access, new_refresh = refresh(
                    self.client_id, self.client_secret, self.refresh_token)
            except TwitchAuthInvalid:
                print("Twitch refresh token rejected; run get_twitch_token.py")
                return "invalid"
            except TwitchAuthError as e:
                print("Twitch token refresh failed (network?): " + str(e))
                return "error"
            self.access_token = new_access
            self.refresh_token = new_refresh
            if self.token_file:
                try:
                    save_token_file(self.token_file, new_access, new_refresh)
                except Exception as e:
                    print("Could not save Twitch token file: " + str(e))
            print("Twitch token refreshed")
            return "refreshed"

    def validate_loop(self, stop_event, every=3600):
        while not stop_event.wait(every):
            try:
                self.check()
            except Exception as e:
                print("Twitch token check error: " + str(e))
