import os, sys, tempfile, unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("VAULT_PATH", tempfile.mkdtemp())
import posts


class Keys(unittest.TestCase):
    ROW = "Thu 12/03 · 11:59 PM — CS 101 · Quiz 7 (10 pts) 🔴 BIG"

    def test_keyed(self):
        self.assertEqual(posts.keyed(self.ROW), "CS 101 · Quiz 7")

    def test_tick_key_strips_stamps(self):
        self.assertEqual(posts.tick_key("~~CS 101 · Quiz 7 — tonight~~ ✅ 2026-12-03"), "CS 101 · Quiz 7")

    def test_quiz_1_does_not_match_quiz_10(self):
        posts.DONE = set()
        self.assertFalse(posts.checked("Thu 12/03 · 11:59 PM — CS 101 · Quiz 1 (10 pts)", "- [x] CS 101 · Quiz 10"))

    def test_due_date_rolls_over_new_year(self):
        posts.TODAY = date(2026, 12, 30)
        self.assertEqual(posts.due_date("Mon 01/04 · 11:59 PM — CS 101 · Quiz"), date(2027, 1, 4))


if __name__ == "__main__":
    unittest.main()
