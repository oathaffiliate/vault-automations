# vault-automations

These scripts run my school week from an Obsidian vault. Every 15 minutes, they do these tasks:

- Write a daily plan from my Blackboard due dates.
- Mark work done from the submission emails.
- File my quick notes in the correct pages.

Every Sunday, they write a weekly overview. All scripts run on my PC through Windows Task Scheduler. No vault data leaves the PC.

I used Claude Code as a pair programmer. I made the design decisions: the scripts run only on my PC, run on a schedule, fail safely, and do not sync personal notes to a cloud service.

## Who can use this

I made these scripts for my own vault. They expect my folder names, my daily note format and my note types.

- You can use `blackboard/bb_assignments.py` with any Blackboard account. You need only your calendar feed URL. Use `blackboard/class_map.js` to add the class names and points.
- You can use `submitted.py` if you use Windows, classic Outlook and Blackboard email receipts.
- `posts.py`, `filer.py` and `sweep.py` need a vault with the same layout as mine. Use them as examples. To use them, change the folder constants at the top of each script.

## What the scripts do

| Script | Runs | Task |
|---|---|---|
| `posts.py home` | every 15 min | Writes `## Plan` in today's daily note: items due today and tomorrow, big items in the next 14 days, my week plan, and health warnings. Keeps the boxes that I tick. From 10 PM, it also writes tomorrow's note, so the note syncs to my phone when the PC is off. |
| `submitted.py` | from posts.py | Reads Blackboard "submitted" receipts and "new grade" digests in classic Outlook (local COM, no tokens). Marks those assignments done. |
| `blackboard/bb_assignments.py` | from posts.py and sweep.py | Reads the Blackboard calendar feed (.ics). Prints each assignment with its class, points and a BIG flag. An item is big if it is worth 2x the class median or more, or if its name contains midterm, final, exam, proposal, paper or presentation. |
| `blackboard/gradebook.js` + `mark_done.py` | when I start it | Reads my gradebook in a browser tab where I am logged in. Finds the work that I submitted (the emails miss some) and the items with a grade of 0 and no submission (missing work). |
| `filer.py` | every 15 min | Files one-line notes from the daily note into people, ideas, books and notes pages. A Claude call with no tools gives only the destination of each note. The script does all writes, verifies each write, and tags the line in place. A safety archive keeps the exact text for 30 days. |
| `sweep.py` | Sundays | Writes the weekly overview: big items, assignments with done marks, tasks moved from last week, and old tasks. |

## Design decisions

- Local only. The vault does not go to git or a cloud service. Only my phone gets it, through Obsidian Sync.
- Fail loudly, not silently. If Blackboard is down, the plan uses the last good pull and shows a warning. Script errors and a missed Sunday sweep show in the "Heads up" section of the plan.
- Do not change my writing. The scripts own their sections (`## Plan` and the calendar page). In all other text, the scripts only append lines or add tags.
- Use the Python standard library, plus `pywin32` for Outlook.

## Setup (Windows)

1. Install Python 3.11 or later. Run `pip install pywin32`.
2. Set `VAULT_PATH` to your vault folder. Optional: set `BLACKBOARD_HOST` and `BLACKBOARD_SENDER`.
3. Put your Blackboard calendar feed URL in `~/.secrets/blackboard-ics.txt` (Blackboard → Calendar → gear → Get calendar feed). Keep this URL secret, like a password.
4. Copy `config.example.json` to `config.json` (people aliases for the filer). Make `blackboard/class-map.json`, which maps each gradebook column id to a class and points: run `blackboard/class_map.js` (the instructions are at the top of the file). See `class-map.example.json` for the format.
5. Schedule the scripts with `pythonw.exe`. It opens no console window, so a closed window cannot stop a run:
   ```
   schtasks /create /tn "today note" /sc minute /mo 15 /tr "pythonw.exe C:\path\posts.py home"
   schtasks /create /tn "inbox filer" /sc minute /mo 15 /tr "pythonw.exe C:\path\filer.py"
   schtasks /create /tn "sunday sweep" /sc weekly /d SUN /st 09:00 /tr "pythonw.exe C:\path\sweep.py"
   ```

## Tests

Run `python -m unittest discover -s tests`. The tests check the assignment-key logic. All scripts use this logic.

## Limits

- The scripts work only with classic Outlook (COM). The new Outlook has no COM.
- The calendar feed has no class names. Update the class map when professors add items.
- The scripts are made for one vault layout. The folder names are constants at the top of each script.
- `filer.py` calls Claude Code at `~/.local/bin/claude.exe`. Change `CLAUDE` if your path is different.
- `sweep.py` contains my habit names in `HABITS`. Change them to your own.
