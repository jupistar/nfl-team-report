#!/usr/bin/env python3
"""Offense report for one NFL team against the rest of the league.

Covers how the team's drives ended, the play that ended each drive that didn't score a
touchdown, the drops and catchable passes that weren't caught, and 17 rates shown beside the
league figure and the team's rank. Reads the whole play-by-play file, since the league figures
need every team.

Writes team_report_<season>_<TEAM>[_weeks].txt, with aligned columns for a fixed-width font,
and team_report_<season>_<TEAM>[_weeks]_forum.txt, one labelled figure per line, for pasting
into a forum post.

Example:  python nfl_team_report.py --team DEN --weeks 1:5 --download
"""

# Data sources and attribution
#   Play-by-play: nflverse, built with nflfastR
#     https://github.com/nflverse/nflverse-data/releases/tag/pbp
#     https://www.nflfastr.com
#   FTN charting: FTN Data via nflverse, released under CC-BY-SA 4.0
#     https://github.com/nflverse/nflverse-data/releases/tag/ftn_charting
#     https://ftnfantasy.com/data
#     https://creativecommons.org/licenses/by-sa/4.0/
#   The drops, throwaways and catchable balls in the report are FTN's charting. The forum
#   version ends with the required credit, "FTN Data via nflverse"; keep it when you post.

import collections
import csv
import operator
import os
import time
import types

import nfl_common as common
from nfl_common import to_float, to_int

# FTN charting flags kept for each play
DROP, THROWAWAY, CATCHABLE, NOT_CATCHABLE, CONTESTED = 1, 2, 4, 8, 16

# A drive counts when at least one of its plays has one of these play types
DRIVE_PLAY_TYPES = {"run", "pass", "punt", "field_goal", "qb_kneel", "qb_spike"}

# Play-by-play columns the report reads. "pass" is a Python keyword, so its field is "dropback".
COLUMNS = ("posteam", "game_id", "play_id", "season_type", "week", "qtr", "down", "ydstogo",
           "series", "fixed_drive", "fixed_drive_result", "play_type", "rush", "pass",
           "qb_kneel", "qb_spike", "qb_scramble", "sack", "interception", "fumble_lost",
           "incomplete_pass", "pass_attempt", "yards_gained", "air_yards", "success", "epa",
           "third_down_converted", "penalty", "penalty_team", "penalty_yards", "desc",
           "pass_defense_1_player_name", "receiver_player_name")
Play = collections.namedtuple("Play", ["dropback" if name == "pass" else name for name in COLUMNS])

DRIVE_RESULT_ORDER = ("Touchdown", "Field goal", "Missed field goal", "Punt", "Turnover",
                      "Turnover on downs", "Opp touchdown", "Safety", "End of half")

# Situation of the play that ended a drive. Drives ended by the clock, a safety or with no
# 3rd down in the final set of downs fall in NO_SITUATION and show only in the totals.
SITUATIONS = ("1st/2nd down", "3rd & 1-3", "3rd & 4-6", "3rd & 7+", "4th down")
SITUATION_HEADERS = ("1st/2nd", "3rd 1-3", "3rd 4-6", "3rd 7+", "4th")
NO_SITUATION, TOTAL = 5, 6


class Counts:
    """One offense's tallies over the selected weeks."""

    __slots__ = ("drives", "td_drives", "third_downs", "third_conversions",
                 "third_short", "third_short_conversions", "third_medium",
                 "third_medium_conversions", "third_long", "third_long_conversions",
                 "third_yards_to_go", "early_runs", "early_run_successes", "early_run_epa",
                 "early_dropbacks", "early_dropback_successes", "early_dropback_epa",
                 "runs", "runs_10_plus", "dropbacks", "dropbacks_20_plus", "sacks",
                 "drops", "throwaways", "offensive_penalties", "attempts")

    def __init__(self):
        for name in self.__slots__:
            setattr(self, name, 0)


def ratio(part, whole):
    return part / whole if whole else 0.0


HIGHER, LOWER, NOT_RANKED = "higher", "lower", None
Metric = collections.namedtuple("Metric", "label forum_label unit places better value")
METRICS = (
    Metric("Drives ending in a TD %", "Drives ending in a TD", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.td_drives, c.drives)),
    Metric("Avg yards to go on 3rd down", "Avg yards to go on 3rd down", "", 1, LOWER,
           lambda c: ratio(c.third_yards_to_go, c.third_downs)),
    Metric("3rd downs at 7+ to go %", "3rd downs needing 7+ yards", "%", 1, LOWER,
           lambda c: 100 * ratio(c.third_long, c.third_downs)),
    Metric("3rd-down conversion %", "3rd-down conversion", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.third_conversions, c.third_downs)),
    Metric("  3rd & 1-3 %", "   on 3rd & 1-3", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.third_short_conversions, c.third_short)),
    Metric("  3rd & 4-6 %", "   on 3rd & 4-6", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.third_medium_conversions, c.third_medium)),
    Metric("  3rd & 7+ %", "   on 3rd & 7+", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.third_long_conversions, c.third_long)),
    Metric("Early-down run success %", "Early-down run success", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.early_run_successes, c.early_runs)),
    Metric("Early-down run EPA/play", "Early-down run EPA per play", "", 2, HIGHER,
           lambda c: ratio(c.early_run_epa, c.early_runs)),
    Metric("Early-down dropback success %", "Early-down dropback success", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.early_dropback_successes, c.early_dropbacks)),
    Metric("Early-down dropback EPA/play", "Early-down dropback EPA per play", "", 2, HIGHER,
           lambda c: ratio(c.early_dropback_epa, c.early_dropbacks)),
    Metric("Runs of 10+ yds %", "Runs of 10+ yards", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.runs_10_plus, c.runs)),
    Metric("Dropbacks gaining 20+ %", "Dropbacks gaining 20+ yards", "%", 1, HIGHER,
           lambda c: 100 * ratio(c.dropbacks_20_plus, c.dropbacks)),
    Metric("Sack rate %", "Sack rate", "%", 1, LOWER,
           lambda c: 100 * ratio(c.sacks, c.dropbacks)),
    Metric("Drop rate % of attempts", "Drop rate (% of attempts)", "%", 1, LOWER,
           lambda c: 100 * ratio(c.drops, c.attempts)),
    Metric("Throwaway rate % of attempts", "Throwaway rate (% of attempts)", "%", 1, NOT_RANKED,
           lambda c: 100 * ratio(c.throwaways, c.attempts)),
    Metric("Accepted off. penalties per drive", "Accepted offensive penalties per drive", "", 2,
           LOWER, lambda c: ratio(c.offensive_penalties, c.drives)),
)


def load_ftn_flags(path):
    """FTN charting flags (DROP, THROWAWAY, ...) for each play, keyed by game_id|play_id."""
    columns = ("nflverse_game_id", "nflverse_play_id", "is_drop", "is_throw_away",
               "is_catchable_ball", "is_contested_ball")
    flags = {}
    with common.open_text(path) as handle:
        reader = csv.reader(handle)
        header, index = common.read_header(reader, path, columns)
        game, play, drop, throw, catch, contest = (index[name] for name in columns)
        for row in reader:
            if len(row) != len(header):
                continue
            flags[common.play_key(row[game], row[play])] = (
                (DROP if row[drop] == "TRUE" else 0)
                | (THROWAWAY if row[throw] == "TRUE" else 0)
                | (CATCHABLE if row[catch] == "TRUE" else 0)
                | (NOT_CATCHABLE if row[catch] == "FALSE" else 0)
                | (CONTESTED if row[contest] == "TRUE" else 0))
    return flags


def ftn_flags_for(play, ftn_flags):
    return ftn_flags.get(common.play_key(play.game_id, play.play_id), 0)


def is_snap(play):
    """A real offensive snap: a run or pass with a down, not a kneel or spike."""
    return (play.play_type in ("run", "pass") and play.qb_kneel != "1"
            and play.qb_spike != "1" and play.down != "")


def tally(play, counts, ftn_flags):
    """Add one play to its offense's counts."""
    desc = play.desc.lower()
    if (play.penalty == "1" and play.penalty_team == play.posteam
            and to_float(play.penalty_yards) > 0
            and "declined" not in desc and "offsetting" not in desc):
        counts.offensive_penalties += 1
    if not is_snap(play):
        return

    down, to_go, yards = to_int(play.down), to_int(play.ydstogo), to_int(play.yards_gained)
    run, dropback, success = play.rush == "1", play.dropback == "1", play.success == "1"
    epa = to_float(play.epa)
    if run:
        counts.runs += 1
        if yards >= 10:
            counts.runs_10_plus += 1
    if dropback:
        counts.dropbacks += 1
        if play.sack == "1":
            counts.sacks += 1
        elif yards >= 20 and play.qb_scramble != "1":
            counts.dropbacks_20_plus += 1
    if play.pass_attempt == "1" and play.sack != "1":
        counts.attempts += 1
        flags = ftn_flags_for(play, ftn_flags)
        if flags & DROP:
            counts.drops += 1
        if flags & THROWAWAY:
            counts.throwaways += 1

    if down in (1, 2):
        if run:
            counts.early_runs += 1
            counts.early_run_successes += success
            counts.early_run_epa += epa
        elif dropback:
            counts.early_dropbacks += 1
            counts.early_dropback_successes += success
            counts.early_dropback_epa += epa
    elif down == 3:
        converted = play.third_down_converted == "1"
        counts.third_downs += 1
        counts.third_conversions += converted
        counts.third_yards_to_go += to_go
        if to_go <= 3:
            counts.third_short += 1
            counts.third_short_conversions += converted
        elif to_go <= 6:
            counts.third_medium += 1
            counts.third_medium_conversions += converted
        else:
            counts.third_long += 1
            counts.third_long_conversions += converted


def read_plays(args, path, ftn_flags):
    """One pass over the play-by-play file.

    Returns each offense's Counts, in the order the offenses first appear; the result of every
    drive, keyed by (offense, game_id, drive number); the target team's plays grouped by drive;
    and every offense in the file.
    """
    teams, drive_results, target_drives, all_teams = {}, {}, {}, set()
    with common.open_text(path) as handle:
        reader = csv.reader(handle)
        header, index = common.read_header(reader, path, COLUMNS)
        get_fields = operator.itemgetter(*[index[name] for name in COLUMNS])
        for row in reader:
            if len(row) != len(header):
                continue
            play = Play._make(get_fields(row))
            offense = play.posteam
            if offense == "":
                continue
            all_teams.add(offense)
            if not args.include_post and play.season_type != "REG":
                continue
            if args.week_set is not None and to_int(play.week) not in args.week_set:
                continue

            drive = (offense, play.game_id, play.fixed_drive)
            if offense == args.team:
                target_drives.setdefault(drive, []).append(play)
            if play.play_type in DRIVE_PLAY_TYPES and drive not in drive_results:
                drive_results[drive] = play.fixed_drive_result
            counts = teams.get(offense)
            if counts is None:
                counts = teams[offense] = Counts()
            tally(play, counts, ftn_flags)

    for (offense, _, _), result in drive_results.items():
        teams[offense].drives += 1
        if result == "Touchdown":
            teams[offense].td_drives += 1
    return teams, drive_results, target_drives, all_teams


def ending_label(play, ftn_flags):
    """What happened on the play that ended a drive."""
    if play.interception == "1":
        return "Interception"
    if play.fumble_lost == "1":
        return "Fumble lost"
    if play.sack == "1":
        return "Sack"
    if play.qb_scramble == "1":
        return "QB scramble, short"
    if play.play_type == "run":
        return "Run, short"
    if play.play_type != "pass":
        return play.play_type
    if play.incomplete_pass != "1":
        return "Completion short of the sticks"
    flags = ftn_flags_for(play, ftn_flags)
    if flags & DROP:
        return "Incomplete, drop"
    if flags & THROWAWAY:
        return "Incomplete, throwaway"
    if play.pass_defense_1_player_name != "":
        return "Incomplete, broken up"
    if flags & NOT_CATCHABLE:
        return "Incomplete, off target"
    return "Incomplete, other"


def situation_of(play):
    """Index into SITUATIONS, or NO_SITUATION for a play with no down."""
    down = to_int(play.down)
    if down in (1, 2):
        return 0
    if down == 3:
        to_go = to_int(play.ydstogo)
        return 1 if to_go <= 3 else 2 if to_go <= 6 else 3
    return 4 if down == 4 else NO_SITUATION


def drive_endings(target_drives, drive_results, ftn_flags):
    """How the target team's drives ended, and the play that ended each one without a TD.

    For turnovers that play is the turnover itself; for punts, field goals and turnovers on
    downs it is the last 3rd-down snap of the final set of downs.
    """
    report = types.SimpleNamespace(drives=0, results={}, endings={}, totals=[0] * 7,
                                   ending_plays=set())
    for drive, plays in target_drives.items():
        if drive not in drive_results:
            continue
        report.drives += 1
        result = plays[0].fixed_drive_result
        report.results[result] = report.results.get(result, 0) + 1
        if result == "Touchdown":
            continue

        play = label = None
        if result in ("End of half", "Safety"):
            label = result
        elif result in ("Turnover", "Opp touchdown"):
            play = next((p for p in reversed(plays)
                         if p.interception == "1" or p.fumble_lost == "1"), None)
            label = "Turnover, other"
        else:
            series = next((p.series for p in reversed(plays) if p.series != ""), "")
            play = next((p for p in reversed(plays)
                         if p.series == series and is_snap(p) and to_int(p.down) == 3), None)
            label = "No 3rd down (%s)" % result
        situation = NO_SITUATION
        if play is not None:
            label = ending_label(play, ftn_flags)
            situation = situation_of(play)
            report.ending_plays.add((play.game_id, play.play_id))

        row = report.endings.setdefault(label, [0] * 7)
        for counts in (row, report.totals):
            counts[situation] += 1
            counts[TOTAL] += 1
    return report


def missed_catches(target_drives, ftn_flags):
    """Incomplete passes FTN charted as a drop or as catchable, in game order, with their flags,
    and per receiver: [drops, other catchable passes not caught]."""
    misses, receivers = [], {}
    for plays in target_drives.values():
        for play in plays:
            if (not is_snap(play) or play.pass_attempt != "1" or play.sack == "1"
                    or play.incomplete_pass != "1"):
                continue
            flags = ftn_flags_for(play, ftn_flags)
            if not flags & (DROP | CATCHABLE):
                continue
            misses.append((play, flags))
            counts = receivers.setdefault(receiver(play), [0, 0])
            counts[0 if flags & DROP else 1] += 1
    return misses, receivers


def by_receiver(receivers):
    """ "Name 2 drops, 1 other catchable; ..." with the most misses first."""
    parts = []
    for name in sorted(receivers, key=lambda name: -sum(receivers[name])):
        drops, other = receivers[name]
        text = name + " "
        if drops:
            text += "%d drop%s" % (drops, "" if drops == 1 else "s")
        if drops and other:
            text += ", "
        if other:
            text += "%d other catchable" % other
        parts.append(text)
    return "; ".join(parts)


def league_table(teams, target):
    """Each metric for the target team and the league, with the team's rank.

    The league figure pools every offense with a drive: their counts are summed, then the rate
    is taken. Rank is 1 plus the number of offenses strictly better.
    """
    ranked = [counts for counts in teams.values() if counts.drives > 0]
    league = Counts()
    for counts in ranked:
        for name in Counts.__slots__:
            setattr(league, name, getattr(league, name) + getattr(counts, name))
    rows = []
    for metric in METRICS:
        value = metric.value(teams[target])
        rank = None
        if metric.better is not NOT_RANKED:
            rank = 1
            for counts in ranked:
                other = metric.value(counts)
                better = other > value if metric.better == HIGHER else other < value
                if better:
                    rank += 1
        rows.append((metric, value, metric.value(league), rank))
    return len(ranked), rows


def ordinal(number):
    if 11 <= number % 100 <= 13:
        return "%dth" % number
    return "%d%s" % (number, {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th"))


def opponent(game_id, team):
    """ "vs KC" at home, "@ KC" away, read from a game_id like 2026_01_KC_DEN (away, home)."""
    parts = game_id.split("_")
    if len(parts) < 4:
        return game_id
    return "vs " + parts[2] if parts[3] == team else "@ " + parts[3]


def quarter(qtr):
    number = to_int(qtr)
    return "OT" if number >= 5 else "Q%d" % number


def down_and_distance(play):
    return "%s & %d" % (ordinal(to_int(play.down)), to_int(play.ydstogo))


def receiver(play):
    return play.receiver_player_name or "(no receiver)"


def miss_kind(play, flags):
    text = "Drop" if flags & DROP else "Catchable, not caught"
    if flags & CONTESTED:
        text += ", contested"
    if play.pass_defense_1_player_name != "":
        text += ", broken up"
    return text


def last_week(game_ids):
    """The highest week number in game_ids like 2026_06_DEN_NYJ."""
    week = 0
    for game_id in game_ids:
        parts = game_id.split("_")
        try:
            week = max(week, int(parts[1]))
        except (IndexError, ValueError):
            pass
    return week


def aligned_report(r):
    """The report with aligned columns, for a fixed-width font."""
    rule = "-" * 78
    lines = []
    add = lines.append
    weeks = "all weeks" if r.week_set is None else "weeks " + r.weeks
    add("%s offense, %s: %d games, %d drives" % (r.team, weeks, len(r.games), r.drives))
    add("")

    add("HOW THE DRIVES ENDED")
    add(rule)
    for result in r.result_order:
        add(result.ljust(36) + str(r.results[result]).rjust(7))
    add("")

    add("PLAY THAT ENDED EACH NON-TD DRIVE (last 3rd-down snap; the turnover play for turnovers)")
    add(rule)
    add(" " * 36 + "".join(name.rjust(8) for name in SITUATION_HEADERS) + "Total".rjust(8))
    for label in r.ending_order:
        row = r.endings[label]
        add(label.ljust(36) + "".join(("." if n == 0 else str(n)).rjust(8) for n in row[:5])
            + str(row[TOTAL]).rjust(8))
    add("Total".ljust(36) + "".join(str(n).rjust(8) for n in r.totals[:5])
        + str(r.totals[TOTAL]).rjust(8))
    add("")

    add("DROPS AND CATCHABLE PASSES NOT CAUGHT "
        "(FTN charting; Air = yards thrown past the line; * = ended the drive)")
    add(rule)
    if not r.misses:
        add("None charted.")
    else:
        add("Wk".ljust(4) + "Opp".ljust(8) + "Qtr".ljust(5) + "Situation".ljust(11)
            + "Receiver".ljust(18) + "Air".rjust(4) + "  Result")
        for play, flags in r.misses:
            air = "?" if play.air_yards == "" else str(to_int(play.air_yards))
            ended = " *" if (play.game_id, play.play_id) in r.ending_plays else ""
            add(str(to_int(play.week)).ljust(4) + opponent(play.game_id, r.team).ljust(8)
                + quarter(play.qtr).ljust(5) + down_and_distance(play).ljust(11)
                + receiver(play).ljust(18) + air.rjust(4) + "  " + miss_kind(play, flags) + ended)
        add("By receiver: " + r.by_receiver)
    add("")

    add("%s AGAINST THE LEAGUE (%d teams, rank 1 = best)" % (r.team, r.ranked))
    add(rule)
    add(" " * 36 + r.team.rjust(10) + "League".rjust(10) + "Rank".rjust(8))
    for metric, value, league, rank in r.metrics:
        add(metric.label.ljust(36) + common.format_number(value, metric.places).rjust(10)
            + common.format_number(league, metric.places).rjust(10)
            + ("-" if rank is None else str(rank)).rjust(8))
    add("")
    c = r.counts
    add("%s counts: %d 3rd-down snaps, %d early-down runs, %d early-down dropbacks, "
        "%d pass attempts, %d drops (%d ms)"
        % (r.team, c.third_downs, c.early_runs, c.early_dropbacks, c.attempts, c.drops,
           (time.monotonic() - r.started) * 1000))
    return "\n".join(lines) + "\n"


def forum_report(r):
    """The report with no column alignment, one labelled figure per line."""
    lines = []
    add = lines.append
    if r.week_set is None:
        span = "THROUGH WEEK %d" % last_week(r.games)
    else:
        span = "WEEKS " + r.weeks.replace(":", "-")
    add("%s OFFENSE %s (%d games, %d drives)" % (r.team, span, len(r.games), r.drives))
    add("")

    add("HOW THE DRIVES ENDED")
    for result in r.result_order:
        if result == "Missed field goal" and "Field goal" in r.results:
            continue  # folded into the field goal line
        line = "%s: %d" % (result, r.results[result])
        if result == "Field goal" and "Missed field goal" in r.results:
            line += " (plus %d missed)" % r.results["Missed field goal"]
        add(line)
    add("")

    add("THE PLAY THAT KILLED EACH OF THE %d NON-TD DRIVES" % r.totals[TOTAL])
    add("(the last 3rd-down snap; for turnovers, the turnover itself)")
    for label in r.ending_order:
        row = r.endings[label]
        used = [k for k in range(5) if row[k]]
        if len(used) == 1 and row[used[0]] == row[TOTAL]:
            detail = SITUATIONS[used[0]]
        else:
            detail = ", ".join("%s: %d" % (SITUATIONS[k], row[k]) for k in used)
        add("%s: %d%s" % (label, row[TOTAL], " (%s)" % detail if used else ""))
    parts = ["%s: %d" % (SITUATIONS[k], r.totals[k]) for k in range(5) if r.totals[k]]
    if r.totals[NO_SITUATION]:
        parts.append("end of half or no 3rd down: %d" % r.totals[NO_SITUATION])
    add("By situation: " + " / ".join(parts))
    add("")

    add("DROPS AND CATCHABLE PASSES NOT CAUGHT (FTN charting)")
    if not r.misses:
        add("None charted.")
    else:
        for play, flags in r.misses:
            air = ("air yards unknown" if play.air_yards == ""
                   else "%d air yards" % to_int(play.air_yards))
            ended = " (ended the drive)" if (play.game_id, play.play_id) in r.ending_plays else ""
            add("Week %d %s, %s, %s: %s, %s - %s%s"
                % (to_int(play.week), opponent(play.game_id, r.team), quarter(play.qtr),
                   down_and_distance(play), receiver(play), air, miss_kind(play, flags), ended))
        add("By receiver: " + r.by_receiver)
        add("Air yards = how far past the line of scrimmage the ball was thrown.")
    add("")

    add("%s VS THE LEAGUE (NFL = all %d offenses combined; rank out of %d, 1st = best)"
        % (r.team, r.ranked, r.ranked))
    for metric, value, league, rank in r.metrics:
        add("%s: %s%s (NFL %s%s)%s" % (
            metric.forum_label, common.format_number(value, metric.places), metric.unit,
            common.format_number(league, metric.places), metric.unit,
            "" if rank is None else " - " + ordinal(rank)))
    add("")
    add("Early downs = 1st and 2nd. EPA = expected points added. "
        "Success = the play added expected points.")
    add("Data: nflverse play-by-play (nflfastR); drops, throwaways and catchability "
        "charted by FTN Data via nflverse.")
    return "\n".join(lines) + "\n"


def main():
    args = common.parse_args(__doc__.split("\n\n")[0])
    pbp_path = common.find_pbp(args.data_dir, args.season, args.download)
    ftn_path = common.find_ftn(args.data_dir, args.season, args.download)
    started = time.monotonic()

    ftn_flags = load_ftn_flags(ftn_path)
    teams, drive_results, target_drives, all_teams = read_plays(args, pbp_path, ftn_flags)
    if not target_drives:
        if args.team not in all_teams:
            common.fail("no team %s in %s. Teams in the file: %s"
                        % (args.team, pbp_path, ", ".join(sorted(all_teams))))
        common.fail("no plays for %s in %s%s"
                    % (args.team, common.describe_weeks(args), common.postseason_hint(args)))

    r = drive_endings(target_drives, drive_results, ftn_flags)
    r.team, r.weeks, r.week_set, r.started = args.team, args.weeks, args.week_set, started
    r.counts = teams[args.team]
    r.games = {plays[0].game_id for plays in target_drives.values()}
    r.result_order = ([result for result in DRIVE_RESULT_ORDER if result in r.results]
                      + [result for result in r.results if result not in DRIVE_RESULT_ORDER])
    r.ending_order = sorted(r.endings, key=lambda label: -r.endings[label][TOTAL])
    r.misses, receivers = missed_catches(target_drives, ftn_flags)
    r.by_receiver = by_receiver(receivers)
    r.ranked, r.metrics = league_table(teams, args.team)

    aligned, forum = aligned_report(r), forum_report(r)
    stem = os.path.join(args.out_dir,
                        "team_report_%d_%s%s" % (args.season, args.team, args.suffix))
    with open(stem + ".txt", "w", encoding="utf-8") as out:
        out.write(aligned)
    with open(stem + "_forum.txt", "w", encoding="utf-8") as out:
        out.write(forum)
    print(aligned + "Written to %s.txt\n       and %s_forum.txt" % (stem, stem))


if __name__ == "__main__":
    common.run(main)
