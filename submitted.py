"""Mark assignments done from Blackboard's "Assessment submitted" emails and the "New grade" lines in its
daily digest (labs graded outside Blackboard send no receipt, but their grades still show up). Plain script, no AI.

  python submitted.py            add newly submitted "CLASS · name" keys to board-state.json "done"
  python submitted.py --dry-run  print what it found, write nothing

Reads classic Outlook's local copy of the school inbox (COM, no token). posts.py and sweep.py already
skip anything in "done", so a submitted assignment drops out of the daily note on the next refresh.
posts.py home calls sync() each hourly run.
"""
import json, os, re, sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
BOARD = HERE / "board-state.json"
SENDER = os.environ.get("BLACKBOARD_SENDER", "admin@school.blackboard.com")  # your school's Blackboard notification address


def receipts(days=60):
    """(class, assignment name) for every submission email in the last `days` days."""
    if not any((Path.home() / "AppData/Local/Microsoft/Outlook").glob("*.ost")):
        raise RuntimeError("classic Outlook has no account signed in yet")  # else COM pops the setup wizard
    import win32com.client
    inbox = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI").GetDefaultFolder(6)  # 6 = Inbox
    items = inbox.Items.Restrict(f"[ReceivedTime] >= '{datetime.now() - timedelta(days=days):%m/%d/%Y}'")
    out = []
    for m in items:
        try:
            if m.Class != 43 or SENDER not in (m.SenderEmailAddress or "").lower():  # 43 = mail item
                continue
            lines = [l.strip() for l in m.Body.splitlines() if l.strip()]
        except Exception:
            continue
        for n, l in enumerate(lines[:-1]):  # Daily Notifications digest: grade line, then its course line
            g = re.match(r"(?:New grade(?: and feedback)?|Grade updated) for (.+?)(?:\s*<http.*)?$", l)
            c = g and re.search(r"\d\d[A-Z]+_([A-Z]+)_(\d+)", lines[n + 1])
            if c:
                out.append((f"{c.group(1)} {c.group(2)}", g.group(1)))
        i = next((n for n, l in enumerate(lines) if re.fullmatch(r"\w+ submitted", l, re.I)), None)
        if i is None or i + 1 >= len(lines):
            continue
        c = re.search(r"\d\d[A-Z]+_([A-Z]+)_(\d+)", m.Body)
        out.append((f"{c.group(1)} {c.group(2)}" if c else "?", lines[i + 1]))
    return out


def sync(dry=False):
    state = json.loads(BOARD.read_text(encoding="utf-8")) if BOARD.exists() else {"posted": {}, "done": []}
    found = receipts()
    new = sorted({f"{cls} · {name}" for cls, name in found} - set(state["done"]))
    if dry:
        for cls, name in found:
            print(f"{cls} · {name}" + ("  (new)" if f"{cls} · {name}" in new else ""))
        return new
    if new:
        state["done"] += new
        BOARD.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    return new


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("marked done:", sync("--dry-run" in sys.argv) or "nothing new")
