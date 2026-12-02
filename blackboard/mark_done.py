"""Add "CLASS · name" keys (one per line on stdin) to board-state.json "done". Prints how many were new."""
import json, sys
from pathlib import Path

BOARD = Path(__file__).resolve().parent.parent / "board-state.json"
sys.stdin.reconfigure(encoding="utf-8")
keys = [l.strip() for l in sys.stdin if " · " in l]
state = json.loads(BOARD.read_text(encoding="utf-8"))
new = [k for k in dict.fromkeys(keys) if k not in state["done"]]
state["done"] += new
BOARD.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
print(f"{len(new)} new: {new}")
