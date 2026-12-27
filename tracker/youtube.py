"""Team match videos from the team's YouTube channel (@ForceMarkham_Rev).

Videos are titled "YYYY-MM-DD Game NN Opponent", e.g. "2026-12-12 Game 01 Smash Raiders Skyline".
The channel's public RSS feed (latest ~15 uploads, no API key) is read on each run and merged
into data/videos_cache.json, so older games stay listed after they drop off the feed.
Fails soft: if YouTube can't be reached, the saved list is used.
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET

import httpx

log = logging.getLogger("youtube")

FEED = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
TITLE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})\s+Game\s*0*(\d+)\s*[-–:]?\s*(.*?)\s*$", re.I)


def parse_title(title: str) -> dict | None:
    m = TITLE.match(title or "")
    if not m:
        return None
    return {"date": m.group(1), "game": int(m.group(2)), "opponent": m.group(3).strip()}


def parse_feed(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    out = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", default="", namespaces=NS)
        title = e.findtext("a:title", default="", namespaces=NS)
        info = parse_title(title)
        if vid and info:
            out.append({"id": vid, "title": title, **info})
    return out


def fetch(channel_id: str) -> list[dict] | None:
    try:
        r = httpx.get(FEED.format(cid=channel_id), timeout=20, follow_redirects=True,
                      headers={"User-Agent": "RevolutionForceScheduleBot/1.0"})
        r.raise_for_status()
        return parse_feed(r.text)
    except Exception as e:  # noqa: BLE001 – never break the build over videos
        log.warning("YouTube feed unavailable: %s", e)
        return None


def by_date(videos: list[dict]) -> dict[str, list[dict]]:
    """{date: [games sorted by game number]} with ready-to-use links."""
    out: dict[str, list[dict]] = {}
    seen = set()
    for v in videos:
        if v["id"] in seen:
            continue
        seen.add(v["id"])
        out.setdefault(v["date"], []).append({
            "game": v["game"], "opponent": v["opponent"],
            "url": f"https://www.youtube.com/watch?v={v['id']}",
            "embed": f"https://www.youtube-nocookie.com/embed/{v['id']}",
        })
    for games in out.values():
        games.sort(key=lambda g: g["game"])
    return out


def _link(vid: str) -> dict:
    return {"url": f"https://www.youtube.com/watch?v={vid}", "embed": f"https://www.youtube-nocookie.com/embed/{vid}"}


def archive_games(games: list[dict]) -> list[dict]:
    """Games from data/videos_archive.json (one video per set) -> the shape the page uses."""
    out = []
    for g in games:
        sets = [{"label": ("Highlight" if s["set"] == "highlight" else (f"Set {s['set']}" if s["set"] else "Full game")),
                 **_link(s["id"])} for s in g["sets"]]
        out.append({"game": g["game"], "opponent": g["opponent"], "round": g.get("round"), "sets": sets,
                    "url": sets[0]["url"], "embed": sets[0]["embed"]})
    return out
