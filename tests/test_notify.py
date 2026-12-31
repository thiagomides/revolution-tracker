from datetime import date
from tracker import notify

TODAY = date(2026, 12, 20)
BASE = {"name": "TLS Girls D1 McGregor Cup", "division": None, "start": "2027-01-23", "end": "2027-01-24",
        "first_match": None, "venue": None, "address": None, "matches": []}


def test_venue_day_and_schedule_posted():
    new = {**BASE, "division": "Trillium G", "start": "2027-01-24", "end": "2027-01-24", "first_match": "09:00",
           "venue": "Huron Heights SS", "address": "40 Huron Heights Dr, Newmarket, ON L3Y 3J9",
           "matches": [{"time": "09:00", "court": "Court 2", "opponent": "YRV Crush", "role": "play"},
                       {"time": "then", "court": "Court 2", "opponent": "Humana Glow", "role": "play"}]}
    [a] = notify.diff({"x": BASE}, {"x": new}, TODAY)
    assert "Sun Jan 24" in a["title"]
    assert "Venue posted: Huron Heights SS, Newmarket" in a["body"]
    assert "Day confirmed: Sun Jan 24" in a["body"]
    assert "Tier posted: Trillium G" in a["body"]
    assert "Schedule is out:\n09:00 – vs YRV Crush (Court 2)\nthen – vs Humana Glow" in a["body"]


def test_scores_and_past_events_do_not_alert():
    m = [{"time": "09:00", "court": "Court 1", "opponent": "A", "role": "play"}]
    old = {**BASE, "venue": "X", "matches": m}
    new = {**old, "matches": [{**m[0], "result": "W 2-0"}]}
    assert notify.diff({"x": old}, {"x": new}, TODAY) == []
    past = {**BASE, "start": "2026-12-12", "end": "2026-12-12"}
    assert notify.diff({"p": past}, {"p": {**past, "venue": "Y"}}, TODAY) == []


def test_old_state_without_division_is_quiet():
    old = {k: v for k, v in BASE.items() if k != "division"}
    assert notify.diff({"x": old}, {"x": {**BASE, "division": "Trillium F"}}, TODAY) == []


def test_updates_log(tmp_path, monkeypatch):
    from tracker import build
    monkeypatch.setattr(build, "UPDATES", tmp_path / "log.json")
    monkeypatch.setenv("OFFLINE", "0")
    a = [{"id": "x", "title": "McGregor Cup – Sun Jan 24", "body": "📍 Venue posted: Huron Heights SS, Newmarket\n🏐 Schedule is out:\n09:00 – vs A"}]
    out = build.log_updates(a, TODAY)
    assert out[0]["when"] == "Dec 20" and len(out[0]["lines"]) == 2
    assert build.log_updates(a, TODAY)[0] == out[0] and len(build.log_updates([], TODAY)) == 1   # no duplicates
    assert build.log_updates([], date(2027, 2, 1)) == []                                          # expires


def test_history_scan_resumes(tmp_path, monkeypatch):
    from tracker import build, timu
    monkeypatch.setattr(build, "SCAN_STATE", tmp_path / "scan.json")
    monkeypatch.setattr(build.time, "sleep", lambda s: None)
    seen = []
    monkeypatch.setattr(timu, "_get", lambda client, url, retries=3: seen.append(url) or None)
    tc = {"history_scan": {"from_tid": 10, "to_tid": 14, "per_run": 3}}
    build.scan_history(None, tc, {"11": None}, ["Markham Revolution Force"])
    assert [u.split("=")[-1] for u in seen] == ["10", "12"]          # 11 already known
    build.scan_history(None, tc, {}, ["Markham Revolution Force"])
    build.scan_history(None, tc, {}, ["Markham Revolution Force"])  # finished: no more requests
    assert [u.split("=")[-1] for u in seen] == ["10", "12", "13", "14"]


def test_multi_day_wording_and_removed_events(tmp_path, monkeypatch):
    from tracker import build
    assert notify._when({"start": "2027-04-02", "end": "2027-04-04"}) == "Fri Apr 2 – Sun Apr 4"
    assert notify._when({"start": "2027-01-23", "end": "2027-01-24"}) == "Sat Jan 23 or Sun Jan 24"
    monkeypatch.setattr(build, "UPDATES", tmp_path / "log.json")
    monkeypatch.setenv("OFFLINE", "0")
    build.log_updates([{"id": "gone", "title": "t", "body": "b"}, {"id": "here", "title": "t", "body": "b"}], TODAY)
    assert len(build.log_updates([], TODAY, valid={"here"})) == 1
