"""The team's story: milestones, a "gym passport" of every venue, and shareable season cards.

Everything here is celebratory and built from the schedule only – no rankings, placements,
win/loss records or player stats.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
from datetime import date
from pathlib import Path

from tracker import extras

log = logging.getLogger("journey")
ROAD = 1.3   # straight-line km -> rough driving km


def season_of(d: date) -> int:
    return d.year if d.month >= 9 else d.year - 1


def season_label(y: int) -> str:
    return f"{y}–{str(y + 1)[2:]}"


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return math.atan2(y, x)   # 0 = north, clockwise


def _sets(result: str | None) -> int:
    m = re.search(r"(\d+)\s*-\s*(\d+)", result or "")
    return int(m.group(1)) + int(m.group(2)) if m else 0


def _played(t: dict) -> list[dict]:
    return [m for m in t.get("matches") or [] if m.get("role", "play") == "play" and m.get("opponent")
            and m.get("result") and _sets(m["result"]) > 0]


def locate(events: list[dict], data_dir: Path) -> dict[str, tuple[float, float]]:
    """{city: (lat, lon)} for every venue city, using the shared geocode cache (filled online)."""
    geo_p = data_dir / "geo_cache.json"
    geo = json.loads(geo_p.read_text()) if geo_p.exists() else {}
    cities = {extras.city_of(e.get("address")) for e in events} - {None}
    missing = [c for c in cities if c not in geo]
    if missing and os.environ.get("OFFLINE") != "1":
        try:
            import httpx
            with httpx.Client(follow_redirects=True) as client:
                for c in missing:
                    extras.geocode(client, c, geo)
            geo_p.write_text(json.dumps(geo, indent=2))
        except Exception as ex:  # noqa: BLE001
            log.warning("geocoding skipped: %s", ex)
    return {c: tuple(geo[c]) for c in cities if geo.get(c)}


def trip_stats(t: dict, seen_opps: set[str], km: float | None) -> dict:
    played = _played(t)
    opps = {extras._key(m["opponent"]) for m in played}
    return {"matches": len(played), "sets": sum(_sets(m["result"]) for m in played),
            "opponents": len(opps), "new_opponents": len(opps - seen_opps), "km": round(km) if km else None}


def card(title: str, sub: str, stats: list[tuple]) -> str:
    """JSON for the share-card canvas: only non-empty numbers."""
    return json.dumps({"title": title, "sub": sub, "stats": [[str(v), l] for v, l in stats if v]}, ensure_ascii=False)


def _passport(events: list[dict], coords: dict, home: tuple, home_name: str, with_next: bool) -> tuple[list, dict]:
    """Stamps (one per gym, in order of first visit) and the distance chart for a set of events."""
    venues: dict[str, dict] = {}
    for t in sorted(events, key=lambda t: t["_start"]):
        if not t.get("venue") or t["venue"] == "TBA":
            continue
        k = extras._key(t["venue"])
        v = venues.setdefault(k, {"name": t["venue"], "city": extras.city_of(t.get("address")) or "",
                                  "visits": 0, "first": None, "map": t.get("_map"), "upcoming": True})
        if t["_status"] == "past":
            v["visits"] += 1
            v["first"] = v["first"] or t["_start"]
            v["upcoming"] = False
    stamps = [v for v in venues.values() if not v["upcoming"]]
    nxt = next((v for v in venues.values() if v["upcoming"]), None) if with_next else None
    shown = stamps + ([nxt] if nxt else [])
    by_city: dict[str, int] = {}
    far = max([_km(home, coords[v["city"]]) for v in shown if v["city"] in coords] or [60]) * 1.12
    rings = [r for r in (25, 50, 100, 200, 400) if r < far] or [25]
    R = 138
    for i, v in enumerate(shown, 1):
        v["n"] = i
        v["first_label"] = v["first"].strftime("%b %Y") if v["first"] else "Next stop"
        ll = coords.get(v["city"])
        if not ll:
            continue
        j = by_city.get(v["city"], 0)
        by_city[v["city"]] = j + 1
        d, b = _km(home, ll), _bearing(home, ll) + j * 0.42
        r = R * math.sqrt(d / far) + j * 6
        v["km"] = round(d * ROAD)
        v["x"], v["y"] = round(160 + r * math.sin(b), 1), round(160 - r * math.cos(b), 1)
    radar = {"rings": [{"km": k, "r": round(R * math.sqrt(k / far), 1)} for k in rings], "home": home_name,
             "pins": [v for v in shown if "x" in v]}
    return shown, radar


THEMES = [("⛈️", "weather", "storm thunder lightning tsunami typhoon blaze surge whirlwind hurricane tornado cyclone frost ice vortex tempest avalanche"),
          ("🦈", "animal", "sharks shark vipers viper eagles eagle falcons falcon tigers tiger ravens raven cubs panthers panther gryphons copperheads whites wolves hawks bears lions cobras raptors rams bulls stingers hornets"),
          ("🔥", "fire", "blaze embers ember spark sparks fireballs flares flame flames inferno dynamite heat fire fury"),
          ("🎨", "colour", "blue purple teal emerald gold black white red green silver orange pink navy")]
TRIPS = [(540, "Montréal"), (800, "Québec City"), (1400, "Thunder Bay"), (1800, "Halifax"), (2150, "Winnipeg"),
         (2700, "Florida and back, almost"), (3400, "Calgary"), (4400, "Vancouver")]
STOP = {"volleyball", "club", "girls", "team", "the", "and", "u13", "u14", "u15"}


def fun_facts(events: list[dict], opponents: list[dict], stamps: list[dict], km: float, own: str, home: str = "home") -> list[dict]:
    """Light-hearted numbers from names, gyms and the calendar. Nothing about winning or losing."""
    out: list[dict] = []
    names = [o["name"] for o in opponents]
    words: dict[str, set] = {}
    for n in names:
        for w in set(re.findall(r"[a-z]{4,}", n.lower())) - STOP:
            words.setdefault(w, set()).add(n)
    if words:
        w, who = max(words.items(), key=lambda kv: (len(kv[1]), kv[0]))
        if len(who) >= 3:
            out.append({"icon": "🌪️" if w in THEMES[0][2].split() else "🔁", "big": str(len(who)),
                        "text": f"different teams with “{w.title()}” in their name", "more": ", ".join(sorted(who))})
    for icon, label, vocab in THEMES:
        vs = set(vocab.split())
        hit = sorted(n for n in names if set(re.findall(r"[a-z]+", n.lower())) & vs)
        if len(hit) >= 3:
            out.append({"icon": icon, "big": str(len(hit)), "text": f"opponents with {'an' if label[0] in 'aeiou' else 'a'} {label} name", "more": ", ".join(hit)})
    if names:
        longest = max(names, key=len)
        out.append({"icon": "📏", "big": str(len(longest)), "text": f"letters in the longest opponent name: {longest}"})
    club = " ".join(own.split()[:2]).lower()
    sisters = sorted(n for n in names if club and n.lower().startswith(club))
    if sisters:
        out.append({"icon": "👯", "big": str(sum(o["count"] for o in opponents if o["name"] in sisters)),
                    "text": "matches against our own club: " + ", ".join(sisters)})
    played = [m for t in events for m in _played(t)]
    three = sum(1 for m in played if re.search(r"\b(2\s*-\s*1|1\s*-\s*2)\b", m["result"]))
    if three:
        out.append({"icon": "😅", "big": str(three), "text": "matches that went the distance to a deciding set"})
    fav = max((v for v in stamps if not v["upcoming"]), key=lambda v: v["visits"], default=None)
    if fav and fav["visits"] >= 3:
        out.append({"icon": "🏠", "big": f"{fav['visits']}×", "text": f"at {fav['name']}, our home away from home"})
    sat = sum(1 for t in events if t["_start"].weekday() == 5)
    sun = sum(1 for t in events if t["_start"].weekday() == 6)
    if sat + sun >= 3:
        out.append({"icon": "📅", "big": str(sat + sun), "text": f"weekend days given to volleyball ({sat} Saturdays, {sun} Sundays)"})
    if events:
        out.append({"icon": "⏰", "big": f"~{len(events) * 8}", "text": "hours spent in gyms, at about 8 per tournament"})
    trip = max((t for t in TRIPS if t[0] <= km), default=None)
    if trip:
        out.append({"icon": "🚗", "big": f"{round(km):,}", "text": f"km driven: farther than {home} to {trip[1]}"})
    return out


def _is_oc(t: dict) -> bool:
    return "ontario championship" in (t.get("name") or "").lower()


def build(ts: list[dict], cfg: dict, today: date, data_dir: Path) -> dict | None:
    home_cfg = (cfg.get("journey") or {}).get("home") or {}
    home = (float(home_cfg.get("lat", 43.8561)), float(home_cfg.get("lon", -79.3370)))
    home_name = home_cfg.get("name", "Markham")
    past = sorted([t for t in ts if t["_status"] == "past"], key=lambda t: t["_start"])
    if not past:
        return None
    upcoming = sorted([t for t in ts if t["_status"] != "past"], key=lambda t: t["_start"])
    coords = locate(ts, data_dir)
    this_season = season_of(today)

    def trip_km(t: dict) -> float | None:
        ll = coords.get(extras.city_of(t.get("address")))
        return _km(home, ll) * ROAD * 2 if ll else None

    # ---- per-tournament cards + who was new
    seen: set[str] = set()
    new_by_event: dict[int, int] = {}
    for t in past:
        st = trip_stats(t, seen, trip_km(t))
        new_by_event[id(t)] = st["new_opponents"]
        seen |= {extras._key(m["opponent"]) for m in _played(t)}
        if st["matches"]:
            t["_card"] = card(t.get("name", ""), f"{t['_date_label']} · {t.get('venue') or ''}",
                              [(st["matches"], "matches"), (st["sets"], "sets played"),
                               (st["new_opponents"], "new opponents"), (st["km"], "km round trip")])

    # ---- milestones (all time; each view shows the ones inside its dates)
    ms: list[dict] = []

    def add(t: dict, title: str, text: str = "") -> None:
        ms.append({"date": t["_start"], "when": t["_start"].strftime("%b %-d, %Y"), "title": title,
                   "text": text or f"{t.get('name', '')} · {t.get('venue') or ''}", "id": t.get("_did")})

    first_fmt: set[str] = set()
    d1 = False
    for i, t in enumerate(past, 1):
        ag = t.get("age_group") or ""
        oc = _is_oc(t)
        exhibition = "exhibition" in ((t.get("division") or "") + (t.get("name") or "")).lower()
        if i == 1:
            add(t, "Where it started", f"First OVA tournament: {t.get('name', '')} at {t.get('venue') or ''}")
        elif oc:
            add(t, "Provincials: Ontario Championships", f"{t.get('name', '')} · {t.get('venue') or ''}, {extras.city_of(t.get('address')) or ''}".rstrip(", "))
        elif ag and ag not in first_fmt and not exhibition:
            add(t, f"First {ag} tournament")
        if ag and not exhibition and not oc:
            first_fmt.add(ag)
        if not d1 and " D1 " in f" {t.get('name', '')} " and not oc:
            d1 = True
            if ms[-1]["date"] != t["_start"]:
                add(t, "Playing in Division 1")
            else:
                ms[-1]["title"] += " · Division 1"
        if i in (10, 25, 50):
            add(t, f"{i}th tournament")
    far_t = max((t for t in past if trip_km(t)), key=trip_km, default=None)
    if far_t and trip_km(far_t) > 120:
        add(far_t, "Longest road trip so far", f"{extras.city_of(far_t.get('address'))} · about {round(trip_km(far_t))} km there and back")
    ms.sort(key=lambda m: m["date"])
    oc_next = next((t for t in upcoming if _is_oc(t)), None)
    if oc_next:
        ms.append({"date": oc_next["_start"], "when": oc_next["_start"].strftime("%b %-d, %Y"), "title": "Next provincials",
                   "text": f"{oc_next['name']} · {oc_next.get('venue') or ''}, {extras.city_of(oc_next.get('address')) or ''}".rstrip(", "),
                   "id": oc_next.get("_did"), "future": True})

    # ---- provincials, one line per season
    provincials = [{"season": season_label(season_of(t["_start"])), "year": t["_start"].year, "name": t.get("name", ""),
                    "venue": t.get("venue") or "", "city": extras.city_of(t.get("address")) or "",
                    "when": t["_date_label"], "id": t.get("_did"), "future": t["_status"] != "past"}
                   for t in sorted(ts, key=lambda t: t["_start"]) if _is_oc(t)]

    # ---- views: all time + one per season
    def view(key: str, label: str, events: list[dict], extra: list[dict], is_all: bool, yrs: tuple = ()) -> dict:
        multi = is_all or len(yrs) > 1
        played = [m for t in events for m in _played(t)]
        opps = {extras._key(m["opponent"]) for m in played}
        km = sum(trip_km(t) or 0 for t in events)
        stamps, radar = _passport(events + extra, coords, home, home_name, bool(extra))
        gyms = len([v for v in stamps if not v["upcoming"]])
        formats = []
        for t in events:
            if t.get("age_group") and t["age_group"] not in formats:
                formats.append(t["age_group"])
        met: dict[str, dict] = {}
        for t in events:
            for m in _played(t):
                o = met.setdefault(extras._key(m["opponent"]), {"name": m["opponent"], "count": 0, "events": [], "videos": []})
                o["count"] += 1
                url = extras.match_video(t, m["opponent"])
                if url and url not in [x["url"] for x in o["videos"]]:
                    o["videos"].append({"url": url, "label": t["_start"].strftime("%b %Y")})
                where = f"{t['_start'].strftime('%b %Y')} · {t.get('name', '')}"
                if where not in o["events"]:
                    o["events"].append(where)
        opp_list = sorted(met.values(), key=lambda o: (-o["count"], o["name"].lower()))
        ev_list = [{"when": t["_start"].strftime("%b %-d, %Y"), "name": t.get("name", ""), "venue": t.get("venue") or "",
                    "tier": t.get("division") or "", "id": t.get("_did")} for t in reversed(events)]
        current = key == str(this_season)
        totals = [(len(events), "tournaments"), (len(played), "matches"), (sum(_sets(m["result"]) for m in played), "sets played"),
                  (len(opps), "different opponents") if multi else (sum(new_by_event[id(t)] for t in events), "new opponents"),
                  (gyms, "gyms visited"), (f"{round(km):,}" if km else None, "km on the road")]
        labels = {season_label(y) for y in yrs}
        if is_all:
            title = f"Since {past[0]['_start'].year}"
        elif len(yrs) > 1:
            title = f"{season_label(min(yrs))} to {season_label(max(yrs))}" if max(yrs) - min(yrs) == len(yrs) - 1 else label
        else:
            title = f"{label} season" + (" so far" if current else "")
        return {"key": key, "label": label, "current": current, "formats": " · ".join(formats), "totals": totals,
                "stamps": stamps, "radar": radar, "single": len(yrs) == 1, "years": list(yrs),
                "milestones": [m for m in ms if is_all or season_of(m["date"]) in yrs],
                "opponents": opp_list, "events": ev_list, "_raw": {"km": round(km), "gyms": gyms},
                "fun": fun_facts(events, opp_list, stamps, km, (cfg.get("team") or {}).get("name", ""), home_name),
                "provincials": [p for p in provincials if is_all or p["season"] in labels],
                "card": card(title, " · ".join(formats), [(v, l.replace(" visited", "").replace("different ", "")) for v, l in totals])}

    years = sorted({season_of(t["_start"]) for t in past}, reverse=True)
    views = [view("all", "All time", past, upcoming, True)]
    for y in years:
        views.append(view(str(y), season_label(y), [t for t in past if season_of(t["_start"]) == y],
                          [t for t in upcoming if season_of(t["_start"]) == y] if y == this_season else [], False, (y,)))
    # combinations of seasons (every mix up to 4 seasons; after that only runs of neighbouring seasons)
    from itertools import combinations
    asc = sorted(years)
    for n in range(2, len(asc)):
        for combo in combinations(asc, n):
            if len(asc) > 4 and combo[-1] - combo[0] != n - 1:
                continue
            views.append(view("+".join(map(str, combo)), " + ".join(season_label(y) for y in combo),
                              [t for t in past if season_of(t["_start"]) in combo],
                              [t for t in upcoming if season_of(t["_start"]) in combo] if this_season in combo else [], False, combo))
    # ---- season-vs-season records ("more travel than any other season")
    seasons = [v for v in views if v["single"]]
    for metric, icon, unit, what in (("km", "🛣️", "km", "on the road"), ("gyms", "🏟️", "gyms", "visited")):
        if len(seasons) < 2:
            break
        top = max(seasons, key=lambda v: v["_raw"][metric])
        others = [v for v in seasons if v is not top]
        if not top["_raw"][metric] or top["_raw"][metric] <= max(v["_raw"][metric] for v in others):
            continue
        versus = ", ".join(f"{v['_raw'][metric]:,} in {v['label']}" for v in others)
        sofar = " already, and the season isn't over" if top["current"] else ""
        top["fun"].insert(0, {"icon": icon, "big": f"{top['_raw'][metric]:,}", "more": f"Compared with {versus}.",
                              "text": f"{unit} {what}: more than any other season{sofar}"})
        views[0]["fun"].append({"icon": icon, "big": top["label"], "more": f"{top['_raw'][metric]:,} {unit}, compared with {versus}.",
                                "text": f"is the record season for {unit} {what}" + (" (so far)" if top["current"] else "")})
    return {"since": past[0]["_start"].year, "views": views, "provincials": provincials,
            "seasons": [{"year": y, "label": season_label(y)} for y in years]}


def est_end(t: dict) -> str | None:
    """Rough finish time on game day from the latest known start (pool grid or playoff box)."""
    times = [m.get("time") for m in t.get("matches") or []] + [b.get("when") for b in (t.get("live") or {}).get("bracket") or []]
    mins = []
    for s in times:
        m = re.search(r"(\d{1,2}):(\d{2})\s*(am|pm)?", str(s or ""), re.I)
        if m:
            h = int(m.group(1)) % 12 + 12 if (m.group(3) or "").lower() == "pm" else int(m.group(1))
            mins.append(h * 60 + int(m.group(2)))
    if not mins:
        return None
    end = max(mins) + 75
    end = round(end / 15) * 15
    return f"{(end // 60 - 1) % 12 + 1}:{end % 60:02d} {'pm' if end >= 720 else 'am'}"
