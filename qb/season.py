"""Read each local season once and select completed team games before qualifying QBs."""
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from common import nfl_common as nfl
from qb.stats import Quarterback, SNAPS_PER_TEAM_GAME

SCHEDULE_COLUMNS = (
    "game_id season week away_team away_qb_id away_qb_name home_team home_qb_id home_qb_name"
).split()
COLUMNS = (
    "game_id week posteam qtr play_type two_point_attempt qb_kneel passer_player_id "
    "play_id qb_dropback passer_player_name rusher_player_name "
    "rusher_player_id pass_attempt sack complete_pass passing_yards "
    "quarter_seconds_remaining yards_gained pass_touchdown interception qb_epa cpoe"
).split()


@dataclass
class Season:
    year: int
    schedule: dict
    active: dict
    finals: set
    roster: str
    snaps: str

    def complete(self, key):
        return key in self.active and key[0] in self.finals

    def last_week(self):
        last = 0
        for week in range(1, 19):
            games = self.schedule.get(week)
            if not games or not all(self.complete(key) for key in games):
                break
            last = week
        if not last:
            nfl.fail(f"No complete regular-season weeks in {self.year}.")
        return last

    def window(self, week, summary, games=None):
        selected = {}
        by_team = Counter()
        for w in range(1 if summary else week, week + 1):
            if not self.schedule.get(w):
                nfl.fail(f"Missing schedule for {self.year} Week {w}.")
            for key, starter in self.schedule[w].items():
                team = key[1]
                if games and by_team[team] >= games:
                    continue
                if not self.complete(key):
                    nfl.fail(f"Incomplete play-by-play for {key[0]} ({team}). "
                             f"Update the local data or select an earlier cutoff.")
                selected[key] = starter
                by_team[team] += 1
            if games and len(by_team) == 32 and min(by_team.values()) == games:
                break
        if games and (len(by_team) != 32 or min(by_team.values()) != games):
            nfl.fail(f"Cannot select {games} regular-season games per team for {self.year}.")
        return selected

    def report(self, week, summary, games=None):
        starters = self.window(week, summary, games)
        players = None
        if summary:
            players = season_quarterbacks(self.year, starters, self.snaps, self.roster)
        return collect(self.active, starters, players)


def read_season(year, args, summary):
    base = Path(args.data_dir) if args.data_dir else nfl.DATASETS
    folder = base / str(year)
    schedule = args.schedule or nfl.local_file(base, "games.csv", year)
    pbp = args.pbp or nfl.find_pbp(folder, year)
    roster = snaps = None
    if summary:
        roster = args.roster or nfl.local_file(folder, f"roster_{year}.csv", year)
        snaps = args.snap_counts or nfl.local_file(folder, f"snap_counts_{year}.csv", year)
    starters = load_starters(schedule, year)
    active, finals = read_plays(pbp, starters)
    return Season(year, starters, active, finals, roster, snaps)


def season_quarterbacks(season, starters, snap_path, roster_path):
    # PFR counts every offensive snap. Use the roster to link PFR IDs to play IDs.
    roster = {}
    with nfl.open_text(roster_path) as source:
        rows = csv.reader(source)
        _, idx = nfl.read_header(rows, roster_path, ("pfr_id", "gsis_id", "full_name"))
        for row in rows:
            pfr, gsis = row[idx["pfr_id"]], row[idx["gsis_id"]]
            if pfr not in ("", "NA") and gsis not in ("", "NA"):
                roster[pfr] = (gsis, row[idx["full_name"]])

    columns = "season week game_id team position pfr_player_id offense_snaps".split()
    covered = set()
    players = {}
    with nfl.open_text(snap_path) as source:
        rows = csv.reader(source)
        _, idx = nfl.read_header(rows, snap_path, columns)
        for row in rows:
            if row[idx["position"]] != "QB" or nfl.to_int(row[idx["season"]]) != season:
                continue
            week = nfl.to_int(row[idx["week"]])
            snaps = nfl.to_int(row[idx["offense_snaps"]])
            if snaps <= 0:
                continue
            key = (row[idx["game_id"]], row[idx["team"]])
            if key not in starters:
                continue  # Outside the selected team-game window.
            covered.add(key)
            pfr = row[idx["pfr_player_id"]]
            if pfr not in roster:
                nfl.fail(f"Missing roster ID for QB {pfr} in {key}.")
            gsis, name = roster[pfr]
            if gsis not in players:
                players[gsis] = Quarterback(key[1], gsis, name, name.partition(" ")[2] or name)
            qb = players[gsis]
            if key in qb.games:
                nfl.fail(f"Duplicate snap count for {name} in {key}.")
            qb.games[key] = week
            qb.snaps += snaps

    missing = starters.keys() - covered
    if missing:
        nfl.fail(f"Missing QB snap counts for {len(missing)} team games, including {min(missing)}.")
    games_by_team = Counter(team for _, team in starters)
    qualified = {}
    for qb in players.values():
        # Pool all appearances. Apply the latest team's game count once after a trade.
        ordered = sorted(qb.games, key=qb.games.get)
        qb.team = "/".join(dict.fromkeys(team for _, team in ordered))
        qb.min_snaps = SNAPS_PER_TEAM_GAME * games_by_team[ordered[-1][1]]
        if qb.snaps >= qb.min_snaps:
            qualified[qb.player_id] = qb
    return qualified


def load_starters(path, season):
    schedule = defaultdict(dict)
    with nfl.open_text(path) as source:
        rows = csv.reader(source)
        _, idx = nfl.read_header(rows, path, SCHEDULE_COLUMNS)
        for row in rows:
            if not row or nfl.to_int(row[idx["season"]]) != season:
                continue
            week = nfl.to_int(row[idx["week"]])
            for side in ("away", "home"):
                team = row[idx[side + "_team"]]
                key = row[idx["game_id"]], team
                if key in schedule[week]:
                    nfl.fail(f"Duplicate schedule entry for {key}.")
                schedule[week][key] = (
                    row[idx[side + "_qb_id"]].strip(), row[idx[side + "_qb_name"]].strip()
                )
    return schedule


def identify_starter(team, scheduled, plays):
    player_id, name = scheduled
    if player_id not in ("", "NA") and name not in ("", "NA"):
        for play in plays:
            if player_id in (play["passer_player_id"], play["rusher_player_id"]):
                return Quarterback(team, player_id, name, name.partition(" ")[2] or name)

    # The schedule sometimes lists an inactive QB. Use the earliest dropback,
    # including a scramble or sack, and flag the inference in the report.
    first = min((p for p in plays if nfl.to_int(p["qb_dropback"])),
                key=lambda p: nfl.to_int(p["play_id"]), default=None)
    if first:
        role = "rusher" if first["play_type"] == "run" else "passer"
        player_id = first[role + "_player_id"]
        name = first[role + "_player_name"]
        if player_id not in ("", "NA") and name not in ("", "NA"):
            return Quarterback(team, player_id, name, name.split(".", 1)[-1] + "*", inferred=True)
    nfl.fail(f"Unable to identify the starting QB for {team}.")


def read_plays(path, schedule):
    active = defaultdict(list)
    finals = set()
    with nfl.open_text(path) as source:
        rows = csv.reader(source)
        _, idx = nfl.read_header(rows, path, COLUMNS + ["desc"])
        for row in rows:
            if not row:
                continue
            game = row[idx["game_id"]]
            if row[idx["desc"]].strip() == "END GAME":
                finals.add(game)
            if row[idx["play_type"]] not in ("pass", "run", "qb_spike"):
                continue
            team = row[idx["posteam"]]
            if not team or nfl.to_int(row[idx["qtr"]]) not in (1, 2, 3, 4):
                continue
            if nfl.to_int(row[idx["two_point_attempt"]]) or nfl.to_int(row[idx["qb_kneel"]]):
                continue
            week = nfl.to_int(row[idx["week"]])
            key = game, team
            if key not in schedule.get(week, {}):
                nfl.fail(f"Schedule has no matching team and game for {key}. Check the season.")
            active[key].append({col: row[idx[col]] for col in COLUMNS})
    return active, finals


def collect(active, starters, season_qbs):
    summary = season_qbs is not None
    players = season_qbs if summary else {}
    for key, plays in active.items():
        if key not in starters:
            continue
        starter = identify_starter(key[1], starters[key], plays)
        if not summary:
            players[starter.player_id] = starter
        # The starter determines GS. Only the weekly report limits plays to that QB.
        starting_qb = players.get(starter.player_id)
        if starting_qb is not None:
            starting_qb.starts += 1
            starting_qb.inferred |= starter.inferred
        for play in plays:
            if summary:
                role = "rusher_player_id" if play["play_type"] == "run" else "passer_player_id"
                qb = players.get(play[role])
                if qb is None:
                    continue
                if key not in qb.games:
                    nfl.fail(f"No offensive snap count for {qb.name} in {key}.")
            else:
                qb = starter
                if qb.player_id not in (play["passer_player_id"], play["rusher_player_id"]):
                    continue
            qb.record(play)
    stats = list(players.values())
    if not any(qb.quarters[0].plays for qb in stats):
        nfl.fail("No qualified QB plays in the selected window.")

    counts = Counter(qb.label.rstrip("*") for qb in stats)
    for qb in stats:
        surname = qb.label.rstrip("*")
        if summary:
            name = qb.name if counts[surname] > 1 else surname
            mark = "*" if qb.inferred else ""
            qb.label = f"{name}{mark} ({qb.team})"
        elif counts[surname] > 1:
            qb.label += f" ({qb.team})"
    return stats
