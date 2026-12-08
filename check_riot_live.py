#!/usr/bin/env python3
"""Simple Riot API demo.

The script performs the following steps:
1. Read the environment variables from a ``.env`` file located next to this script.
2. Split the user’s Riot ID into *name* and *tagline*.
3. URL‑encode the name because it may contain spaces.
4. Resolve the regional routing prefix for the requested region:
   * Account-V1 and Match-V5 use the *regional* routing (``americas`` for NA1).
   * League-V4 uses the *platform* routing, which is the region string itself (``na1``).
5. Call the Riot endpoints in the correct order:
   * ``/lol/summoner/v4/summoners/by-name/{name}`` → get the PUUID.
   * ``/lol/match/v5/matches/by-puuid/{puuid}/ids`` → most recent match ID.
   * ``/lol/match/v5/matches/{matchId}`` → full match data.
   * ``/lol/league/v4/positions/by-summoner/{summonerId}`` → ranked tier.
6. Print the required information.
7. Any HTTP error prints the status code, Riot’s error message and a short description.

The script uses only the standard library unless the ``requests`` package is already
installed. The API key is never printed or logged.
"""

#!/usr/bin/env python3
"""Simple Riot API demo.
The script performs the following steps:
1. Read the environment variables from a .env file located next to this script.
2. Split the user’s Riot ID into *name* and *tagline*.
3. URL‑encode the name because it may contain spaces.
4. Resolve the regional routing prefix for the requested region:
   * Account-V1 and Match-V5 use the regional routing (americas for NA1).
   * League-V4 uses the platform routing, which is the region string itself (na1).
5. Call the Riot endpoints in the correct order:
   * https://americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{encoded_name}/{encoded_tagline} → get the PUUID.
   * /lol/match/v5/matches/by-puuid/{puuid}/ids → most recent match ID.
   * /lol/match/v5/matches/{matchId} → full match data.
   * /lol/league/v4/entries/by-puuid/{puuid} → ranked tier.
6. Print the required information.
7. Any HTTP error prints the status code and the raw response body from Riot (never prints the API key or headers).
The script uses only the standard library unless the requests package is already installed.
The API key is never printed or logged.
"""

import os
import sys
import json
import urllib.parse
import urllib.request
from pathlib import Path

# ---------- Helper to load .env -------------------------------------------------
def load_env(env_path: Path) -> dict:
    """Return a dict of key/value pairs from a .env file.
    Lines starting with `#` or empty lines are ignored.
    Values are kept as plain strings.
    """
    env = {}
    if not env_path.exists():
        return env
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '=' not in line:
            continue
        key, val = line.split('=', 1)
        env[key.strip()] = val.strip()
    return env

# ---------- Load configuration -----------------------------------------------
script_dir = Path(__file__).parent.resolve()
env = load_env(script_dir / '.env')
# Prefer .env, fall back to environment variable
api_key = env.get('RIOT_API_KEY') or os.getenv('RIOT_API_KEY')
riot_id = env.get('RIOT_ID') or os.getenv('RIOT_ID')
region = env.get('RIOT_REGION', 'na1').lower()

if not api_key or not riot_id:
    print('Error: RIOT_API_KEY and RIOT_ID must be set in .env or the environment.')
    sys.exit(1)

# ---------- Parse RIOT_ID -----------------------------------------------------
try:
    name, tagline = riot_id.split('#', 1)
except ValueError:
    print('Error: RIOT_ID must be in the form Name#Tagline (e.g., Example Player#NA1)')
    sys.exit(1)

# URL‑encode the name (spaces become %20)
encoded_name = urllib.parse.quote(name)

# ---------- Determine routing prefixes --------------------------------------
# Regional routing for Account-V1 and Match-V5
REGIONAL_ROUTING = {
    'na1': 'americas',
    'br1': 'americas',
    'la1': 'americas',
    'la2': 'americas',
    'na2': 'americas',
    'oc1': 'americas',
    'ru': 'americas',
    'tr1': 'americas',
    'eun1': 'europe',
    'euw1': 'europe',
    'kr': 'asia',
    'jp1': 'asia',
}
regional_prefix = REGIONAL_ROUTING.get(region)
if not regional_prefix:
    print(f'Unsupported region: {region}')
    sys.exit(1)

# Platform routing for League-V4 is simply the region string
platform_prefix = region

# ---------- HTTP request helper ---------------------------------------------
HEADERS = {
    'X-Riot-Token': api_key,
    'Accept': 'application/json',
    'User-Agent': 'DeadLeagueBot/0.1 (personal Twitch bot)',
}

def get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req) as resp:
            data = resp.read().decode()
            return json.loads(data)
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors='replace')
        print(f'HTTP Error {e.code}: {raw}')
        print('Request failed: ' + url)
        sys.exit(1)
    except Exception as e:
        print(f'Unexpected error: {e}')
        sys.exit(1)

# ---------- 1. Get summoner data (Account-V1) ---------------------------------
account_url = f'https://{regional_prefix}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{encoded_name}/{urllib.parse.quote(tagline)}'
account = get_json(account_url)
puuid = account.get('puuid')
if not puuid:
    print('Could not retrieve PUUID for', name)
    sys.exit(1)

# ---------- 2. Get most recent match ID (Match-V5) ----------------------------
match_ids_url = f'https://{regional_prefix}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids?count=1'
match_ids = get_json(match_ids_url)
if not match_ids:
    print('No recent matches found for', name)
    sys.exit(1)
match_id = match_ids[0]

# ---------- 3. Get match details --------------------------------------------
match_url = f'https://{regional_prefix}.api.riotgames.com/lol/match/v5/matches/{match_id}'
match = get_json(match_url)

# Find the participant corresponding to our puuid
participants = match.get('info', {}).get('participants', [])
participant = next((p for p in participants if p.get('puuid') == puuid), None)
if not participant:
    print('Our participant not found in the match data.')
    sys.exit(1)

wins = participant.get('win')
champion = participant.get('championName')
kills = participant.get('kills')
deaths = participant.get('deaths')
assists = participant.get('assists')
duration = match.get('info', {}).get('gameDuration', 0)  # seconds

print(f"Match result: {'win' if wins else 'loss'}")
print(f"Champion: {champion}")
print(f"K/D/A: {kills}/{deaths}/{assists}")
print(f"Duration: {duration//60}m {duration%60}s")

# ---------- 4. Get ranked tier (League-V4) -----------------------------------
rank_url = f'https://{platform_prefix}.api.riotgames.com/lol/league/v4/entries/by-puuid/{puuid}'
positions = get_json(rank_url)
ranked = None
for pos in positions:
    if pos.get('queueType') == 'RANKED_SOLO_5x5':
        ranked = pos
        break
if ranked:
    tier = ranked.get('tier')
    division = ranked.get('rank')
    lp = ranked.get('leaguePoints')
    print(f"Ranked: {tier} {division} ({lp} LP)")
else:
    print('No ranked solo queue data available.')