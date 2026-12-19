"""Pull one team's plays out of an nflverse play-by-play file, with FTN charting joined on.

Keeps every play where the team is home or away, minus the game-start, end-of-quarter and
end-of-game marker rows. Drops the ID columns (game_id and play_id stay), rounds the model
outputs (EPA, win probability and the like) to 4 decimal places, and appends the FTN charting
columns (drops, throwaways, play action, blitzers...) matched on game_id + play_id.

Writes play_by_play_<season>_<TEAM>[_weeks].csv.

Example:  python nfl_extract.py --team DEN --weeks 1:5,7
"""

# Data sources and attribution
#   Play-by-play: nflverse, built with nflfastR
#     https://github.com/nflverse/nflverse-data/releases/tag/pbp
#     https://www.nflfastr.com
#   FTN charting: FTN Data via nflverse, released under CC-BY-SA 4.0
#     https://github.com/nflverse/nflverse-data/releases/tag/ftn_charting
#     https://ftnfantasy.com/data
#     https://creativecommons.org/licenses/by-sa/4.0/
#   The CSV this script writes carries FTN data: credit "FTN Data via nflverse" wherever you
#   share it, under the same license.

import csv
import os
import re
import time

from common import nfl_common as nfl
from team.charting import require_coverage

DECIMALS = 4
MARKER_PLAYS = {"GAME_START", "END_QUARTER", "END_GAME"}
FTN_ID_COLUMNS = {"ftn_game_id", "nflverse_game_id", "season", "week", "ftn_play_id",
                  "nflverse_play_id", "date_pulled"}
FTN_VALUES = {"TRUE": "1", "FALSE": "0", "NA": ""}
_WEEK_RE = re.compile("[0-9]{1,2}")


def is_id_column(name):
    """ID columns are dropped, except game_id and play_id."""
    if name in ("game_id", "play_id"):
        return False
    return name == "id" or name.endswith("_id") or name.startswith("drive_play_id_")


def round_field(text):
    """The field rounded to 4 decimal places, or None when it is left as it is.

    Only numbers with more than 4 decimal places or an exponent ("1.5e-05", "1.5E-05") are
    rounded.
    """
    if not text or text[0] not in "0123456789-.":
        return None
    dot = text.find(".")
    if not ((dot >= 0 and len(text) - dot - 1 > DECIMALS) or "e" in text or "E" in text):
        return None
    if not nfl.is_number(text):
        return None
    value = nfl.round_half_away(float(text), DECIMALS)
    return nfl.format_number(value, DECIMALS, trim=True)


def load_ftn(path):
    """The FTN columns to append, and their values keyed by game_id|play_id.

    TRUE/FALSE become 1/0 and NA becomes blank.
    """
    with nfl.open_text(path) as handle:
        reader = csv.reader(handle)
        header, index = nfl.read_header(reader, path, ("nflverse_game_id", "nflverse_play_id"))
        keep = [i for i, name in enumerate(header) if name not in FTN_ID_COLUMNS]
        game_col, play_col = index["nflverse_game_id"], index["nflverse_play_id"]
        plays = {}
        for row in reader:
            if len(row) != len(header):
                continue
            plays[nfl.play_key(row[game_col], row[play_col])] = [
                FTN_VALUES.get(row[i], row[i]) for i in keep]
    return [header[i] for i in keep], plays


def main():
    args = nfl.parse_args(__doc__.split("\n\n")[0])
    pbp_path = nfl.find_pbp(args.data_dir, args.season)
    ftn_path = nfl.find_ftn(args.data_dir, args.season)
    started = time.monotonic()

    ftn_header, ftn_plays = load_ftn(ftn_path)
    no_ftn = [""] * len(ftn_header)
    rows, teams_seen = [], set()
    hs_sSelected, hs_sMatched = set(), set()
    markers = rounded = matched = malformed = 0
    with nfl.open_text(pbp_path) as handle:
        reader = csv.reader(handle)
        header, index = nfl.read_header(
            reader, pbp_path, ("game_id", "play_id", "home_team", "away_team", "season_type",
                               "week", "play_type_nfl"))
        keep = [i for i, name in enumerate(header) if not is_id_column(name)]
        game_col, play_col = index["game_id"], index["play_id"]
        home_col, away_col = index["home_team"], index["away_team"]
        type_col, week_col, marker_col = (index["season_type"], index["week"],
                                          index["play_type_nfl"])
        for row in reader:
            if len(row) != len(header):
                malformed += 1
                continue
            if not args.include_post and row[type_col] != "REG":
                continue
            teams_seen.add(row[home_col])
            teams_seen.add(row[away_col])
            if args.team != row[home_col] and args.team != row[away_col]:
                continue
            week = row[week_col]
            if not _WEEK_RE.fullmatch(week) or int(week) > nfl.MAX_WEEK:
                continue
            if args.week_set is not None and int(week) not in args.week_set:
                continue
            if row[marker_col] in MARKER_PLAYS:
                markers += 1
                continue

            values = []
            for i in keep:
                new = round_field(row[i])
                if new is None:
                    values.append(row[i])
                else:
                    values.append(new)
                    rounded += 1
            sGame = row[game_col]
            hs_sSelected.add(sGame)
            ftn_values = ftn_plays.get(nfl.play_key(sGame, row[play_col]))
            if ftn_values is None:
                values.extend(no_ftn)
            else:
                values.extend(ftn_values)
                hs_sMatched.add(sGame)
                matched += 1
            rows.append(values)

    if not rows:
        if args.team not in teams_seen:
            nfl.fail("no team %s in %s. Teams in the file: %s"
                        % (args.team, pbp_path, ", ".join(sorted(teams_seen))))
        nfl.fail("no plays for %s in %s%s"
                    % (args.team, nfl.describe_weeks(args), nfl.postseason_hint(args)))

    require_coverage(args.season, hs_sSelected, hs_sMatched)
    out_path = os.path.join(args.out_dir, "play_by_play_%d_%s%s.csv"
                            % (args.season, args.team, args.suffix))
    with open(out_path, "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator=os.linesep)
        writer.writerow([header[i] for i in keep] + ftn_header)
        writer.writerows(rows)

    print("%d rows, %d of %d columns + %d FTN columns written to %s" % (
        len(rows), len(keep), len(header), len(ftn_header), out_path))
    print("(%d marker rows dropped, %d malformed, %d values rounded, FTN matched on %d rows) "
          "in %d ms" % (markers, malformed, rounded, matched,
                        (time.monotonic() - started) * 1000))
