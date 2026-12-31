from tracker import youtube

FEED = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
<entry><yt:videoId>tzGPZXT4aYA</yt:videoId><title>2026-12-12 Game 01 Smash Raiders Skyline</title></entry>
<entry><yt:videoId>Q5jkF8PcUp0</yt:videoId><title>2026-12-12 Game 04 EVP Eagles Storm</title></entry>
<entry><yt:videoId>zzzzzzzzzzz</yt:videoId><title>Team highlights</title></entry>
</feed>"""


def test_feed_and_grouping():
    vids = youtube.parse_feed(FEED)
    assert [v["game"] for v in vids] == [1, 4]  # non-game upload ignored
    g = youtube.by_date(vids)["2026-12-12"]
    assert g[0]["opponent"] == "Smash Raiders Skyline" and g[0]["embed"].endswith("/tzGPZXT4aYA")
    assert youtube.parse_title("2026-11-14 Game 01 UnityAmethyst")["opponent"] == "UnityAmethyst"


def _t(id_, d, opps, end=None):
    from datetime import date
    return {"id": id_, "start": d, "_start": date.fromisoformat(d), "_end": date.fromisoformat(end or d),
            "matches": [{"opponent": o, "role": "play"} for o in opps]}


def test_match_any_title_format():
    from tracker import youtube
    ts = [_t("timu-1", "2026-01-31", ["Markham Revolution Sparks", "St Thomas Express Sparks", "Vaughan Legends Eclipse"]),
          _t("timu-2", "2026-02-21", ["Storm Tsunami", "Vaughan Legends Emerald"]),
          _t("oc", "2026-04-19", [], end="2026-04-21")]
    vids = [{"id": "a", "title": "Force x Spark   6V6 Champ C   Pool Game1 Set 2", "published": "2026-02-01"},
            {"id": "b", "title": "St Thomas Express Sparks vs Force   6V6 Champ C   Pool G2 Set 1", "published": "2026-02-01"},
            {"id": "c", "title": "Force x Vaughan Legends E    TLS Trill I   Pool G3 Set 1", "published": "2026-02-21"},
            {"id": "d", "title": "Force vs. Storm Qrt final Highlight (2026-02-21)", "published": "2026-03-30"},
            {"id": "e", "title": "Storm Tsunami x Force   TLS Trill I   Qrt final Set 1", "published": "2026-02-21"},
            {"id": "f", "title": "Venom Copperheads vs Markham Rev Force   Day1 Game3   set2", "published": "2026-04-24"},
            {"id": "g", "title": "Team pizza party", "published": "2026-02-22"}]
    got, unsorted = youtube.match(vids, ts, ["Markham Revolution Force"])
    where = {s["id"]: (tid, g["opponent"], g["round"], s["set"]) for tid, gs in got.items() for g in gs for s in g["sets"]}
    assert where["a"] == ("timu-1", "Markham Revolution Sparks", "Pool 1", 2)
    assert where["b"][:2] == ("timu-1", "St Thomas Express Sparks")
    assert where["c"][:2] == ("timu-2", "Vaughan Legends Emerald")          # cut-short name, right weekend
    assert where["d"] == ("timu-2", "Storm Tsunami", "Quarter-final", "highlight") and where["e"][2] == "Quarter-final"
    assert where["f"] == ("oc", "Venom Copperheads", "Day 1 · Game 3", 2)   # hand-entered event, no match list
    assert [v["id"] for v in unsorted] == ["g"]
    forced, _ = youtube.match(vids[-1:], ts, ["Markham Revolution Force"], assign={"g": "2026-04-19"})
    assert "oc" in forced


def test_fetch_all_pages():
    import httpx
    from tracker import youtube
    def handler(req):
        if req.url.path.endswith("/channels"):
            assert req.url.params["forHandle"] == "@team"
            return httpx.Response(200, json={"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        page2 = req.url.params.get("pageToken") == "p2"
        return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": "v2" if page2 else "v1", "videoPublishedAt": "2026-01-10T12:00:00Z"},
                                                     "snippet": {"title": "t"}}], **({} if page2 else {"nextPageToken": "p2"})})
    vids = youtube.fetch_all("@team", "k", httpx.Client(transport=httpx.MockTransport(handler)))
    assert [(v["id"], v["published"]) for v in vids] == [("v1", "2026-01-10"), ("v2", "2026-01-10")]
