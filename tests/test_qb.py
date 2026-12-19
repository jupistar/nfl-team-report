"""Offline unit tests for QB attribution, statistical denominators and cutoffs."""
import csv
import io
import unittest
from unittest.mock import patch

from qb import season, stats


def play(**fields):
    row = dict.fromkeys(season.COLUMNS, "0")
    row.update(game_id="g1", posteam="A", week="1", qtr="2", play_type="pass",
               quarter_seconds_remaining="300", play_id="5", passer_player_id="a",
               passer_player_name="A.Alpha", qb_dropback="1", pass_attempt="1",
               qb_epa="1", cpoe="NA")
    row.update(fields)
    return row


def read_plays(*plays):
    source = io.StringIO()
    writer = csv.DictWriter(source, season.COLUMNS + ["desc"])
    writer.writeheader()
    writer.writerows(plays)
    source.seek(0)
    with patch.object(season.nfl, "open_text", return_value=source):
        return season.read_plays("plays", {1: {("g1", "A"): ("a", "A Alpha")}})


def qualify(starters, rows):
    roster = "pfr_id,gsis_id,full_name\np1,a,A Alpha\np2,b,B Beta\np3,c,C Gamma\n"
    header = "season,week,game_id,team,position,pfr_player_id,offense_snaps\n"
    sources = {"roster": roster, "snaps": header + rows}
    with patch.object(season.nfl, "open_text", side_effect=lambda name: io.StringIO(sources[name])):
        return season.season_quarterbacks(2024, starters, "snaps", "roster")


class Metrics(unittest.TestCase):
    def test_each_metric_uses_its_own_denominator(self):
        s = stats.Stats()
        s.add(play(complete_pass="1", passing_yards="32", pass_touchdown="1",
                   qb_epa="2.5", cpoe="18"))
        s.add(play(interception="1", qb_epa="-3", cpoe="-68"))
        s.add(play(sack="1", yards_gained="-7", qb_epa="-1", cpoe="99"))
        s.add(play(play_type="run", pass_attempt="0", qb_epa="0", cpoe="99"))
        s.add(play(qb_epa="NA", cpoe="NA"))
        self.assertEqual((s.plays, s.attempts, s.sacks, s.modeled), (4, 3, 1, 2))
        self.assertEqual(stats.total_epa(s), -1.5)
        self.assertEqual(s.epa_per_play(), -1.5 / 4)
        self.assertEqual(stats.success_rate(s), 25)
        self.assertEqual(s.anya(), (32 + 20 - 45 - 7) / 4)
        self.assertEqual(stats.cpoe(s), -25)

    def test_empty_sample_is_undefined(self):
        s = stats.Stats()
        for name, metric, _, _, count in stats.METRICS:
            with self.subTest(metric=name):
                self.assertIsNone(metric(s))
                self.assertEqual(count(s), 0)

    def test_clock_boundaries_do_not_change_full_quarters(self):
        qb = stats.Quarterback("A", "a", "A Alpha", "Alpha")
        for quarter in range(1, 5):
            for seconds, epa in [(451, 15), (450, 2), (0, -1)]:
                qb.record(play(qtr=str(quarter), quarter_seconds_remaining=str(seconds),
                               qb_epa=str(quarter * epa)))
            self.assertEqual(qb.quarters[quarter].plays, 3)
            self.assertEqual(qb.quarters[quarter].epa, quarter * 16)
        self.assertEqual((qb.quarters[0].plays, qb.quarters[0].epa), (12, 160))
        self.assertEqual(set(qb.late), {2, 4})
        for quarter in (2, 4):
            self.assertEqual((qb.late[quarter].plays, qb.late[quarter].epa), (2, quarter))

    def test_invalid_clock_cannot_silently_enter_late_splits(self):
        for clock in ("", "NA", "-1", "901"):
            qb = stats.Quarterback("A", "a", "A Alpha", "Alpha")
            with self.subTest(clock=clock), self.assertRaises(SystemExit):
                qb.record(play(quarter_seconds_remaining=clock))

    def test_play_filter_and_final_marker(self):
        active, finals = read_plays(
            play(), play(qtr="5"), play(play_type="run", qb_kneel="1"),
            play(two_point_attempt="1"), play(play_type="no_play"),
            play(play_type="qb_spike", play_id="8"),
            play(qtr="5", play_type="NA", desc="END GAME"))
        self.assertEqual(finals, {"g1"})
        self.assertEqual([p["play_id"] for p in active["g1", "A"]], ["5", "8"])


class Attribution(unittest.TestCase):
    def test_weekly_starter_season_includes_relief(self):
        starters = {("g1", "A"): ("a", "A Alpha")}
        active = {("g1", "A"): [play(), play(passer_player_id="b", qb_epa="-2"),
                                play(play_type="run", passer_player_id="NA",
                                     rusher_player_id="b", pass_attempt="0", qb_epa="3.5")]}
        weekly = season.collect(active, starters, None)
        self.assertEqual([(qb.player_id, qb.quarters[0].epa) for qb in weekly], [("a", 1)])
        players = qualify(starters, "2024,1,g1,A,QB,p1,27\n2024,1,g1,A,QB,p2,18\n")
        summary = season.collect(active, starters, players)
        self.assertEqual({qb.player_id: (qb.starts, qb.quarters[0].epa) for qb in summary},
                         {"a": (1, 1), "b": (0, 1.5)})

    def test_inactive_starter_uses_earliest_dropback(self):
        plays = [play(play_id="11"), play(play_id="9", play_type="run", passer_player_id="NA",
                                          rusher_player_id="b", rusher_player_name="B.Beta")]
        qb = season.identify_starter("A", ("c", "C Gamma"), plays)
        self.assertEqual(qb.player_id, "b")
        self.assertTrue(qb.inferred)

    def test_trade_pools_snaps_and_uses_latest_team_games(self):
        starters = dict.fromkeys([("g1", "A"), ("g2", "B"), ("g3", "B")])
        # A played once. B played twice. The traded QB has 36 snaps, B's backup 35.
        players = qualify(starters, "2024,3,g3,B,QB,p1,11\n2024,1,g1,A,QB,p1,25\n"
                          "2024,2,g2,B,QB,p2,35\n2024,1,g1,A,QB,p3,18\n"
                          "2024,4,g4,B,QB,p2,50\n")
        self.assertEqual(set(players), {"a", "c"})
        self.assertEqual((players["a"].team, players["a"].snaps, players["a"].min_snaps),
                         ("A/B", 36, 36))
        self.assertEqual(players["c"].min_snaps, 18)

    def test_missing_duplicate_or_unmapped_snaps_stop_reporting(self):
        rows = "2024,1,g1,A,QB,p1,25\n"
        for data in ("", rows * 2, rows.replace("p1", "invalid")):
            with self.subTest(data=data), self.assertRaises(SystemExit):
                qualify({("g1", "A"): ("a", "A Alpha")}, data)


class Cutoffs(unittest.TestCase):
    def test_in_progress_game_does_not_complete_week(self):
        schedule = {1: {("g1", "A"): None}, 2: {("g2", "A"): None, ("g3", "B"): None}}
        active = {key: [play()] for games in schedule.values() for key in games}
        data = season.Season(2024, schedule, active, {"g1", "g2"}, None, None)
        self.assertEqual(data.last_week(), 1)
        for summary in (False, True):
            with self.subTest(summary=summary), self.assertRaises(SystemExit):
                data.window(2, summary)

    def test_equal_games_by_team_across_different_byes(self):
        # Teams 00 and 01 sit out week 2. Their week 3 opponents already played twice.
        schedule = {}
        active = {}
        finals = set()
        for week in (1, 2, 3):
            teams = list(range(2 if week == 2 else 0, 32))
            if week == 3:
                teams[1], teams[2] = teams[2], teams[1]
            games = {}
            for i, team in enumerate(teams):
                game = f"{week}_{i // 2}"
                key = game, f"T{team:02d}"
                games[key] = None
                active[key] = [play()]
                finals.add(game)
            schedule[week] = games
        data = season.Season(2024, schedule, active, finals, None, None)
        self.assertEqual(len(data.window(2, True)), 62)
        selected = data.window(18, True, games=2)
        self.assertEqual(len(selected), 64)
        self.assertIn(("3_0", "T00"), selected)
        self.assertNotIn(("3_0", "T02"), selected)
        self.assertEqual({key for key in selected if key[0].startswith("3_")},
                         {("3_0", "T00"), ("3_1", "T01")})


if __name__ == "__main__":
    unittest.main()
