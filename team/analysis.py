"""Calculate team and league metrics from local play-by-play and FTN charting."""

import collections
import csv
import operator
import types

from common import nfl_common as nfl
from common.nfl_common import to_float, to_int
from team.charting import require_coverage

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
    with nfl.open_text(path) as handle:
        reader = csv.reader(handle)
        header, index = nfl.read_header(reader, path, columns)
        game, play, drop, throw, catch, contest = (index[name] for name in columns)
        for row in reader:
            if len(row) != len(header):
                continue
            flags[nfl.play_key(row[game], row[play])] = (
                (DROP if row[drop] == "TRUE" else 0)
                | (THROWAWAY if row[throw] == "TRUE" else 0)
                | (CATCHABLE if row[catch] == "TRUE" else 0)
                | (NOT_CATCHABLE if row[catch] == "FALSE" else 0)
                | (CONTESTED if row[contest] == "TRUE" else 0))
    return flags


def ftn_flags_for(play, ftn_flags):
    return ftn_flags.get(nfl.play_key(play.game_id, play.play_id), 0)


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
    hs_sMatched = set()
    with nfl.open_text(path) as handle:
        reader = csv.reader(handle)
        header, index = nfl.read_header(reader, path, COLUMNS)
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

            if play.game_id not in hs_sMatched and nfl.play_key(play.game_id, play.play_id) in ftn_flags:
                hs_sMatched.add(play.game_id)
            drive = (offense, play.game_id, play.fixed_drive)
            if offense == args.team:
                target_drives.setdefault(drive, []).append(play)
            if play.play_type in DRIVE_PLAY_TYPES and drive not in drive_results:
                drive_results[drive] = play.fixed_drive_result
            counts = teams.get(offense)
            if counts is None:
                counts = teams[offense] = Counts()
            tally(play, counts, ftn_flags)

    # League comparisons need FTN coverage for every selected game.
    require_coverage(args.season, {key[1] for key in drive_results}, hs_sMatched)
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


def receiver(play):
    return play.receiver_player_name or "(no receiver)"
