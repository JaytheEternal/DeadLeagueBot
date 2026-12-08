import personality
CASES = [
    (5, 0, 7, True, "DEATHLESS"),
    (0, 0, 3, False, "DEATHLESS"),
    (2, 0, 0, True, "WIN_DEFAULT"),
    (1, 0, 1, False, "LOSS_COMFORT"),
    (8, 2, 2, True, "BIG_KDA"),
    (4, 2, 5, False, "LOSS_COMFORT"),
    (12, 10, 40, True, "BIG_KDA"),
    (3, 10, 8, False, "ROUGH"),
    (3, 9, 8, False, "LOSS_COMFORT"),
    (6, 12, 4, True, "ROUGH"),
    (7, 3, 4, True, "WIN_DEFAULT"),
]
for k, d, a, win, want in CASES:
    got = personality.reaction_pool({"kills": k, "deaths": d, "assists": a, "win": win})
    assert got == want, (k, d, a, win, want, got)
assert len(CASES) == 11
print("ALL TESTS PASSED")
