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
