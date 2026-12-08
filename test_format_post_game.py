# Offline tests for riot.format_post_game (no network).
import riot


def summary(win, champion, kills, deaths, assists, kp, duration, cs, cs_per_min, damage):
    return {
        "win": win,
        "champion": champion,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "kill_participation": kp,
        "duration": duration,
        "cs": cs,
        "cs_per_min": cs_per_min,
        "damage": damage,
    }


def rank(tier, division, lp):
    return {"tier": tier, "division": division, "lp": lp}


# Normal WIN (live game 7)
text = riot.format_post_game(summary(True, "Cassiopeia", 0, 3, 5, 14, 2219, 121, 3.3, 6145))
assert text == "\U0001F3C6 WIN as Cassiopeia \u00b7 0/3/5 \u00b7 KP 14% \u00b7 36m 59s \u00b7 121 CS (3.3/min) \u00b7 6,145 dmg", text

# Normal LOSS (live game 5)
text = riot.format_post_game(summary(False, "Mel", 5, 2, 1, 27, 1513, 231, 9.2, 11870))
assert text == "\U0001F480 LOSS as Mel \u00b7 5/2/1 \u00b7 KP 27% \u00b7 25m 13s \u00b7 231 CS (9.2/min) \u00b7 11,870 dmg", text

# Ranked LOSS (live game 3)
text = riot.format_post_game(summary(False, "Yunara", 1, 7, 5, 33, 2123, 257, 7.3, 6868), rank("GOLD", "IV", 46))
assert text == "\U0001F480 LOSS as Yunara \u00b7 1/7/5 \u00b7 KP 33% \u00b7 35m 23s \u00b7 257 CS (7.3/min) \u00b7 6,868 dmg \u00b7 Ranked Solo: Gold IV (46 LP)", text

# Ranked WIN (deliberate fixture: game 6 stats with a made-up rank)
text = riot.format_post_game(summary(True, "Ezreal", 5, 1, 9, 32, 1722, 237, 8.3, 25183), rank("GOLD", "IV", 65))
assert text == "\U0001F3C6 WIN as Ezreal \u00b7 5/1/9 \u00b7 KP 32% \u00b7 28m 42s \u00b7 237 CS (8.3/min) \u00b7 25,183 dmg \u00b7 Ranked Solo: Gold IV (65 LP)", text

# Worst-case length: long name, long game, big numbers, high rank
text = riot.format_post_game(summary(True, "Nunu & Willump", 30, 20, 40, 100, 3959, 650, 9.9, 150000), rank("GRANDMASTER", "I", 1234))
assert text == "\U0001F3C6 WIN as Nunu & Willump \u00b7 30/20/40 \u00b7 KP 100% \u00b7 65m 59s \u00b7 650 CS (9.9/min) \u00b7 150,000 dmg \u00b7 Ranked Solo: Grandmaster (1234 LP)", text
assert len(text) <= 300, len(text)

# FF loss before 25:00 (FF15 at 945 s)
s = summary(False, "Mel", 5, 2, 1, 27, 945, 231, 9.2, 11870)
s["surrender"] = True
text = riot.format_post_game(s)
assert text == "\U0001F480 LOSS as Mel \u00b7 \U0001F3F3\uFE0F FF at 15m \u00b7 5/2/1 \u00b7 KP 27% \u00b7 15m 45s \u00b7 231 CS (9.2/min) \u00b7 11,870 dmg", text

# WIN because the other team surrendered before 25:00
s = summary(True, "Ezreal", 5, 1, 9, 32, 1335, 237, 8.3, 25183)
s["surrender"] = True
text = riot.format_post_game(s)
assert text == "\U0001F3C6 WIN as Ezreal \u00b7 \U0001F3F3\uFE0F they FF'd at 22m \u00b7 5/1/9 \u00b7 KP 32% \u00b7 22m 15s \u00b7 237 CS (8.3/min) \u00b7 25,183 dmg", text

# Surrender at exactly 25:00 or later: no tag
s = summary(False, "Mel", 5, 2, 1, 27, 1500, 231, 9.2, 11870)
s["surrender"] = True
text = riot.format_post_game(s)
assert text == "\U0001F480 LOSS as Mel \u00b7 5/2/1 \u00b7 KP 27% \u00b7 25m 0s \u00b7 231 CS (9.2/min) \u00b7 11,870 dmg", text

# Remake: its own line, never WIN/LOSS
text = riot.format_remake(summary(True, "Yone", 0, 0, 0, 0, 145, 3, 1.2, 150))
assert text == "\U0001F504 REMAKE as Yone \u00b7 2m 25s \u00b7 nobody's fault, nothing counts", text

# summarize_match reads both ending flags from Riot's data
match = {"metadata": {"matchId": "NA1_1"}, "info": {"gameDuration": 945, "queueId": 400, "participants": [{"puuid": "me", "teamId": 100, "win": False, "championName": "Mel", "gameEndedInSurrender": True, "gameEndedInEarlySurrender": False}]}}
s = riot.summarize_match(match, "me")
assert s["surrender"] is True, s
assert s["remake"] is False, s

# !stats on a remake
s = summary(True, "Yone", 0, 0, 0, 0, 145, 3, 1.2, 150)
s["remake"] = True
assert riot.format_stat(s, "stats") == riot.format_remake(s), "stats on remake should equal format_remake"
assert "WIN" not in riot.format_stat(s, "stats"), "stats on remake should not contain WIN"
assert "LOSS" not in riot.format_stat(s, "stats"), "stats on remake should not contain LOSS"

# Normal game: !stats still calls format_post_game
s = summary(True, "Cassiopeia", 0, 3, 5, 14, 2219, 121, 3.3, 6145)
assert riot.format_stat(s, "stats") == riot.format_post_game(s), "stats on normal game should equal format_post_game"

# Guard: no chat message may contain a literal backslash (catches doubled escapes in code AND test)
assert chr(92) not in riot.format_remake(summary(True, "Yone", 0, 0, 0, 0, 145, 3, 1.2, 150)) + riot.format_post_game(summary(True, "Ezreal", 5, 1, 9, 32, 1335, 237, 8.3, 25183)), "literal backslash in a chat message"

print("ALL TESTS PASSED")