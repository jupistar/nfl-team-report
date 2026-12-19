"""Run weekly, season and comparison reports using local NFL data."""
from common import nfl_common as nfl
from qb.cli import main


if __name__ == "__main__":
    nfl.run(main)
