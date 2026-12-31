from datetime import date
from tracker import extras, journey


def ev(d, name, venue, addr, opps, status="past", age="TLS", games=None):
    y, m, dd = map(int, d.split("-"))
    return {"_start": date(y, m, dd), "_status": status, "name": name, "venue": venue, "address": addr, "age_group": age,
            "_date_label": d, "_did": "x", "games": games or [],
            "matches": [{"opponent": o, "result": r, "role": "play"} for o, r in opps]}


def test_journey_counts_and_cards(tmp_path, monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    (tmp_path / "geo_cache.json").write_text('{"Newmarket": [44.0592, -79.4613]}')
    ts = [ev("2024-11-16", "4v4 Girls Provincial Cup", "Gym A", "1 A St, Newmarket, ON", [("Storm", "W 2-0"), ("Ice", "L 1-2")], age="4v4"),
          ev("2025-11-15", "TLS Girls Provincial Cup", "Gym A", "1 A St, Newmarket, ON", [("Storm", "L 0-2")]),
          ev("2027-01-24", "TLS Girls D1 McGregor Cup", "Gym B", "2 B St, Newmarket, ON", [], status="upcoming")]
    j = journey.build(ts, {}, date(2026, 12, 30), tmp_path)
    assert dict((l, v) for v, l in j["views"][0]["totals"])["sets played"] == 7
    assert [v["label"] for v in j["views"]] == ["All time", "2025–26", "2024–25"] and [y["year"] for y in j["seasons"]] == [2025, 2024]
    assert dict((l, v) for v, l in j["views"][1]["totals"])["new opponents"] == 0
    assert [(v["name"], v["visits"], v["upcoming"]) for v in j["views"][0]["stamps"]] == [("Gym A", 2, False), ("Gym B", 0, True)]
    assert j["views"][0]["milestones"][0]["title"] == "Where it started" and "W 2-0" not in str(j["views"][0]["card"])
    assert '"2", "matches"' in ts[0]["_card"]


def test_watch_last_time_and_end_estimate():
    g = [{"opponent": "Storm Tsunami", "url": "https://youtu.be/x"}]
    old = ev("2026-02-21", "TLS Bugarski", "Gym", None, [("Storm Tsunami", "L 0-2")], games=g)
    m = extras.last_meeting(extras.history([old]), "Storm Tsunami", date(2027, 1, 24))
    assert m["video"] == "https://youtu.be/x" and m["label"] == "Feb 21, 2026"
    assert journey.est_end({"matches": [{"time": "09:00"}, {"time": "then"}], "live": {"bracket": [{"when": "1:30pm"}]}}) == "2:45 pm"
