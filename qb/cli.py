"""Generate local weekly, cumulative, late-quarter and comparison reports."""
import argparse
import os
from pathlib import Path
import re
import sys
import tempfile

from common import nfl_common as nfl
from qb.reports import build_report, comparison, diagnostics, late_report
from qb.season import read_season


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    seasons = parser.add_mutually_exclusive_group()
    seasons.add_argument("--season", type=int, default=nfl.current_season(), help="NFL season")
    seasons.add_argument("--compare", type=int, nargs="+", help="Compare seasons for --qb")
    window = parser.add_mutually_exclusive_group()
    window.add_argument("--week", type=int, choices=range(1, nfl.MAX_WEEK + 1),
                        help="Week or cutoff (default: last complete regular-season week)")
    window.add_argument("--games", type=int, choices=range(1, 18),
                        help="First N regular-season games for every team")
    window.add_argument("--full-season", action="store_true", help="All 18 regular-season weeks")
    parser.add_argument("--qb", help="Full QB name or GSIS ID for comparisons")
    parser.add_argument("--season-to-date", action="store_true", help="Cumulative report through cutoff")
    parser.add_argument("--all-weeks", action="store_true", help="Write weekly reports through cutoff")
    parser.add_argument("--check", action="store_true", help="Print additional validation stats")
    parser.add_argument("--data-dir", help="Local datasets root containing games.csv and year folders")
    parser.add_argument("--out-dir", help="Override output root (normally temp/nfl)")
    parser.add_argument("--pbp", help="Local play-by-play CSV or CSV.gz")
    parser.add_argument("--schedule", help="Local games CSV or CSV.gz")
    parser.add_argument("--snap-counts", help="Local season snap counts CSV or CSV.gz")
    parser.add_argument("--roster", help="Local season roster CSV or CSV.gz")
    args = parser.parse_args()
    if args.compare:
        if len(set(args.compare)) != len(args.compare) or len(args.compare) < 2 or not args.qb:
            parser.error("Supply two or more distinct seasons and --qb with a full name or GSIS ID.")
        if args.all_weeks or args.check or args.pbp or args.roster or args.snap_counts:
            parser.error("Comparisons use season folders. Use --data-dir to select a dataset root.")
        if args.week and args.week > 18:
            parser.error("Comparisons use regular-season weeks 1–18.")
    elif args.qb:
        parser.error("--qb selects a player for --compare.")
    if args.all_weeks and args.games:
        parser.error("Use --week with --all-weeks. A game count can span different weeks.")
    return args


def save(folder, name, report):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    f = tempfile.NamedTemporaryFile(dir=folder, delete=False, suffix=".part",
                                    mode="w", encoding="utf-8")
    partial = Path(f.name)
    try:
        with f:
            f.write(report)
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)
    return path


def label(week, summary, games):
    if games:
        return f"First {games} games per team", f"first_{games:02d}_games"
    if summary:
        span = f"Weeks 1–{week}" if week > 1 else "Week 1"
        return span, f"through_w{week:02d}"
    return f"Week {week}", f"w{week:02d}"


def publish(season, week, summary, args, root):
    players = season.report(week, summary, args.games)
    span, suffix = label(week, summary, args.games)
    report = build_report(players, season.year, week, summary, span)
    extra = late_report(players, season.year, span, summary)
    folder = root / str(season.year) / "qb" / ("season" if summary else "weekly")
    prefix = f"nfl_qb_quarters_{season.year}_{suffix}"
    path = save(folder, prefix + ".txt", report)
    save(folder, prefix + "_late.txt", extra)
    if args.all_weeks:
        print(f"{path.name} + late splits  |  {len(players)} QBs")
    else:
        sys.stdout.write(report)
    if args.check:
        diagnostics(players)


def compare(args, root):
    years = sorted(args.compare)
    seasons = [read_season(year, args, True) for year in years]
    week = 18 if args.full_season or args.games else args.week
    if not week:
        week = min(s.last_week() for s in seasons)
    span, suffix = label(week, True, args.games)
    groups = [(s.year, s.report(week, True, args.games)) for s in seasons]
    name, report = comparison(groups, span, args.qb.strip())
    filename = re.sub(r"[^\w-]+", "_", name).strip("_")
    years_text = "_".join(str(y) for y in years)
    save(root / "comparisons", f"{filename}_{years_text}_{suffix}.txt", report)
    sys.stdout.write(report)


def main():
    args = options()
    if not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = Path(args.out_dir) if args.out_dir else nfl.OUTPUT
    if args.compare:
        compare(args, root)
        return
    summary = bool(args.season_to_date or args.games or args.full_season)
    season = read_season(args.season, args, summary)
    week = 18 if args.full_season or args.games else (args.week or season.last_week())
    if args.all_weeks:
        season.window(week, True)
        for w in range(1, week + 1):
            publish(season, w, False, args, root)
    if summary or not args.all_weeks:
        publish(season, week, summary, args, root)
