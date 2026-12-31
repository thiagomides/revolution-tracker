"""Phone notifications when an upcoming tournament gets its venue, day, tier or match schedule.

Two channels, both free and optional (see config.yaml → notify):
  • ntfy  – push to the ntfy app (iPhone/Android), subscribe to the topic in config.
  • GitHub issue – the repo owner gets a GitHub notification (email + GitHub app).
"""
from __future__ import annotations

import logging
import os
from datetime import date

import httpx

from tracker import extras

log = logging.getLogger("tracker")


def schedule(matches: list[dict] | None) -> list[list[str]]:
    """Only who/when/where – ignore scores so game-day results never trigger an alert."""
    return [[str(m.get("time") or ""), str(m.get("court") or ""), str(m.get("opponent") or "")]
            for m in (matches or []) if m.get("role", "play") == "play" and m.get("opponent")]


def _day(iso: str | None) -> str:
    return date.fromisoformat(iso).strftime("%a %b %-d") if iso else "TBA"


def _when(fp: dict) -> str:
    s, e = fp.get("start"), fp.get("end")
    if not e or s == e:
        return _day(s)
    one_apart = (date.fromisoformat(e) - date.fromisoformat(s)).days == 1
    return f"{_day(s)} or {_day(e)}" if one_apart else f"{_day(s)} – {_day(e)}"   # "Sat OR Sun" cups vs multi-day events


def _sched_text(rows: list[list[str]]) -> str:
    out = []
    for i, (tm, court, opp) in enumerate(rows):
        lead = (tm if tm and tm != "then" else "then") if i else (tm or "First match")
        out.append(f"{lead} – vs {opp}" + (f" ({court})" if court else ""))
    return "\n".join(out)


def diff(old: dict, new: dict, today: date) -> list[dict]:
    """Compare two {id: fingerprint} maps. Returns [{title, body, id}] for upcoming tournaments."""
    out = []
    for tid, fp in new.items():
        if not fp.get("start") or fp["start"] < today.isoformat():
            continue
        name = fp.get("name") or tid
        was = old.get(tid)
        if was is None:
            if old:
                out.append({"id": tid, "title": f"New tournament: {name}", "body": _when(fp)})
            continue
        lines = []
        if fp.get("venue") != was.get("venue") and fp.get("venue"):
            where = fp["venue"] + (f", {extras.city_of(fp.get('address'))}" if extras.city_of(fp.get("address")) else "")
            lines.append(("📍 Venue posted: " if not was.get("venue") else "📍 Venue changed: ") + where)
        if (fp.get("start"), fp.get("end")) != (was.get("start"), was.get("end")):
            confirmed = was.get("end") and was.get("start") != was.get("end") and fp.get("start") == fp.get("end")
            lines.append(("📅 Day confirmed: " if confirmed else "📅 Date changed: ") + _when(fp))
        if "division" in was and fp.get("division") != was.get("division") and fp.get("division"):
            lines.append(("🏷 Tier posted: " if not was.get("division") else "🏷 Tier changed: ") + fp["division"])
        now_s, was_s = schedule(fp.get("matches")), schedule(was.get("matches"))
        if now_s and now_s != was_s:
            lines.append(("🏐 Schedule is out:\n" if not was_s else "🏐 Schedule changed:\n") + _sched_text(now_s))
        elif fp.get("first_match") != was.get("first_match") and fp.get("first_match"):
            lines.append(f"⏰ First match: {fp['first_match']}")
        if lines:
            out.append({"id": tid, "title": f"{name} – {_when(fp)}", "body": "\n".join(lines)})
    return out


def send(alerts: list[dict], cfg: dict) -> None:
    ncfg = cfg.get("notify") or {}
    if not alerts or not ncfg.get("enabled", True):
        return
    url = cfg["site"]["base_url"]
    topic = ncfg.get("ntfy_topic")
    if topic:
        for a in alerts:
            try:
                httpx.post(f"https://ntfy.sh/{topic}", content=a["body"].encode(), timeout=20, headers={
                    "Title": a["title"].encode("utf-8").decode("latin-1", "replace"),
                    "Tags": "volleyball", "Click": url, "Priority": "default"}).raise_for_status()
            except Exception as e:  # never fail the build because of a notification
                log.warning("ntfy failed: %s", e)
        log.info("Sent %d ntfy notification(s)", len(alerts))
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if ncfg.get("github_issue", True) and repo and token:
        body = "\n\n".join(f"### {a['title']}\n{a['body']}" for a in alerts) + f"\n\n[Open the schedule]({url})"
        title = alerts[0]["title"] if len(alerts) == 1 else f"{len(alerts)} tournament updates"
        try:
            httpx.post(f"https://api.github.com/repos/{repo}/issues", timeout=20,
                       headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                       json={"title": f"🏐 {title}", "body": body}).raise_for_status()
            log.info("Opened GitHub issue for %d update(s)", len(alerts))
        except Exception as e:
            log.warning("GitHub issue failed: %s", e)
