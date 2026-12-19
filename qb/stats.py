"""The same play contributions feed the regulation, quarter and late-quarter totals."""
from dataclasses import dataclass, field

from common import nfl_common as nfl


SNAPS_PER_TEAM_GAME = 18


@dataclass
class Stats:
    plays: int = 0
    epa: float = 0.0
    successes: int = 0
    modeled: int = 0
    cpoe: float = 0.0
    attempts: int = 0
    completions: int = 0
    yards: int = 0
    touchdowns: int = 0
    picks: int = 0
    sacks: int = 0
    lost: int = 0

    def add(self, play):
        # Both QB rates include sacks, scrambles and designed QB runs.
        if nfl.is_number(play["qb_epa"]):
            value = float(play["qb_epa"])
            self.plays += 1
            self.epa += value
            self.successes += value > 0

        if nfl.to_int(play["sack"]):
            self.sacks += 1
            self.lost -= nfl.to_int(play["yards_gained"])
        elif nfl.to_int(play["pass_attempt"]):
            self.attempts += 1
            self.completions += nfl.to_int(play["complete_pass"])
            self.yards += nfl.to_int(play["passing_yards"])
            self.touchdowns += nfl.to_int(play["pass_touchdown"])
            self.picks += nfl.to_int(play["interception"])
            if nfl.is_number(play["cpoe"]):
                self.modeled += 1
                self.cpoe += float(play["cpoe"])

    def epa_per_play(self):
        return self.epa / self.plays if self.plays else None

    def anya(self):
        count = self.attempts + self.sacks
        net = self.yards + 20 * self.touchdowns - 45 * self.picks - self.lost
        return net / count if count else None

    def rating(self):
        n = self.attempts
        if not n:
            return None
        parts = ((self.completions / n - 0.3) * 5, (self.yards / n - 3) / 4,
                 20 * self.touchdowns / n, 2.375 - 25 * self.picks / n)
        return sum(min(2.375, max(0, part)) for part in parts) * 100 / 6


@dataclass
class Quarterback:
    team: str
    player_id: str
    name: str
    label: str
    inferred: bool = False
    starts: int = 0
    games: dict = field(default_factory=dict)
    snaps: int = 0
    min_snaps: int = 0
    # Index 0 holds the regulation totals. Indices 1 through 4 are the quarters.
    quarters: list = field(default_factory=lambda: [Stats() for _ in range(5)])

    late: dict = field(default_factory=lambda: {2: Stats(), 4: Stats()})

    def record(self, play):
        q = nfl.to_int(play["qtr"])
        self.quarters[q].add(play)
        self.quarters[0].add(play)
        if q in (2, 4):
            clock = play["quarter_seconds_remaining"]
            if not nfl.is_number(clock) or not 0 <= float(clock) <= 900:
                nfl.fail("Invalid quarter clock on %s play %s" %
                         (play["game_id"], play["play_id"]))
            if float(clock) <= 450:
                self.late[q].add(play)


def display_order(score):
    overall, qb = score
    return (float("inf") if overall is None else -overall), qb.label, qb.team




def success_rate(s):
    return 100 * s.successes / s.plays if s.plays else None


def cpoe(s):
    return s.cpoe / s.modeled if s.modeled else None


def total_epa(s):
    return s.epa if s.plays else None


def plays(s):
    return s.plays


def attempts_and_sacks(s):
    return s.attempts + s.sacks


def modeled(s):
    return s.modeled


# Caption, value, decimal places, show positive sign, sample size.
METRICS = (
    ("EPA PER PLAY", Stats.epa_per_play, 2, True, plays),
    ("ANY/A", Stats.anya, 2, False, attempts_and_sacks),
    ("SUCCESS RATE (%)", success_rate, 1, False, plays),
    ("CPOE (pp)", cpoe, 1, True, modeled),
    ("TOTAL EPA", total_epa, 2, True, plays),
)
