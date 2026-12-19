"""Fixed-cutoff opponent ratings with rolling season statistics."""
import io
import unittest
from unittest.mock import patch

from charts.ratings import progression, ratings
from qb.season import COLUMNS, Season


class Progression(unittest.TestCase):
    def setUp(self):
        schedule, active, roster = {}, {}, {}
        snaps = ["season,week,game_id,team,position,pfr_player_id,offense_snaps"]

        def game(week, pair, first, second):
            for team, lines in zip(pair, (first, second)):
                key = pair, team
                starter = lines[0][0]
                schedule.setdefault(week, {})[key] = (starter, starter)
                active[key] = []
                for player, count, *gains in lines:
                    roster[player] = f"{player},{player},Test {player}"
                    snaps.append(f"2026,{week},{pair},{team},QB,{player},{count}")
                    for yards in gains:
                        row = dict.fromkeys(COLUMNS, "0")
                        row.update(week=str(week), game_id=pair, posteam=team, qtr="1",
                                   play_type="pass", passer_player_id=player,
                                   yards_gained=str(yards), passing_yards=str(max(0, yards)),
                                   sack=str(int(yards < 0)), pass_attempt=str(int(yards >= 0)))
                        active[key].append(row)

        game(1, "AB", [("Alpha", 40, 20, -4)], [("B", 10, 7)])
        game(1, "DC", [("Delta", 20, 6)], [("C", 10, 2)])
        game(2, "AC", [("Alpha", 40, 14), ("Delta", 5, 10)], [("C", 10, 2)])
        game(2, "DB", [("Beta", 40, 3)], [("B", 10, 7)])
        # Completed games beyond the cutoff must affect neither rates nor weights.
        game(3, "AD", [("Alpha", 40, 65)], [("Beta", 40, 4)])
        game(3, "CB", [("C", 40, 70)], [("B", 40, 60)])

        files = {"roster": "pfr_id,gsis_id,full_name\n" + "\n".join(roster.values()),
                 "snaps": "\n".join(snaps)}
        source = patch("qb.season.nfl.open_text", side_effect=lambda path: io.StringIO(files[path]))
        source.start()
        self.addCleanup(source.stop)
        self.season = Season(2026, schedule, active, {game for game, team in active}, "roster", "snaps")

    def test_full_cutoff_weights_and_defenses_with_rolling_actuals(self):
        first, second = progression(self.season, 2)
        a, b = [next(row for row in frame if row.player_id == "Alpha") for frame in (first, second)]
        # B allowed 3 elsewhere, C allowed 6. The sack counts toward B's weight.
        self.assertEqual(a.expected, (2 * 3 + 6) / 3)
        self.assertEqual(a.expected, b.expected)
        self.assertEqual((a.actual, a.count), (8, 2))
        self.assertEqual((b.actual, b.count), (10, 3))
        self.assertEqual(second, ratings(self.season, 2))

    def test_each_frame_qualifies_and_assigns_teams_as_of_its_week(self):
        first, second = progression(self.season, 2)
        opening = {row.player_id: row for row in first}
        self.assertEqual(set(opening), {"Alpha", "Delta"})
        self.assertCountEqual([row.player_id for row in second], ["Alpha", "Beta"])
        # Delta switched teams and fell short of 36 snaps. Both games still
        # weight his baseline against C, which allowed 12 and 6 in the other game.
        delta = opening["Delta"]
        self.assertEqual((delta.team, delta.actual, delta.count), ("D", 6, 1))
        self.assertEqual(delta.expected, (12 + 6) / 2)
