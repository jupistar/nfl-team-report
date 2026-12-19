"""Render a single cutoff from the local data, without fetching or publishing."""
from argparse import Namespace
from tempfile import TemporaryDirectory
from pathlib import Path

import matplotlib as mpl

from charts import any_a, series
from charts.plot import STYLE
from charts.ratings import progression
from common.nfl_common import DATASETS
from qb.season import read_season


def render(iSeason, iWeek, issue):
    args = Namespace(data_dir=DATASETS, schedule=None, pbp=None, snap_counts=None, roster=None)
    season = read_season(iSeason, args, True)
    lst_groups = progression(season, iWeek)
    lst_final = lst_groups[-1]
    logos = DATASETS / "logos"
    target = any_a.select(lst_final, None)
    any_a.render(lst_final, iSeason, iWeek, logos, target, issue / "anya.png")

    sPlayer = series.highlighted(lst_groups, None)
    with TemporaryDirectory(dir=issue) as sFrames, mpl.rc_context(STYLE):
        lst_paths = []
        for iFrame in range(1, iWeek + 1):
            path = Path(sFrames) / f"w{iFrame:02d}.png"
            series.draw_frame(lst_groups, iFrame, iSeason, logos, sPlayer, path)
            lst_paths.append(path)
        series.animation(lst_paths, issue / "anya.gif")
    print(f"{len(lst_final)} qualifying QBs, {iWeek} verified frames.")
