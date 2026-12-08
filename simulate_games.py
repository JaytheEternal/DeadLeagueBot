import argparse
import contextlib
import io
import random
import shutil
import socket
import sys
from pathlib import Path

import deadleaguebot
import lp_tracker
import personality
import riot

SIM_DIR = Path(__file__).parent.resolve() / ".sim_tmp"
STAMP = "[SCENARIO] "
BANNER = STAMP + "===== FAKE GAMES FROM simulate_games.py - NOT A LIVE LOG ====="

COMMANDS = ["hello", "damage", "cs", "kp", "vision", "kda", "stats", "rank", "session"]


def blocked(*args, **kwargs):
    raise RuntimeError("SIMULATOR: network call blocked")


def install_fakes():
    riot._load_env = lambda: {}
    riot._get_json = blocked
    riot.get_latest_match_id = blocked
    riot.get_match_summary = blocked
    riot.get_puuid = lambda: "SIM-PUUID"
    socket.create_connection = blocked
    socket.socket.connect = blocked
    SIM_DIR.mkdir(exist_ok=True)
    deadleaguebot.LP_FILE = SIM_DIR / "lp_state.json"


def rank(tier, division, lp):
    return {"tier": tier, "division": division, "lp": lp}


DEFAULT_SUMMARY = {
    "match_id": "SIM",
    "win": True,
    "champion": "Ezreal",
    "kills": 7,
    "deaths": 3,
    "assists": 4,
    "duration": 1800,
    "queue_id": 400,
    "remake": False,
    "surrender": False,
    "cs": 240,
    "cs_per_min": 8.0,
    "damage": 22000,
    "kill_participation": 55,
    "team_kills": 20,
    "vision_score": 25,
    "penta_kills": 0
}


def make_summary(**changes):
    result = DEFAULT_SUMMARY.copy()
    result.update(changes)
    return result


def game(label, summary, old_rank=None, new_rank=None, commands=False, live=False):
    return {
        "label": label,
        "summary": summary,
        "old_rank": old_rank,
        "new_rank": new_rank,
        "commands": commands,
        "live": live
    }


def play_game(bot, name, index, g, clock):
    g["summary"]["match_id"] = "SIM_" + name + "_" + str(index)
    if g["live"]:
        play_live(bot, g)
        return clock

    if g["old_rank"] is None:
        lp_file = deadleaguebot.LP_FILE
        if lp_file.exists():
            lp_file.unlink()
    else:
        lp_tracker.save_last_rank(str(deadleaguebot.LP_FILE), g["old_rank"])
    
    riot.get_ranked_solo = lambda puuid: g["new_rank"]
    
    bot.remember(g["summary"])
    bot.announce(g["summary"], wait_for_rank=True)
    record = bot.record_session(g["summary"])
    if record:
        bot.say(record)
    
    if g["commands"]:
        for c in COMMANDS:
            clock += 11.0
            t = bot.handle_chat("sim_viewer", "!" + c, now=clock)
            if t:
                t.join(5)
    
    return clock


def play_live(bot, g):
    class FakeWatcher:
        def __init__(self, puuid, region, key):
            self.puuid = puuid

        def is_in_game(self):
            print("FAKE SPECTATOR: in game")
            return True

        def wait_for_game_end(self, timeout_seconds=0):
            print("FAKE SPECTATOR: game ended")
            return {"detected": "not_in_game"}

    def fake_summary(match_id, puuid):
        bot.stop_event.set()
        return g["summary"]

    real_watcher = deadleaguebot.game_watcher.GameWatcher
    real_rank = riot.get_ranked_solo
    riot.get_latest_match_id = lambda puuid: g["summary"]["match_id"]
    riot.get_match_summary = fake_summary
    riot.get_ranked_solo = lambda puuid: g["new_rank"]
    deadleaguebot.game_watcher.GameWatcher = FakeWatcher
    bot.riot_api_key = "SIM-KEY"
    try:
        bot.watch_live_game()
    finally:
        deadleaguebot.game_watcher.GameWatcher = real_watcher
        riot.get_ranked_solo = real_rank
        riot.get_latest_match_id = blocked
        riot.get_match_summary = blocked


def run_scenario(name, seed):
    print("=== SCENARIO " + name + " ===")
    deadleaguebot.LP_FILE.unlink(missing_ok=True)
    bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer", dry_run=True, rank_wait=0)
    rng = random.Random(seed)
    bot.picker = personality.LinePicker(choose=rng.choice)
    if name == "rare_egg":
        bot.picker.rare = lambda: True

    clock = 1000.0
    errors = 0
    
    for index, g in enumerate(SCENARIOS[name], 1):
        print("GAME " + str(index) + ": " + g["label"])
        try:
            clock = play_game(bot, name, index, g, clock)
        except Exception as error:
            print("BOT ERROR in game " + str(index) + ": " + type(error).__name__ + ": " + str(error))
            errors += 1
    
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--scenario", default=None)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--emoji", action="store_true")
    args = parser.parse_args(argv)
    
    if args.list:
        for name in SCENARIOS:
            print(name)
        return 0
    
    if args.scenario is not None and args.scenario not in SCENARIOS:
        print("UNKNOWN SCENARIO: " + args.scenario)
        return 2
    
    names = [args.scenario] if args.scenario else list(SCENARIOS)
    install_fakes()
    
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            total = sum(run_scenario(n, args.seed) for n in names)
            print("SCENARIOS RUN: " + str(len(names)) + ", ERRORS: " + str(total))
    finally:
        shutil.rmtree(SIM_DIR, ignore_errors=True)
    
    text = buf.getvalue()
    text = BANNER + "\n" + "".join(STAMP + line for line in text.splitlines(True))
    if args.emoji:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        text = text.encode("ascii", "backslashreplace").decode("unicode_escape")
    
    print(text, end="")
    return 0 if total == 0 else 1


SCENARIOS = {
    "normal_win": [game("win 7/3/4", make_summary())],
    "normal_loss": [game("loss 4/2/5", make_summary(win=False, kills=4, deaths=2, assists=5))],
    "deathless": [game("deathless win 5/0/2", make_summary(win=True, kills=5, deaths=0, assists=2))],
    "big_kda": [game("big KDA win 8/2/2", make_summary(win=True, kills=8, deaths=2, assists=2))],
    "rough_game": [game("rough loss 3/10/8", make_summary(win=False, kills=3, deaths=10, assists=8))],
    "remake": [game("remake", make_summary(remake=True, duration=185))],
    "win_streak": [
        game("win 1", make_summary(win=True, kills=7, deaths=3, assists=4)),
        game("win 2", make_summary(win=True, kills=7, deaths=3, assists=4)),
        game("win 3", make_summary(win=True, kills=7, deaths=3, assists=4)),
        game("win 4", make_summary(win=True, kills=7, deaths=3, assists=4))
    ],
    "loss_streak": [
        game("loss 1", make_summary(win=False, kills=4, deaths=2, assists=5)),
        game("loss 2", make_summary(win=False, kills=4, deaths=2, assists=5)),
        game("loss 3", make_summary(win=False, kills=4, deaths=2, assists=5)),
        game("win, streak broken", make_summary(win=True, kills=7, deaths=3, assists=4))
    ],
    "remake_in_streak": [
        game("loss 1", make_summary(win=False, kills=4, deaths=2, assists=5)),
        game("loss 2", make_summary(win=False, kills=4, deaths=2, assists=5)),
        game("loss 3", make_summary(win=False, kills=4, deaths=2, assists=5)),
        game("remake", make_summary(remake=True, duration=185)),
        game("loss 4", make_summary(win=False, kills=4, deaths=2, assists=5))
    ],
    "pentakill": [game("pentakill win 22/4/9", make_summary(win=True, kills=22, deaths=4, assists=9, penta_kills=1))],
    "perfect_game": [game("perfect win 9/0/12", make_summary(win=True, kills=9, deaths=0, assists=12))],
    "promotion_division": [game("Gold III 85 -> Gold II 5", make_summary(queue_id=420), old_rank=rank("GOLD", "III", 85), new_rank=rank("GOLD", "II", 5))],
    "promotion_tier": [game("Gold I 90 -> Platinum IV 10", make_summary(queue_id=420), old_rank=rank("GOLD", "I", 90), new_rank=rank("PLATINUM", "IV", 10))],
    "demotion": [game("Platinum IV 10 -> Gold I 85", make_summary(win=False, kills=4, deaths=2, assists=5, queue_id=420), old_rank=rank("PLATINUM", "IV", 10), new_rank=rank("GOLD", "I", 85))],
    "rare_egg": [game("win 7/3/4 (rare egg roll)", make_summary())],
    "apex_promo_master": [game("Diamond I 90 -> Master 15", make_summary(queue_id=420), old_rank=rank("DIAMOND", "I", 90), new_rank=rank("MASTER", "I", 15))],
    "apex_promo_grandmaster": [game("Master 480 -> Grandmaster 510", make_summary(queue_id=420), old_rank=rank("MASTER", "I", 480), new_rank=rank("GRANDMASTER", "I", 510))],
    "apex_promo_challenger": [game("Grandmaster 700 -> Challenger 760", make_summary(queue_id=420), old_rank=rank("GRANDMASTER", "I", 700), new_rank=rank("CHALLENGER", "I", 760))],
    "apex_lp_gain": [game("Master 100 -> Master 120", make_summary(queue_id=420), old_rank=rank("MASTER", "I", 100), new_rank=rank("MASTER", "I", 120))],
    "apex_demotion": [game("Master 0 -> Diamond I 75", make_summary(win=False, kills=4, deaths=2, assists=5, queue_id=420), old_rank=rank("MASTER", "I", 0), new_rank=rank("DIAMOND", "I", 75))],
    "apex_drop_gm": [game("Grandmaster 500 -> Master 480", make_summary(win=False, kills=4, deaths=2, assists=5, queue_id=420), old_rank=rank("GRANDMASTER", "I", 500), new_rank=rank("MASTER", "I", 480))],
    "apex_no_division": [
        game("Master, no division key", make_summary(queue_id=420), old_rank=rank("DIAMOND", "I", 90), new_rank={"tier": "MASTER", "lp": 15}),
        game("Master, division I", make_summary(queue_id=420), old_rank=rank("DIAMOND", "I", 90), new_rank=rank("MASTER", "I", 15)),
        game("Master, division None", make_summary(queue_id=420), old_rank=rank("DIAMOND", "I", 90), new_rank=rank("MASTER", None, 15))
    ],
    "commands": [
        game("high stats", make_summary(win=True, kills=15, deaths=2, assists=10, damage=35000, cs=280, cs_per_min=9.3, kill_participation=75, vision_score=45), commands=True, new_rank=rank("GOLD", "II", 40)),
        game("low stats", make_summary(win=False, kills=1, deaths=8, assists=3, damage=8000, cs=120, cs_per_min=4.0, kill_participation=30, vision_score=10), commands=True, new_rank=rank("GOLD", "II", 40)),
        game("middle stats", make_summary(), commands=True, new_rank=rank("GOLD", "II", 40))
    ],
    "live_watcher": [game("live game ends, watcher announces perfect win 9/0/12", make_summary(win=True, kills=9, deaths=0, assists=12), live=True)]
}


if __name__ == "__main__":
    sys.exit(main())
