import lp_tracker

def r(tier, division, lp):
    return {"tier": tier, "division": division, "lp": lp}

CASES = [
    (None, r("GOLD", "II", 10), None),
    (r("GOLD", "II", 10), None, None),
    (r("GOLD", "III", 85), r("GOLD", "II", 5), "DIVISION_UP"),
    (r("IRON", "IV", 0), r("IRON", "III", 0), "DIVISION_UP"),
    (r("GOLD", "I", 90), r("PLATINUM", "IV", 10), "TIER_UP"),
    (r("PLATINUM", "IV", 10), r("GOLD", "I", 85), "DEMOTED"),
    (r("GOLD", "II", 40), r("GOLD", "III", 80), "DEMOTED"),
    (r("GOLD", "II", 40), r("GOLD", "II", 60), None),
    (r("DIAMOND", "I", 90), r("MASTER", "I", 15), "MASTER_PROMO"),
    (r("DIAMOND", "I", 90), {"tier": "MASTER", "lp": 15}, "MASTER_PROMO"),
    (r("DIAMOND", "I", 90), r("MASTER", None, 15), "MASTER_PROMO"),
    (r("MASTER", "I", 480), r("GRANDMASTER", "I", 510), "GRANDMASTER_PROMO"),
    (r("GRANDMASTER", "I", 700), r("CHALLENGER", "I", 760), "CHALLENGER_PROMO"),
    (r("MASTER", "I", 100), r("MASTER", "I", 120), None),
    ({"tier": "MASTER", "lp": 100}, r("MASTER", None, 120), None),
    (r("MASTER", "I", 0), r("DIAMOND", "I", 75), "DEMOTED"),
    (r("GRANDMASTER", "I", 500), r("MASTER", "I", 480), "DEMOTED"),
]

for old, new, want in CASES:
    got = lp_tracker.rank_change_kind(old, new)
    assert got == want, (old, new, want, got)
assert len(CASES) == 17
print("ALL TESTS PASSED")
