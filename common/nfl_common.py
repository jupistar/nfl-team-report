"""Local inputs, output paths and formatting for NFL reports.

Standard library only; runs on Python 3.9 or newer.
"""

# Data sources and attribution
#   Play-by-play: nflverse, built with nflfastR
#     https://github.com/nflverse/nflverse-data/releases/tag/pbp
#     https://www.nflfastr.com
#   FTN charting: FTN Data via nflverse, released under CC-BY-SA 4.0
#     https://github.com/nflverse/nflverse-data/releases/tag/ftn_charting
#     https://ftnfantasy.com/data
#     https://creativecommons.org/licenses/by-sa/4.0/
#   Anything published with the FTN data must credit "FTN Data via nflverse".

import argparse
import csv
import datetime
import gzip
import math
import os
import re
from pathlib import Path
import sys
from decimal import ROUND_HALF_UP, Decimal

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "datasets"
OUTPUT = ROOT.parents[1] / "temp" / "nfl"
FTN_FIRST_SEASON = 2022
MAX_WEEK = 22

# A number: optional sign, digits with an optional decimal point, optional exponent
_NUMBER_RE = re.compile(r"\s*[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*")
_WEEKS_PART_RE = re.compile(r"([0-9]+)(?::([0-9]+))?")
_TEAM_RE = re.compile(r"[A-Z]{2,3}")


def fail(message):
    """Stop with a one-line error message and exit status 1."""
    sys.exit("error: " + message)


def run(main):
    """Run main(), turning file and CSV trouble into a one-line error instead of a traceback."""
    try:
        main()
    except KeyboardInterrupt:
        fail("interrupted")
    except (OSError, EOFError, csv.Error, UnicodeDecodeError) as exc:
        fail("file trouble (%s: %s). If a data file may be damaged or half-downloaded, "
             "delete it and download it again." % (type(exc).__name__, exc))


def current_season():
    """The most recent NFL season: this year from September on, last year before that."""
    today = datetime.date.today()
    return today.year if today.month >= 9 else today.year - 1


def parse_args(description):
    """Read the command line shared by both scripts and check it."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--team", required=True, help="team abbreviation, e.g. DEN")
    parser.add_argument("--weeks", default="",
                        help='weeks to include, ":" for a range and "," for a list, '
                             'e.g. "1:5,7,9" (default: every week)')
    parser.add_argument("--season", type=int, default=current_season(),
                        help="season (default: %(default)s)")
    parser.add_argument("--data-dir", default=None,
                        help="folder holding the nflverse files (default: datasets/SEASON)")
    parser.add_argument("--out-dir",
                        help="folder for the output (default: temp/nfl/SEASON/team/TEAM)")
    parser.add_argument("--include-post", action="store_true",
                        help="include postseason games (default: regular season only)")
    parser.add_argument("--download", action="store_true",
                        help=argparse.SUPPRESS)
    args = parser.parse_args()

    args.team = check_team(args.team)
    args.week_set, args.suffix = parse_weeks(args.weeks)
    if args.season < FTN_FIRST_SEASON:
        fail("FTN charting data exists from %d onward, and both scripts need it, so they can't "
             "run on %d." % (FTN_FIRST_SEASON, args.season))
    if args.download:
        parser.error("Run update_data.py --season %d --ftn separately." % args.season)
    if args.data_dir is None:
        args.data_dir = str(DATASETS / str(args.season))
    if args.out_dir is None:
        args.out_dir = str(OUTPUT / str(args.season) / "team" / args.team)
    if not os.path.isdir(args.data_dir):
        fail("data folder not found: %s. Run update_data.py --season %d --ftn." %
             (args.data_dir, args.season))
    os.makedirs(args.out_dir, exist_ok=True)
    # A player name the console can't show shouldn't stop the run
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    return args


def check_team(text):
    """The team abbreviation in upper case, e.g. "den" -> "DEN"."""
    team = text.strip().upper()
    if not _TEAM_RE.fullmatch(team):
        fail('bad team "%s": use the 2- or 3-letter abbreviation, e.g. DEN' % text)
    return team


def parse_weeks(text):
    """Read --weeks ("1:5,7,9") into a set of week numbers, or None for every week.

    Also returns the file-name suffix: "_1-5,7,9" (":" written as "-"), or "" for every week.
    """
    if not text.strip():
        return None, ""
    parts = [part for part in re.split("[, ]", text) if part]
    if not parts:
        fail('--weeks "%s" has no week numbers in it' % text)
    weeks = set()
    for part in parts:
        match = _WEEKS_PART_RE.fullmatch(part)
        if not match:
            fail('bad --weeks entry "%s": use a week (7), a range (1:5) or a list (1:5,7,9)'
                 % part)
        first = int(match.group(1))
        last = int(match.group(2)) if match.group(2) else first
        if first < 1 or last > MAX_WEEK or first > last:
            fail('bad --weeks range "%s": weeks run 1 to %d, lower number first'
                 % (part, MAX_WEEK))
        weeks.update(range(first, last + 1))
    return weeks, "_" + ",".join(parts).replace(":", "-")


def describe_weeks(args):
    """ "weeks 1:5" for messages, or "the <season> season" when every week is included."""
    return "weeks " + args.weeks if args.week_set else "the %d season" % args.season


def postseason_hint(args):
    """A reminder to add --include-post when the weeks asked for are likely postseason."""
    if args.include_post or not args.week_set or max(args.week_set) < 18:
        return ""
    return " (postseason games are left out unless you add --include-post)"


def local_file(folder, name, season, ftn=False):
    path = os.path.join(folder, name)
    found = [p for p in (path, path + ".gz") if os.path.isfile(p)]
    if found:
        return max(found, key=os.path.getmtime)
    fail(f"Missing {path} or .gz. Run update_data.py --season {season}" + (" --ftn" if ftn else ""))


def find_pbp(data_dir, season):
    return local_file(data_dir, f"play_by_play_{season}.csv", season)


def find_ftn(data_dir, season):
    return local_file(data_dir, f"ftn_charting_{season}.csv", season, True)


def open_text(path):
    """Open a .csv or .csv.gz file for csv.reader."""
    path = os.fspath(path)
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8-sig", newline="")
    return open(path, encoding="utf-8-sig", newline="")


def read_header(reader, path, required):
    """Read the header row; returns it and a {column name: index} lookup."""
    header = next(reader, None)
    if not header:
        fail("%s is empty" % path)
    index = {name: i for i, name in enumerate(header)}
    missing = [name for name in required if name not in index]
    if missing:
        fail("%s is missing column(s): %s" % (path, ", ".join(missing)))
    return header, index


def play_key(game_id, play_id):
    """Join key for play-by-play and FTN rows: game_id|play_id, a trailing ".0" dropped."""
    if play_id.endswith(".0"):
        play_id = play_id[:-2]
    return game_id + "|" + play_id


def is_number(text):
    return _NUMBER_RE.fullmatch(text) is not None


def to_float(text):
    """The field as a number; 0.0 when it isn't one (blank, NA)."""
    return float(text) if _NUMBER_RE.fullmatch(text) else 0.0


def to_int(text):
    """The field as a whole number, cut toward zero; 0 when it isn't a number."""
    return int(to_float(text))


def round_half_away(value, places):
    """Round half away from zero to `places` decimals.

    Scales the number up, splits off the fraction, rounds, and scales back down, the same
    arithmetic as .NET's Math.Round(value, places, MidpointRounding.AwayFromZero).
    """
    if abs(value) >= 1e16:
        return value
    scale = 10.0 ** places
    fraction, whole = math.modf(value * scale)
    if abs(fraction) >= 0.5:
        whole += math.copysign(1.0, fraction)
    return whole / scale


def format_number(value, places, trim=False):
    """Format a number with `places` decimals, halves rounded away from zero.

    The number is first cut to 15 significant digits, so 0.125 shows as 0.13 and 2.675 as 2.68,
    as a person would round them. trim=True drops trailing zeros ("0.1250" -> "0.125"). A number
    that rounds to zero is written without a minus sign.
    """
    rounded = Decimal("%.14e" % abs(value)).quantize(Decimal(1).scaleb(-places),
                                                      rounding=ROUND_HALF_UP)
    text = format(rounded, "f")
    if trim and "." in text:
        text = text.rstrip("0").rstrip(".")
    return "-" + text if value < 0 and rounded != 0 else text
