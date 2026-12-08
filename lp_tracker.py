"""
LP tracker utilities.
"""

import json
import os

TIER_ORDER = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"]
DIVISION_ORDER = ["IV", "III", "II", "I"]

def rank_points(rank):
    """Return integer points for a rank dict.
    For IRON through DIAMOND, formula: tier_index*400 + division_index*100 + lp.
    For MASTER, GRANDMASTER, CHALLENGER: 2800 + lp.
    """
    tier = rank["tier"]
    lp = rank["lp"]
    if tier in ("MASTER", "GRANDMASTER", "CHALLENGER"):
        return 2800 + lp
    tier_index = TIER_ORDER.index(tier)
    division_index = DIVISION_ORDER.index(rank["division"])
    return tier_index * 400 + division_index * 100 + lp

def describe_change(old, new):
    """Return a string describing the change from old to new rank.
    """
    if old is None:
        return ""
    change = rank_points(new) - rank_points(old)
    sign = "+" if change >= 0 else "-"
    abs_change = abs(change)
    text = f"{sign}{abs_change} LP"
    # determine if tier or division changed
    def tier_div(rank):
        if rank["tier"] in APEX_TIERS:
            return rank["tier"], None
        return rank["tier"], rank.get("division")
    old_tier, old_div = tier_div(old)
    new_tier, new_div = tier_div(new)
    if old_tier != new_tier or (old_div != new_div):
        # decide promoted or demoted
        # higher tier/div considered higher rank
        def rank_value(t,d):
            t_index = TIER_ORDER.index(t)
            d_index = DIVISION_ORDER.index(d) if d else -1
            return t_index, d_index
        old_val = rank_value(old_tier, old_div)
        new_val = rank_value(new_tier, new_div)
        if new_val > old_val:
            direction = "promoted"
        else:
            direction = "demoted"
        if new_tier in APEX_TIERS or not new_div:
            text += f" ({direction} to {new_tier.title()})"
        else:
            text += f" ({direction} to {new_tier.title()} {new_div})"
    return text

APEX_TIERS = ("MASTER", "GRANDMASTER", "CHALLENGER")


def rank_change_kind(old, new):
    if not old or not new:
        return None
    old_t = TIER_ORDER.index(old["tier"])
    new_t = TIER_ORDER.index(new["tier"])
    if new_t > old_t:
        if new["tier"] in APEX_TIERS:
            return new["tier"] + "_PROMO"
        return "TIER_UP"
    if new_t < old_t:
        return "DEMOTED"
    if new["tier"] in APEX_TIERS:
        return None
    old_d = DIVISION_ORDER.index(old["division"])
    new_d = DIVISION_ORDER.index(new["division"])
    if new_d > old_d:
        return "DIVISION_UP"
    if new_d < old_d:
        return "DEMOTED"
    return None


def save_last_rank(path, rank):

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(rank, f)

def load_last_rank(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = f.read()
            if not data.strip():
                return None
            return json.loads(data)
    except Exception:
        return None
