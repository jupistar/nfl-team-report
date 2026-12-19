"""Acquire and validate nflverse releases. Only this module needs network access."""

import gzip
import os
import shutil
import tempfile
import urllib.error
import urllib.request
from email.utils import formatdate
from pathlib import Path

from common.nfl_common import DATASETS, current_season
from .coverage import final_week, rows, schedule, validate


BASE = "https://github.com/nflverse/nflverse-data/releases/download/"


def destinations(folder, iYear, fFTN):
    season = folder / str(iYear)
    pbp = season / f"play_by_play_{iYear}.csv"
    compressed = pbp.with_suffix(".csv.gz")
    if pbp.exists() and compressed.exists():
        raise ValueError(f"Keep just one play-by-play file in {season}")
    paths = {
        "schedules": folder / "games.csv",
        "rosters": season / f"roster_{iYear}.csv",
        "snap_counts": season / f"snap_counts_{iYear}.csv",
        "pbp": pbp if pbp.exists() else compressed,
    }
    if fFTN:
        paths["ftn_charting"] = season / f"ftn_charting_{iYear}.csv"
    return paths


def fetch(sKind, path, target, fForce):
    fExpand = sKind == "pbp" and path.suffix == ".csv"
    sFile = path.name + (".gz" if fExpand else "")
    req = urllib.request.Request(BASE + sKind + "/" + sFile)
    if not fForce and path.is_file():
        req.add_header("If-Modified-Since", formatdate(path.stat().st_mtime, usegmt=True))
    print(f"Checking {sFile}", flush=True)
    try:
        with urllib.request.urlopen(req, timeout=120) as response, target.open("wb") as dst:
            if fExpand:
                with gzip.GzipFile(fileobj=response, mode="rb") as src:
                    shutil.copyfileobj(src, dst)
            else:
                shutil.copyfileobj(response, dst)
    except urllib.error.HTTPError as exc:
        if exc.code == 304 and path.is_file():
            return False
        raise OSError(f"{sFile} returned HTTP {exc.code}") from exc
    return True


def publish(dctNew):
    """Swap each file atomically. If a swap fails, undo earlier swaps."""
    dctBackups = {}
    try:
        for path, staged in dctNew.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if path.is_file():
                backup = staged.with_name(staged.name + ".bak")
                shutil.copy2(path, backup)
            os.replace(staged, path)
            dctBackups[path] = backup
    except BaseException:
        for path, backup in reversed(dctBackups.items()):
            if backup is None:
                path.unlink()
            else:
                os.replace(backup, path)
        raise


def update(iYear, iThrough=None, fMissing=False, fForce=False, fFTN=False, folder=DATASETS):
    fHistorical = iYear < current_season()
    fReuse = fMissing or (fHistorical and not fForce)
    dctPaths = destinations(folder, iYear, fFTN)
    dctNew = {}
    dctOld = {}
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix=f".refresh-{iYear}-") as tmp:
        for sKind, path in dctPaths.items():
            if not (path.is_file() and fReuse):
                staged = Path(tmp) / path.name
                if fetch(sKind, path, staged, fForce):
                    if path.is_file():
                        dctOld[sKind] = path
                    dctNew[path] = staged
                    dctPaths[sKind] = staged

            if sKind == "schedules":
                dctWeeks, hs_scored = schedule(dctPaths[sKind], iYear)
                iFinal = final_week(dctWeeks, hs_scored)
                if iThrough is None:
                    iThrough = len(dctWeeks) if fHistorical else iFinal
                if not iThrough or iThrough > iFinal:
                    raise ValueError(f"{iYear} schedule complete through Week {iFinal}. "
                                     "Wait for final scores or refresh a stale schedule.")
                if sKind in dctOld:
                    # games.csv is shared. Keep all previously scored games, even in other seasons.
                    if scored_games(path) - scored_games(staged):
                        raise ValueError("Schedule update loses previously scored games")

        validate(dctPaths, iYear, dctWeeks, hs_scored, iThrough, dctOld)
        publish(dctNew)
    print(f"{iYear} validated through Week {iThrough}. Updated {len(dctNew)} of {len(dctPaths)} files.")
    return iThrough


def scored_games(path):
    return {sGame for sGame, sHome, sAway in rows(path, "game_id home_score away_score",
                                                  "game_id home_score away_score")
            if sHome not in ("", "NA") and sAway not in ("", "NA")}
