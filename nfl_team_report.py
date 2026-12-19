#!/usr/bin/env python3
"""Generate the team and league report from local data."""

from common import nfl_common as nfl
from team.report import main


if __name__ == "__main__":
    nfl.run(main)
