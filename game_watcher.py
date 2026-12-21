"""
Spectator-404 trick: when a player leaves a game, the Riot Spectator API returns 404.
"""
import json, time
import urllib.request, urllib.error
import logging

log = logging.getLogger(__name__)

class GameWatcher:
    def __init__(self, puuid, platform, api_key, poll_seconds=3, retries=5, retry_delay=1.0):
        self.puuid = puuid
        self.platform = platform
        self.api_key = api_key
        self.poll_seconds = poll_seconds
        self.retries = retries
        self.retry_delay = retry_delay
        self.label = None
        self.last_queue_id = None

    def _make_request(self, url):
        req = urllib.request.Request(url, headers={"X-Riot-Token": self.api_key, "User-Agent": "DeadLeagueBot/1.0"})
        return urllib.request.urlopen(req, timeout=10)

    def wait_for_game_end(self, timeout_seconds=7200):
        attempts = 0
        start = time.time()
        while True:
            if time.time() - start > timeout_seconds:
                return {"detected": "timeout", "attempts": attempts}
            try:
                attempts += 1
                url = f"https://{self.platform}.api.riotgames.com/lol/spectator/v5/active-games/by-summoner/{self.puuid}"
                resp = self._make_request(url)
                if resp.status == 200:
                    time.sleep(self.poll_seconds)
                    continue
                elif resp.status == 404:
                    return {"detected": "not_in_game", "attempts": attempts}
                else:
                    body = resp.read().decode(errors="ignore")[:200]
                    raise RuntimeError(f"Unexpected status {resp.status}: {body}")
            except urllib.error.HTTPError as e:
                attempts += 1
                if e.code == 404:
                    return {"detected": "not_in_game", "attempts": attempts}
                if 500 <= e.code <= 599:
                    time.sleep(self.poll_seconds)
                    continue
                if e.code == 429:
                    retry_after = e.headers.get("Retry-After")
                    try:
                        wait = float(retry_after) if retry_after else 5.0
                    except Exception:
                        wait = 5.0
                    time.sleep(wait)
                    continue
                body = e.read().decode(errors="ignore")[:200]
                raise RuntimeError(f"HTTPError {e.code}: {body}")
            except (urllib.error.URLError, TimeoutError):
                attempts += 1
                time.sleep(self.poll_seconds)
                continue

    def fetch_new_match(self, start_time_ms, timeout_seconds=60, retries=5, retry_delay=1.0):
        attempts = 0
        for _ in range(retries):
            try:
                attempts += 1
                url = f"https://americas.api.riotgames.com/lol/match/v5/matches/by-puuid/{self.puuid}/ids?startTime={start_time_ms}&count=1"
                resp = self._make_request(url)
                if resp.status == 200:
                    body = json.loads(resp.read().decode())
                    if body:
                        return body[0]
                    else:
                        return None


                else:
                    body = resp.read().decode(errors="ignore")[:200]
                    raise RuntimeError(f"Unexpected status {resp.status}: {body}")
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    retry_after = e.headers.get("Retry-After")
                    try:
                        wait = float(retry_after) if retry_after else 5.0
                    except Exception:
                        wait = 5.0
                    time.sleep(wait)
                    continue
                body = e.read().decode(errors="ignore")[:200]
                raise RuntimeError(f"HTTPError {e.code}: {body}")
            except (urllib.error.URLError, TimeoutError):
                time.sleep(retry_delay)
                continue
        return None

    def is_in_game(self, timeout_seconds=10):
        """Return True if a game is in progress for this puuid, else False.

        Single HTTP check against Spectator V5. Never raises: 404 (not in game),
        429 (rate limited), and network errors all return False so the caller
        can retry on its own schedule.
        """
        url = ("https://%s.api.riotgames.com/lol/spectator/v5/active-games/by-summoner/%s"
               % (self.platform, self.puuid))
        req = urllib.request.Request(url, headers={"X-Riot-Token": self.api_key, "User-Agent": "DeadLeagueBot/1.0"})
        try:
            resp = urllib.request.urlopen(req, timeout=timeout_seconds)
            try:
                body = json.loads(resp.read().decode(errors="ignore"))
            except Exception:
                body = None
            qid = body.get("gameQueueConfigId") if isinstance(body, dict) else None
            self.last_queue_id = qid if isinstance(qid, int) and not isinstance(qid, bool) else None
            return True
        except Exception as e:
            kind = "HTTP %s" % e.code if isinstance(e, urllib.error.HTTPError) else type(e).__name__
            if kind != getattr(self, "_last_spectator_kind", None):
                self._last_spectator_kind = kind
                label = getattr(self, "label", None)
                print(time.strftime("%H:%M:%S"), "Spectator check: %s%s" % (kind, " [#%s]" % label if label else ""))
            return False
