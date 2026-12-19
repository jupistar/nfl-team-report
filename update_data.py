"""Refresh nflverse data separately from local report generation."""

import argparse
import csv
import http.client
import zlib

from data.refresh import current_season, update


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=current_season(),
                        help="NFL year. Existing past-season files are reused by default.")
    parser.add_argument("--through", type=int, choices=range(1, 19), metavar="WEEK",
                        help="Require coverage through this regular-season week. "
                             "Defaults to the latest fully scored week, or Week 18 for past seasons.")
    parser.add_argument("--ftn", action="store_true", help="Include FTN charting for team reports.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--missing-only", action="store_true",
                      help="Fetch only absent files, reusing existing local data.")
    mode.add_argument("--force", action="store_true",
                      help="Refresh all requested files, even for past seasons.")
    args = parser.parse_args()
    try:
        update(args.season, args.through, args.missing_only, args.force, args.ftn)
    except (ValueError, OSError, EOFError, csv.Error, http.client.HTTPException, zlib.error) as exc:
        parser.exit(1, f"Update failed. {exc}\n")


if __name__ == "__main__":
    main()
