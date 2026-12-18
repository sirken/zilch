"""Rules-engine tests: python -m unittest discover -s tests"""

import random
import tempfile
import unittest
from pathlib import Path

from zilch import db, scoring
from zilch.game import ZilchGame


class ScoringTests(unittest.TestCase):
    def check(self, dice, expected):
        self.assertEqual(scoring.score_selection(dice), expected, dice)

    def test_singles(self):
        self.check([1], 100)
        self.check([5], 50)
        self.check([1, 5], 150)
        self.check([2], None)
        self.check([], 0)

    def test_n_of_a_kind(self):
        self.check([2, 2, 2], 200)
        self.check([1, 1, 1], 1000)
        self.check([2, 2, 2, 2], 400)
        self.check([4, 4, 4, 4], 800)
        self.check([1, 1, 1, 1], 2000)
        self.check([4, 4, 4, 4, 4], 1600)
        self.check([3] * 6, 2400)

    def test_six_dice_combos(self):
        self.check([1, 2, 3, 4, 5, 6], 2000)
        self.check([2, 2, 4, 4, 6, 6], 500)
        self.check([3, 3, 3, 5, 5, 5], 1000)
        self.check([2, 2, 2, 2, 3, 3], 500)   # four of a kind + pair beats 400
        self.check([1, 1, 1, 1, 5, 5], 2100)  # four 1s + two 5s beats 500

    def test_rule_page_example(self):
        self.check([2, 2, 2, 1, 5], 350)
        self.check([2, 2, 2, 1, 3, 5], None)  # the 3 doesn't score
        self.assertEqual(scoring.max_score([2, 2, 2, 1, 3, 5]), 350)

    def test_zilch(self):
        self.assertTrue(scoring.is_zilch([2, 3, 4, 6, 6, 2]))
        self.assertFalse(scoring.is_zilch([2, 3, 4, 6, 6, 5]))

    def test_best_hold(self):
        self.assertEqual(
            scoring.best_hold([2, 2, 2, 1, 3, 5], [True] * 6),
            [True, True, True, True, False, True],
        )
        # Locked dice are never selected.
        self.assertEqual(
            scoring.best_hold([1, 1, 3, 4, 6, 2], [False, True, True, True, True, True]),
            [False, True, False, False, False, False],
        )


class GameTests(unittest.TestCase):
    def test_entry_threshold_blocks_bank(self):
        g = ZilchGame(["A"], rounds=1, min_entry=1000, rng=random.Random(0))
        g.roll()
        g.dice = [1, 2, 3, 4, 6, 6]
        g.held = [True, False, False, False, False, False]
        self.assertFalse(g.can_bank)
        g.min_entry = 0
        self.assertTrue(g.can_bank)

    def test_hot_dice(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()
        g.dice = [1, 2, 3, 4, 5, 6]
        g.hold_all()
        self.assertEqual(g.selection_score, 2000)
        g.roll()
        self.assertEqual(g.turn_total, 2000)
        self.assertTrue(g.hot_dice or g.phase == "zilch")
        self.assertFalse(any(g.locked))

    def test_rounds_and_players(self):
        g = ZilchGame(["A", "B", "C"], rounds=4, min_entry=1000, rng=random.Random(5))
        guard = 0
        while not g.is_over:
            guard += 1
            self.assertLess(guard, 5000)
            if g.phase == "ready":
                g.roll()
            elif g.phase == "zilch":
                g.end_zilch_turn()
            else:
                g.hold_all()
                if g.can_bank:
                    g.bank()
                else:
                    g.roll()
        for p in g.players:
            self.assertEqual(len(p.turns), 4)
            self.assertEqual(p.score, sum(p.turns))
        self.assertEqual(sum(r["result"] in ("Won", "Tied") for r in g.results()) >= 1, True)


class DbTests(unittest.TestCase):
    def test_record_and_query(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.db"
            db.init_db(path)
            db.record_game("Multi", 10, 1000, [
                {"name": "Ann", "score": 5000, "result": "Won"},
                {"name": "Bob", "score": 3000, "result": "2nd"},
            ], db_path=path)
            db.record_game("Single", 10, 1000, [
                {"name": "Ann", "score": 7000, "result": "Solo"},
            ], db_path=path)
            top = db.top_scores(5, db_path=path)
            self.assertEqual([r["score"] for r in top], [7000, 5000, 3000])
            self.assertEqual(top[0]["rank"], 1)
            rows = db.all_results(db_path=path)
            self.assertEqual(len(rows), 3)
            self.assertTrue(db.row_matches(rows[0], db.RESULT_COLUMNS, "solo"))
            self.assertFalse(db.row_matches(rows[0], db.RESULT_COLUMNS, "zzz"))
            db.clear_stats(db_path=path)
            self.assertEqual(db.all_results(db_path=path), [])


if __name__ == "__main__":
    unittest.main()
