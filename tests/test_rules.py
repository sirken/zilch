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


class OnlyOptionTests(unittest.TestCase):
    def hold(self, dice, locked=None):
        avail = [not lk for lk in (locked or [False] * len(dice))]
        return scoring.only_option_hold(dice, avail)

    def test_single_choices(self):
        self.assertEqual(self.hold([1, 2, 3, 4, 6, 6]), [True] + [False] * 5)     # lone 1
        self.assertEqual(self.hold([2, 3, 5, 4, 6, 6]), [False, False, True, False, False, False])
        self.assertEqual(self.hold([2, 3, 2, 4, 2, 6]),                            # three 2s
                         [True, False, True, False, True, False])
        self.assertEqual(self.hold([2, 2, 4, 4, 6, 6]), [True] * 6)               # three pairs
        self.assertEqual(self.hold([1, 2, 3, 4, 5, 6]), None)                     # 1, 5, 1+5, straight

    def test_same_number_selects_all_of_it(self):
        self.assertEqual(self.hold([2, 2, 2, 2, 3, 4]), [True] * 4 + [False] * 2)  # four 2s
        self.assertEqual(self.hold([6, 6, 3, 6, 6, 6]), [True, True, False, True, True, True])
        self.assertEqual(self.hold([1, 3, 1, 1, 6, 2]), [True, False, True, True, False, False])

    def test_pairs_of_ones_or_fives_left_to_player(self):
        self.assertIsNone(self.hold([1, 1, 2, 3, 4, 6]))
        self.assertIsNone(self.hold([5, 2, 5, 3, 4, 6]))

    def test_mixed_numbers_left_to_player(self):
        self.assertIsNone(self.hold([1, 5, 2, 3, 4, 6]))     # 1, 5 or both
        self.assertIsNone(self.hold([2, 2, 2, 1, 3, 4]))     # three 2s and a 1
        self.assertIsNone(self.hold([2, 2, 2, 5, 3, 4]))     # three 2s and a 5
        self.assertIsNone(self.hold([1, 1, 1, 1, 5, 3]))     # four 1s and a 5
        self.assertIsNone(self.hold([2, 3, 4, 6, 6, 3]))     # zilch: nothing to choose

    def test_only_free_dice_count(self):
        # The 1 is locked from an earlier roll; the 5 is the only free scorer.
        self.assertEqual(self.hold([1, 5, 2, 3, 4, 6], [True] + [False] * 5),
                         [False, True, False, False, False, False])

    def test_game_auto_select(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()
        g.dice, g.locked, g.held = [3, 3, 3, 4, 6, 2], [False] * 6, [False] * 6
        self.assertTrue(g.auto_select())
        self.assertEqual(g.held, [True, True, True, False, False, False])
        g.held = [True] + [False] * 5                 # player already chose: leave it
        self.assertFalse(g.auto_select())
        g.held = [False] * 6
        g.dice = [1, 5, 3, 4, 6, 2]
        self.assertFalse(g.auto_select())
        self.assertEqual(g.held, [False] * 6)

    def test_ones_and_fives_option(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()
        g.locked = [False] * 6

        def run(dice, **kw):
            g.dice, g.held = dice, [False] * 6
            g.auto_select(**kw)
            return [d for d, h in zip(g.dice, g.held) if h]

        self.assertEqual(run([1, 1, 2, 3, 4, 6]), [])                       # none: pair left alone
        self.assertEqual(run([1, 1, 2, 3, 4, 6], ones_and_fives="all"), [1, 1])
        self.assertEqual(run([2, 2, 2, 1, 5, 4], ones_and_fives="all"), [1, 5])  # 2s left to player
        self.assertEqual(run([1, 1, 1, 1, 5, 3], ones_and_fives="all"), [1, 1, 1, 1, 5])
        self.assertEqual(run([2, 2, 2, 3, 4, 6], ones_and_fives="all"), [2, 2, 2])  # only-option still works
        self.assertEqual(run([2, 2, 2, 3, 4, 6], only_option=False), [])
        # single: one 1, else one 5
        self.assertEqual(run([1, 1, 2, 3, 4, 6], ones_and_fives="single"), [1])
        self.assertEqual(run([5, 1, 5, 3, 4, 6], ones_and_fives="single"), [1])
        self.assertEqual(run([5, 2, 5, 3, 4, 6], ones_and_fives="single"), [5])
        self.assertEqual(run([2, 2, 2, 1, 5, 4], ones_and_fives="single"), [1])
        g.locked = [True] + [False] * 5                                     # locked 1 not re-held
        self.assertEqual(run([1, 5, 2, 3, 4, 6], only_option=False, ones_and_fives="all"), [5])
        self.assertEqual(run([1, 5, 1, 3, 4, 6], only_option=False, ones_and_fives="single"), [1])

    def test_all_valid_option(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()

        def run(dice, locked, **kw):
            g.dice, g.locked, g.held = dice, locked, [False] * 6
            g.auto_select(**kw)
            return [d for d, h, lk in zip(g.dice, g.held, g.locked) if h]

        four_set_aside = [True, True, True, True, False, False]
        # A 1 and a 5 after four dice set aside: both, even with "single".
        self.assertEqual(run([2, 2, 2, 1, 1, 5], four_set_aside, all_valid=True,
                             ones_and_fives="single"), [1, 5])
        self.assertEqual(run([2, 2, 2, 1, 1, 5], four_set_aside, all_valid=False,
                             ones_and_fives="single"), [1])
        # Full roll: straight / three pairs / 1-1-1-5-5-5.
        none_locked = [False] * 6
        self.assertEqual(run([4, 1, 3, 2, 6, 5], none_locked, all_valid=True), [4, 1, 3, 2, 6, 5])
        self.assertEqual(run([1, 1, 1, 5, 5, 5], none_locked, all_valid=True), [1, 1, 1, 5, 5, 5])
        # Not all valid: falls back to the other options.
        self.assertEqual(run([1, 5, 2, 3, 4, 4], none_locked, all_valid=True,
                             ones_and_fives="single"), [1])
        self.assertEqual(g.held, [True] + [False] * 5)

    def test_hint_text(self):
        from zilch import presenter
        g = ZilchGame(["A"], rounds=10, min_entry=0, rng=random.Random(0))
        g.players[0].score = 4200
        self.assertEqual(presenter.hint(g)[0], "Press Space to roll.")
        g.roll()
        g.dice, g.locked, g.held = [1, 5, 2, 3, 4, 6], [False] * 6, [True] + [False] * 5
        g.turn_total = 300
        self.assertEqual(presenter.hint(g)[0], "Total if banked: 4,200 → 4,600")
        self.assertEqual(presenter.turn_text(g), "Turn: 300 + 100 = 400")
        g.held = [True, False, True, False, False, False]          # the 2 can't score
        self.assertEqual(presenter.hint(g)[0], "Every held die must score.")
        g2 = ZilchGame(["A"], rounds=10, min_entry=1000, rng=random.Random(0))
        g2.roll()
        g2.dice, g2.locked, g2.held = [1, 5, 2, 3, 4, 6], [False] * 6, [True] + [False] * 5
        self.assertIn("Need 1,000", presenter.hint(g2)[0])

    def test_triples_option(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()

        def run(dice, **kw):
            g.dice, g.locked, g.held = dice, [False] * 6, [False] * 6
            g.auto_select(**kw)
            return [d for d, h in zip(g.dice, g.held) if h]

        self.assertEqual(run([5, 5, 1, 5, 3, 4], triples=True), [5, 5, 5])          # 1 left
        self.assertEqual(run([2, 2, 2, 2, 1, 3], triples=True), [2, 2, 2, 2])
        self.assertEqual(run([5, 5, 1, 5, 3, 4], triples=False), [])
        self.assertEqual(run([5, 5, 1, 5, 3, 4], triples=True, ones_and_fives="all"),
                         [5, 5, 1, 5])
        self.assertEqual(run([2, 2, 4, 4, 2, 4], triples=True, all_valid=False),
                         [2, 2, 4, 4, 2, 4])                                    # two triplets

    def test_ones_fives_config(self):
        from zilch import config
        self.assertEqual(config.ones_fives_mode(dict(config.DEFAULTS)), "none")
        self.assertEqual(config.ones_fives_mode({"auto_select_ones_fives": True}), "all")
        self.assertEqual(config.ones_fives_mode({"auto_select_ones_fives": False}), "none")
        self.assertEqual(config.ones_fives_mode({"auto_select_ones_fives": "single"}), "single")


class GameTests(unittest.TestCase):
    def test_entry_threshold_blocks_bank(self):
        g = ZilchGame(["A"], rounds=1, min_entry=1000, rng=random.Random(0))
        g.roll()
        g.dice = [1, 2, 3, 4, 6, 6]
        g.held = [True, False, False, False, False, False]
        self.assertFalse(g.can_bank)
        g.min_entry = 0
        self.assertTrue(g.can_bank)

    def test_toggle_face(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()
        g.dice = [5, 2, 5, 2, 2, 1]
        g.locked = [False] * 6
        self.assertTrue(g.toggle_face(2))
        self.assertEqual(g.held, [False, True, False, True, True, False])
        g.toggle_face(5)
        self.assertEqual(g.selection_score, 300)
        g.toggle_face(2)  # all 2s held -> release them
        self.assertEqual(g.held, [True, False, True, False, False, False])
        self.assertFalse(g.toggle_face(6))  # no 6s showing
        # Locked dice are left alone.
        g.locked = [True, False, False, False, False, False]
        g.held = [False] * 6
        g.toggle_face(5)
        self.assertEqual(g.held, [False, False, True, False, False, False])

    def test_cycle_face(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()
        g.dice = [1, 2, 1, 3, 1, 4]
        g.locked = [False] * 6
        g.held = [False] * 6
        seen = []
        for _ in range(5):
            g.cycle_face(1)
            seen.append(sum(g.held))
        self.assertEqual(seen, [1, 2, 3, 0, 1])
        self.assertEqual(g.held, [True] + [False] * 5)  # left to right
        g.toggle_face(1)   # plain 1: not all held -> hold all
        self.assertEqual(sum(g.held), 3)
        g.toggle_face(1)   # all held -> none
        self.assertEqual(sum(g.held), 0)

    def test_hold_all_toggles(self):
        g = ZilchGame(["A"], rounds=1, min_entry=0, rng=random.Random(0))
        g.roll()
        g.dice = [1, 2, 5, 3, 3, 4]
        g.locked = [False] * 6
        g.held = [False] * 6
        g.hold_all()
        self.assertEqual(g.held, [True, False, True, False, False, False])
        g.hold_all()
        self.assertEqual(g.held, [False] * 6)
        g.toggle_face(1)   # partial selection -> A selects all again
        g.hold_all()
        self.assertEqual(g.held, [True, False, True, False, False, False])

    def _play(self, g):
        guard = 0
        while not g.is_over:
            guard += 1
            self.assertLess(guard, 20000)
            if g.phase == "ready":
                g.roll()
            elif g.phase == "zilch":
                g.end_zilch_turn()
            else:
                if not any(g.held):
                    g.hold_all()
                if g.can_bank:
                    g.bank()
                else:
                    g.roll()

    def test_points_mode_single(self):
        g = ZilchGame(["A"], min_entry=1000, end_mode="points", target=3000,
                      rng=random.Random(2))
        self._play(g)
        self.assertGreaterEqual(g.player.score, 3000)
        # Ended on the very turn the target was reached.
        self.assertLess(sum(g.player.turns[:-1]), 3000)
        self.assertEqual(g.rounds_played, len(g.player.turns))
        self.assertEqual(g.goal_text, "3,000 pts")

    def test_points_mode_everyone_gets_last_turn(self):
        for seed in range(30):
            g = ZilchGame(["A", "B", "C"], min_entry=0, end_mode="points",
                          target=2000, rng=random.Random(seed))
            self._play(g)
            trig = g.final_trigger
            self.assertIsNotNone(trig)
            # The trigger player's turn count is the max; players after the
            # trigger get the same number of turns, players before it too
            # (they had their final turn in the next round).
            n = len(g.players[trig].turns)
            for i, p in enumerate(g.players):
                self.assertEqual(len(p.turns), n + (1 if i < trig else 0), (seed, i))
            self.assertGreaterEqual(max(p.score for p in g.players), 2000)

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
            top = db.leaderboard(("rounds", 10), db_path=path)
            self.assertEqual([r["score"] for r in top], [7000, 5000, 3000])
            self.assertEqual(top[0]["rank"], 1)
            rows = db.all_results(db_path=path)
            self.assertEqual(len(rows), 3)
            self.assertTrue(db.row_matches(rows[0], db.RESULT_COLUMNS, "solo"))
            self.assertFalse(db.row_matches(rows[0], db.RESULT_COLUMNS, "zzz"))
            self.assertEqual(rows[0]["goal"], "10 rounds")
            db.clear_stats(db_path=path)
            self.assertEqual(db.all_results(db_path=path), [])

    def test_abandoned_games(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.db"
            db.init_db(path)
            g = ZilchGame(["Ann", "Bob"], rounds=10, min_entry=0)
            self.assertFalse(g.has_progress)
            g.players[0].turns, g.players[0].score, g.players[0].best_turn = [9000], 9000, 9000
            self.assertTrue(g.has_progress)
            info = g.record_info(abandoned=True)
            self.assertEqual(info["status"], "abandoned")
            self.assertEqual(info["rounds"], 1)
            self.assertEqual({p["result"] for p in info["players"]}, {"Abandoned"})
            db.record_game(**info, db_path=path)
            db.record_game("Multi", 10, 0, [
                {"name": "Ann", "score": 5000, "result": "Won", "best_turn": 800},
                {"name": "bob", "score": 3000, "result": "2nd", "zilches": 2},
            ], db_path=path)
            db.record_game("Single", 10, 0, [
                {"name": "Ann", "score": 6000, "result": "Solo", "zilches": 1},
            ], db_path=path)
            # Abandoned games stay out of the leaderboards...
            self.assertEqual([r["score"] for r in db.leaderboard(("rounds", 10), db_path=path)],
                             [6000, 5000, 3000])
            self.assertEqual(db.top_turns(db_path=path)[0]["best_turn"], 800)
            self.assertEqual(db.best_result(("rounds", 10), db_path=path)["score"], 6000)
            # ...but show in the history and the overall stats.
            self.assertEqual(sum(r["result"] == "Abandoned" for r in db.all_results(db_path=path)), 2)
            stats = {r["name"].lower(): r for r in db.player_stats(db_path=path)}
            ann, bob = stats["ann"], stats["bob"]                  # names grouped ignoring case
            self.assertEqual((ann["played"], ann["won"], ann["abandoned"]), (3, 1, 1))
            self.assertEqual(ann["win_pct"], 100)                  # 1 of 1 multiplayer games
            self.assertEqual((ann["high_score"], ann["best_turn"]), (6000, 800))
            self.assertEqual((ann["avg_score"], ann["total_points"], ann["zilches"]),
                             (5500, 11000, 1))
            self.assertEqual((bob["played"], bob["won"], bob["win_pct"], bob["zilches"]),
                             (2, 0, 0, 2))
            self.assertEqual(bob["skunked"], 0)       # 0 in an abandoned game doesn't count
            # A finished multiplayer game on zero points is a skunk; solo never is.
            db.record_game("Multi", 10, 0, [
                {"name": "Ann", "score": 2000, "result": "Won"},
                {"name": "Bob", "score": 0, "result": "2nd"},
            ], db_path=path)
            db.record_game("Single", 10, 0, [{"name": "Bob", "score": 0, "result": "Solo"}],
                           db_path=path)
            stats = {r["name"].lower(): r for r in db.player_stats(db_path=path)}
            self.assertEqual((stats["ann"]["skunked"], stats["bob"]["skunked"]), (0, 1))
            self.assertEqual(db.cell_text("win_pct", 50), "50%")
            self.assertEqual(db.cell_text("high_score", db.NO_VALUE), "–")
            self.assertEqual(db.cell_text("total_points", 11000), "11,000")

    def test_player_pool(self):
        from zilch.players_common import duplicate_name
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.db"
            db.init_db(path)
            db.record_game("Multi", 10, 0, [
                {"name": "Ann", "score": 1, "result": "Won"},
                {"name": "Player 2", "score": 0, "result": "2nd"},   # default names skipped
            ], db_path=path)
            db.add_players(["Cy", "ann", "Player", " "], db_path=path)
            self.assertEqual(sorted(db.player_names(db_path=path)), ["Ann", "Cy"])
            self.assertEqual(db.player_names(db_path=path)[0] in ("Ann", "Cy"), True)
            db.delete_player("Cy", db_path=path)
            self.assertEqual(db.player_names(db_path=path), ["Ann"])
            self.assertEqual(len(db.player_stats(db_path=path)), 2)   # stats untouched
            self.assertEqual(duplicate_name(["Ann", "Bob", "ann "]), "ann ")
            self.assertIsNone(duplicate_name(["Ann", "Bob"]))

    def test_migrates_old_schema(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            conn = sqlite3.connect(path)
            conn.executescript("""
                CREATE TABLE games (id INTEGER PRIMARY KEY AUTOINCREMENT, played_at TEXT NOT NULL,
                    mode TEXT NOT NULL, rounds INTEGER NOT NULL, num_players INTEGER NOT NULL,
                    min_entry INTEGER NOT NULL);
                CREATE TABLE results (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id INTEGER NOT NULL,
                    name TEXT NOT NULL, score INTEGER NOT NULL, result TEXT NOT NULL,
                    best_turn INTEGER NOT NULL DEFAULT 0, zilches INTEGER NOT NULL DEFAULT 0);
                INSERT INTO games VALUES (1, '2026-01-01 10:00:00', 'Single', 10, 1, 1000);
                INSERT INTO results VALUES (1, 1, 'Old', 4200, 'Solo', 900, 2);
            """)
            conn.commit()
            conn.close()
            db.init_db(path)
            rows = db.all_results(db_path=path)
            self.assertEqual(rows[0]["goal"], "10 rounds")
            db.record_game("Single", 7, 1000, [{"name": "New", "score": 10050, "result": "Solo"}],
                           db_path=path, end_mode="points", target=10000)
            self.assertEqual(db.leaderboard(("points", 10000), db_path=path)[0]["name"], "New")
            self.assertEqual(db.game_types(db_path=path), [("rounds", 10), ("points", 10000)])
            self.assertEqual(db.player_names(db_path=path)[:2], ["New", "Old"])  # pool seeded

    def test_leaderboards(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.db"
            db.init_db(path)

            def rec(end_mode, value, rounds, players):
                db.record_game("Multi" if len(players) > 1 else "Single", rounds, 1000,
                               [{"name": n, "score": sc, "result": "-", "best_turn": bt}
                                for n, sc, bt in players],
                               db_path=path, end_mode=end_mode,
                               target=value if end_mode == "points" else 0)

            rec("rounds", 10, 10, [("A", 6000, 1500)])
            rec("rounds", 5, 5, [("B", 9000, 3000)])            # different game type
            rec("points", 10000, 14, [("C", 10200, 1200), ("D", 9800, 4000)])
            rec("points", 10000, 9, [("E", 10050, 2000)])
            rec("points", 5000, 4, [("F", 5100, 2500)])

            self.assertEqual([r["name"] for r in db.leaderboard(("rounds", 10), db_path=path)], ["A"])
            # Fewest rounds first; D fell short of the target so isn't ranked.
            pts = db.leaderboard(("points", 10000), db_path=path)
            self.assertEqual([(r["name"], r["rounds"]) for r in pts], [("E", 9), ("C", 14)])
            self.assertEqual(
                db.game_types(db_path=path),
                [("rounds", 5), ("rounds", 10), ("points", 5000), ("points", 10000)],
            )
            turns = db.top_turns(3, db_path=path)
            self.assertEqual([(r["name"], r["best_turn"]) for r in turns],
                             [("D", 4000), ("B", 3000), ("F", 2500)])
            self.assertEqual(turns[0]["rank"], 1)


class ChartTests(unittest.TestCase):
    def test_multiplayer_rows_scale_to_leader(self):
        from zilch import presenter
        g = ZilchGame(["A", "B"], rounds=10, min_entry=0)
        g.players[0].score, g.players[1].score = 4000, 2000
        rows = presenter.chart_rows(g)
        self.assertEqual([r.label for r in rows], ["A", "B"])       # no par row
        self.assertEqual([r.banked for r in rows], [1.0, 0.5])
        self.assertEqual(rows[0].kind, "current")

    def test_points_scale_and_pending(self):
        from zilch import presenter
        g = ZilchGame(["A", "B"], end_mode="points", target=1000, min_entry=0,
                      rng=random.Random(0))
        g.players[0].score = 600
        g.roll()
        g.dice = [1, 1, 1, 2, 3, 4]
        g.locked = [False] * 6
        g.held = [True, True, True, False, False, False]   # 1,000 at risk
        a, b = presenter.chart_rows(g)
        self.assertAlmostEqual(a.banked, 0.6)
        self.assertAlmostEqual(a.pending, 0.4)            # clipped to the bar
        self.assertEqual(a.value, "600")   # no "+at risk" text (keeps bars steady)
        self.assertEqual((b.banked, b.pending), (0.0, 0.0))

    def test_single_player_par_row(self):
        from zilch import presenter
        g = ZilchGame(["A"], rounds=4, min_entry=0)
        rows = presenter.chart_rows(g)                    # no history: no par row
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].banked, 0.0)
        best = {"score": 4000, "rounds": 4, "turns": [500, 0, 1500, 2000]}
        # Right from the first turn, par shows the record's total after turn 1.
        self.assertEqual(presenter.par_points(g, best), 500)
        g.player.turns, g.player.score = [300, 900], 1200   # playing turn 3
        you, par = presenter.chart_rows(g, best)
        self.assertEqual((par.label, par.kind, par.value), ("High score", "par", "2,000"))
        self.assertAlmostEqual(you.banked, 1200 / 4000)   # scaled to the high score
        self.assertAlmostEqual(par.banked, 2000 / 4000)
        # Old record without turns: straight line (3 of 4 turns).
        self.assertEqual(presenter.par_points(g, {"score": 4000, "rounds": 4, "turns": []}), 3000)
        # Game over after all 4 turns: the record's final total.
        g.player.turns = [300, 900, 0, 1000]
        g.phase = "over"
        self.assertEqual(presenter.par_points(g, best), 4000)


class HighScoreTests(unittest.TestCase):
    def test_beats(self):
        best_rounds = {"score": 5000, "rounds": 10}
        self.assertTrue(db.beats(best_rounds, ("rounds", 10), 5050, 10))
        self.assertFalse(db.beats(best_rounds, ("rounds", 10), 5000, 10))
        self.assertFalse(db.beats(None, ("rounds", 10), 99999, 10))   # nothing to beat yet
        best_pts = {"score": 10100, "rounds": 12}
        self.assertTrue(db.beats(best_pts, ("points", 10000), 10000, 11))
        self.assertTrue(db.beats(best_pts, ("points", 10000), 10500, 12))
        self.assertFalse(db.beats(best_pts, ("points", 10000), 10050, 12))
        self.assertFalse(db.beats(best_pts, ("points", 10000), 9000, 5))  # didn't reach it

    def test_best_result_keeps_turns(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.db"
            db.init_db(path)
            g = ZilchGame(["A"], rounds=3, min_entry=0, rng=random.Random(3))
            while not g.is_over:
                if g.phase == "ready":
                    g.roll()
                elif g.phase == "zilch":
                    g.end_zilch_turn()
                else:
                    if not any(g.held):
                        g.hold_all()
                    g.bank() if g.can_bank else g.roll()
            db.record_game(**g.record_info(), db_path=path)
            best = db.best_result(("rounds", 3), db_path=path)
            self.assertEqual(best["turns"], g.player.turns)
            self.assertEqual(sum(best["turns"]), best["score"])

    def test_high_score_card(self):
        from zilch import presenter
        g = ZilchGame(["A"], rounds=1, min_entry=0)
        g.player.score = 900
        g.phase = "over"
        self.assertEqual(presenter.player_view(g, g.player, {0})[0], presenter.HIGH_SCORE_TEXT)
        self.assertEqual(presenter.hint(g)[0], "Press Space for a new game.")


class SummaryTests(unittest.TestCase):
    def test_engine_counts(self):
        g = ZilchGame(["A"], rounds=5, min_entry=0, rng=random.Random(0))
        g.roll()
        g.phase, g.dice = "rolled", [1, 1, 1, 1, 1, 1]
        g.locked, g.held = [False] * 6, [True] * 6
        g.rng = random.Random(3)
        g.roll()                                  # hot dice
        p = g.player
        self.assertEqual((p.rolls, p.hot_dice, p.most_hot_dice), (2, 1, 1))
        # Two zilches in a row: the first loses nothing, the second loses 700.
        no_score = [2, 3, 4, 6, 2, 3]
        for lost in (0, 700):
            g.phase, g.turn_total = "ready", lost
            g._reset_dice()
            g.rng.randint = lambda a, b, it=iter(no_score): next(it)
            g.roll()
            self.assertEqual(g.phase, "zilch")
            g.end_zilch_turn()
        self.assertEqual((p.zilch_streak, p.biggest_loss, p.points_lost), (2, 700, 700))

    def test_round_tally(self):
        g = ZilchGame(["A", "B", "C"], rounds=3, min_entry=0)
        g.players[0].score, g.players[1].score = 500, 500
        g._tally_round()                         # A & B tie for the lead; C last
        g.players[1].score = 900
        g._tally_round()                         # B leads by 400; C last
        for p in g.players:
            p.score = 1000
        g._tally_round()                         # all level: nothing counted
        a, b, c = g.players
        self.assertEqual((a.rounds_leading, b.rounds_leading, c.rounds_leading), (1, 2, 0))
        self.assertEqual((a.rounds_last, b.rounds_last, c.rounds_last), (0, 0, 2))
        self.assertEqual((a.biggest_lead, b.biggest_lead), (0, 400))

    def test_summary_table(self):
        from zilch import presenter
        g = ZilchGame(["Ann", "Bob"], rounds=2, min_entry=0)
        ann, bob = g.players
        ann.turns, ann.score, ann.best_turn, ann.zilches = [0, 1500], 1500, 1500, 1
        bob.turns, bob.score, bob.best_turn = [300, 400], 700, 400
        ann.rolls, bob.rolls = 9, 4
        g.phase = "over"
        t = presenter.summary_table(g)
        self.assertEqual(t.columns, ["Ann", "Bob"])
        self.assertIn("Ann wins with 1,500", t.heading)
        rows = {r.label: r for r in t.rows}
        self.assertEqual(rows["Place"].cells, ["1st", "2nd"])
        self.assertEqual(rows["Worst Turn"].cells, ["1,500", "300"])
        self.assertEqual(rows["Average Turn"].cells, ["750", "350"])
        self.assertEqual(rows["Turns Banked"].cells, ["1 of 2", "2 of 2"])
        self.assertEqual(rows["Turns Banked"].best, {1})
        self.assertEqual(rows["Total Zilches"].best, {1})   # fewer is better
        self.assertEqual(rows["Score"].best, {0})
        self.assertEqual(rows["Rolls"].best, set())        # never highlighted
        self.assertEqual(rows["Total Hot Dice"].best, set())  # all equal
        self.assertEqual(rows["Skunked"].cells, ["No", "No"])
        self.assertNotIn("skunked", t.heading)
        bob.score, bob.turns = 0, [0, 0]
        t = presenter.summary_table(g)
        self.assertEqual({r.label: r for r in t.rows}["Skunked"].cells, ["No", "Yes"])
        self.assertIn("🦨 Bob was skunked!", t.heading)
        from zilch.commentary import Commentator
        com = Commentator(rng=random.Random(0))
        com.game_over(g)
        self.assertIn("Bob", com.lines[-1].text)
        self.assertIn("🦨", com.lines[-1].text)
        solo = ZilchGame(["Ann"], rounds=1, min_entry=0)
        solo.phase = "over"
        self.assertEqual(solo.skunked(), [])
        labels = [r.label for r in presenter.summary_table(solo).rows]
        self.assertNotIn("Place", labels)
        self.assertNotIn("Rounds in the Lead", labels)
        self.assertNotIn("Skunked", labels)
        self.assertEqual(presenter.summary_table(solo).rows[2].cells, ["–"])  # best turn

    def test_old_save_loads(self):
        g = ZilchGame(["A", "B"], rounds=3, min_entry=0)
        data = g.to_dict()
        for p in data["players"]:               # a save from before these stats
            for k in ("rolls", "hot_dice", "most_hot_dice", "zilch_streak", "points_lost",
                      "biggest_loss", "rounds_leading", "rounds_last", "biggest_lead"):
                del p[k]
        g2 = ZilchGame.from_dict(data)
        self.assertEqual(g2.players[0].rolls, 0)


class CommentaryTests(unittest.TestCase):
    def setUp(self):
        from zilch import commentary
        self.c = commentary

    def make(self, names, records=None, **kw):
        g = ZilchGame(names, min_entry=0, rng=random.Random(1), **kw)
        com = self.c.Commentator(records or self.c.Records(), rng=random.Random(2))
        return g, com

    def bank(self, g, com, pts, hot=0):
        """Bank ``pts`` for the current player as if it were rolled."""
        g.roll()
        g.drain_events()
        # One free 5 held (50 points); the rest of the turn is already banked up.
        g.phase, g.dice = "rolled", [5, 2, 2, 3, 3, 4]
        g.locked, g.held = [False] + [True] * 5, [True] + [False] * 5
        g.turn_total, g.turn_hot_dice = pts - 50, hot
        self.assertIsNotNone(g.bank())
        com.consume(g)
        return [ln.text for ln in com.lines]

    def test_tiers_and_phrases(self):
        self.assertEqual(self.c.bank_tier(50), "super_low")
        self.assertEqual(self.c.bank_tier(300), "low")
        self.assertEqual(self.c.bank_tier(950), "average")
        self.assertEqual(self.c.bank_tier(1000), "high")
        self.assertEqual(self.c.bank_tier(2500), "very_high")
        self.assertEqual(self.c.bank_tier(3000), "shocking")
        self.assertEqual(self.c.bank_tier(4950), "ridiculous")
        self.assertEqual(self.c.bank_tier(5000), "crazy")
        fields = dict(name="Bob", pts="100", total="1,000", lost="500", n="3", nth="3rd",
                      other="Ann", turn="600", score="9,000", margin="200",
                      goal="10-round game", rank="2", target="10,000", names="Ann and Bob")
        for cat, phrases in self.c.PHRASES.items():
            self.assertGreaterEqual(len(phrases), 2, cat)
            for ph in phrases:
                ph.format(**fields)                       # every field is known
                self.assertNotRegex(ph.lower(), r"\b(he|him|his|she|her|himself|herself)\b")
        self.assertEqual([self.c.ordinal(n) for n in (1, 2, 3, 4, 11, 22)],
                         ["1st", "2nd", "3rd", "4th", "11th", "22nd"])

    def test_bank_lead_and_window(self):
        g, com = self.make(["Ann", "Bob"], rounds=10)
        lines = self.bank(g, com, 100)
        self.assertIn("Ann", lines[-2])
        self.assertIn("100", lines[-2])
        self.assertIn("Ann", lines[-1])                 # takes the early lead
        lines = self.bank(g, com, 3000)
        self.assertTrue(any("Bob" in ln and "Ann" in ln for ln in lines[-1:]))  # lead change
        for _ in range(4):
            self.bank(g, com, 200)
        self.assertEqual(len(com.lines), self.c.MAX_LINES)
        self.assertEqual({ln.kind for ln in com.lines} <= set(self.c.COMMENTARY_KINDS), True)

    def test_hot_dice_and_zilch(self):
        g, com = self.make(["Ann"], rounds=10)
        lines = self.bank(g, com, 1500, hot=3)
        self.assertIn("3", lines[-1])
        g.roll()
        g.phase = "rolled"
        g.dice, g.locked, g.held = [1, 1, 1, 1, 1, 1], [False] * 6, [True] * 6
        g.rng = random.Random(0)
        g.roll()                                       # hot dice -> rolls six again
        com.consume(g)
        self.assertEqual(com.lines[-1].kind, self.c.HOT)
        g.phase, g.lost_total = "zilch", 0
        com._on_zilch(g, {"player": 0, "lost": 2500, "hot_dice": 0, "streak": 3})
        self.assertIn("2,500", com.lines[-2].text)
        self.assertIn("3", com.lines[-1].text)          # zilch streak

    def test_records(self):
        rec = self.c.Records(
            leaderboard=[{"name": "X", "score": s, "rounds": 10}
                         for s in (9000, 8000, 7000, 6000, 5000)],
            top_turns=[3000, 2500, 2000, 1800, 1500],
            personal_turn={"ann": 900}, personal_best={"ann": {"score": 4000, "rounds": 10}},
        )
        g, com = self.make(["Ann"], rec, rounds=1)
        lines = self.bank(g, com, 3500)
        self.assertIn("🏆", lines[-1])                  # all-time best turn
        self.assertEqual(rec.top_turns[0], 3500)
        com.game_over(g)
        self.assertNotIn("🏆", com.lines[-1].text)      # 3,500 isn't a top game score
        g2, com2 = self.make(["Ann"], rec, rounds=1)
        self.bank(g2, com2, 1900)      # list is now 3,500 3,000 2,500 2,000 1,800
        self.assertIn("⭐", com2.lines[-1].text)         # top 5 turn
        g2.players[0].score = 8500
        com2.game_over(g2)
        self.assertEqual(com2.lines[-1].kind, self.c.RECORD)   # #2 game score
        self.assertIn("Ann", com2.lines[-1].text)
        self.assertNotIn("🏆", com2.lines[-1].text)

    def test_pace(self):
        rec = self.c.Records(par_turns=[500, 500, 500])
        g, com = self.make(["Ann"], rec, rounds=3)
        self.bank(g, com, 1000)        # ahead (first check sets the baseline, no line)
        self.assertNotIn("pace", com.lines[-1].text)
        self.bank(g, com, 50)          # 1,050 vs 1,000: still ahead
        g.roll()
        g.phase, g.lost_total = "zilch", 0
        g.end_zilch_turn()             # 1,050 vs 1,500: behind
        com.consume(g)
        self.assertIn("pace", com.lines[-1].text)

    def test_resume_lines(self):
        g, com = self.make(["Ann"])
        com.start(g)
        data = com.to_list()
        restored = self.c.Commentator(lines=self.c.Commentator.lines_from_list(data))
        self.assertEqual([ln.text for ln in restored.lines], [ln.text for ln in com.lines])
        self.assertEqual(self.c.Commentator.lines_from_list("junk"), [])


class ConfigTests(unittest.TestCase):
    def test_single_player_entry_rule_off_by_default(self):
        from zilch import config
        cfg = dict(config.DEFAULTS)
        self.assertFalse(config.single_min_entry(cfg))
        self.assertEqual(config.game_kwargs(cfg, False)["min_entry"], 0)
        self.assertEqual(config.game_kwargs(cfg, True)["min_entry"], 1000)


class SaveGameTests(unittest.TestCase):
    def setUp(self):
        import os
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = self._tmp.name

    def tearDown(self):
        import os
        if self._old is None:
            os.environ.pop("XDG_DATA_HOME", None)
        else:
            os.environ["XDG_DATA_HOME"] = self._old
        self._tmp.cleanup()

    def test_round_trip_mid_turn(self):
        from zilch import savegame
        g = ZilchGame(["Ann", "Bob"], min_entry=1000, end_mode="points", target=5000,
                      rng=random.Random(1))
        g.roll()
        while g.phase == "zilch":
            g.end_zilch_turn()
            g.roll()
        g.hold_all()
        g.players[1].score = 1234
        savegame.save(g, solo_unnamed=False)
        loaded, unnamed = savegame.load()
        self.assertFalse(unnamed)
        self.assertEqual(loaded.to_dict(), g.to_dict())
        self.assertEqual(loaded.selection_score, g.selection_score)
        # The restored game keeps playing.
        loaded.roll()
        self.assertIn(loaded.phase, ("rolled", "zilch"))

    def test_finished_or_corrupt_saves_are_ignored(self):
        from zilch import savegame
        from zilch.config import data_dir
        self.assertIsNone(savegame.load())
        g = ZilchGame(["A"], rounds=1, min_entry=0)
        g.phase = "over"
        savegame.save(g)
        self.assertIsNone(savegame.load())
        (data_dir() / "savegame.json").write_text("{not json")
        self.assertIsNone(savegame.load())
        self.assertFalse((data_dir() / "savegame.json").exists())


if __name__ == "__main__":
    unittest.main()
