"""Fills ## Plan in today's daily note. Plain script, no AI. Task "oth today note" runs it every 15 min.

  python posts.py home

"""
import json, os, re, socket, subprocess, sys, time
from functools import cache
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
VAULT = Path(os.environ.get("VAULT_PATH", Path.home() / "vault"))
BB = HERE / "blackboard/bb_assignments.py"
BB_CACHE = HERE / "bb-cache.txt"  # last good Blackboard pull, used when Blackboard or Wi-Fi is down
CALENDAR = VAULT / "0 Cyber & School/Assignments.md"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TODAY = date.today()
LOG = HERE / "logs" / "posts.log"


def log(msg):
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M} {msg}\n")


def wait_for_net(minutes=20):
    """PC just woke: Wi-Fi isn't up yet. sweep.py uses this too."""
    for _ in range(minutes * 2):
        try:
            socket.getaddrinfo(os.environ.get("BLACKBOARD_HOST", "blackboard.example.edu"), 443)
            return True
        except OSError:
            time.sleep(30)
    return False


def safe(fn, *a, default=None):
    """Run a side part of the Plan; if it breaks, log it and keep going so the Plan still gets written."""
    try:
        return fn(*a)
    except Exception as e:
        log(f"{fn.__name__} FAILED: {e!r}")
        return default


def overview():
    mon = TODAY - timedelta(days=TODAY.weekday())
    iso = mon.isocalendar()
    p = VAULT / f"Weekly/{iso[0]}-W{iso[1]:02d} Weekly Overview.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


BOARD = HERE / "board-state.json"
DONE = set()


def checked(row, ov):
    """row = 'Thu 10/22 · 11:59 PM — CS 101 · Quiz (20 pts)'. Done if 'CS 101 · Quiz' is in DONE, or its bare name
    (old reactions), or '(class?) · Quiz' (ticked before the class map knew it), or it's ticked in the weekly note."""
    row = row.replace(" 🔴 BIG", "")
    name = row.split(" · ", 2)[-1].split(" (")[0]
    k = keyed(row)
    if k in DONE or name in DONE or f"(class?) · {name}" in DONE:
        return True
    hit = re.compile(re.escape(name) + r"(?![\w])")  # 'Quiz 1' must not match 'Quiz 10'
    return any(hit.search(l) for l in ov.splitlines() if re.match(r"^\s*- \[x\]", l, re.I))


@cache
def bb_rows():
    """One Blackboard pull per run, this Monday through 240 days out (Plan + Assignments.md share it).
    Returns (rows, pulled_at). Blackboard down or Wi-Fi off → the last good pull from bb-cache.txt."""
    mon = date.today() - timedelta(days=date.today().weekday())
    try:
        out = subprocess.run([sys.executable, str(BB), mon.isoformat(), (mon + timedelta(days=240)).isoformat()],
                             capture_output=True, text=True, encoding="utf-8", check=True, timeout=120,
                             creationflags=NO_WINDOW).stdout
        rows = [l.replace("- [ ] ", "") for l in out.splitlines() if l.startswith("- [ ]")]
        if not rows:
            raise RuntimeError("Blackboard returned no assignments")
        BB_CACHE.write_text("\n".join(rows), encoding="utf-8")
        return rows, None
    except Exception as e:
        if not BB_CACHE.exists():
            raise
        log(f"blackboard FAILED, using cache: {e!r}")
        return BB_CACHE.read_text(encoding="utf-8").splitlines(), datetime.fromtimestamp(BB_CACHE.stat().st_mtime)


def content_action():
    """The item furthest right on Creative/Content Pipeline.md (Posted excluded) + that stage's '> next:' moves."""
    p = VAULT / "Creative/Content Pipeline.md"
    if not p.exists():
        return None
    stages = re.findall(r"(?ms)^### (.+?)\n(.*?)(?=^### |^## |\Z)", p.read_text(encoding="utf-8"))
    for name, sec in reversed([s for s in stages if s[0].strip() != "Posted"]):
        item = re.search(r"^- \[ \] (.+)", sec, re.M)
        if item:
            nxt = re.search(r"^> next: (.+)", sec, re.M)
            return f"{item.group(1).split(':')[0]} ({name.strip()}) → {nxt.group(1) if nxt else 'move it forward'}"
    return None


def advance_content(done):
    """Main move of the current video ticked (in `done`) → cut it and its sub-lines into the next column.
    From Ready to post it becomes a row in the Posted table. Low-drive ticks don't move it."""
    p = VAULT / "Creative/Content Pipeline.md"
    if not (c := content_action()):
        return
    name, steps = c.split(" → ", 1)
    title, stage = name.rsplit(" (", 1)
    stage = stage.rstrip(")")
    if f"{title}: {steps.split(' · low drive: ')[0]}" not in done:
        return
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    heads = [(i, l[4:].strip()) for i, l in enumerate(lines) if l.startswith("### ")]
    order = [h for _, h in heads]
    nxt = order[order.index(stage) + 1]
    s = next(i for i, h in heads if h == stage)
    at = next(i for i in range(s + 1, len(lines)) if lines[i].startswith("- [ ] ") and lines[i][6:].split(":")[0].strip() == title)
    end = at + 1
    while end < len(lines) and lines[end].startswith(("\t", "    ")):
        end += 1
    block = lines[at:end]
    del lines[at:end]
    t = next(i for i, l in enumerate(lines) if l.startswith("### ") and l[4:].strip() == nxt)
    if nxt == "Posted":  # table row after the |---| line; he fills views/subs/CTR
        t = next(i for i in range(t, len(lines)) if lines[i].startswith("|---"))
        block = [f"| {TODAY:%m/%d} | {title} | | | |\n"]
    elif t + 1 < len(lines) and lines[t + 1].startswith("> "):
        t += 1
    lines[t + 1:t + 1] = block
    p.write_text("".join(lines), encoding="utf-8")
    log(f"content: {title} {stage} -> {nxt}")


def note_path(d):
    return VAULT / f"Journals/{d:%Y} Journals/{d:%m %B}/{d:%Y.%m.%d}.md"


TODO_SEC = re.compile(r"(?ms)^## To do\n.*?(?=^#{1,2} |^×|\Z)")
ASSIGNMENT = re.compile(r"^(?:[A-Z]{2,4} \d{3}|\(class\?\)) · .+ — (tonight|tmrw|\w{3} \d\d/\d\d \(\d+d\))( \d{1,2}:\d\d [AP]M)?( · BIG)?$")  # a Plan row


def carry_todos(body, days=7):
    """Move unchecked to-dos from the last `days` daily notes' ## To do into today's. Old line becomes '- [>]' (moved).
    Only ## To do is read, and Plan-style assignment rows are skipped: Plan rebuilds those from Blackboard + receipts."""
    have = set(re.findall(r"(?m)^\s*- \[.\] (.+\S)", body))
    moved = []

    def move(m):
        if ASSIGNMENT.match(m.group(2)):
            return m.group(0)
        moved.append(m.group(2))
        return f"{m.group(1)}- [>] {m.group(2)}"

    for i in range(days, 0, -1):
        p = note_path(TODAY - timedelta(days=i))
        if not p.exists() or p.stat().st_mtime > time.time() - 180:  # skip a note he's typing in
            continue
        old = p.read_text(encoding="utf-8")
        new = TODO_SEC.sub(lambda s: re.sub(r"(?m)^(\s*)- \[ \] (.+\S)", move, s.group(0)), old)
        if new != old:
            p.write_text(new, encoding="utf-8")
    add = [t for t in dict.fromkeys(moved) if t not in have]
    if add:
        lines = "".join(f"- [ ] {t}\n" for t in add)
        body = re.sub(r"(## To do\n)(- \[ \] \n)?", lambda m: m.group(1) + lines, body, count=1) \
            if "## To do" in body else body + f"\n## To do\n{lines}"
    return body


PLAN = re.compile(r"(?ms)^#{1,3} Plan\n(.*?)(?=^#{1,2} |\Z)")  # any # level (a stray "# Plan" once spawned a 2nd Plan); the script owns this whole section; ticks inside it are kept
CHAPTERS = VAULT / "Mission/Chapters"


def due_date(row):
    """'Thu 10/22 · ...' → date. The feed has no year: pick the one nearest today, so Dec → Jan rolls over."""
    m = re.match(r"\w{3} (\d{2})/(\d{2})", row)
    if not m:
        return None
    d = date(TODAY.year, int(m.group(1)), int(m.group(2)))
    if (d - TODAY).days < -180:
        d = d.replace(year=d.year + 1)
    elif (d - TODAY).days > 185:
        d = d.replace(year=d.year - 1)
    return d


def keyed(row):
    """'Thu 10/29 · 11:59 PM — CS 201 · Quiz 7 (10 pts) 🔴 BIG' → 'CS 201 · Quiz 7' (the key in DONE)."""
    return row.replace(" 🔴 BIG", "").split(" — ", 1)[-1].split(" (")[0]


def tick_key(text):
    """A ticked line → its DONE key. Drops ~~, the Tasks plugin's '✅ 2026-11-15' / '📅 …' stamps, and ' — when'."""
    text = re.sub(r"\s*[✅📅]\s*\d{4}-\d{2}-\d{2}", "", text.replace("~~", ""))
    return text.split(" — ")[0].strip()


def ticked_by_hand(body):
    """Boxes he ticked inside the Plan block → DONE, so the rebuild keeps them crossed out."""
    m = PLAN.search(body)
    return [tick_key(t) for t in re.findall(r"(?m)^- \[x\] (.+)$", m.group(1) if m else "", re.I)]


def ticked_in_calendar():
    """Boxes he ticked in Assignments.md → DONE."""
    if not CALENDAR.exists():
        return []
    return [tick_key(t) for t in re.findall(r"(?m)^- \[x\] (.+)$", CALENDAR.read_text(encoding="utf-8"), re.I)]


def remember():
    """One chapter or video note a day: its Do this / Takeaway line (else its opening), so the words come back on their own."""
    ch = sorted([p for p in CHAPTERS.glob("*.md") if not p.stem.startswith("ō")]
                + [p for p in (VAULT / "Creative/Video/Video Notes").glob("*.md") if "[!tip] Takeaway" in p.read_text(encoding="utf-8")])
    if not ch:
        return None
    p = ch[TODAY.toordinal() % len(ch)]
    t = p.read_text(encoding="utf-8")
    m = re.search(r"(?m)^> \[!tip\][^\n]*\n> (.+)$", t) or re.search(r"(?m)^(?:> )?\*(.+)\*\s*$", t)
    if not m:
        return None
    line = m.group(1).strip()  # long Do-this: first sentence only; short ones ("record. document. ...") stay whole
    return f"{line if len(line) <= 90 else re.split(r'(?<=[.!?]) ', line)[0]} · [[{p.stem}]]"


QUESTIONS = VAULT / "Claude Workspace/Seeds.md"
THINK = "%%think%%"  # hidden Obsidian comment marking the day's question lines in ## Notes; filer.py skips them and reads them as context


def think_question():
    """One seed (a line to ponder, not a question) a day from Seeds.md, themes interleaved so back-to-back days differ."""
    if not QUESTIONS.exists():
        return None
    by = {}
    for ch, block in re.findall(r"(?ms)^## (.+?)\n(.*?)(?=^## |\Z)", QUESTIONS.read_text(encoding="utf-8")):
        if (qs := re.findall(r"(?m)^- (.+\S)", block)):
            by[ch.strip()] = qs
    flat = [(ch, qs[i]) for i in range(max(map(len, by.values()), default=0)) for ch, qs in by.items() if i < len(qs)]
    if not flat:
        return None
    ch, q = flat[TODAY.toordinal() % len(flat)]
    link = f" · [[{ch}]]" if (CHAPTERS / f"{ch}.md").exists() else ""  # seed theme = chapter name
    return f"*{q}*{link} {THINK}\n\n- "


def throwback():
    """A line he wrote in ō.md about 30 days ago (within a day of that), else an older one by rotation."""
    p = VAULT / "Mission/ō.md"
    if not p.exists():
        return None
    entries, day = [], None
    for l in p.read_text(encoding="utf-8").splitlines():
        if (m := re.match(r"^(\d+)/(\d+)/(\d\d)\s*$", l)):
            day = date(2000 + int(m.group(3)), int(m.group(1)), int(m.group(2)))
        elif day and (m := re.match(r"^\t[•⁃-]\t(.+?)\s*\^(o\d+-\d+)\s*$", l)):
            entries.append((day, m.group(1), m.group(2)))
    old = [e for e in entries if e[0] <= TODAY - timedelta(days=30)]
    if not old:
        return None
    target = TODAY - timedelta(days=30)
    near = min(old, key=lambda e: abs((e[0] - target).days))
    d, text, bid = near if abs((near[0] - target).days) <= 1 else old[TODAY.toordinal() % len(old)]
    text = text if len(text) <= 160 else text[:157].rsplit(" ", 1)[0] + "…"
    return f"{text} · [[ō#^{bid}|{d.month}/{d.day}/{d:%y}]]"


def contents():
    """Mission/Chapters/ō — Contents.md: every chapter, newest stress point first, opening line + its Do-this."""
    rows = []
    for p in CHAPTERS.glob("*.md"):
        if p.stem.startswith("ō"):
            continue
        t = p.read_text(encoding="utf-8")
        op = re.search(r"(?m)^(?:> )?\*(.+)\*\s*$", t)
        do = re.search(r"(?m)^> \[!tip\][^\n]*\n> (.+)$", t)
        last = re.search(r"(?m)^last: (\S+)", t)
        rows.append((last.group(1) if last else "", p.stem, op.group(1) if op else "", do.group(1) if do else ""))
    L = ["# ō", "*Your own words, by what you're going through. Newest first. Open the one you're in.*", ""]
    for i, (_, stem, op, do) in enumerate(sorted(rows, reverse=True), 1):
        L += [f"**{i}. [[{stem}]]**", f"*{op}*" + (f"  \n→ {do}" if do and do != op else ""), ""]
    (CHAPTERS / "ō — Contents.md").write_text("\n".join(L), encoding="utf-8")


NEVER_OPEN = set(filter(None, os.environ.get("NEVER_OPEN", "").split(",")))  # e.g. a notes file that holds keys
SKIP = (".obsidian", ".trash", ".archive", "Journals/20", "attachments", ".pytest_cache")


def vault_index():
    """Claude Workspace/vault-index.md: every note outside the dailies with its first real line, so Claude can
    find anything in one read. Notes named in NEVER_OPEN are listed by name only, never opened."""
    L = ["# Vault index", "*Rebuilt hourly by posts.py. For Claude: read this first, then open only the notes you need.*", ""]
    for folder in sorted({p.parent for p in VAULT.rglob("*.md")}, key=lambda f: f.as_posix().lower()):
        rel = folder.relative_to(VAULT).as_posix()
        if any(s in rel + "/" for s in SKIP):
            continue
        notes = sorted(folder.glob("*.md"), key=lambda p: p.name.lower())
        L.append(f"## {rel if rel != '.' else '(root)'}")
        for n in notes:
            first = ""
            if n.name not in NEVER_OPEN:
                body = re.sub(r"\A---\n.*?\n---\n", "", n.read_text(encoding="utf-8", errors="ignore"), flags=re.S)
                first = next((re.sub(r"[#*>\[\]!]|^- ", "", l).strip() for l in body.splitlines()
                              if re.sub(r"[#*>\[\]!-]", "", l).strip() and "http" not in l
                              and not re.fullmatch(r"\s*#\w+\s*", l)), "")[:90]  # skip embeds/links and bare #tags
                if " " not in first and len(first) >= 8 and re.search(r"\d", first) and re.search(r"[^\w./:-]", first):
                    first = "(first line hidden: looks like a password)"
            L.append(f"- [[{n.stem}]]" + (f" — {first}" if first and first.lower() != n.stem.lower() else ""))
        L.append("")
    (VAULT / "Claude Workspace/vault-index.md").write_text("\n".join(L), encoding="utf-8")


def due_time(row):
    """'Thu 11/19 · 04:45 PM — …' → '4:45 PM', or '' for the usual 11:59 PM."""
    t = row.split(" · ", 2)[1].split(" — ")[0].lstrip("0")
    return "" if t == "11:59 PM" else t


def assignment_calendar(start, ov):
    """Assignments.md: every assignment from this Monday to the end of the feed, by week and day. Rebuilt each run."""
    if CALENDAR.exists() and CALENDAR.stat().st_mtime > time.time() - 180:  # he's ticking boxes: try next run
        return
    rows, _ = bb_rows()
    days = {}
    for r in rows:
        days.setdefault(due_date(r), []).append(r)
    L, week = ["Auto-updates hourly from the Blackboard calendar. Tick a box to mark it done."], None
    for d in sorted(days):
        m = d - timedelta(days=d.weekday())
        if m != week:
            week = m
            L.append(f"\n## Week of {m:%b} {m.day}")
        L.append(f"\n### {d:%a %m/%d}" + (" (today)" if d == start else ""))
        for r in days[d]:
            t = f"{keyed(r)} — {r.split(' · ')[1].split(' — ')[0].lstrip('0')}" + (" · BIG" if "BIG" in r else "")
            L.append((f"- [x] ~~{t}~~" if checked(r, ov) else f"- [ ] {t}") + f" 📅 {d.isoformat()}")  # 📅 = Tasks plugin due date, so the daily note can query it with the PC off
    CALENDAR.write_text("\n".join(L) + "\n", encoding="utf-8")


def sync_receipts():
    """Blackboard "Assessment submitted" emails in classic Outlook → done. Own process with a time limit:
    a stuck Outlook can't hold up the Plan."""
    try:
        r = subprocess.run([sys.executable, str(HERE / "submitted.py")], capture_output=True, text=True, timeout=120,
                           creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:  # Outlook busy or starting up: the next run (15 min) retries, not an error
        log("sync_receipts skipped: Outlook did not answer in 120 s")
        return
    if r.returncode:
        raise RuntimeError(f"submitted.py exit {r.returncode}: {(r.stderr or '').strip().splitlines()[-1:]}")


def said_yesterday(start):
    y = note_path(start - timedelta(days=1))
    m = re.search(r"(?ms)^## Tomorrow\n(.*?)(?=^## |^×|\Z)", y.read_text(encoding="utf-8")) if y.exists() else None
    return " / ".join(l.strip() for l in m.group(1).splitlines() if l.strip()) if m else ""


def content_boxes():
    """Each stage move of the current video is a box, keyed by video so the next video starts unticked."""
    if not (c := content_action()):
        return []
    name, steps = c.split(" → ", 1)
    out = []
    for step in steps.split(" · low drive: "):
        t = f"{name.rsplit(' (', 1)[0]}: {step}"
        out.append(f"- [x] ~~{t}~~" if t in DONE else f"- [ ] {t}")
    return out


def week_boxes(start, skip):
    """Claude Workspace/Week Plan.md: lines under '## YYYY-MM-DD' for `start`, plus earlier days' lines not yet done
    (marked carried; Blackboard items only). Key = text before ' — ', so Blackboard items use their 'CLASS · name' key. Skips keys in `skip`."""
    p = VAULT / "Claude Workspace/Week Plan.md"
    if not p.exists():
        return []
    out, seen = [], set(skip)
    for d, sec in re.findall(r"(?ms)^## (\d{4}-\d{2}-\d{2})\n(.*?)(?=^## |\Z)", p.read_text(encoding="utf-8")):
        d = date.fromisoformat(d)
        if d > start:
            continue
        for t in re.findall(r"(?m)^- \[ \] (.+\S)", sec):
            k = tick_key(t)
            if k in seen or (d < start and (" · " not in k or k in DONE or k.split(" · ", 1)[-1] in DONE)):
                continue
            seen.add(k)
            t = t if d == start else f"{t} (carried from {d:%a})"
            out.append(f"- [x] ~~{t}~~" if k in DONE else f"- [ ] {t}")
    return out


def site_boxes():
    """First open line of Creative/Site oth/Site Next.md not ticked in a Plan → one 'Site: …' box."""
    p = VAULT / "Creative/Site oth/Site Next.md"
    if not p.exists():
        return []
    for t in re.findall(r"(?m)^- \[ \] (.+)$", p.read_text(encoding="utf-8")):
        if (k := f"Site: {t.strip()}") not in DONE:
            return [f"- [ ] {k}"]
    return []


def health(rows, start):
    """Problems he should see at 8 AM instead of trusting a wrong Plan. Empty when all is well."""
    out = []
    if (n := sum("(class?)" in r for r in rows if (due_date(r) or start) >= start)):
        out.append(f'- {n} upcoming {"item shows" if n == 1 else "items show"} (class?): tell Claude "refresh class map"')
    since = f"{datetime.now() - timedelta(days=1):%Y-%m-%d %H:%M}"
    fails = {l[17:].split(" FAILED")[0] for l in LOG.read_text(encoding="utf-8").splitlines()
             if "FAILED" in l and "using cache" not in l and l[:16] >= since} if LOG.exists() else set()
    if fails:
        out.append(f"- Script error in the last 24 h ({', '.join(sorted(fails))}): tell Claude \"check posts.log\"")
    last = json.loads((HERE / "state.json").read_text(encoding="utf-8")).get("last_run", "") if (HERE / "state.json").exists() else ""
    if last and datetime.fromisoformat(last) < datetime.now() - timedelta(days=8):
        out.append(f'- Sunday sweep last ran {last[5:10].replace("-", "/")}: tell Claude "run the sweep"')
    if (VAULT / "! Filer error.md").exists():
        out.append("- Filer error: open [[! Filer error]]")
    return out


def home(day=None):
    """Fills ## Plan in today's daily note (owns the whole section; boxes he ticks are kept) and carries open to-dos in.
    Local only; Obsidian Sync carries it to the phone. From 10 PM on, each run also builds tomorrow's note + Plan,
    so it's on the phone in the morning even if the PC is shut down overnight."""
    global TODAY, DONE
    start = TODAY = day or date.today()
    ahead = start != date.today()  # tomorrow's pre-build: Plan only, no to-do carry / content move / calendar
    if not ahead:
        safe(contents)
        safe(vault_index)
    p = note_path(start)
    if not p.exists():  # same file Obsidian's Daily Notes would make, from the same template
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((VAULT / "Journals/Daily Note Template.md").read_text(encoding="utf-8"), encoding="utf-8")
    elif p.stat().st_mtime > time.time() - 180:  # he's typing in it: try next run
        return
    body = p.read_text(encoding="utf-8")
    state = json.loads(BOARD.read_text(encoding="utf-8")) if BOARD.exists() else {"posted": {}, "done": []}
    if (mine := [k for k in ticked_by_hand(body) + ticked_in_calendar() if k not in state["done"]]):
        state["done"] += mine
        BOARD.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    if not ahead:
        safe(sync_receipts)
    DONE = set(json.loads(BOARD.read_text(encoding="utf-8"))["done"])
    ov = overview()
    rows, stale = bb_rows()

    # today + tomorrow only; the whole semester lives in Assignments.md. Done ones stay, crossed out
    due = []
    for r in rows:
        d = due_date(r)
        if d and start <= d <= start + timedelta(days=1):
            due.append((d, r, checked(r, ov)))
    S = []  # (heading, lines): each part of the Plan is its own ### section so it reads in pieces

    def sec(head, lines):
        if lines:
            S.append(f"### {head}\n" + "\n".join(lines))

    warn = [f"- Blackboard unreachable — list from {stale:%a %I:%M %p}"] if stale else []
    sec("Heads up", warn + safe(health, rows, start, default=[]))
    L = []
    for d, r, done in sorted(due, key=lambda x: (x[2], x[0], x[1])):
        t = f"{keyed(r)} — {'tonight' if d == start else 'tmrw'}" + (f" {due_time(r)}" if due_time(r) else "") \
            + (" · BIG" if "BIG" in r else "")
        L.append(f"- [x] ~~{t}~~" if done else f"- [ ] {t}")
    # three tiers, by what he does with each: do it today (boxes) → know it's coming (list) → read it (quiet callout)
    # 12/1/2026: video pipeline paused (he asked); site + branding moves show instead. Swap back to resume videos.
    # if not ahead:
    #     safe(advance_content, DONE)
    # L += safe(content_boxes, default=[])
    L += safe(week_boxes, start, {keyed(r) for _, r, _ in due}, default=[])
    L += safe(site_boxes, default=[])
    sec("Today", L or ["- nothing due"])
    bigs = sorted((due_date(r), keyed(r)) for r in rows if "BIG" in r and not checked(r, ov)
                  and start + timedelta(days=1) < due_date(r) <= start + timedelta(days=14))
    sec("Coming up", [f"- {k} — {d:%a %m/%d} ({(d - start).days}d)" for d, k in bigs] + ["- full semester: [[Assignments]]"])
    if (said := safe(said_yesterday, start)):
        sec("Yesterday you said", [said])
    t = safe(throwback)
    quiet = [x for x in (safe(remember), f"you wrote: {t}" if t else None) if x]
    if quiet:
        S.append("> [!quote] Remember\n" + "\n>\n".join(f"> {x}" for x in quiet))
    block = "## Plan\n" + "\n\n".join(S) + "\n"

    if (m := PLAN.search(body)):
        body = body[:m.start()] + block + body[m.end():]
    else:  # older notes made from the old template: Plan goes above everything after the frontmatter
        fm = re.match(r"---\n.*?\n---\n", body, re.S)
        cut = fm.end() if fm else 0
        body = body[:cut] + block + body[cut:]
    if THINK not in body and (n := re.search(r"(?ms)^## Notes\n.*?(?=^## |\Z)", body)) and (q := safe(think_question)):
        # seed goes at the bottom of Notes, under his quick jots
        body = body[:n.start()] + n.group(0).rstrip("\n") + f"\n\n---\n\n{q}\n\n" + body[n.end():]  # --- = divider between jots and seed
    if not ahead:
        body = safe(carry_todos, body, default=body)
    p.write_text(body, encoding="utf-8")
    if ahead:
        return
    safe(assignment_calendar, start, ov)
    if datetime.now().hour >= 22:
        safe(home, start + timedelta(days=1))


if __name__ == "__main__":
    if sys.argv[1:2] != ["home"]:
        sys.exit("usage: python posts.py home")
    try:
        wait_for_net(2)  # just woke: give Wi-Fi 2 min, then go on with the cached Blackboard list
        home()
        log("home ok")
    except Exception as e:
        log(f"home FAILED: {e!r}")
        raise
