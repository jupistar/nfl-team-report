"""Check that each selected game has at least one matching FTN play."""

from common import nfl_common as nfl


def require_coverage(iSeason, hs_sGames, hs_sMatched):
    hs_sMissing = hs_sGames - hs_sMatched
    if hs_sMissing:
        nfl.fail(f"No matching FTN plays for {len(hs_sMissing)} game(s), including {min(hs_sMissing)}. "
                 f"Run update_data.py --season {iSeason} --ftn or limit --weeks to charted games.")
