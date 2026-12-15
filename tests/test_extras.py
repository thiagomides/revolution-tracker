from datetime import date
from pathlib import Path

from tracker import extras

FIX = Path(__file__).parent / "fixtures"


def test_city_of():
    assert extras.city_of("40 Wilson Drive, Simcoe, On N3Y 2E5") == "Simcoe"
    assert extras.city_of("379 Victoria Street, Toronto, Ontario, M5B 2K3") == "Toronto"
    assert extras.city_of("355 Holiday Inn Dr, Cambridge, ON") == "Cambridge"
    assert extras.city_of("299 Fennell Ave West, Hamilton, ON L9C1G3") == "Hamilton"


def test_weather_summary_winter():
    w = extras.summarize({"code": 73, "hi": -1.6, "lo": -7.2, "pop": 80, "snow": 3.4})
    assert w["winter"] and w["text"] == "Snow" and w["lo"] == -7
    assert not extras.summarize({"code": 2, "hi": 5, "lo": 0, "pop": 10, "snow": 0})["winter"]


def test_timu_venue_notes():
    text = ("Venue Info for Hillfield Strathallan College\n Doors open at 7:45am \n"
            "Potlucks are permitted \nNo vaping in school â€“ alarms present \n"
            "Tournament Info for 15U Girls Bugarski Cup\n MRS roster ...")
    notes = extras.timu_venue_notes(text)
    assert notes[0] == "Doors open at 7:45am" and "No vaping in school – alarms present" in notes
    assert all("MRS" not in n for n in notes)


def test_ova_tier_notes():
    # Same structure as the live OVA event page (Nov 2026)
    page = ('<h1>Trillium G - Saturday November 14</h1></div></div>'
            '<h3><span>Location:</span></h3><p>Elsewhere SS</p><ol><li>Other team</li></ol>'
            '<h3><span>Tournament Notes:</span></h3><ol><li>Doors open at 7:00am</li></ol>'
            '<h1>Trillium H&nbsp;- Saturday&nbsp;November 14</h1></div></div>'
            '<h3><span>Location: </span></h3><p>Simcoe Composite School</p>'
            '<table><tr><td>4</td><td>Markham Revolution FORCE</td></tr></table>'
            '<h3><span>Tournament Notes:</span></h3><div class="text clearfix"><ol>'
            '<li><span><span>Doors open at 8:20am</span></span></li>'
            '<li><span>General OVA Venue Rules:</span><ol><li>No plugin appliances allowed</li></ol></li>'
            '<li>Enter through the east side parking lot</li></ol></div>'
            '<h3><span>Host:</span></h3><p>PVC</p>')
    notes = extras.ova_tier_notes(page, "Trillium H")
    assert notes[0] == "Doors open at 8:20am"
    assert "Enter through the east side parking lot" in notes and "No plugin appliances allowed" in notes
    assert "Doors open at 7:00am" not in notes


def test_last_meeting():
    evs = [{"_start": date(2026, 11, 22), "name": "15U Provincial",
            "matches": [{"opponent": "YRV Crush", "result": "W 2-0"}]},
           {"_start": date(2026, 12, 12), "name": "TLS Challenge",
            "matches": [{"opponent": "Yrv  crush", "result": "L 1-2"}]}]
    h = extras.history(evs)
    m = extras.last_meeting(h, "YRV Crush", date(2027, 1, 23))
    assert m["label"] == "Dec 12" and m["result"] == "L 1-2" and m["count"] == 2
    assert extras.last_meeting(h, "YRV Crush", date(2026, 11, 22)) is None


def test_timeline_and_announcements(tmp_path):
    evs = [{"_start": date(2026, 11, 14), "name": "TLS Girls D1 Provincial Cup", "age_group": "TLS", "_did": "d-past-1"},
           {"_start": date(2027, 1, 23), "name": "TLS Girls D1 McGregor Cup", "age_group": "TLS", "_did": "d-up-1"}]
    tl = extras.season_timeline(evs, [{"label": "Ontario Champs", "when": "April (TBA)"}], date(2026, 12, 15))
    assert [i["label"] for i in tl] == ["Provincial", "McGregor", "Ontario Champs"]
    assert [i["state"] for i in tl] == ["done", "next", "later"]
    p = tmp_path / "a.yaml"
    p.write_text('announcements:\n  - date: "2026-12-10"\n    text: "No practice Tue"\n  - date: "2026-11-01"\n    text: "old"\n')
    assert [a["text"] for a in extras.announcements(p, date(2026, 12, 15))] == ["No practice Tue"]
