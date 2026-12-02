"""Real-time inbox filer. Task Scheduler runs it every 15 min while the PC is on.

  python filer.py            file new ## Notes lines from today's + yesterday's daily note into the vault
  python filer.py --dry-run  classify + show where each would go; writes nothing

He types one thought per line under ## Notes (phone or laptop, Obsidian Sync carries it). Lines above and below × are read.
AI (no tools, settings ignored) only answers "where does this go + how to word it".
This script does every write, verifies it, then tags the line in place: "→ [[Money]]" / "→ To do". The line stays
(the daily note is his log); "nothing to save" lines stay untagged. Failed lines stay untagged and retry.
Verbatim safety copy: Journals/Inbox Archive.md (30 days).
Vault-only since 2026-11-22: no Discord code or inbox.py import.
"""
import hashlib, json, os, re, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
VAULT = Path(os.environ.get("VAULT_PATH", Path.home() / "vault"))
ARCHIVE = VAULT / "Journals/Inbox Archive.md"
STATE = HERE / "filer-state.json"
LOG = HERE / "logs" / "filer.log"
DRY = "--dry-run" in sys.argv
CLAUDE = Path.home() / ".local/bin/claude.exe"
ALLOWED = ("Notes/People/", "Notes/Creators/", "Notes/Ideas/", "Notes/Books/", "Creative/", "0 Cyber & School/notes/")


def log(msg):
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M} {msg}\n")


def alert(text):
    if not DRY:
        (VAULT / "! Filer error.md").write_text(f"⚠️ **inbox filer:** {text}\n\nDelete this note once it's fixed.\n", encoding="utf-8")


NOTES_DAYS = 2  # today + yesterday: a thought written late at night still gets filed next morning
TAG = re.compile(r" → (\[\[.+?\]\]|To do)\s*$")


def daily_path(d):
    return VAULT / f"Journals/{d:%Y} Journals/{d:%m %B}/{d:%Y.%m.%d}.md"


def notes_lines(p):
    """(line, text) for each untagged line under ## Notes, above AND below the × line, up to the next heading.
    (2026-11-18: he writes below ×, so it's read too; the × line itself stays.)"""
    sec = re.search(r"(?ms)^## Notes\n(.*?)(?=^## |\Z)", p.read_text(encoding="utf-8"))
    out = []
    for l in (sec.group(1).splitlines() if sec else []):
        if "%%think%%" in l:  # the day's Think question lines (posts.py) are context, not notes
            continue
        text = re.sub(r"^\s*(- \[ \] |[-*⁃] )", "", l).strip()
        if text in ("×", "---"):  # --- = posts.py's divider above the seed
            continue
        if text and not TAG.search(l) and not re.match(r"(\d+\.\s*)?Q\d+", text):
            out.append((l, text))
    return out


def note_messages():
    """Untagged ## Notes lines from recent daily notes, in the order written, timestamped by the note's last change."""
    out = []
    for i in range(NOTES_DAYS):
        p = daily_path(date.today() - timedelta(days=i))
        if not p.exists():
            continue
        ts = datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()
        for raw, text in notes_lines(p):
            out.append({"id": str(int(hashlib.sha1(f"{p.stem}|{text}".encode()).hexdigest()[:12], 16)), "content": text,
                        "timestamp": ts, "raw": raw, "path": p})
    return out


def archived_ids():
    return set(re.findall(r"<!-- id:(\d+) -->", ARCHIVE.read_text(encoding="utf-8"))) if ARCHIVE.exists() else set()


def archive_note(new):
    """Verbatim copy into the safety archive before anything is filed; exits if it didn't land."""
    lines = [f"- [{datetime.now():%a %m/%d %I:%M %p}] {m['content']} <!-- id:{m['id']} -->" for m in new]
    with ARCHIVE.open("a", encoding="utf-8") as f:
        f.write(f"\n## Captured {datetime.now():%Y-%m-%d %a %I:%M %p}\n" + "\n".join(lines) + "\n")
    if {m["id"] for m in new} - archived_ids():
        sys.exit("VERIFY FAILED: notes lines not in archive — nothing filed")


def prune_archive(days=30):
    """Drop '## Captured' blocks older than `days` from the safety copy."""
    if not ARCHIVE.exists():
        return
    cutoff = datetime.now() - timedelta(days=days)
    head, *blocks = re.split(r"(?m)^(?=## Captured )", ARCHIVE.read_text(encoding="utf-8"))
    keep = [b for b in blocks if datetime.strptime(b.splitlines()[0][12:].strip(), "%Y-%m-%d %a %I:%M %p") >= cutoff]
    ARCHIVE.write_text(head + "".join(keep), encoding="utf-8")


def tag_filed(done):
    """Tag each filed line in place with where it went (→ [[Money]]). The line itself stays: the daily note is the log."""
    for p in {m["path"] for m in note_messages()}:
        body = p.read_text(encoding="utf-8")
        for m in (m for m in note_messages() if m["path"] == p and m["id"] in done):
            d = done[m["id"]]
            w = d["where"]
            if w.startswith("(") or d.get("joined"):  # nothing to save, or a continuation line: one tag per thought, on its first line
                continue
            ch = d.get("chapter")  # realization: link the chapter it went into, not the raw log
            links = [ch] if ch and w == "Mission/ō.md" else [Path(w).stem]
            tag = "To do" if w.startswith("Journals/20") else " · ".join(f"[[{x}]]" for x in links + d.get("also", []))
            body = re.sub(rf"(?m)^{re.escape(m['raw'])}$", lambda _: f"{m['raw']} → {tag}", body, count=1)  # also the last line with no newline
        p.write_text(body, encoding="utf-8")


def names(folder):
    return sorted(p.relative_to(VAULT).as_posix() for p in (VAULT / folder).rglob("*.md"))


def prompt(msgs, ctx=""):
    aliases = json.loads((HERE / "config.json").read_text(encoding="utf-8")).get("people_aliases", {})
    people = [f"{s} (= {aliases[s]})" if s in aliases else s
              for s in (Path(p).stem for p in names("Notes/People")) if "template" not in s.lower()]
    files = names("Notes/Ideas") + names("Creative") + names("Notes/Books")
    items = "\n".join(f'{m["id"]} [{m["path"].stem}]: {m["content"]}' for m in msgs)
    chapters = "; ".join(f'"{t}" ({o})' for t, o in chapter_list()) or "none yet"
    return f"""You sort one person's quick notes into their Obsidian vault. Reply with ONLY a JSON list, no prose.
For each note: {{"id": "...", "kind": KIND, "file": FILE, "text": TEXT, "chapter": CHAPTER}}
Each note is one line from the ## Notes section of his daily note (tagged with that note's date), listed in the order he wrote them.
CHAINS: he often writes one thought across several lines in a row. Consecutive lines from the same daily note that read as one continuing thought (same subject, refers back with "it"/"that"/"tho", finishes the sentence, or adds detail — e.g. a quote followed by its book title or author) are ONE chain, however many there are. For the FIRST note of a chain, write TEXT as the whole combined thought in order; for every later note in it reply ONLY {{"id": "...", "continues": "<first note's id>"}}. A clearly new subject starts a new note even on the next line.
CHAPTER: his notes on personal stress points live in chapters, each titled as a short, gentle phrase pointing the way through the struggle (e.g. "Take your time", "Learn to let go"). Existing chapters (title + opening line): {chapters}.
- For a "realization", CHAPTER is REQUIRED: the existing chapter it fits (prefer existing — similar things share a chapter), or a NEW title in the same style (short, plain, gentle, e.g. "Let them see you" — no clever twists) only if nothing fits.
- For a "book" note (a quote or thought from a book) that clearly speaks to one of these chapters, set CHAPTER to that chapter and add "excerpt": the shortest exact phrase copied from TEXT that carries the point (under 20 words, no paraphrase). Prefer an existing chapter; a NEW title in the same style is allowed only if the quote names a real stress point none of them cover. If nothing fits, CHAPTER = "" and no excerpt.
- For any other note that shows him IN one of these struggles right now (e.g. "im overthinking this video"), set CHAPTER to that existing chapter so it can remind him. Otherwise CHAPTER = "".
KIND is one of:
- "person": someone he knows personally or will talk to. If they match an existing file, FILE = "Notes/People/<exact file name>.md" (existing: {", ".join(people)}). If new, FILE = "new" and add "name": "<Full Name>".
- "creator": an artist / creator / public figure he follows but doesn't know personally. FILE = "Notes/Creators/<Name>.md" (existing: {", ".join(Path(p).stem for p in names("Notes/Creators"))})
- "idea": app / product / kit / project concept. FILE = an existing or new file under Notes/Ideas/
- "video": a video he wants to make, OR new info about one (title, hook, thumbnail, what to show, why it'll perform). FILE = "Creative/Content Pipeline.md". Videos already on his board: {"; ".join(f'"{t}"' for t in board_items()) or "none"}. If the note is about one of them, add "item": "<that exact title>"; if it's a new video, "item": "".
- "creative": a specific thing to MAKE — a beat, sound, or design concept (not a video). FILE = an existing or new file under Creative/
- "realization": a lesson, rule of thumb, insight, or realization — about life, faith, character, OR craft (music/video/design lessons count). FILE = "Mission/ō.md"
- "book": a quote from or thought about a book. FILE = an existing or new file under Notes/Books/. TEXT = only the quote or thought. Drop attribution — "Excerpt From", the book title, the author's name — since the file already is that book; keep a location marker if given, at the end as "(Law 25)" / "(p. 40)". Lines that are only attribution (title, author, "Excerpt From") belong to the chain of the quote before them.
- "cyber": something learned about cybersecurity, IT, or school tech topics. FILE = "0 Cyber & School/notes/Cyber Notes.md"
- "vocab": a single word (or short term) on its own line that he's saving to learn — not a reply like "ok". FILE = "Vocab.md". TEXT = the word, correctly spelled (if he misspelled it, use the real word he most likely meant). Also add "pron": simple respelling with stress in caps (KIL-ee-oh-koz-əm), "pos": part of speech, "means": plain definition in 1-2 sentences, "from": origin/roots in one line, "use": one example sentence.
- "task": something to do. FILE = "today"
- "unsure": you can't tell. FILE = "To Sort"
- "nothing": a short reply with nothing worth saving ("ok", "done", "bet", "thanks"). FILE = ""
Existing files: {", ".join(files)}
TEXT = the note, lightly cleaned (keep his words and slang; fix only obvious typos). Never invent details.
{ctx}Notes:
{items}"""


def ask_ai(text, what="classify"):
    """One no-tools Claude call that must answer with a JSON list. Returns the list, or None on failure."""
    try:
        r = subprocess.run([str(CLAUDE), "-p", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
                            "--no-session-persistence"], input=text, capture_output=True,
                           text=True, encoding="utf-8", timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console pop-up every 15 min
        out = r.stdout.strip()
        m = re.search(r"\[.*\]", out, re.S)
        if r.returncode != 0 or not m:
            log(f"{what} failed (rc {r.returncode}): {out[:300]}")
            return None
        return json.loads(m.group(0))
    except Exception as ex:
        log(f"{what} error: {ex}")
        return None


def classify(msgs, ctx=""):
    """Returns {id: dict} or None if the AI call failed or was flagged."""
    got = ask_ai(prompt(msgs, ctx))
    return {str(d["id"]): d for d in got} if got is not None else None


BOOK_LINE = re.compile(r"^- (.+) \((\d+/\d+/\d{2})\)$")  # an unlinked book line (linked ones end in "· [[Chapter]] ^bid")


def seed_chapter(title):
    """A chapter was just started: pull in existing ō entries and unlinked book quotes that clearly fit it."""
    p = CHAPTERS / f"{title}.md"
    have = set(re.findall(r"\^(o\d{6}-\d+)", p.read_text(encoding="utf-8")))
    opening = next((o for t, o in chapter_list() if t == title), "")
    cands, day = {}, ""
    for l in (VAULT / "Mission/ō.md").read_text(encoding="utf-8").splitlines():
        if re.match(r"^\d+/\d+/\d+$", l.strip()):
            day = l.strip()
        elif (m := re.match(r"^\s*[•⁃]\s*(.+?)\s*\^(o\d{6}-\d+)\s*$", l)) and m.group(2) not in have:
            cands[m.group(2)] = ("log", day, m.group(1))
    for bp in sorted((VAULT / "Notes/Books").glob("*.md")):
        for i, l in enumerate(bp.read_text(encoding="utf-8").splitlines()):
            if m := BOOK_LINE.match(l):
                cands[f"b{len(cands)}"] = ("book", bp, i, m.group(1), m.group(2))
    if not cands:
        return
    listing = "\n".join(f'{k}: {v[2]}' if v[0] == "log" else f'{k} [book: {v[1].stem}]: {v[3]}' for k, v in cands.items())
    got = ask_ai(f"""A new chapter was just started in his notes: "{title}" (opening line: "{opening}").
Chapters hold his notes on one personal stress point. From his existing notes below, pick the ones that clearly speak to THIS chapter — at most 6, and none is a fine answer. Reply with ONLY a JSON list, no prose: {{"id": "..."}} for each pick; for a [book] pick also add "excerpt": the shortest exact phrase copied from it that carries the point (under 20 words).
{listing}""", "seed")
    for d in got or []:
        v = cands.get(str(d.get("id")))
        if not v:
            continue
        if v[0] == "log":
            add_to_chapter(title, v[2], f"[[ō#^{d['id']}|{v[1]}]]")
        elif (ex := (d.get("excerpt") or "").strip()) and ex in v[3]:
            _, bp, i, text, stamp = v
            lines = bp.read_text(encoding="utf-8").splitlines(keepends=True)
            day = datetime.strptime(stamp, "%m/%d/%y")
            bid = f"b{day:%y%m%d}-{len(re.findall(rf'\^b{day:%y%m%d}-', ''.join(lines))) + 1}"
            lines[i] = lines[i].rstrip("\r\n") + f" · [[{title}]] ^{bid}\n"
            bp.write_text("".join(lines), encoding="utf-8")
            add_to_chapter(title, f"“{ex}” — {bp.stem}", f"[[{bp.stem}#^{bid}|{bp.stem} {stamp}]]")
        log(f"seeded: {d['id']} -> {title}")


def daily_note(d):
    p = VAULT / f"Journals/{d:%Y} Journals/{d:%m %B}/{d:%Y.%m.%d}.md"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((VAULT / "Journals/Daily Note Template.md").read_text(encoding="utf-8"), encoding="utf-8")
    return p


CHAPTERS = VAULT / "Mission/Chapters"
CONTENTS = CHAPTERS / "ō — Contents.md"


def chapter_list():
    """[(title, opening line)] from Mission/Chapters/."""
    out = []
    for p in sorted(CHAPTERS.glob("*.md")) if CHAPTERS.exists() else []:
        if p == CONTENTS:
            continue
        m = re.search(r"^(?:> )?\*(.+)\*\s*$", p.read_text(encoding="utf-8"), re.M)
        out.append((p.stem, m.group(1) if m else ""))
    return out


def set_props(p):
    """Frontmatter the ō base reads: tags, opening line, entry count, date of the newest entry."""
    body = re.sub(r"\A---\n.*?\n---\n", "", p.read_text(encoding="utf-8"), flags=re.S)
    m = re.search(r"^(?:> )?\*(.+)\*\s*$", body, re.M)
    srcs = body.rpartition("\n— ")[2].strip().split(" · ") if "\n— " in body else []
    dates = [datetime.strptime(d, "%m/%d/%y").date() for d in re.findall(r"\|[^\]|]*?(\d+/\d+/\d{2})\]\]", body)]  # ō sources and book sources ("Book 11/22/26")
    fm = ["---", "tags: [chapter]", f"opening: {json.dumps(m.group(1) if m else '', ensure_ascii=False)}",
          f"entries: {len(srcs)}", f"last: {max(dates).isoformat() if dates else ''}", "---", ""]
    p.write_text("\n".join(fm) + body, encoding="utf-8")


def add_to_chapter(title, text, src):
    """Continue an existing chapter (new line above its source line), or start a new one (the ō base lists it)."""
    title = re.sub(r'[\\/:*?"<>|]', "", title).strip()
    p = CHAPTERS / f"{title}.md"
    if p.exists():
        body = p.read_text(encoding="utf-8").rstrip("\n")
        head, sep, srcs = body.rpartition("\n— ")
        body = f"{head}\n{text}\n{sep}{srcs} · {src}" if sep else f"{body}\n\n{text}\n\n— {src}"
        p.write_text(body + "\n", encoding="utf-8")
    else:
        CHAPTERS.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# {title}\n\n> [!quote]\n> *{text}*\n\n— {src}\n", encoding="utf-8")
        NEW_CHAPTERS.append(title)  # main() seeds it with existing notes that fit
    set_props(p)


NEW_CHAPTERS = []


def append_line(p, line):
    """Append one line, making sure it starts on its own line."""
    body = p.read_text(encoding="utf-8") if p.exists() else ""
    sep = "" if not body or body.endswith("\n") else "\n"
    p.write_text(body + sep + line + "\n", encoding="utf-8")


PIPELINE = VAULT / "Creative/Content Pipeline.md"


def board_items():
    """Titles of the open videos on the content board (text before the first ':')."""
    if not PIPELINE.exists():
        return []
    board = PIPELINE.read_text(encoding="utf-8").split("\n## Board\n", 1)[-1].split("\n## ", 1)[0]
    return [t.split(":")[0].strip() for t in re.findall(r"(?m)^- \[ \] (.+)", board)]


def write(item, when):
    """Write one filed item; returns the path written. Raises on any problem."""
    kind, text, f = item["kind"], item["text"].strip(), item.get("file", "")
    stamp = f"{when.month}/{when.day}/{when:%y}"
    if kind in ("content", "video"):  # video idea or new info on one → the content board
        p = PIPELINE
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        title = (item.get("item") or "").strip()
        at = next((i for i, l in enumerate(lines) if title and l.startswith("- [ ] ")
                   and l[6:].split(":")[0].strip() == title), None)
        if at is not None:  # existing video: new sub-bullet after its last sub-line
            end = at + 1
            while end < len(lines) and lines[end].startswith(("\t", "    ")):
                end += 1
            lines.insert(end, f"\t- {text} ({stamp})\n")
        else:  # new video: Idea column, under its '> next:' line
            at = next((i for i, l in enumerate(lines) if l.strip() == "### Idea"), None)
            if at is None:
                raise ValueError("no ### Idea heading in Content Pipeline.md")
            at += 1 + (at + 1 < len(lines) and lines[at + 1].startswith("> "))
            lines.insert(at, f"- [ ] {text} ({stamp})\n\t- why: \n")
        p.write_text("".join(lines), encoding="utf-8")
    elif kind == "task":
        p = daily_note(when.date())
        body = p.read_text(encoding="utf-8")
        line = f"- [ ] {text}"
        body = re.sub(r"(## To do\n)(- \[ \] \n)?", lambda m: m.group(1) + line + "\n", body, count=1) \
            if "## To do" in body else body + f"\n## To do\n{line}\n"
        p.write_text(body, encoding="utf-8")
    elif kind == "realization":
        p = VAULT / "Mission/ō.md"
        body = p.read_text(encoding="utf-8").rstrip("\n")
        last_date = next((l for l in reversed(body.splitlines()) if re.match(r"^\d+/\d+/\d+$", l)), None)
        day = f"{when:%y%m%d}"
        bid = f"o{day}-{len(re.findall(rf'\^o{day}-', body)) + 1}"  # block id so the chapter links to this exact line
        body += ("" if last_date == stamp and body.splitlines()[-1].startswith("\t") else f"\n{stamp}") + f"\n\t⁃\t{text} ^{bid}\n"
        p.write_text(body, encoding="utf-8")
        if item.get("chapter"):
            add_to_chapter(item["chapter"], text, f"[[ō#^{bid}|{stamp}]]")
    elif kind == "person" and f == "new":
        # new people get initials as the file name (his convention), full name in frontmatter
        full = item.get("name", "").strip() or text.split()[0]
        words = [w for w in full.split() if w[0].isalpha()]
        # his convention is initials (TO, RA); a one-word name stays a name (Roland, not R)
        stem = "".join(w[0] for w in words).upper() if len(words) > 1 else (full.strip().title() or "Unknown")
        p = VAULT / f"Notes/People/{stem}.md"
        if p.exists():  # initials taken by someone else
            p = VAULT / f"Notes/People/{stem} ({full.split()[0]}).md"
        if not p.exists():
            tpl = (VAULT / "Notes/People/People template.md").read_text(encoding="utf-8")
            p.write_text(tpl.replace("tags: [ppl]", f"tags: [ppl]\nname: {full}", 1), encoding="utf-8")
        append_line(p, f"- {stamp}: {text}")
    elif kind == "vocab":
        p = VAULT / "Vocab.md"
        g = lambda k: str(item.get(k, "")).strip()
        src = f"[[{item['_src']}]]" if item.get("_src") else f"{when:%Y-%m-%d}"  # link back to the daily note it came from
        append_line(p, f"\n### {text}\n*{g('pron')}* · {g('pos')} · added {src}\n"
                       f"**Means:** {g('means')}\n**From:** {g('from')}\n**Use:** {g('use')}\n\n---")
    elif kind == "unsure" or not f:
        p = VAULT / "Journals/To Sort.md"
        head = "" if p.exists() else "# To Sort\nNotes the filer couldn't place. Say \"sort my inbox\" to Claude.\n"
        with p.open("a", encoding="utf-8") as fh:
            fh.write(f"{head}- [ ] [{stamp}] {text}\n")
    else:
        rel = f.replace("\\", "/").lstrip("/")
        if ".." in rel or not rel.endswith(".md") or not rel.startswith(ALLOWED):
            raise ValueError(f"refused path {rel!r}")
        p = VAULT / rel
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            tpl = VAULT / "Notes/People/People template.md"
            p.write_text(tpl.read_text(encoding="utf-8") if rel.startswith("Notes/People/") else f"# {p.stem}\n", encoding="utf-8")
        ch = re.sub(r'[\\/:*?"<>|]', "", item.get("chapter") or "").strip()
        ex = (item.get("excerpt") or "").strip()
        if kind == "book" and ch and ex and ex in text:
            # book quote that fits a chapter: small excerpt into the chapter, links both ways
            body = p.read_text(encoding="utf-8")
            bid = f"b{when:%y%m%d}-{len(re.findall(rf'\^b{when:%y%m%d}-', body)) + 1}"
            append_line(p, f"- {text} ({stamp}) · [[{ch}]] ^{bid}")
            add_to_chapter(ch, f"“{ex}” — {p.stem}", f"[[{p.stem}#^{bid}|{p.stem} {stamp}]]")
            item["_also"] = [ch]  # the daily-note tag lists every note this went to
        else:
            append_line(p, f"- {stamp}: {text}" if rel.startswith("Notes/People/") else f"- {text} ({stamp})")
    if text not in p.read_text(encoding="utf-8"):  # verify the write landed
        raise IOError(f"verify failed for {p}")
    return p


def main():
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"done": {}, "fails": 0}
    done = state["done"]  # id -> {"status": filed|tosort, "at": iso, "where": path}
    new = [m for m in note_messages() if m["id"] not in done]
    now = datetime.now(timezone.utc)
    if new and max(datetime.fromisoformat(m["timestamp"]) for m in new) > now - timedelta(minutes=3):
        new = []  # he's still typing in a daily note: wait until it's been quiet 3 min, so a thought files as one
    ctx = ""
    qs = {q for m in new for q in re.findall(r"(?m)^\*(.+?)\*(?: · \[\[(.+?)\]\])? %%think%%$", m["path"].read_text(encoding="utf-8"))}
    if qs:  # his daily note gave him a seed to ponder; what he writes off it is a realization
        ctx += "".join(f'His daily note gave him this line to ponder: "{q}"' + (f' (from chapter "{ch}")' if ch else "")
                       + '. A note that reflects on it is a "realization" ('
                       + (f'CHAPTER = "{ch}" unless it clearly fits another' if ch else "pick the chapter it fits")
                       + "); TEXT = only his own words, lightly cleaned. Never put the seed line itself in TEXT.\n" for q, ch in qs)

    if new:
        if not DRY:
            archive_note(new)  # verbatim safety copy first; exits if verify fails
        result = classify(new, ctx)
        if result is None and len(new) > 1:  # one flagged message shouldn't sink the batch
            result = {}
            for m in new:
                one = classify([m], ctx)
                if one:
                    result.update(one)
        for m in new:
            when = datetime.fromisoformat(m["timestamp"]).astimezone()
            item = (result or {}).get(m["id"]) or {"kind": "unsure", "text": m["content"]}
            tag = re.match(r"(?i)content:\s*(.+)", m.get("content") or "")
            if tag:  # explicit tag beats the AI's guess
                item = {"kind": "content", "text": tag.group(1)}
            par = str(item.get("continues", ""))
            if par and par != m["id"] and par in [x["id"] for x in new[:new.index(m)]]:  # joined into the note before
                if DRY:
                    print(f"{m['content'][:60]!r} -> joined to {par}")
                elif par in done:
                    done[m["id"]] = {**done[par], "text": "(joined to the line before)", "chapter": "", "joined": True}
                    log(f"joined: {m['id']} -> {par}")
                continue  # if the line it continues failed, both stay untagged and retry next run
            if DRY:
                print(f"{m['content'][:60]!r} -> {item.get('kind')} · {item.get('file')} · {item.get('text', '')[:90]!r}")
                continue
            if item.get("kind") == "nothing":  # "ok"/"done" reply: nothing to save
                done[m["id"]] = {"status": "filed", "at": datetime.now().isoformat(timespec="seconds"),
                                 "where": "(nothing to save)", "text": item.get("text", "")[:80], "chapter": ""}
                continue
            item["_src"] = m["path"].stem
            try:
                p = write(item, when)
                status = "tosort" if p.name == "To Sort.md" else "filed"
                done[m["id"]] = {"status": status, "at": datetime.now().isoformat(timespec="seconds"),
                                 "where": p.relative_to(VAULT).as_posix(), "text": item["text"][:80],
                                 "chapter": item.get("chapter", ""), "also": item.get("_also", [])}
                log(f"{status}: {m['id']} -> {done[m['id']]['where']}")
            except Exception as ex:
                log(f"write failed {m['id']}: {ex}")

    if DRY:
        return
    for t in NEW_CHAPTERS:  # a new chapter pulls in existing notes that fit it
        try:
            seed_chapter(t)
        except Exception as ex:
            log(f"seed failed {t}: {ex}")
    tag_filed(done)  # filed lines get → [[where]] in the daily note
    # forget ids older than 30 days; trim the safety copy to 30 days
    old = (datetime.now() - timedelta(days=30)).isoformat()
    state["done"] = {k: v for k, v in done.items() if v["at"] > old}
    prune_archive(days=30)
    STATE.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    if sys.stdout:  # None under pythonw (Task Scheduler, no console)
        sys.stdout.reconfigure(encoding="utf-8")
    state_path = STATE
    try:
        main()
        if not DRY and state_path.exists():
            s = json.loads(state_path.read_text(encoding="utf-8")); s["fails"] = 0
            state_path.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    except Exception as ex:  # whole-run failure: count it, alert after 2 in a row
        log(f"RUN FAILED: {ex}")
        s = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"done": {}, "fails": 0}
        s["fails"] = s.get("fails", 0) + 1
        state_path.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
        if s["fails"] == 2:
            alert(f"2 runs failed in a row ({ex}). Unfiled lines stay untagged in the daily note; check logs/filer.log.")
        raise
