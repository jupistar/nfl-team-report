"""Stage a weekly edition offline or prepare an approved release locally."""
import argparse
from pathlib import Path

from common.nfl_common import OUTPUT, ROOT
from .release import check, prepare, stage


PREVIEWS = OUTPUT / "publication"
SITE_DIR = ROOT / "site"


def run(args):
    if args.action in ("check", "prepare"):
        if (SITE_DIR.resolve() != SITE_DIR or (SITE_DIR / ".git").exists()
                or not (SITE_DIR / "wrangler.jsonc").is_file()):
            raise ValueError(f"Expected the chart site in this checkout at {SITE_DIR}")
    if args.action == "check":
        lst_issues = check(SITE_DIR / "public")
        iSeason, iWeek = lst_issues[0]
        print(f"{len(lst_issues)} editions verified. Latest is {iSeason} Week {iWeek}.")
        return
    iSeason, iWeek = args.season, args.through
    if args.action == "prepare":
        prepare(iSeason, iWeek, args.preview, PREVIEWS, SITE_DIR, args.rebuild_pages)
        print(f"Prepared {iSeason} Week {iWeek} in {SITE_DIR / 'public'}. No Git operations or deployment.")
        return

    from .render import render
    sID = stage(iSeason, iWeek, PREVIEWS, render)
    key = Path(str(iSeason), f"w{iWeek:02d}")
    page = PREVIEWS / key / sID / "qb" / key / "index.html"
    print(f"Verified preview {sID} for {iSeason} Week {iWeek}. Awaiting approval.")
    print(page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="Validate the entire local release site.")
    for sAction in ("stage", "prepare"):
        cmd = commands.add_parser(sAction)
        cmd.add_argument("--season", type=int, required=True)
        cmd.add_argument("--through", type=int, choices=range(2, 19), metavar="WEEK", required=True)
        if sAction == "prepare":
            cmd.add_argument("--rebuild-pages", action="store_true",
                             help="Regenerate all site text after an approved template update.")
            cmd.add_argument("--preview", required=True, help="Approved 16-character preview ID")
    try:
        run(parser.parse_args())
    except (OSError, ValueError) as err:
        parser.exit(1, f"Publication failed. {err}\n")


if __name__ == "__main__":
    main()
