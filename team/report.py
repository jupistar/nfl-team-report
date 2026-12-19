"""Offense report for one NFL team against the rest of the league.

Covers how the team's drives ended, the play that ended each drive that didn't score a
touchdown, the drops and catchable passes that weren't caught, and 17 rates shown beside the
league figure and the team's rank. Reads the whole play-by-play file, since the league figures
need every team.

Writes team_report_<season>_<TEAM>[_weeks].txt, with aligned columns for a fixed-width font,
and team_report_<season>_<TEAM>[_weeks]_forum.txt, one labelled figure per line, for pasting
into a forum post.

Example:  python nfl_team_report.py --team DEN --weeks 1:5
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

import os
import time

from common import nfl_common as nfl
from common.nfl_common import to_int
from team.analysis import (
    CONTESTED, DRIVE_RESULT_ORDER, DROP, NO_SITUATION, SITUATION_HEADERS, SITUATIONS, TOTAL,
    by_receiver, drive_endings, league_table, load_ftn_flags, missed_catches, read_plays, receiver,
)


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
        add(metric.label.ljust(36) + nfl.format_number(value, metric.places).rjust(10)
            + nfl.format_number(league, metric.places).rjust(10)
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
            metric.forum_label, nfl.format_number(value, metric.places), metric.unit,
            nfl.format_number(league, metric.places), metric.unit,
            "" if rank is None else " - " + ordinal(rank)))
    add("")
    add("Early downs = 1st and 2nd. EPA = expected points added. "
        "Success = the play added expected points.")
    add("Data: nflverse play-by-play (nflfastR); drops, throwaways and catchability "
        "charted by FTN Data via nflverse.")
    return "\n".join(lines) + "\n"


def main():
    args = nfl.parse_args(__doc__.split("\n\n")[0])
    pbp_path = nfl.find_pbp(args.data_dir, args.season)
    ftn_path = nfl.find_ftn(args.data_dir, args.season)
    started = time.monotonic()

    ftn_flags = load_ftn_flags(ftn_path)
    teams, drive_results, target_drives, all_teams = read_plays(args, pbp_path, ftn_flags)
    if not target_drives:
        if args.team not in all_teams:
            nfl.fail("no team %s in %s. Teams in the file: %s"
                        % (args.team, pbp_path, ", ".join(sorted(all_teams))))
        nfl.fail("no plays for %s in %s%s"
                    % (args.team, nfl.describe_weeks(args), nfl.postseason_hint(args)))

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
