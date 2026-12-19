"""Offline regression checks for rankings, comparisons and the weekly updater."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from data import refresh
from data.coverage import final_week
from qb.reports import build_report, comparison, late_report, ranked_split
from qb.stats import Quarterback, Stats


def passer(name, player_id, first_half, second_half):
    qb = Quarterback("DEN", player_id, name, name.split()[-1])
    qb.late[2] = Stats(plays=1, epa=first_half)
    qb.late[4] = Stats(plays=1, epa=second_half)
    qb.quarters[0] = Stats(plays=2, epa=first_half + second_half)
    return qb


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.a = passer("Andy Smith", "id-a", 0.124, -0.2)
        self.b = passer("Ben Smith", "id-b", 0.123, 0.3)

    def test_split_rank_before_rounding_and_missing_rate(self):
        players = [self.b, self.a]
        for quarter, leader in [(2, self.a), (4, self.b)]:
            scores = list(ranked_split(players, Stats.epa_per_play, quarter, True))
            self.assertEqual([row[0] for row in scores], ["1", "2"])
            self.assertIs(scores[0][2], leader)
        for rank, score, _ in ranked_split(players, Stats.anya, 2, True):
            self.assertEqual(rank, "—")
            self.assertIsNone(score)

    def test_tied_ranks_leave_gap(self):
        c = passer("Casey Green", "id-c", self.a.late[2].epa, 0.0)
        scores = ranked_split([self.a, self.b, c], Stats.epa_per_play, 2, True)
        self.assertEqual([rank for rank, _, _ in scores], ["1", "1", "3"])

    def test_selection_by_id_and_missing_season(self):
        groups = [(2024, [self.a, self.b]), (2025, [self.b])]
        name, text = comparison(groups, "Week 1", self.a.player_id)
        self.assertEqual(name, self.a.name)
        self.assertEqual(text, comparison(groups, "Week 1", self.a.name.lower())[1])
        self.assertIn("No qualifying season", text)
        self.assertEqual(text.count(" | Late Q4"), 5)
        self.assertEqual(text.count(" | Late Q2"), 5)
        with self.assertRaises(SystemExit):
            comparison(groups, "Week 1", "Smith")

    def test_existing_and_supplemental_tables_are_separate(self):
        standard = build_report([self.a], 2026, 1, False)
        season = build_report([self.a], 2026, 1, True)
        extra = late_report([self.a], 2026, "Week 1", False)
        self.assertNotIn("TOTAL EPA", standard)
        self.assertIn("TOTAL EPA", season)
        self.assertIn("TOTAL EPA", extra)
        self.assertNotIn("7:30", standard)
        self.assertIn("7:30", extra)


class UpdateTests(unittest.TestCase):
    def test_stop_on_first_incomplete_week(self):
        weeks = {1: {"a": ()}, 2: {"b": (), "c": ()}, 3: {"d": ()}}
        self.assertEqual(final_week(weeks, {"a", "b", "d"}), 1)

    def test_no_download_on_repeat_historical_update(self):
        with TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
            base = Path(tmp)
            for path in refresh.destinations(base, 2024, False).values():
                path.parent.mkdir(exist_ok=True)
                path.write_text("retained", encoding="utf-8")
            with patch.object(refresh, "fetch") as fetch, \
                    patch.object(refresh, "schedule", return_value=({1: {"g": ()}}, {"g"})), \
                    patch.object(refresh, "validate") as validate, \
                    patch.object(refresh, "current_season", return_value=2026):
                self.assertEqual(refresh.update(2024, folder=base), 1)
                validate.assert_called_once()
                fetch.assert_not_called()

    def test_swap_failure_restores_previous_snapshot(self):
        with TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
            root = Path(tmp)
            first, second = root / "a", root / "b"
            staged, missing = root / "new-a", root / "new-b"
            first.write_bytes(b"first")
            second.write_bytes(b"second")
            staged.write_bytes(b"new")
            with self.assertRaises(FileNotFoundError):
                refresh.publish({first: staged, second: missing})
            self.assertEqual(first.read_bytes(), b"first")
            self.assertEqual(second.read_bytes(), b"second")
