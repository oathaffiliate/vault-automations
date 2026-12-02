"""Sunday vault sweep. This is a plain script with no AI. Task Scheduler runs it.

  python sweep.py            real run: write Weekly/ and Journals/To Sort.md
  python sweep.py --dry-run  write all output to ./dry-run/ and change nothing else

The script writes only these files: Weekly/<week> Weekly Overview.md, Weekly/.sweep-log.md,
Journals/To Sort.md and state.json. filer.py files the notes. This script does not change source notes.
People notes wait in To Sort.md for an AI pass ("sort my inbox").
"""
import json, os, re, subprocess, sys
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
VAULT = Path(os.environ.get("VAULT_PATH", Path.home() / "vault"))
BB = HERE / "blackboard/bb_assignments.py"
STATE = HERE / "state.json"
DRY = "--dry-run" in sys.argv
OUT = HERE / "dry-run" if DRY else VAULT
UNCHECKED = re.compile(r"^\s*- \[ \] (.+\S)")
CHECKED = re.compile(r"^\s*- \[x\] ", re.I)


def week_bounds():
    """Return the week that contains tomorrow. A Sunday run gives next week. A late Monday run gives this week."""
    mon = date.today() + timedelta(days=1)
    mon -= timedelta(days=mon.weekday())
    return mon, mon + timedelta(days=6)


def sections(text):
    """Return {heading: [lines]} for each ## heading."""
    out, cur = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur:
            out[cur].append(line)
    return out


def frontmatter(text, key):
    m = re.search(rf"^{key}:[ \t]*\"?([^\"\n]*)\"?[ \t]*$", text, re.M)  # Use [ \t] so an empty field does not take the next line.
    return m.group(1).strip() if m else ""


def previous_overview(mon):
    tag = f"{mon.isocalendar()[0]}-W{mon.isocalendar()[1]:02d}"
    olds = sorted(p for p in (VAULT / "Weekly").glob("*Weekly Overview.md") if p.name[:8] < tag)
    return olds[-1] if olds else None


def carried(prev):
    """Return the open tasks from last week. A task moves to Tasks one time. A task that moved before, or that is
    from an old-format note, goes to Stale. Remove assignment lines: Blackboard supplies them again."""
    tasks, stale, done = [], [], 0
    if not prev:
        return tasks, stale, done
    text = prev.read_text(encoding="utf-8")
    secs = sections(text)
    wk = prev.name[:8]
    done = sum(1 for l in text.splitlines() if CHECKED.match(l))
    if "Tasks" in secs:  # New format.
        for l in secs.get("Tasks", []):
            m = UNCHECKED.match(l)
            if m:
                item = m.group(1)
                (stale if "(carried from" in item else tasks).append(
                    item if "(carried from" in item else f"{item} (carried from {wk})")
        stale += [UNCHECKED.match(l).group(1) for l in secs.get("Stale — keep or drop?", []) if UNCHECKED.match(l)]
    else:  # Old-format note: all open items are 2 or more weeks old.
        stale = [f"{m.group(1)} (from {wk})" for l in text.splitlines() if (m := UNCHECKED.match(l))]
    return tasks, stale, done


def journals_since(since):
    for p in sorted((VAULT / "Journals").rglob("????.??.??.md")):
        if datetime.fromtimestamp(p.stat().st_mtime) > since:
            yield p


def from_journals(since):
    """Return the user's text from daily notes: open to-dos, Notes lines, and the shipped, energy and sleep fields."""
    todos, notes, shipped, energy = [], [], [], []
    for p in journals_since(since):
        text = p.read_text(encoding="utf-8")
        day = p.stem[5:].replace(".", "/")
        link = f"[[{p.stem}]]"
        secs = sections(text)
        for l in secs.get("To do", []):
            if (m := UNCHECKED.match(l)):
                todos.append(f"{m.group(1)} (from {link})")
        # filer.py files ## Notes lines when they are written (since 2026-10-29). The sweep does not copy them to To Sort.
        if (s := frontmatter(text, "shipped")):
            shipped.append(f"{day}: {s}")
        e, sl = frontmatter(text, "energy"), frontmatter(text, "sleep")
        if e or sl:
            energy.append((day, e, sl))
    return todos, notes, shipped, energy


def inbox_entries(archive, since):
    """Return the archive lines captured after `since`."""
    if not archive.exists():
        return []
    out, take = [], False
    for l in archive.read_text(encoding="utf-8").splitlines():
        if l.startswith("## Captured "):
            stamp = datetime.strptime(l[12:].strip(), "%Y-%m-%d %a %I:%M %p")
            take = stamp > since
        elif take and l.startswith("- ["):
            out.append(re.sub(r"\s*<!-- id:\d+ -->", "", l[2:]))
    return out


MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
HABITS = ("No more crunch", "Learn it", "Packaging")  # These are standing rules, not weekly picks.


def parse_goals():
    """Return [(track, section, title, line, [open sub-items], all_subs_done)] for each open top-level goal."""
    p = VAULT / "GOALS.md"
    if not p.exists():
        return []
    out, track, sec, cur = [], "", "", None
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.startswith("## "):
            track = l[3:].split("—")[0].strip()
        elif l.startswith("### "):
            sec = l[4:].strip()
        elif re.match(r"^- \[[ x]\] ", l):
            cur = None
            if l.startswith("- [ ] "):
                title = (re.search(r"\*\*(.+?)\*\*", l) or re.search(r"- \[ \] (.+)", l)).group(1).rstrip(":")
                cur = [track, sec, title, l[6:], [], []]
                out.append(cur)
        elif cur and re.match(r"^\s+- \[[ x]\] ", l):
            (cur[4] if "[ ]" in l else cur[5]).append(l.strip()[6:])
    return [(t, s, ti, ln, subs, bool(done) and not subs) for t, s, ti, ln, subs, done in out]


def deadline(text, today):
    m = re.search(r"by (" + "|".join(MONTHS) + r")\w* (\d{1,2})", text)
    if not m:
        return ""
    d = date(today.year, MONTHS[m.group(1)], int(m.group(2)))
    d = d if d >= today else date(today.year + 1, d.month, d.day)
    return f" — {(d - today).days} days left"


def goal_actions(mon):
    """Return 3 picks: the Cyber semester goal, the Oath content goal and one goal that rotates. Also return suggested check-offs."""
    goals = [g for g in parse_goals() if not g[2].startswith(HABITS)]
    def first(track, sec):
        return next((g for g in goals if g[0].startswith(track) and g[1].startswith(sec)), None)
    picks = [first("Cyber", "This semester"), first("Oath", "Content")]
    rest = [g for g in goals if g not in picks and not g[1].startswith("Parked") and not g[1].startswith("Ongoing")]
    due = sorted((int(re.search(r"(\d+) days", deadline(g[3], mon)).group(1)), i, g)
                 for i, g in enumerate(rest) if deadline(g[3], mon))
    if due and due[0][0] <= 75:  # A goal with a deadline in the next 10 weeks gets the third pick until it is done.
        picks.append(due[0][2])
    elif rest:
        picks.append(rest[mon.isocalendar()[1] % len(rest)])  # If not, rotate each week, so each goal gets a turn.
    lines = []
    for g in filter(None, picks):
        # Use the first open sub-step. If there is none, use the text after the bold title, up to " — " or "*(".
        after = re.sub(r"^\*\*.+?\*\*:?\s*", "", g[3])
        action = g[4][0] if g[4] else re.split(r" — | \*\(", after.lstrip("— "))[0].strip(" .") or g[2]
        lines.append(f"- [ ] **{g[2]}** ({g[0]}) → {action}{deadline(g[3], mon)}")
    suggest = [f"- {g[2]}: every step is checked — mark it done in [[GOALS]]?" for g in parse_goals() if g[5]]
    return lines, suggest


def chapter_of_week(mon):
    """Return the title of the chapter used most in the last 7 days of notes. If there is none, rotate each week."""
    ch_dir = VAULT / "Mission/Chapters"
    titles = sorted(p.stem for p in ch_dir.glob("*.md") if "Contents" not in p.stem) if ch_dir.exists() else []
    if not titles:
        return None
    hits = {}
    st = HERE / "filer-state.json"
    if st.exists():
        since = (datetime.now() - timedelta(days=7)).isoformat()
        for v in json.loads(st.read_text(encoding="utf-8")).get("done", {}).values():
            if v.get("chapter") in titles and v["at"] > since:
                hits[v["chapter"]] = hits.get(v["chapter"], 0) + 1
    if hits:
        top = max(hits, key=hits.get)
        return top, f"came up {hits[top]}x in your dumps this week"
    return titles[mon.isocalendar()[1] % len(titles)], "this week's rotation"


def write(rel, text, append=False):
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if append and p.exists():
        text = p.read_text(encoding="utf-8") + text
    p.write_text(text, encoding="utf-8")
    return p


def main():
    started = datetime.now()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    since = datetime.fromisoformat(state["last_run"]) if "last_run" in state else started - timedelta(days=21)
    mon, sun = week_bounds()
    iso = mon.isocalendar()
    tag = f"{iso[0]}-W{iso[1]:02d}"

    # 1. filer.py files the notes when they are written. The sweep does not file them.

    # 2. Collect the data.
    assignments = subprocess.run([sys.executable, str(BB), mon.isoformat(), sun.isoformat()],
                                 capture_output=True, text=True, encoding="utf-8", check=True, timeout=300).stdout.strip().splitlines()
    prev = previous_overview(mon)
    tasks, stale, done_last = carried(prev)
    todos, notes, shipped, energy = from_journals(since)
    dumps = []  # filer.py files the notes.
    board = HERE / "board-state.json"  # These assignments are done.
    done = set(json.loads(board.read_text(encoding="utf-8"))["done"]) if board.exists() else set()
    key = lambda a: a.replace(" 🔴 BIG", "").split(" — ", 1)[-1].split(" (")[0]  # Key format 'CS 101 · Quiz', the same as submitted.py.
    assignments = [a.replace("- [ ] ", "- [x] ", 1) if key(a) in done or key(a).split(" · ", 1)[-1] in done else a
                   for a in assignments]
    big = [a.replace("- [ ] ", "") for a in assignments if "BIG" in a and a.startswith("- [ ]")]

    # 3. To Sort: raw notes for the AI pass (people notes). Journals/ stays on this PC.
    # The script finds journals by edit time, so an edit to an old note can add its lines again. Skip lines that are in To Sort.
    seen = (VAULT / "Journals/To Sort.md").read_text(encoding="utf-8") if (VAULT / "Journals/To Sort.md").exists() else ""
    to_sort = [t for t in dict.fromkeys(notes + [f"{d} (#inbox)" for d in dumps]) if f"] {t}\n" not in seen + "\n"]
    if to_sort:
        write("Journals/To Sort.md",
              ("" if (OUT / "Journals/To Sort.md").exists() else "# To Sort\nRaw notes + #inbox dumps waiting to be filed into People / Ideas. Say \"sort my inbox\" to Claude.\n")
              + f"\n## {tag} (swept {started:%a %m/%d})\n" + "\n".join(f"- [ ] {t}" for t in to_sort) + "\n", append=True)

    # 4. Weekly overview. Do not put people notes or raw notes in it.
    L = [f"# {tag} · {mon:%b %d} – {sun:%b %d}", f"*Swept {started:%a %m/%d %I:%M %p} by sweep.py.*", ""]
    if big:
        L += ["## 🔴 BIG", *[f"- {b}" for b in big], ""]
    actions, suggest = goal_actions(mon)
    if actions:
        L += ["## This week's goal actions", *actions, ""]
    if suggest:
        L += ["## Suggested goal updates (only change GOALS.md if you agree)", *suggest, ""]
    if (ch := chapter_of_week(mon)):
        L += ["## Read this week", f"- [[{ch[0]}]] — {ch[1]}. Same piece, returned to.", ""]
    L += ["## Assignments", *(assignments or ["- nothing due from Blackboard"]), ""]
    L += ["## Tasks", *([f"- [ ] {t}" for t in todos + tasks] or ["- [ ] (none found — add yours)"]), ""]
    L += ["## Overview", f"- {len(to_sort)} notes / inbox items waiting in [[To Sort]] (local only)."]
    if energy:
        L.append(f"- Energy/sleep logged on {len(energy)} day(s): " + ", ".join(f"{d} e{e or '?'} s{s or '?'}" for d, e, s in energy))
    L += ["", "## Shipped this week", *([f"- {s}" for s in shipped] or ["- nothing logged in `shipped:`"]),
          f"- {done_last} box(es) checked last week" + (f" in [[{prev.stem}]]" if prev else ""), ""]
    if stale:
        L += ["## Stale — keep or drop?", *[f"- [ ] {s}" for s in stale], ""]
    overview = write(f"Weekly/{tag} Weekly Overview.md", "\n".join(L))

    # 5. Write the log and the state.
    write("Weekly/.sweep-log.md",
          f"\n## {started:%Y-%m-%d %a %I:%M %p}{' — DRY RUN' if DRY else ''}\n- wrote {overview.relative_to(OUT)}\n"
          + ("- appended Journals/To Sort.md\n" if to_sort else "")
          + f"- sources: {len(list(journals_since(since)))} journal note(s) since {since:%m/%d}, {len(dumps)} inbox message(s), Blackboard {mon}..{sun}\n",
          append=True)
    if not DRY:
        STATE.write_text(json.dumps({"last_run": started.isoformat(timespec="seconds")}))
    print(f"{'DRY RUN — ' if DRY else ''}wrote {overview}")


if __name__ == "__main__":
    if sys.stdout:  # sys.stdout is None under pythonw (Task Scheduler).
        sys.stdout.reconfigure(encoding="utf-8")
    if not DRY:
        from posts import wait_for_net
        wait_for_net()  # The PC just woke. Blackboard needs the network.
    try:
        main()
    except Exception as e:  # The script runs with no window (pythonw). Log the error, so the Heads up section of the Plan shows it.
        from posts import log
        log(f"sweep FAILED: {e!r}")
        raise
