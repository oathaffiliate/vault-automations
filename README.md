# vault-automations

Local scripts that run my school week from an Obsidian vault. Every 15 minutes they build a daily plan from my Blackboard due dates, mark work done from submission emails, file my quick notes into the right places, and write a weekly overview every Sunday. Everything runs on my own PC through Windows Task Scheduler. No vault data leaves the machine.

Built with Claude Code as a pair programmer. The design decisions are mine: local-only, scheduled, fail-safe, no cloud sync of personal notes.

## What it does

| Script | Runs | Job |
|---|---|---|
| `posts.py home` | every 15 min | Writes `## Plan` in today's daily note: what's due today and tomorrow, big items in the next 14 days, my week plan, health warnings. Keeps boxes I tick. From 10 PM it also pre-builds tomorrow's note so it syncs to my phone even if the PC is off. |
| `submitted.py` | called by posts.py | Reads Blackboard "submitted" receipts and "new grade" digests from classic Outlook (local COM, no tokens) and marks those assignments done. |
| `blackboard/bb_assignments.py` | called by posts.py / sweep.py | Pulls the Blackboard calendar feed (.ics) and prints assignments with class, points and a BIG flag (2x the class median, or exam/final/project names). |
| `blackboard/gradebook.js` + `mark_done.py` | on demand | Reads my own gradebook in a logged-in browser tab: what I submitted (emails miss some) and what is graded 0 with no submission (missing work). |
| `filer.py` | every 15 min | Files one-line notes from the daily note into people/ideas/books/notes pages. A no-tools Claude call only answers "where does this go"; the script does every write, verifies it, and tags the line in place. Verbatim safety archive for 30 days. |
| `sweep.py` | Sundays | Writes the weekly overview: big items, assignments with done marks, carried tasks, stale tasks. |

## Design choices

- Local only. The vault never goes to git or a cloud service; only the phone gets it through Obsidian Sync.
- Fail loud, not wrong. If Blackboard is down the plan uses the last good pull and says so. Script errors and a missed Sunday sweep show up in the plan's "Heads up" section instead of failing silently.
- Never edit my own writing. Scripts own their sections (`## Plan`, the calendar page); everything else is append-only or tag-only.
- Plain Python standard library, plus `pywin32` for Outlook.

## Setup (Windows)

1. Python 3.11+ and `pip install pywin32`.
2. Set `VAULT_PATH` to your vault folder. Optional: `BLACKBOARD_HOST`, `BLACKBOARD_SENDER`.
3. Put your Blackboard calendar feed URL in `~/.secrets/blackboard-ics.txt` (Blackboard → Calendar → gear → Get calendar feed). Treat it like a password.
4. Copy `config.example.json` to `config.json` (people aliases for the filer) and build `blackboard/class-map.json` (gradebook column id → class + points; see `class-map.example.json`).
5. Schedule with `pythonw.exe` (no console window, so closing a window can't kill a run):
   ```
   schtasks /create /tn "today note" /sc minute /mo 15 /tr "pythonw.exe C:\path\posts.py home"
   schtasks /create /tn "inbox filer" /sc minute /mo 15 /tr "pythonw.exe C:\path\filer.py"
   schtasks /create /tn "sunday sweep" /sc weekly /d SUN /st 09:00 /tr "pythonw.exe C:\path\sweep.py"
   ```

## Tests

`python -m unittest discover tests` checks the assignment-key logic that every part depends on.

## Limits

- Classic Outlook (COM) only; the new Outlook has no COM.
- The calendar feed has no class names, so the class map needs a refresh when professors add items.
- Built for one person's vault layout; folder names are constants at the top of each script.
