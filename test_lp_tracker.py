import json

# Test script
import lp_tracker

# Helper to create rank dict

def r(tier, div, lp):
    return {"tier": tier, "division": div, "lp": lp}

assert lp_tracker.describe_change(r("GOLD","IV",56), r("GOLD","IV",77)) == "+21 LP"
assert lp_tracker.describe_change(r("GOLD","IV",56), r("GOLD","IV",38)) == "-18 LP"
assert lp_tracker.describe_change(r("GOLD","IV",56), r("GOLD","IV",56)) == "+0 LP"
assert lp_tracker.describe_change(r("GOLD","IV",90), r("GOLD","III",10)) == "+20 LP (promoted to Gold III)"
assert lp_tracker.describe_change(r("GOLD","III",5), r("GOLD","IV",85)) == "-20 LP (demoted to Gold IV)"
assert lp_tracker.describe_change(r("GOLD","I",80), r("PLATINUM","IV",10)) == "+30 LP (promoted to Platinum IV)"
assert lp_tracker.describe_change(None, r("GOLD","IV",56)) == ""

# Test save/load
path = "temp_rank.json"
lp_tracker.save_last_rank(path, r("GOLD","IV",56))
assert lp_tracker.load_last_rank(path) == r("GOLD","IV",56)
import os
os.remove(path)

# Loading non-existent
assert lp_tracker.load_last_rank("nonexistent.json") is None

print("ALL TESTS PASSED")
