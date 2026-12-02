"""Print the Blackboard assignments due in a date range as an Obsidian checkbox list.

Usage: python bb_assignments.py 2026-10-19 2026-11-01
The script reads the feed URL from ~/.secrets/blackboard-ics.txt. Do not print the URL.
Class names come from class-map.json in this folder: {"845572": {"class": "CS 101", "points": 50}, ...}
For an id that is not in the map, the script uses PATTERNS, then "(class?)".
"""
import json, re, sys, urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
FEED = Path.home() / ".secrets" / "blackboard-ics.txt"
MAP = HERE / "class-map.json"

# Name patterns for items added after you built the map. Update them each semester.
PATTERNS = [
    (r"Virtual Lab|Quiz: Chapter", "CS 101"),  # Examples. Use name patterns from your own courses.
    (r"Exercise \d|Homework [A-Z]", "CS 201"),
]
BIG_NAMES = r"Midterm|Final|Exam|Proposal|Paper|Presentation"
BIG_RATIO = 2  # An item is big if it is worth 2x or more the median item in its class.
SKIP_NAMES = r"^Professionalism Week"  # The professor fills in these items.


def events(text):
    text = re.sub(r"\r?\n[ \t]", "", text)
    for e in text.split("BEGIN:VEVENT")[1:]:
        s = re.search(r"\nSUMMARY[^:]*:(.*)", e)
        d = re.search(r"\nDTSTART[^:]*:(\d{8})(?:T(\d{4}))?", e)
        u = re.search(r"GradableItem-_(\d+)_1", e)
        if s and d and u:  # Skip class meetings. Use only items with a grade.
            yield d.group(1), d.group(2) or "2359", u.group(1), s.group(1).strip().replace("\\,", ",")


def main(start, end):
    url = FEED.read_text().strip()
    text = urllib.request.urlopen(url, timeout=60).read().decode("utf-8", "ignore")
    if "BEGIN:VCALENDAR" not in text:  # A login page or an outage: fail, so the Plan does not show "nothing due" by mistake.
        raise RuntimeError("Blackboard feed did not return a calendar")
    cmap = json.loads(MAP.read_text()) if MAP.exists() else {}
    by_cls = {}
    for v in cmap.values():
        if v["points"] > 0:
            by_cls.setdefault(v["class"], []).append(v["points"])
    median = {c: sorted(p)[len(p) // 2] for c, p in by_cls.items()}
    lo, hi = start.replace("-", ""), end.replace("-", "")
    rows = []
    for d, t, uid, name in events(text):
        if not lo <= d <= hi or re.search(SKIP_NAMES, name):
            continue
        info = cmap.get(uid, {})
        cls = info.get("class") or next((c for p, c in PATTERNS if re.search(p, name)), "(class?)")
        pts = info.get("points")
        big = (pts or 0) >= BIG_RATIO * median.get(cls, 1e9) or re.search(BIG_NAMES, name)
        rows.append((d, t, cls, name, pts, big))
    for d, t, cls, name, pts, big in sorted(rows):
        when = datetime.strptime(d + t, "%Y%m%d%H%M").strftime("%a %m/%d · %I:%M %p")
        flag = " 🔴 BIG" if big else ""
        p = f" ({pts:g} pts)" if pts else ""
        print(f"- [ ] {when} — {cls} · {name}{p}{flag}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(*sys.argv[1:3])
