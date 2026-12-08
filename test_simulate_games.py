import contextlib
import io
import os

import personality
import riot
import simulate_games

FOLDER = os.path.dirname(os.path.abspath(__file__))
NAMES = ["normal_win", "normal_loss", "deathless", "big_kda", "rough_game", "remake",
         "win_streak", "loss_streak", "remake_in_streak", "pentakill", "perfect_game",
         "promotion_division", "promotion_tier", "demotion", "rare_egg",
         "apex_promo_master", "apex_promo_grandmaster", "apex_promo_challenger",
         "apex_lp_gain", "apex_demotion", "apex_drop_gm", "apex_no_division", "commands", "live_watcher"]
failures = []


def esc(text):
    return text.encode("ascii", "backslashreplace").decode("ascii")


def run(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = simulate_games.main(args)
    return code, buf.getvalue()


def check(name, ok):
    if not ok:
        failures.append(name)


def any_line(pool, out, n=None):
    for line in pool:
        if n is not None:
            line = line.replace("{n}", str(n))
        if esc(line) in out:
            return True
    return False

# 1. --list
code, out = run(["--list"])
check("list code", code == 0)
check("list names", out.split() == NAMES)

# 2. every scenario runs clean
OUTS = {}
for name in NAMES:
    code, out = run(["--scenario", name, "--seed", "1"])
    OUTS[name] = out
    check(name + " code", code == 0)
    check(name + " errors", "SCENARIOS RUN: 1, ERRORS: 0" in out)
    games = sum(1 for line in out.splitlines() if line.startswith("[SCENARIO] GAME "))
    check(name + " dry-run lines", out.count("DRY-RUN: ") >= games and games >= 1)

# 3. reaction pools
check("normal_win pool", any_line(personality.WIN_DEFAULT, OUTS["normal_win"]))
check("normal_loss pool", any_line(personality.LOSS_COMFORT, OUTS["normal_loss"]))
check("deathless pool", any_line(personality.DEATHLESS, OUTS["deathless"]))
check("big_kda pool", any_line(personality.BIG_KDA, OUTS["big_kda"]))
check("rough_game pool", any_line(personality.ROUGH, OUTS["rough_game"]))
check("remake pool", any_line(personality.REMAKE, OUTS["remake"]))

# 4. streak pools
check("win_streak pool 3", any_line(personality.WIN_STREAK, OUTS["win_streak"], "3"))
check("win_streak pool 4", any_line(personality.WIN_STREAK, OUTS["win_streak"], "4"))
check("loss_streak pool 3", any_line(personality.LOSS_STREAK, OUTS["loss_streak"], "3"))
check("streak_broken check loss_streak 3", any_line(personality.STREAK_BROKEN, OUTS["loss_streak"], "3"))
check("remake_in_streak pool 3", any_line(personality.LOSS_STREAK, OUTS["remake_in_streak"], "3"))
check("remake_in_streak pool 4", any_line(personality.LOSS_STREAK, OUTS["remake_in_streak"], "4"))

# 5. LP change text
check("promotion_division LP", "+20 LP (promoted to Gold II)" in OUTS["promotion_division"])
check("promotion_tier LP", "+20 LP (promoted to Platinum IV)" in OUTS["promotion_tier"])
check("demotion LP", "-25 LP (demoted to Gold I)" in OUTS["demotion"])
check("apex_promo_master LP", "+25 LP (promoted to Master)" in OUTS["apex_promo_master"])
check("apex_promo_grandmaster LP", "+30 LP (promoted to Grandmaster)" in OUTS["apex_promo_grandmaster"])
check("apex_promo_challenger LP", "+60 LP (promoted to Challenger)" in OUTS["apex_promo_challenger"])
check("apex_demotion LP", "-25 LP (demoted to Diamond I)" in OUTS["apex_demotion"])
check("apex_drop_gm LP", "-20 LP (demoted to Master)" in OUTS["apex_drop_gm"])
check("apex_lp_gain no promotion text", "+20 LP" in OUTS["apex_lp_gain"] and "promoted" not in OUTS["apex_lp_gain"] and "demoted" not in OUTS["apex_lp_gain"])

# 6. apex_no_division posts all 3 games with the tier only
out = OUTS["apex_no_division"]
check("apex_no_division LP change", out.count("+25 LP (promoted to Master)") == 3)
check("apex_no_division rank text", out.count("Ranked Solo: Master (15 LP)") == 3)
check("apex_no_division no None", "Master None" not in out and "Master I (" not in out)
check("apex_no_division games count", out.count("GAME ") == 3)
check("apex_no_division master line", any_line(personality.MASTER_PROMO, out))

# 7. commands
out = OUTS["commands"]
check("commands hello line", any_line(personality.HELLO, out))
check("commands ranked solo", "Ranked Solo: Gold II (40 LP)" in out)
check("commands no fetch error", "Couldn't fetch" not in out)

# 7b. batch B pools
check("pentakill pool", any_line(personality.PENTAKILL, OUTS["pentakill"]))
check("perfect pool", any_line(personality.PERFECT, OUTS["perfect_game"]))
check("rare egg pool", any_line(personality.RARE_EGG, OUTS["rare_egg"]))
check("no rare egg by default", not any_line(personality.RARE_EGG, OUTS["normal_win"]))
check("division up pool", any_line(personality.DIVISION_UP, OUTS["promotion_division"]))
check("tier up pool", any_line(personality.TIER_UP, OUTS["promotion_tier"]))
check("demoted pool", any_line(personality.DEMOTED, OUTS["demotion"]))
check("master promo pool", any_line(personality.MASTER_PROMO, OUTS["apex_promo_master"]))
check("grandmaster promo pool", any_line(personality.GRANDMASTER_PROMO, OUTS["apex_promo_grandmaster"]))
check("challenger promo pool", any_line(personality.CHALLENGER_PROMO, OUTS["apex_promo_challenger"]))
check("apex demoted pool", any_line(personality.DEMOTED, OUTS["apex_demotion"]))
check("gm drop demoted pool", any_line(personality.DEMOTED, OUTS["apex_drop_gm"]))
RANK_POOLS = (personality.TIER_UP + personality.DIVISION_UP + personality.DEMOTED + personality.MASTER_PROMO
              + personality.GRANDMASTER_PROMO + personality.CHALLENGER_PROMO)
check("apex lp gain no rank line", not any_line(RANK_POOLS, OUTS["apex_lp_gain"]))
for pool_name in ["KDA_HIGH", "CS_HIGH", "VISION_HIGH", "KP_HIGH", "DAMAGE_HIGH",
                  "KDA_LOW", "CS_LOW", "VISION_LOW", "KP_LOW", "DAMAGE_LOW"]:
    check("commands tail " + pool_name, any_line(personality.POOLS[pool_name], OUTS["commands"]))
remake_record = "[SCENARIO] DRY-RUN: " + esc(riot.format_session_record(0, 3, 1))
check("remake in streak no streak line", remake_record in OUTS["remake_in_streak"].splitlines())
check("live watcher saw the game end", "FAKE SPECTATOR: game ended" in OUTS["live_watcher"])
check("live watcher announced", "Watcher: new match announced." in OUTS["live_watcher"])
check("live watcher perfect pool", any_line(personality.PERFECT, OUTS["live_watcher"]))

# 8. same seed, same output; temp folder removed; network blocked
a = run(["--scenario", "win_streak", "--seed", "7"])
b = run(["--scenario", "win_streak", "--seed", "7"])
check("same seed same output", a == b)
temp_path = os.path.join(FOLDER, ".sim_tmp")
check("temp folder removed", not os.path.exists(temp_path))
blocked = False
try:
    riot._get_json("https://example.invalid/x")
except Exception:
    blocked = True
check("network blocked", blocked)

# 9. unknown scenario
code, out = run(["--scenario", "nope"])
check("unknown scenario code", code == 2)
check("unknown scenario text", "UNKNOWN SCENARIO: nope" in out)

# 10. full run
code, out = run(["--seed", "1"])
check("full run scenarios count", "SCENARIOS RUN: 24, ERRORS: 0" in out)
check("full run code correct", code == 0)
check("full run scenario lines", out.count("=== SCENARIO ") == 24)

# 11. every output line carries the SCENARIO stamp
BANNER = "[SCENARIO] ===== FAKE GAMES FROM simulate_games.py - NOT A LIVE LOG ====="
full_lines = out.splitlines()
check("stamp banner first", len(full_lines) > 0 and full_lines[0] == BANNER)
check("stamp every line", all(line.startswith("[SCENARIO] ") for line in full_lines if line.strip()))
check("stamp last line", len(full_lines) > 0 and full_lines[-1] == "[SCENARIO] SCENARIOS RUN: 24, ERRORS: 0")
check("stamp live watcher", any(line.startswith("[SCENARIO] ") and "Watcher: new match announced." in line for line in OUTS["live_watcher"].splitlines()))
code, emoji_out = run(["--scenario", "normal_win", "--emoji"])
check("stamp emoji code", code == 0)
check("stamp emoji every line", all(line.startswith("[SCENARIO] ") for line in emoji_out.splitlines() if line.strip()))
code, list_out = run(["--list"])
check("list not stamped", "[SCENARIO]" not in list_out and list_out.splitlines()[0] == "normal_win")
code, bad_out = run(["--scenario", "nope"])
check("unknown not stamped", "[SCENARIO]" not in bad_out)

if failures:
    print("FAILED: " + ", ".join(failures))
    raise SystemExit(1)
print("ALL TESTS PASSED")
