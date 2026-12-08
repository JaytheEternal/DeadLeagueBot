import personality

def s(k, d, a, win=True, **more):
    base = {"kills": k, "deaths": d, "assists": a, "win": win, "remake": False,
            "cs_per_min": 6.0, "vision_score": 25, "kill_participation": 50, "damage": 20000}
    base.update(more)
    return base

EGG_CASES = [
    (s(22, 4, 9, penta_kills=1), "PENTAKILL"),
    (s(9, 0, 12, win=False, penta_kills=2), "PENTAKILL"),
    (s(9, 0, 12), "PERFECT"),
    (s(9, 0, 12), "PERFECT"),
    (s(5, 0, 4), None),
    (s(9, 0, 12, win=False), None),
    (s(7, 3, 4), None),
]
for summary, want in EGG_CASES:
    got = personality.egg_pool(summary)
    assert got == want, (summary, want, got)
assert personality.egg_pool({"kills": 9, "deaths": 0, "assists": 12, "win": True}) == "PERFECT"

TAIL_CASES = [
    (s(10, 2, 0), "kda", "KDA_HIGH"),
    (s(9, 2, 0), "kda", None),
    (s(1, 8, 3), "kda", "KDA_LOW"),
    (s(4, 0, 1), "kda", "KDA_HIGH"),
    (s(2, 0, 2), "kda", "KDA_HIGH"),
    (s(0, 0, 0), "kda", None),
    (s(3, 4, 1), "kda", None),
    (s(7, 3, 4, cs_per_min=8.0), "cs", "CS_HIGH"),
    (s(7, 3, 4, cs_per_min=4.9), "cs", "CS_LOW"),
    (s(7, 3, 4, cs_per_min=5.0), "cs", None),
    (s(7, 3, 4, vision_score=40), "vision", "VISION_HIGH"),
    (s(7, 3, 4, vision_score=14), "vision", "VISION_LOW"),
    (s(7, 3, 4, vision_score=15), "vision", None),
    (s(7, 3, 4, kill_participation=70), "kp", "KP_HIGH"),
    (s(7, 3, 4, kill_participation=34), "kp", "KP_LOW"),
    (s(7, 3, 4, kill_participation=69), "kp", None),
    (s(7, 3, 4, damage=30000), "damage", "DAMAGE_HIGH"),
    (s(7, 3, 4, damage=9999), "damage", "DAMAGE_LOW"),
    (s(7, 3, 4, damage=10000), "damage", None),
    (s(15, 1, 10, damage=35000), "stats", None),
    (s(15, 1, 10, remake=True), "kda", None),
    (s(7, 3, 4, remake=True, vision_score=50), "vision", None),
]
for summary, name, want in TAIL_CASES:
    got = personality.stat_tail_pool(summary, name)
    assert got == want, (name, summary, want, got)

SIZES = {"HELLO": 18,"TIER_UP": 3, "DIVISION_UP": 3, "DEMOTED": 3, "MASTER_PROMO": 2,
         "GRANDMASTER_PROMO": 2, "CHALLENGER_PROMO": 2, "PENTAKILL": 3, "PERFECT": 3, "RARE_EGG": 6,
         "KDA_HIGH": 1, "KDA_LOW": 1, "CS_HIGH": 1, "CS_LOW": 1, "VISION_HIGH": 1, "VISION_LOW": 1,
         "KP_HIGH": 1, "KP_LOW": 1, "DAMAGE_HIGH": 1, "DAMAGE_LOW": 1}
for name, size in SIZES.items():
    pool = getattr(personality, name)
    assert len(pool) == size, (name, len(pool))
    assert personality.POOLS[name] is pool, name
for line in personality.PENTAKILL:
    assert line.startswith("\U0001F4A5\U0001F4A5 PENTAKILL "), line
for line in personality.PERFECT:
    assert line.startswith("\U0001F4A5\U0001F4A5 PERFECT GAME "), line
for line in personality.RARE_EGG:
    assert line.startswith("\U0001F48E RARE \U0001F48E "), line
for line in personality.MASTER_PROMO:
    assert "lowmastas" in line, line
assert personality.HELLO[0] == "Hello! o7", personality.HELLO[0]

first = lambda xs: xs[0]
p = personality.LinePicker(choose=first)
assert [p.rare() for i in range(200)].count(True) == 0
p2 = personality.LinePicker(choose=first, rare=lambda: True)
assert p2.rare() is True
assert personality.RARE_ODDS == 50
print("ALL TESTS PASSED")
