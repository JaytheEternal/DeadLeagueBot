# Offline tests for riot.kda_ratio_text and format_stat kda.
import riot


def summary(champion, kills, deaths, assists, cs, cs_per_min, damage, kp, duration, vision_score, team_kills):
    return {
        "champion": champion,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "cs": cs,
        "cs_per_min": cs_per_min,
        "damage": damage,
        "kill_participation": kp,
        "duration": duration,
        "vision_score": vision_score,
        "team_kills": team_kills,
    }


# Test kda_ratio_text with deaths > 0
assert riot.kda_ratio_text(5, 2, 7) == "KDA 6.00", riot.kda_ratio_text(5, 2, 7)
assert riot.kda_ratio_text(1, 3, 0) == "KDA 0.33", riot.kda_ratio_text(1, 3, 0)
assert riot.kda_ratio_text(10, 1, 5) == "KDA 15.00", riot.kda_ratio_text(10, 1, 5)

# Test kda_ratio_text with deaths == 0 (perfect KDA)
assert riot.kda_ratio_text(3, 0, 4) == "Perfect KDA", riot.kda_ratio_text(3, 0, 4)
assert riot.kda_ratio_text(0, 0, 0) == "Perfect KDA", riot.kda_ratio_text(0, 0, 0)
assert riot.kda_ratio_text(15, 0, 8) == "Perfect KDA", riot.kda_ratio_text(15, 0, 8)

# Test format_stat with kda (full line with middle dot)
text = riot.format_stat(summary("Ahri", 5, 2, 7, 121, 3.3, 6145, 14, 2219, 42, 15), "kda")
assert text == "Last game (Ahri): 5/2/7 %s KDA 6.00" % chr(0xB7), text

# Test format_stat with kda and perfect KDA
text = riot.format_stat(summary("Ezreal", 3, 0, 4, 237, 8.3, 25183, 32, 1722, 123, 25), "kda")
assert text == "Last game (Ezreal): 3/0/4 %s Perfect KDA" % chr(0xB7), text

# Test format_stat with kda and low ratio
text = riot.format_stat(summary("Mel", 1, 7, 5, 231, 9.2, 11870, 33, 2123, 87, 32), "kda")
assert text == "Last game (Mel): 1/7/5 %s KDA 0.86" % chr(0xB7), text

print("ALL TESTS PASSED")