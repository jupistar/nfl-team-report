"""Check the local NFL regular season against the schedule, including QB links."""

import csv
import gzip
from collections import Counter, defaultdict
from operator import itemgetter


SCHEDULE = ("game_id season game_type week home_team away_team home_score away_score "
            "home_qb_id home_qb_name away_qb_id away_qb_name")
PLAYS = ("game_id season season_type week desc posteam qtr play_type quarter_seconds_remaining "
         "two_point_attempt qb_kneel passer_player_id play_id qb_dropback passer_player_name "
         "rusher_player_name rusher_player_id pass_attempt sack complete_pass passing_yards "
         "yards_gained pass_touchdown interception qb_epa cpoe down ydstogo series fixed_drive "
         "fixed_drive_result rush pass qb_spike qb_scramble fumble_lost incomplete_pass air_yards "
         "success epa third_down_converted penalty penalty_team penalty_yards "
         "pass_defense_1_player_name receiver_player_name")
SNAPS = "season week game_id team position pfr_player_id offense_snaps"
FTN = ("nflverse_game_id nflverse_play_id season week is_drop is_throw_away "
       "is_catchable_ball is_contested_ball")
ROSTER = "pfr_id gsis_id full_name"
EMPTY = ("", "NA")


def rows(path, sRequired, sSelect):
    """Reject malformed records even if only a few columns are in use."""
    fnOpen = gzip.open if path.suffix == ".gz" else open
    with fnOpen(path, "rt", encoding="utf-8-sig", newline="") as src:
        reader = csv.reader(src, strict=True)
        header = next(reader, [])
        hs_missing = set(sRequired.split()) - set(header)
        if hs_missing:
            raise ValueError(f"{path.name} missing {', '.join(sorted(hs_missing))}")
        fnSelect = itemgetter(*(header.index(s) for s in sSelect.split()))
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"{path.name} has a broken record at line {reader.line_num}")
            yield fnSelect(row)


def schedule(path, iYear):
    dctWeeks = defaultdict(dict)
    hs_scored = set()
    counts = Counter()
    for sGame, sYear, sType, sWeek, sHome, sAway, sHomeScore, sAwayScore in rows(
            path, SCHEDULE, "game_id season game_type week home_team away_team home_score away_score"):
        if sYear != str(iYear) or sType != "REG":
            continue
        iWeek = int(sWeek)
        if sGame in dctWeeks[iWeek] or not sGame or not sHome or not sAway or sHome == sAway:
            raise ValueError(f"Invalid game in {path.name}, {sGame}")
        dctWeeks[iWeek][sGame] = (sHome, sAway)
        counts.update((sHome, sAway))
        if sHomeScore not in EMPTY and sAwayScore not in EMPTY:
            hs_scored.add(sGame)

    # The supported seasons have 32 teams, each playing 17 games in 18 weeks.
    if set(dctWeeks) != set(range(1, 19)) or len(counts) != 32 or set(counts.values()) != {17}:
        raise ValueError(f"{path.name} lacks a full {iYear} regular-season schedule")
    return dctWeeks, hs_scored


def final_week(dctWeeks, hs_scored):
    for iWeek in sorted(dctWeeks):
        if not hs_scored.issuperset(dctWeeks[iWeek]):
            return iWeek - 1
    return len(dctWeeks)


def final_games(path, iYear):
    hs_final = set()
    hs_active = set()
    for sGame, sYear, sType, sDesc, sTeam, sPlay in rows(
            path, PLAYS, "game_id season season_type desc posteam play_type"):
        if sYear != str(iYear):
            raise ValueError(f"Unexpected season in {path.name} for {sGame}")
        if sType != "REG":
            continue
        if sDesc == "END GAME":
            hs_final.add(sGame)
        if sPlay in ("run", "pass") and sTeam not in EMPTY:
            hs_active.add((sGame, sTeam))
    return hs_final, hs_active


def snap_coverage(path, iYear):
    dctSnaps = defaultdict(set)
    for sYear, sWeek, sGame, sTeam, sPos, sPfr, sCount in rows(path, SNAPS, SNAPS):
        if sYear != str(iYear):
            raise ValueError(f"Unexpected season in {path.name} for {sGame}")
        if sPos == "QB" and sCount not in EMPTY and float(sCount) > 0:
            key = (int(sWeek), sGame, sTeam)
            if sPfr in dctSnaps[key]:
                raise ValueError(f"Duplicate QB snap count for {sPfr} in {sGame}")
            dctSnaps[key].add(sPfr)
    return dctSnaps


def roster_ids(path):
    return {sPfr for sPfr, sGsis, sName in rows(path, ROSTER, ROSTER)
            if sPfr not in EMPTY and sGsis not in EMPTY and sName not in EMPTY}


def ftn_games(path, iYear):
    return {sGame for sGame, sYear in rows(path, FTN, "nflverse_game_id season")
            if sYear == str(iYear) and sGame not in EMPTY}


def validate(dctPaths, iYear, dctWeeks, hs_scored, iThrough, dctOld):
    """Validate a staged set before replacing any local file."""
    hs_final, hs_active = final_games(dctPaths["pbp"], iYear)
    dctSnaps = snap_coverage(dctPaths["snap_counts"], iYear)
    hs_roster = roster_ids(dctPaths["rosters"])
    hs_ftn = ftn_games(dctPaths["ftn_charting"], iYear) if "ftn_charting" in dctPaths else None

    for iWeek in range(1, iThrough + 1):
        for sGame, teams in dctWeeks[iWeek].items():
            if sGame not in hs_scored:
                raise ValueError(f"Schedule missing final score for {sGame}")
            if sGame not in hs_final:
                raise ValueError(f"Missing finished play-by-play for {sGame}")
            if hs_ftn is not None and sGame not in hs_ftn:
                raise ValueError(f"Missing FTN charting for {sGame}")
            for sTeam in teams:
                if (sGame, sTeam) not in hs_active:
                    raise ValueError(f"Missing plays for {sTeam} in {sGame}")
                hs_qbs = dctSnaps.get((iWeek, sGame, sTeam))
                if not hs_qbs:
                    raise ValueError(f"Missing QB snap counts for {sTeam} in {sGame}")
                hs_missing = hs_qbs - hs_roster
                if hs_missing:
                    raise ValueError(f"Unlinked QB {min(hs_missing)} for {sTeam} in {sGame}")

    # A lower requested cutoff must never discard games from a newer local file.
    if "pbp" in dctOld and final_games(dctOld["pbp"], iYear)[0] - hs_final:
        raise ValueError("Play-by-play update loses previously finished games")
    if "snap_counts" in dctOld and snap_coverage(dctOld["snap_counts"], iYear).keys() - dctSnaps.keys():
        raise ValueError("Snap count update loses previously covered team games")
    if "ftn_charting" in dctOld and ftn_games(dctOld["ftn_charting"], iYear) - hs_ftn:
        raise ValueError("FTN update loses previously covered games")
