#!/usr/bin/env python3
"""Extract team plays and local FTN charting."""

from common import nfl_common as nfl
from team.extract import main


if __name__ == "__main__":
    nfl.run(main)
