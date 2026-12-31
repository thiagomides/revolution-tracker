"""Team match videos from the team's YouTube channel(s).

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


def parse_feed_all(xml_text: str) -> list[dict]:
    """Every entry in the feed (any title), with its upload date – input for match()."""
    root = ET.fromstring(xml_text)
    return [{"id": e.findtext("yt:videoId", default="", namespaces=NS), "title": e.findtext("a:title", default="", namespaces=NS),
             "published": (e.findtext("a:published", default="", namespaces=NS) or "")[:10]}
            for e in root.findall("a:entry", NS) if e.findtext("yt:videoId", default="", namespaces=NS)]


# ------------------------------------------------------------------ whole channel (YouTube Data API, free key)
API = "https://www.googleapis.com/youtube/v3"


def fetch_all(channel: str, key: str, client: httpx.Client | None = None) -> list[dict] | None:
    """All uploads of a channel ("UC…" id or "@handle") as [{id, title, published}]. Needs an API key
    (repo secret YT_API_KEY); the key-less RSS feed only ever lists the newest ~15."""
    own = client is None
    client = client or httpx.Client(timeout=20)
    try:
        who = {"forHandle": channel} if channel.startswith("@") else {"id": channel}
        r = client.get(f"{API}/channels", params={"part": "contentDetails", "key": key, **who})
        r.raise_for_status()
        items = r.json().get("items") or []
        if not items:
            log.warning("YouTube: channel %s not found", channel)
            return None
        uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        out, token = [], None
        for _ in range(40):   # 40 pages x 50 = 2000 videos is plenty for a team
            params = {"part": "snippet,contentDetails", "playlistId": uploads, "maxResults": 50, "key": key}
            if token:
                params["pageToken"] = token
            r = client.get(f"{API}/playlistItems", params=params)
            r.raise_for_status()
            j = r.json()
            for it in j.get("items") or []:
                cd, sn = it.get("contentDetails") or {}, it.get("snippet") or {}
                if cd.get("videoId"):
                    out.append({"id": cd["videoId"], "title": sn.get("title", ""),
                                "published": (cd.get("videoPublishedAt") or sn.get("publishedAt") or "")[:10]})
            token = j.get("nextPageToken")
            if not token:
                break
        return out
    except Exception as e:  # noqa: BLE001
        log.warning("YouTube API unavailable for %s: %s", channel, str(e).split("key=")[0])
        return None
    finally:
        if own:
            client.close()


# ------------------------------------------------------------------ match any title to a tournament
_GENERIC = {"volleyball", "club", "girls", "boys", "team", "the", "and", "set", "game", "pool", "final", "semi", "quarter",
            "highlight", "highlights", "day", "cup", "vs"}
_ROUNDS = [(r"pre[ -]?(qrt|1/4|quarter)", "Pre-quarter"), (r"(qrt|1/4|quarter)", "Quarter-final"), (r"semi", "Semi-final"),
           (r"(\b\d(st|nd|rd|th)\s*(place|/|game\b)|bronze)", "Placement match"), (r"\bfinals?\b", "Final"),
           (r"(1st pool|pool game ?1|pool g1|\bgame ?1\b)", "Pool 1"), (r"(2nd pool|pool game ?2|pool g2|\bgame ?2\b)", "Pool 2"),
           (r"(3rd pool|pool g3|pool game ?3|\bgame ?3\b)", "Pool 3"), (r"(4th pool|pool g4|pool game ?4|\bgame ?4\b)", "Pool 4")]
_ORDER = ["Pool 1", "Pool 2", "Pool 3", "Pool 4", "Pre-quarter", "Quarter-final", "Semi-final", "Placement match", "Final"]


def _toks(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in _GENERIC]


def _round(title: str) -> str | None:
    tl = title.lower()
    m = re.search(r"day\s*(\d)\s*,?\s*game\s*(\d)", tl)
    if m:
        return f"Day {m.group(1)} · Game {m.group(2)}"
    return next((lab for pat, lab in _ROUNDS if re.search(pat, tl)), None)


def _round_key(r: str | None) -> tuple:
    m = re.match(r"Day (\d) · Game (\d)", r or "")
    if m:
        return (0, int(m.group(1)), int(m.group(2)))
    return (1, _ORDER.index(r) if r in _ORDER else 98, 0)


def _score(opponent: str, title_toks: list[str], own: set[str]) -> tuple[float, float]:
    """Share of the opponent's name found in the title; a word may be cut short ("Panther", "E")."""
    want = [w for w in _toks(opponent) if w not in own]
    if not want:
        return 0.0, 0.0
    got = 0.0
    for w in want:
        if w in title_toks:
            got += 1
        elif any(len(t) >= 4 and (w.startswith(t) or t.startswith(w)) for t in title_toks):
            got += 0.9
        elif any(len(t) == 1 and w.startswith(t) for t in title_toks):
            got += 0.4
    return got / len(want), got   # share of the name, and how much of it (breaks ties)


def _title_opponent(title: str, own: set[str]) -> str:
    head = re.sub(r"\s{2}(?!\s)", " ", re.split(r"\s{3,}|\s[-–|]\s|\(", title.strip())[0])
    sides = re.split(r"(?i)\s+(?:vs\.?|v|x|@)\s+", re.sub(r"(?i)^highlights?\s+", "", head))
    other = [x for x in sides if not set(_toks(x)) <= own] or sides
    return re.sub(r"(?i)\s+(day\s*\d.*|game\s*\d.*|set\s*\d.*)$", "", other[0]).strip() or title.strip()


def match(videos: list[dict], tournaments: list[dict], aliases: list[str], assign: dict | None = None,
          window_days: int = 14) -> tuple[dict[str, list[dict]], list[dict]]:
    """Sort channel videos into tournaments without relying on a title format.

    A video goes to the tournament (played shortly before its upload date, or on a date written in the
    title) whose opponent is named in the title. Returns ({tournament_id: games}, unsorted_videos);
    games have one entry per set, the shape archive_games() expects. `assign` ({video_id: date or
    tournament id}) settles the ones the rules can't.
    """
    from datetime import date, timedelta
    own = {w for a in aliases for w in _toks(a)} | {"rev"}
    assign = assign or {}
    placed: dict[str, dict] = {}
    unsorted = []
    hl_last = sorted(videos, key=lambda v: bool(re.search(r"(?i)highlight", v.get("title") or "")))   # games first
    for v in hl_last:
        title, tt = v.get("title") or "", _toks(v.get("title") or "")
        m = re.search(r"(20\d\d-\d\d-\d\d)", title)
        try:
            when = date.fromisoformat(m.group(1) if m else v.get("published") or "")
        except ValueError:
            when = None
        forced = assign.get(v["id"])
        if forced:
            cands = [t for t in tournaments if str(t["id"]) == str(forced) or str(t["start"]) == str(forced)]
        elif when:
            lo = when if m else when - timedelta(days=window_days)
            cands = [t for t in tournaments if lo <= t["_end"] and t["_start"] <= when]
        else:
            cands = []
        best = None   # (score, -days after, tournament, opponent)
        for t in cands:
            gap = (when - t["_end"]).days if when else 0
            for mt in t.get("matches") or []:
                if mt.get("opponent") and mt.get("role", "play") == "play":
                    sc = _score(mt["opponent"], tt, own)
                    if sc[0] >= 0.5 and (best is None or (sc, -gap) > best[:2]):
                        best = (sc, -gap, t, mt["opponent"])
        if not best:
            bare = [t for t in cands if not any(x.get("opponent") for x in t.get("matches") or [])]
            if forced and cands:
                best = ((0, 0), 0, cands[0], _title_opponent(title, own))
            elif len(bare) == 1 and len(cands) == 1:   # e.g. provincials typed in by hand: no match list to compare with
                best = ((0, 0), 0, bare[0], _title_opponent(title, own))
        if not best:
            unsorted.append(v)
            continue
        _, _, t, opp = best
        hl = bool(re.search(r"(?i)highlight", title))
        rnd = _round(title)
        sm = re.search(r"(?i)set\s*(\d)", title)
        games = placed.setdefault(str(t["id"]), {})
        key = (opp, None if hl else rnd)
        if hl:   # a highlight joins that opponent's game when there is one
            key = next((k for k in games if k[0] == opp), key)
        g = games.setdefault(key, {"opponent": opp, "round": key[1], "sets": []})
        g["sets"].append({"id": v["id"], "set": "highlight" if hl else (int(sm.group(1)) if sm else None), "title": title})
    out = {}
    for tid, games in placed.items():
        gl = sorted(games.values(), key=lambda g: _round_key(g["round"]))
        for i, g in enumerate(gl, 1):
            g["game"] = i
            g["sets"].sort(key=lambda x: (x["set"] == "highlight", x["set"] if isinstance(x["set"], int) else 0))
        out[tid] = gl
    return out, unsorted


def fetch(channel_id: str) -> list[dict] | None:
    try:
        r = httpx.get(FEED.format(cid=channel_id), timeout=20, follow_redirects=True,
                      headers={"User-Agent": "TeamScheduleBot/1.0"})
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
