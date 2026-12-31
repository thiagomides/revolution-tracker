"""Parent-friendly extras: weather for travel days, venue tips, past meetings,
season timeline and team announcements. Everything here fails soft."""
from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta
from pathlib import Path

import httpx
import yaml

log = logging.getLogger("extras")

# ------------------------------------------------------------------ weather (Open-Meteo, free, no key)
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WX_URL = "https://api.open-meteo.com/v1/forecast"
WMO = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Freezing fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
       61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
       71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Rain showers",
       81: "Rain showers", 82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers",
       95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}
WINTER_CODES = {56, 57, 66, 67, 71, 73, 75, 77, 85, 86}


def city_of(address: str | None) -> str | None:
    """'40 Wilson Drive, Simcoe, On N3Y 2E5' -> 'Simcoe'."""
    if not address:
        return None
    parts = [p.strip() for p in address.split(",") if p.strip()]
    for i, p in enumerate(parts):
        if re.match(r"(?i)^(on|ont|ontario)\b", p) and i > 0:
            return re.sub(r"\d.*$", "", parts[i - 1]).strip() or None
    return parts[1] if len(parts) > 1 else None


def geocode(client: httpx.Client, city: str, cache: dict) -> tuple[float, float] | None:
    if city in cache:
        return tuple(cache[city]) if cache[city] else None
    try:
        r = client.get(GEO_URL, params={"name": city, "count": 10, "country": "CA", "language": "en"}, timeout=15)
        r.raise_for_status()
        res = [x for x in r.json().get("results") or [] if x.get("admin1") == "Ontario"]
        cache[city] = [res[0]["latitude"], res[0]["longitude"]] if res else None
    except Exception as e:  # noqa: BLE001
        log.warning("geocode %s failed: %s", city, e)
        return None
    return tuple(cache[city]) if cache[city] else None


def summarize(day: dict) -> dict:
    code = int(day.get("code") or 0)
    snow = float(day.get("snow") or 0)
    winter = code in WINTER_CODES or snow >= 0.5
    return {"text": WMO.get(code, "—"), "hi": round(day["hi"]), "lo": round(day["lo"]),
            "precip": day.get("pop"), "snow": round(snow, 1), "winter": winter}


def forecast(events: list[dict], data_dir: Path, today: date, days_ahead: int = 10) -> dict:
    """{event_id: summary} for events within days_ahead with an address. Geocodes are cached."""
    want = [e for e in events if e.get("address") and 0 <= (e["_start"] - today).days <= days_ahead]
    if not want:
        return {}
    geo_p = data_dir / "geo_cache.json"
    geo = json.loads(geo_p.read_text()) if geo_p.exists() else {}
    out = {}
    try:
        with httpx.Client(follow_redirects=True) as client:
            for e in want:
                city = city_of(e["address"])
                ll = geocode(client, city, geo) if city else None
                if not ll:
                    continue
                d = e["_start"].isoformat()
                r = client.get(WX_URL, timeout=15, params={
                    "latitude": ll[0], "longitude": ll[1], "timezone": "America/Toronto",
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                             "precipitation_probability_max,snowfall_sum",
                    "start_date": d, "end_date": d})
                r.raise_for_status()
                dl = r.json()["daily"]
                s = summarize({"code": dl["weather_code"][0], "hi": dl["temperature_2m_max"][0],
                               "lo": dl["temperature_2m_min"][0], "pop": dl["precipitation_probability_max"][0],
                               "snow": dl["snowfall_sum"][0]})
                s["city"] = city
                out[e["id"]] = s
    except Exception as ex:  # noqa: BLE001
        log.warning("weather unavailable: %s", ex)
    geo_p.write_text(json.dumps(geo, indent=2))
    return out


# ------------------------------------------------------------------ venue tips
def _fix_mojibake(s: str) -> str:
    if "â€" in s or "Ã" in s:
        for enc in ("cp1252", "latin-1"):
            try:
                return s.encode(enc).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
    return s


def tidy_notes(lines: list[str]) -> list[str]:
    out = []
    for ln in lines:
        ln = re.sub(r"\s+", " ", _fix_mojibake(ln)).strip(" -••")
        if ln and ln not in out and len(ln) < 400:
            out.append(ln)
    return out[:25]


def timu_venue_notes(page_text: str) -> list[str]:
    """From timu's schedule page text: the 'Venue Info for …' box."""
    m = re.search(r"Venue Info for [^\n]*\n(.*?)(?:\n\s*Tournament Info for|\n\s*Venue Rating|$)", page_text, re.S)
    return tidy_notes(m.group(1).split("\n")) if m else []


def ova_tier_notes(page: str, tier: str) -> list[str]:
    """From the OVA event page: the 'Tournament Notes' list under our tier's heading."""
    for part in re.split(r"<h1[^>]*>", page)[1:]:
        head, _, body = part.partition("</h1>")
        if not re.sub(r"<[^>]+>|&nbsp;|\s", "", head).lower().startswith(re.sub(r"\s", "", tier).lower()):
            continue
        m = re.search(r"Tournament Notes:?(.*?)(?:<h3|Hosting|Schedule/Results|$)", body, re.S | re.I)
        if not m:
            return []
        items = re.findall(r"<li[^>]*>(.*?)(?=<li|</ol>|</ul>)", m.group(1), re.S)
        import html as h
        return tidy_notes([h.unescape(re.sub(r"<[^>]+>", " ", i)) for i in items])
    return []


# ------------------------------------------------------------------ past meetings
def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def history(events: list[dict]) -> dict[str, list[dict]]:
    """{opponent_key: [{date, result, event}]} from every match with a result."""
    h: dict[str, list[dict]] = {}
    for e in events:
        for m in e.get("matches") or []:
            if m.get("opponent") and m.get("result") and not m["result"].lower().startswith("split 0"):
                h.setdefault(_key(m["opponent"]), []).append(
                    {"date": e["_start"], "result": m["result"], "event": e.get("name", ""), "ev": e})
    return h


def last_meeting(hist: dict, opponent: str, before: date) -> dict | None:
    prior = [x for x in hist.get(_key(opponent), []) if x["date"] < before]
    if not prior:
        return None
    x = max(prior, key=lambda r: r["date"])
    return {"label": x["date"].strftime("%b %-d" if (before - x["date"]).days < 240 else "%b %-d, %Y"),
            "result": x["result"], "event": x["event"], "count": len(prior), "video": match_video(x.get("ev"), opponent)}


def match_video(ev: dict | None, opponent: str) -> str | None:
    """YouTube link for our recorded game against this opponent at that tournament, if there is one."""
    k = _key(opponent)
    for g in (ev or {}).get("games") or []:
        gk = _key(g.get("opponent"))
        if gk and k and (gk == k or gk in k or k in gk):
            return g.get("url")
    return None


# ------------------------------------------------------------------ season timeline
CUP_ORDER = ["Provincial", "Challenge", "McGregor", "Bugarski", "Furlani"]


def short_name(name: str) -> str:
    for c in CUP_ORDER:
        if c.lower() in name.lower():
            return c
    if "exhibition" in name.lower():
        return "Exhibition"
    if "championship" in name.lower():
        return "Ontario Champs"
    return name.split("–")[0].strip()[:18]


def season_timeline(events: list[dict], extra: list[dict], today: date) -> list[dict]:
    items = [{"date": e["_start"], "label": short_name(e.get("name", "")), "age": e.get("age_group", ""),
              "id": e.get("_did")} for e in events]
    for x in extra:
        items.append({"date": None, "label": x.get("label", ""), "age": x.get("age", ""), "when": x.get("when", ""),
                      "id": None})
    items.sort(key=lambda i: (i["date"] is None, i["date"] or date.max))
    nxt = next((i for i in items if i["date"] and i["date"] >= today), None)
    for i in items:
        i["state"] = "next" if i is nxt else ("done" if i["date"] and i["date"] < today else "later")
        i["when"] = i.get("when") or (i["date"].strftime("%b %-d") if i["date"] else "TBA")
    return items


# ------------------------------------------------------------------ announcements
def announcements(path: Path, today: date) -> list[dict]:
    """data/announcements.yaml – shown until `until` (default: 14 days after `date`)."""
    if not path.exists():
        return []
    raw = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("announcements") or []
    out = []
    for a in raw:
        if not isinstance(a, dict) or not a.get("text"):
            continue
        try:
            d = date.fromisoformat(str(a.get("date") or today))
            until = date.fromisoformat(str(a["until"])) if a.get("until") else d + timedelta(days=14)
        except ValueError:
            continue
        if d <= today <= until:
            out.append({"date": d.strftime("%b %-d"), "text": str(a["text"]).strip(), "_d": d})
    out.sort(key=lambda a: a["_d"], reverse=True)
    return out
