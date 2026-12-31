# Team schedule tracker

A free, automatic website for a club volleyball team: schedule, game day, videos, results and the
team's story. It was built for **Markham Revolution Force** and reads the Ontario Volleyball
Association's public pages, so it works for any Ontario team whose tournaments run on OVA / timu.ca.

What parents get on one link:

- **Next tournament** with date, venue, map, weather, venue tips and the match schedule.
- **Game day**: next match, last result, playoffs and a big-screen "Now / Next" view.
- **Calendar feed** and per-event calendar buttons, plus WhatsApp and email sharing.
- **Match videos** from the team's YouTube channel, sorted into the right tournament.
- **Results by season**, **Our journey** (totals, gym passport, milestones, fun facts, share cards)
  and **Volleyball 101** for new families.
- **Phone alerts** when a venue, day, tier or schedule is posted.

Hosting is free on GitHub Pages. Everything specific to a team lives in `config.yaml` and the
`data/` folder; the code in `tracker/` and `templates/` is generic.

---

## Set it up for your team

About 20 minutes, one time.

### 1. Copy the repository

On GitHub, open this repo and click **Use this template** (or **Fork**). Name your copy, keep it
**Public** (free Pages hosting needs that).

### 2. Clear the old team's data

On your computer (or in a GitHub Codespace):

```
python tools/new_team.py --yes
```

This empties the saved schedule, results and video lists in `data/`. Commit the result.

### 3. Edit `config.yaml`

| Setting | What to put |
|---|---|
| `team.name`, `short_name`, `highlight` | Your team's name. `highlight` is the part shown in the club colour. |
| `team.aliases` | The **exact** name on timu.ca seeding lists. Keep it specific. |
| `site.base_url` | `https://<your-github-name>.github.io/<repo-name>/` |
| `site.title`, `app_name`, `tagline` | Page title, the name under the home-screen icon, the small line above the team name. |
| `theme` | Club colours. Use lighter shades for the `*_dark` values so text stays readable. |
| `journey.home` | Your home town and its latitude/longitude (distances are measured from here). |
| `timu.divisions` | The codes in timu's filter menu, e.g. `["15UG", "TLSG"]`, `["6v6G"]`, `["16UB"]`. |
| `timu.season_start` | First day of the current season, e.g. `"2026-09-01"`. Update it every September. |
| `timu.show_results_from` | How far back results go, e.g. the September the team started. |
| `ova_events.calendar_id`, `titles` | The OVA calendar for your division and the event-name prefixes to keep. |
| `rankings.url` | The OVA rankings page for your division (or `enabled: false`). |
| `youtube.channel_id`, `channel_url`, `credit` | Your channel (see **Videos** below). |
| `notify.ntfy_topic` | Any hard-to-guess word, e.g. `myteam-8f3k2`. Parents subscribe to it in the ntfy app. |
| `timu.extra_events`, `timu.history_scan` | Delete the old team's entries. See **Past seasons** below. |

### 4. Icons (optional)

The home-screen icon is a volleyball in the club colours:

```
pip install cairocffi
python tools/make_icons.py static "#111111" "#C8102E"
```

The two colours are the background and the ball. Or replace the PNG files in `static/` with your own.

### 5. Turn it on

1. **Settings → Pages → Source**: choose **GitHub Actions**.
2. **Settings → Actions → General → Workflow permissions**: choose **Read and write permissions**.
3. **Actions → Update schedule → Run workflow**. After about 2 minutes the page is live at your `base_url`.

Share that one link with parents.

---

## Videos

**Automatic, no key:** the tracker reads the newest ~15 uploads of `youtube.channel_id` on every
update. Videos titled `YYYY-MM-DD Game NN Opponent` go to that day's tournament.

**Whole channels, any title format:** add a free YouTube API key and the tracker reads every upload
of `channel_id` and of any channel in `youtube.more_channels`. It sorts each video into the
tournament played shortly before the upload, by finding an opponent's name in the title. Sets
("Set 2"), rounds ("Semi", "Pool Game 1") and highlights are recognised.

1. In [Google Cloud Console](https://console.cloud.google.com/) create a project, enable
   **YouTube Data API v3**, and create an **API key**.
2. In your repo: **Settings → Secrets and variables → Actions → New repository secret**, named
   `YT_API_KEY`.
3. Run **Update schedule**.

Videos the rules can't place are listed in `data/videos_unsorted.json`. To place one, add it under
`assign:` in `data/videos.yaml` with the tournament's date. Titles that name the opponent always
match best.

`channel_id` is the `UC…` id of the channel (YouTube → channel page → Share → Copy channel ID).
`more_channels` also accepts `@handles`.

## Past seasons

Old tournaments drop off timu's menu, so the tracker can look them up by number once:

```yaml
timu:
  show_results_from: "2024-09-01"
  history_scan: {from_tid: 2150, to_tid: 3330, per_run: 350}
```

It checks 350 timu ids per update and stops when it reaches the end. Rough id ranges: 2024–25 is
2150–3330, 2025–26 is 3330–4200. Tournaments that aren't on timu (Ontario Championships,
exhibitions) are typed into `data/tournaments.yaml`.

## Everyday use

| You want to… | Do this |
|---|---|
| Post a note to parents | Add it to `data/announcements.yaml` |
| Add an exhibition or the Ontario Championships | Add it to `data/tournaments.yaml` |
| Hide the OVA ranking from the main page | `rankings.show_on_main_page: false` (it stays on the unlisted `private_page`) |
| Hide final placements | `results.show_placement: "hidden"` |
| Force an update now | **Actions → Update schedule → Run workflow** |
| Start a new season | Change `timu.season_start`; last season moves under "Previous seasons" by itself |

The page updates every 3 hours, hourly on weekends, and about every 10 minutes on tournament days.

## How it works

`tracker/build.py` runs in GitHub Actions. It reads timu.ca and the OVA calendar, merges the hand
entries in `data/`, renders `templates/index.html.j2` into one static page plus calendar files, and
publishes it to GitHub Pages. Saved results live in `data/*.json` and are committed back by the
workflow, so each tournament is downloaded once.

| File | Job |
|---|---|
| `tracker/timu.py`, `ova_events.py`, `rankings.py` | Read timu.ca and ontariovolleyball.org |
| `tracker/youtube.py` | Read the channel(s) and match videos to tournaments |
| `tracker/journey.py` | Totals, gym passport, milestones, fun facts, share cards |
| `tracker/notify.py` | Alerts for new venues, days, tiers and schedules |
| `tracker/extras.py` | Weather, venue tips, past meetings, announcements |

Run it locally with `pip install -r requirements.txt` and `python -m tracker.build`
(`OFFLINE=1` uses saved data only). Tests: `python -m pytest`.

## Limits

- Ontario only: the readers are written for OVA's calendar and the timu.ca tournament app. Another
  league needs its own reader in `tracker/`.
- Ontario Championships run on a different system, so they are typed in by hand.
- The page is public. Keep rankings, placements and anything about individual players to what the
  coach is comfortable with; the defaults keep them off the main page.
