"""Season ANY/A against what each opponent allowed in its other games."""
from collections import Counter, defaultdict
from dataclasses import dataclass

from common import nfl_common as nfl
from qb.stats import Stats, attempts_and_sacks


@dataclass(frozen=True)
class Rating:
    player_id: str
    name: str
    label: str
    team: str
    actual: float
    expected: float
    count: int

    @property
    def differential(self):
        return self.actual - self.expected


def _other_games(total, game):
    # Subtract the entire matchup, including relief and non-QB passers.
    return Stats(
        attempts=total.attempts - game.attempts,
        sacks=total.sacks - game.sacks,
        yards=total.yards - game.yards,
        lost=total.lost - game.lost,
        touchdowns=total.touchdowns - game.touchdowns,
        picks=total.picks - game.picks,
    ).anya()


def _baselines(season, week, weights):
    teams = defaultdict(list)
    for game, team in season.window(week, True):
        teams[game].append(team)

    allowed = defaultdict(Stats)
    matchups = {}
    for game, pair in teams.items():
        if len(pair) != 2:
            raise ValueError(f"Expected two teams for {game}.")
        first, second = pair
        for offense, defense in ((first, second), (second, first)):
            key = game, offense
            matchup = Stats()
            matchups[key] = defense, matchup
            total = allowed[defense]
            for play in season.active[key]:
                if not (nfl.to_int(play["sack"]) or nfl.to_int(play["pass_attempt"])):
                    continue
                total.add(play)
                matchup.add(play)
                # Match season.collect's attribution. Only qualified QBs need weights.
                role = "rusher_player_id" if play["play_type"] == "run" else "passer_player_id"
                player_id = play[role]
                if player_id in weights:
                    weights[player_id][key] += 1

    baselines = {}
    for key, (defense, matchup) in matchups.items():
        rate = _other_games(allowed[defense], matchup)
        if rate is None:
            raise ValueError(f"No other pass attempts or sacks against {defense} "
                             f"through Week {week} outside {key[0]}.")
        baselines[key] = rate
    return baselines


def _rank(players, week, weights, expected):
    results = []
    for qb in players:
        stats = qb.quarters[0]
        count = attempts_and_sacks(stats)
        by_game = weights[qb.player_id]
        if sum(n for key, n in by_game.items() if key in qb.games) != count:
            raise ValueError(f"Attempt and sack counts disagree for {qb.name}.")
        if not count:
            raise ValueError(f"No pass attempts or sacks for {qb.name} through Week {week}.")
        team = max(qb.games, key=qb.games.get)[1]
        label = qb.name.partition(" ")[2] or qb.name
        results.append(Rating(qb.player_id, qb.name, label, team, stats.anya(), expected[qb.player_id], count))
    results.sort(key=lambda row: (-row.differential, row.name, row.player_id))
    return results


def _frames(season, through, weeks):
    if through < 2:
        raise ValueError("ANY/A comparisons require at least two weeks of games.")
    # A QB can qualify early, then drop out. Give everyone one full-window reference.
    groups = [(w, season.report(w, True)) for w in weeks]
    weights = {p.player_id: Counter() for _, players in groups for p in players}
    baselines = _baselines(season, through, weights)
    expected = {}
    for player_id, by_game in weights.items():
        total = sum(by_game.values())
        if total:
            expected[player_id] = sum(n * baselines[key] for key, n in by_game.items()) / total
    return [_rank(players, week, weights, expected) for week, players in groups]


def ratings(season, week):
    """Rank qualified QBs by ANY/A above their attempt-and-sack weighted baseline."""
    return _frames(season, week, [week])[0]


def progression(season, through):
    """Cumulative actual, qualification and team by frame. Expected is fixed at the cutoff."""
    return _frames(season, through, range(1, through + 1))
