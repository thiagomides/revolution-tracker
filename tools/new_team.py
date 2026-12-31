"""Start fresh for a different team: empties this repo's saved data so nothing from the old team shows.

    python tools/new_team.py --yes

Then edit config.yaml (see README, "Set it up for your team") and run the "Update schedule" workflow.
"""
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
EMPTY = {"timu_cache.json": {}, "aes_cache.json": {}, "ova_cache.json": {}, "rankings_cache.json": {}, "last_build.json": {},
         "videos_cache.json": [], "videos_all.json": [], "videos_unsorted.json": [], "changes_log.json": [],
         "videos_archive.json": {"tls": {}, "events": []}}
REMOVE = ["timu_scan.json"]
YAML = {
    "tournaments.yaml": "# Hand-entered events that OVA/timu don't list (exhibitions, Ontario Championships).\n"
                        "# Example:\n#   - id: \"2027-04-02-oc\"\n#     name: \"TLS Girls Ontario Championships\"\n"
                        "#     age_group: \"TLS\"\n#     start: \"2027-04-02\"\n#     end: \"2027-04-04\"\n"
                        "#     venue: \"RIM Park\"\n#     address: \"2001 University Ave E, Waterloo, ON\"\ntournaments: []\n",
    "announcements.yaml": "# Short notes shown at the top of the page.\n# - date: \"2027-01-05\"\n#   text: \"Practice moves to Friday this week.\"\nannouncements: []\n",
    "videos.yaml": "# Manual video links per tournament day, and fixes for videos the matcher couldn't place.\n"
                   "videos: {}\n# assign:\n#   \"VIDEO_ID\": \"2027-01-10\"\nassign: {}\n",
}

if "--yes" not in sys.argv:
    sys.exit("This erases the saved schedule, results and video lists in data/. Run again with --yes to confirm.")
for name, value in EMPTY.items():
    (DATA / name).write_text(json.dumps(value, indent=1) + "\n")
for name in REMOVE:
    (DATA / name).unlink(missing_ok=True)
for name, text in YAML.items():
    (DATA / name).write_text(text)
print("data/ is empty. Next: edit config.yaml, then run the Update schedule workflow.")
