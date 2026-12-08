import riot

def match(**player_extra):
    player = {"puuid": "me", "teamId": 100, "kills": 5, "deaths": 1, "assists": 3,
              "win": True, "championName": "Ahri", "totalMinionsKilled": 200,
              "neutralMinionsKilled": 10, "totalDamageDealtToChampions": 21000, "visionScore": 22}
    player.update(player_extra)
    other = {"puuid": "x", "teamId": 100, "kills": 3}
    return {"metadata": {"matchId": "NA1_1"},
            "info": {"gameDuration": 1800, "queueId": 420, "participants": [player, other]}}

s1 = riot.summarize_match(match(pentaKills=2), "me")
assert s1["penta_kills"] == 2, s1
s2 = riot.summarize_match(match(), "me")
assert s2["penta_kills"] == 0, s2
s3 = riot.summarize_match(match(pentaKills=0), "me")
assert s3["penta_kills"] == 0, s3
assert s1["kills"] == 5 and s1["champion"] == "Ahri" and s1["queue_id"] == 420, s1
assert s1["kill_participation"] == 100, s1
assert s1["cs"] == 210 and s1["damage"] == 21000, s1
print("ALL TESTS PASSED")
