# nfl-team-report

Two small Python scripts for looking at one NFL team's offense, built on the free play-by-play
data from [nflverse](https://github.com/nflverse) and FTN Data's charting of drops, throwaways
and catchable passes.

- **`nfl_team_report.py`** writes an offense report for one team against the league: how its
  drives ended, the play that ended each drive that didn't score a touchdown, the drops and
  catchable passes that weren't caught, and 17 rates shown beside the league figure and the
  team's rank. It writes two versions, one with aligned columns and one for pasting into a
  forum post.
- **`nfl_extract.py`** pulls one team's plays out of the season's play-by-play file into a much
  smaller CSV you can open in a spreadsheet, with FTN's charting columns added to each play.

## What you need

Python 3.9 or newer, and nothing else: the scripts use only Python's standard library, so there
is nothing to install.

- **Windows:** install Python from [python.org](https://www.python.org/downloads/). If `python`
  isn't found in the commands below, type `py` instead.
- **Mac:** type `python3` instead of `python`.

To get the scripts, click **Code → Download ZIP** on this page and unzip it. Keep the three
`.py` files together; both scripts use `nfl_common.py`.

## Getting the data

The data isn't in this repo; it comes from nflverse. The simplest way is to add `--download`
the first time you run a script, and it fetches what's missing into the data folder. Or
download the two files yourself and put them in the folder you run from:

| File | Download |
|---|---|
| `play_by_play_2026.csv.gz` (a `.csv` works too) | https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_2026.csv.gz |
| `ftn_charting_2026.csv` | https://github.com/nflverse/nflverse-data/releases/download/ftn_charting/ftn_charting_2026.csv |

Change 2026 to the season you want. FTN charting starts with the 2022 season, so 2022 is the
earliest season the scripts can run on.

nflverse refreshes both files through the season. `--download` only fetches files you don't
have, so to pick up the latest games, delete the two files first. Get both at the same time:
a play with no FTN charting counts as having no drop or throwaway charted.

## Running

Open a terminal (Command Prompt on Windows, Terminal on a Mac) in the folder with the scripts:

```
python nfl_team_report.py --team DEN --download
python nfl_team_report.py --team DEN --weeks 1:5
python nfl_team_report.py --team KC --weeks 1:3,7 --season 2025
python nfl_extract.py --team DEN --weeks 6
```

Both scripts take the same options:

| Option | Meaning |
|---|---|
| `--team` | Required. The team's abbreviation as nflverse writes it: `DEN`, `KC`, `LV`, `LAC`, `LA` (the Rams), `JAX`, `WAS`... |
| `--weeks` | The weeks to include: `7` for one week, `1:5` for weeks 1 through 5, `1:5,7,9` for a list. Leave it off for every week. |
| `--season` | The season, e.g. `2025`. Defaults to the current season. |
| `--data-dir` | The folder holding the data files. Defaults to the current folder. |
| `--out-dir` | The folder for the output. Defaults to the data folder. |
| `--include-post` | Include playoff games. Off by default, so you get the regular season only. Playoff weeks are numbered after the regular season: 19 to 22 since 2021. |
| `--download` | Download any missing data files from nflverse first. |

The output files are named for the season and team, plus the weeks when you choose them:
`team_report_2026_DEN.txt`, `team_report_2026_DEN_forum.txt` and `play_by_play_2026_DEN.csv`,
or `team_report_2026_DEN_1-5,7.txt` for `--weeks 1:5,7`.

If `--download` fails on a Mac with a certificate error, run *Install Certificates.command*
from your Python folder in Applications, or download the files in a browser.

## The team report

Two files with the same figures:

- `team_report_<season>_<TEAM>.txt` lines the numbers up in columns. Read it in a fixed-width
  font, such as Notepad or a code block.
- `team_report_<season>_<TEAM>_forum.txt` puts one labelled figure per line, so it reads fine in
  a forum post. Its last line credits the data sources; keep that line when you post.

Rates are shown to one decimal place (two for EPA and penalties per drive), with halves rounded
up.

### What counts as a drive

A drive is one possession, counted when it has at least one run, pass, punt, field goal try,
kneel-down or spike. A possession with none of those, such as a kickoff returned for a
touchdown, doesn't count.

### How the drives ended

nflverse's result for each drive:

| Result | Meaning |
|---|---|
| Touchdown | The offense scored a touchdown. |
| Field goal | The drive ended in a made field goal. |
| Missed field goal | The drive ended in a missed or blocked field goal. The forum version folds these into the field goal line. |
| Punt | The offense punted. |
| Turnover | An interception or a lost fumble. |
| Turnover on downs | The offense went for it on 4th down and failed. |
| Opp touchdown | The defense scored on the drive, e.g. a pick-six or fumble return. |
| Safety | The offense gave up a safety. |
| End of half | Time ran out in the half or the game. |

### The play that ended each non-TD drive

For each drive that didn't end in a touchdown, the play that decided it:

- For turnovers (Turnover and Opp touchdown): the interception or lost fumble itself.
- For punts, field goals, missed field goals and turnovers on downs: the **last 3rd-down snap
  of the final set of downs**, the play where the drive failed to keep going.

Each play is put in the first category below that fits it:

| Category | Meaning |
|---|---|
| Interception | The pass was intercepted. |
| Fumble lost | The offense fumbled and the defense recovered. |
| Sack | The quarterback was sacked. |
| QB scramble, short | The quarterback ran on a pass play and didn't reach the line to gain. |
| Run, short | A designed run that didn't reach the line to gain. |
| Completion short of the sticks | A completed pass that didn't reach the line to gain. |
| Incomplete, drop | FTN charted the pass as dropped. |
| Incomplete, throwaway | FTN charted the pass as thrown away on purpose. |
| Incomplete, broken up | A defender was credited with defending the pass. |
| Incomplete, off target | FTN charted the pass as not catchable. |
| Incomplete, other | Any other incomplete pass. |

Some drives have no deciding play and are listed by name instead:

| Category | Meaning |
|---|---|
| End of half, Safety | The drive's result; no single play is picked out. |
| No 3rd down (*result*) | The final set of downs had no 3rd-down snap, e.g. a field goal on 2nd down just before halftime. |
| Turnover, other | A turnover drive with no interception or lost fumble on it. |

The columns split the plays by situation: 1st or 2nd down, 3rd down with 1-3, 4-6 or 7+ yards
to go, and 4th down. Turnovers can come on any down; every other play in the table is a 3rd
down. Drives with no deciding play are counted only in the Total column.

### Drops and catchable passes not caught

Every incomplete pass that FTN charted as a drop or as catchable, in game order, with the week,
the opponent (`vs` at home, `@` away), quarter, down and distance, receiver, air yards (how far
past the line of scrimmage the ball was thrown; negative is behind it, `?` is unknown) and what
happened:

| Result | Meaning |
|---|---|
| Drop | FTN charted the pass as dropped. |
| Catchable, not caught | FTN charted the pass as catchable (on target and not knocked away), but not as a drop. |
| , contested | Added when FTN charted the receiver as facing contact at the catch point. |
| , broken up | Added when a defender was credited with defending the pass. |
| `*` / "ended the drive" | This was the play that ended the drive, in the table above. |

A line at the end totals the drops and other catchable misses for each receiver.

### The team against the league

Terms used below:

- **Snap:** a run or pass play with a down. Kneel-downs, spikes and two-point tries are left
  out.
- **Early downs:** 1st and 2nd down.
- **Designed run:** a called run. A quarterback scramble counts as a dropback, not a run.
- **Dropback:** a called pass play: pass attempts, sacks and scrambles.
- **Pass attempt:** a throw. Sacks aren't attempts.
- **EPA (expected points added):** how much the play changed the offense's expected points,
  from nflverse's model.
- **Success:** the play's EPA was above zero.

| Metric | What it measures | Better is |
|---|---|---|
| Drives ending in a TD % | Touchdown drives out of all drives. | higher |
| Avg yards to go on 3rd down | The average distance needed on 3rd-down snaps. | lower |
| 3rd downs at 7+ to go % | The share of 3rd-down snaps needing 7 or more yards. | lower |
| 3rd-down conversion % | The share of 3rd-down snaps that picked up a first down. | higher |
| 3rd & 1-3 %, 3rd & 4-6 %, 3rd & 7+ % | The same conversion rate, split by yards to go. | higher |
| Early-down run success % | The share of early-down designed runs that were a success. | higher |
| Early-down run EPA/play | The average EPA of early-down designed runs. | higher |
| Early-down dropback success % | The share of early-down dropbacks that were a success. | higher |
| Early-down dropback EPA/play | The average EPA of early-down dropbacks. | higher |
| Runs of 10+ yds % | The share of designed runs, on any down, gaining 10 or more yards. | higher |
| Dropbacks gaining 20+ % | The share of dropbacks, on any down, that gained 20 or more yards, not counting sacks and scrambles (they stay in the total). | higher |
| Sack rate % | Sacks out of dropbacks. | lower |
| Drop rate % of attempts | FTN-charted drops out of pass attempts. | lower |
| Throwaway rate % of attempts | FTN-charted throwaways out of pass attempts. | not ranked: a throwaway is often the right call |
| Accepted off. penalties per drive | Penalties called on the offense and accepted, per drive. Declined and offsetting penalties don't count. Penalties on any play count, not just snaps. | lower |

**League** is every offense's counts added together, then the rate taken: the rate across all
plays in the league, not the average of the 32 team rates. **Rank** 1 is best; teams with the
same figure share a rank (a team's rank is 1 plus the number of offenses strictly better).
Every offense with a drive in the chosen weeks is ranked.

The aligned report ends with the team's sample sizes: 3rd-down snaps, early-down runs and
dropbacks, pass attempts and drops.

## The extract

`nfl_extract.py` writes one row for every play in the team's games, on offense and defense,
leaving out the game-start, end-of-quarter and end-of-game marker rows. Compared with the
nflverse file:

- **ID columns are dropped:** any column named `id` or ending in `_id`, and the
  `drive_play_id_*` columns. `game_id` and `play_id` stay.
- **Model outputs are rounded:** a number with more than 4 decimal places, or written with an
  exponent such as `1.5e-05`, is rounded to 4 places, halves away from zero, with trailing zeros
  dropped. These are EPA, win probability and the like. A result of -0 is written as 0.
- **FTN's charting columns are added** to the end of each row: play action, motion, blitzers,
  box count, drops, throwaways and so on, matched on game and play. TRUE and FALSE become 1 and
  0, and NA becomes blank. A play FTN didn't chart has blank FTN columns.

nflverse explains every column in its data dictionaries for
[play-by-play](https://nflreadr.nflverse.com/articles/dictionary_pbp.html) and
[FTN charting](https://nflreadr.nflverse.com/articles/dictionary_ftn_charting.html).

## Caveats

- **Drops, throwaways and catchable and contested balls are FTN's charting:** a person's
  judgment about each play. Another charter could call some plays differently.
- **The league figures and ranks cover only the weeks you choose**, and only the regular season
  unless you add `--include-post`. A few weeks is a small sample, and one game can move a rate a
  long way.
- **With `--include-post`, playoff teams have more games** in the league totals than the rest.
- **nflverse corrects plays during the season**, so a later run on fresh data can change a
  number slightly.

## Data credits

- **Play-by-play:** [nflverse](https://github.com/nflverse/nflverse-data), built with
  [nflfastR](https://www.nflfastr.com).
- **FTN charting:** [FTN Data](https://ftnfantasy.com/data) provides its charting through
  [nflverse](https://github.com/nflverse/nflverse-data/releases/tag/ftn_charting) under the
  [CC-BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) license, which requires the
  credit **"FTN Data via nflverse"** on anything you publish with it. The forum version of the
  report already ends with that credit. An extract CSV contains FTN data too, so if you share
  one, credit it the same way and share it under the same license.

## License

The scripts are under the MIT License; see [LICENSE](LICENSE). It covers the code only, not the
data, which stays under its owners' terms above.
