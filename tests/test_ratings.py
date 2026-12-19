"""Offline checks for the opponent baselines used by the ANY/A chart."""
import unittest
from unittest.mock import Mock

from charts.ratings import ratings
from qb.season import COLUMNS, Season
from qb.stats import Quarterback, Stats


def play(passer, yards, sack=False):
    row = dict.fromkeys(COLUMNS, "0")
    row.update(play_type="pass", passer_player_id=passer, yards_gained=str(yards),
               sack="1" if sack else "0", pass_attempt="0" if sack else "1",
               passing_yards="0" if sack else str(yards))
    return row


def two_weeks():
    schedule = {}
    active = {}
    for week, games in ((1, ("AB", "DC")), (2, ("AC", "DB"))):
        schedule[week] = {}
        for game in games:
            for team in game:
                schedule[week][game, team] = (team, team)
                active[game, team] = [play(team, 5)]
    active["AB", "A"] = [play("A", 24), play("A", -6, sack=True), play("backup", 28)]
    active["AC", "A"] = [play("A", 6)]
    active["DB", "D"] = [play("D", 4)]
    active["DC", "D"] = [play("D", 30), play("D", -6, sack=True)]

    season = Season(2026, schedule, active, {"AB", "DC", "AC", "DB"}, "", "")
    qb = Quarterback("A", "A", "Alex Alpha", "Alpha", games={("AB", "A"): 1, ("AC", "A"): 2})
    qb.quarters[0] = Stats(attempts=2, sacks=1, yards=30, lost=6)
    season.report = Mock(return_value=[qb])
    return season


class Ratings(unittest.TestCase):
    def test_exclude_entire_game_and_weight_by_qb_attempts_and_sacks(self):
        row, = ratings(two_weeks(), 2)
        # Exclude the backup too. B allowed 4 against D and C allowed (30 - 6) / 2.
        self.assertEqual(row.count, 3)
        self.assertEqual(row.actual, 8)
        self.assertAlmostEqual(row.expected, (2 * 4 + 12) / 3)
        self.assertAlmostEqual(row.differential, 4 / 3)

    def test_no_other_opportunities_against_defense(self):
        season = two_weeks()
        season.active["DB", "D"] = []
        with self.assertRaisesRegex(ValueError, "against B"):
            ratings(season, 2)
