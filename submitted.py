"""Mark assignments done from the Blackboard "Assessment submitted" emails and the "New grade" lines in the
daily digest. Labs graded outside Blackboard send no receipt, but their grades show. This is a plain script with no AI.

  python submitted.py            add new "CLASS · name" keys to "done" in board-state.json
  python submitted.py --dry-run  print the results and write nothing

The script reads the local copy of the school inbox in classic Outlook (COM, no token). posts.py and sweep.py
skip all keys in "done", so a submitted assignment leaves the daily note on the next run.
posts.py home calls sync() on each run.
"""
import json, os, re, sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
BOARD = HERE / "board-state.json"
SENDER = os.environ.get("BLACKBOARD_SENDER", "admin@school.blackboard.com")  # The Blackboard notification address of your school.


def receipts(days=60):
    """Return (class, assignment name) for each submission email in the last `days` days."""
    if not any((Path.home() / "AppData/Local/Microsoft/Outlook").glob("*.ost")):
        raise RuntimeError("classic Outlook has no account signed in yet")  # If not, COM opens the setup wizard.
    import win32com.client
    inbox = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI").GetDefaultFolder(6)  # 6 is the Inbox.
    items = inbox.Items.Restrict(f"[ReceivedTime] >= '{datetime.now() - timedelta(days=days):%m/%d/%Y}'")
    out = []
    for m in items:
        try:
            if m.Class != 43 or SENDER not in (m.SenderEmailAddress or "").lower():  # 43 is a mail item.
                continue
            lines = [l.strip() for l in m.Body.splitlines() if l.strip()]
        except Exception:
            continue
        for n, l in enumerate(lines[:-1]):  # Daily Notifications digest: a grade line, then its course line.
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
