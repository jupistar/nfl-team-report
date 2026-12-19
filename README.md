# NFL reports

Use Python 3.9 or later. Text reports and data updates use the standard library. The optional scatterplot also uses Matplotlib and Pillow. Run the commands below in this directory. Reports and charts work offline.

## Where things go

| Location | Contents |
|---|---|
| `update_data.py` and `data/` | The only Python tool that downloads data and validates it before replacement |
| `datasets/games.csv` | Shared schedule and starters |
| `datasets/YEAR/` | Play-by-play, roster, PFR snap counts and optional FTN charting, excluded from Git |
| `nfl_qb_quarters.py` and `qb/` | QB metrics, splits, ranks and comparisons |
| `nfl_team_report.py`, `nfl_extract.py` and `team/` | Team reports and CSV extracts |
| `common/` | File locations, input parsing and number formats |
| `tests/` | Offline checks |

The default output root is `temp/nfl` beside `Dev`. Use `--out-dir` to override it. The QB tool takes an output root. The team tools take a destination folder.

## Update the data

Run after the last game of the week and the stat corrections. Thursday afternoon Eastern leaves time before Thursday night kickoff. Set the minimum complete week with `--through`. Omit it to require the latest fully scored regular-season week on the schedule.

```text
python update_data.py --season 2026 --through 14
python update_data.py --season 2024 --missing-only
python update_data.py --season 2025 --missing-only
```

For the initial setup, `--missing-only` keeps existing files. Completed historical seasons reuse their existing files by default. Use `--force` to replace them deliberately. Add `--ftn` for team reports. The QB reports require no FTN data.

Updates use the [nflverse releases](https://github.com/nflverse/nflverse-data/releases). Files are staged and checked against scheduled games, final scores, end-of-game markers, both teams' plays, QB snaps and roster links. An incomplete target week stops the update. A release can contain parts of the next week. The QB report excludes unfinished weeks by default.

## Quarterback reports

```text
python nfl_qb_quarters.py --season 2026 --week 14
python nfl_qb_quarters.py --season 2026 --week 14 --season-to-date
python nfl_qb_quarters.py --season 2026 --all-weeks --season-to-date
python nfl_qb_quarters.py --season 2025 --full-season
```

Without `--week`, a weekly or cumulative run uses the last complete regular-season week. `--all-weeks` generates every weekly report through the cutoff. Adding `--season-to-date` also generates the cumulative report at that cutoff. `--check` prints diagnostics to the console.

| Under the output root | Contents |
|---|---|
| `YEAR/qb/weekly/` | Each week's starters, labeled by week |
| `YEAR/qb/season/` | Cumulative reports labeled by cutoff week or number of team games |
| `comparisons/` | QB comparisons labeled by player, years and cutoff |
| `YEAR/team/TEAM/` | Team reports and extracts |

Each standard QB report has a separate `_late.txt` companion. It ranks Q2 and Q4 independently, using plays that start between 7:30 and 0:00 inclusive, at any score. N gives the number of eligible plays for that metric. A dash means no qualifying value. An asterisk marks a start inferred from the first dropback.

## Comparing seasons

```text
python nfl_qb_quarters.py --compare 2024 2025 2026 --qb "Bo Nix" --week 14
python nfl_qb_quarters.py --compare 2024 2025 2026 --qb "Bo Nix" --games 13
python nfl_qb_quarters.py --compare 2024 2025 --qb "Bo Nix" --full-season
```

Use a full name or GSIS ID. If no cutoff is specified, the latest complete week shared by all selected seasons is used. `--games` counts the first N games of each team, so an early bye does not reduce its sample. It does not count the quarterback's personal starts. `--full-season` covers Weeks 1–18. Missing or unqualified seasons are marked separately.

## How to read the numbers

Weekly tables count the starters. Season totals pool all starts and relief appearances. A passer needs 18 offensive snaps per team game in the window. For a traded QB, the latest team's game count sets the threshold once. Regulation totals and the four quarters exclude overtime, kneels and two-point tries. PFR offensive snap counts determine eligibility independently of those filters.

| Metric | Calculation |
|---|---|
| EPA/play | Mean nflfastR QB EPA across eligible plays, including sacks, scrambles and designed QB runs |
| ANY/A | Passing yards plus 20 per TD, less 45 per interception and sack yards lost, divided by attempts plus sacks |
| Success rate | Share of plays with positive QB EPA among those with a QB EPA value |
| CPOE | Mean nflfastR CPOE in percentage points over modeled pass attempts |
| Total EPA | Sum of QB EPA. Included in cumulative, comparison and late tables |

The standard weekly report retains four tables. Standard tables rank by overall values before rounding. Late and comparison ranks use each split's unrounded values among the same qualifying QBs. Small samples can move a rank substantially.

## Actual vs. expected ANY/A

Run `python -m charts.any_a --season 2026 --week 14`. Omit the week for the last complete week. Add `--qb "Josh Allen"` or a GSIS ID to change the highlight. By default Bo Nix is highlighted when qualified. The PNG goes under `YEAR/qb/charts/` with an `_auto.png` suffix. Use `--out-dir` to change the output root.

The chart reads the season inputs plus square transparent team PNGs in `datasets/logos/`, named by nflverse abbreviation (e.g. `DEN.png`, `LA.png`). The local set uses [ESPN logos indexed by nflverse](https://github.com/nflverse/nflverse-pbp/blob/master/teams_colors_logos.csv). Logos identify the player’s latest team. A leader line connects a displaced logo to its true position.

Each defense’s baseline pools attempts and sacks against all passers through the cutoff, excluding the entire game being evaluated. A rematch is a separate game. Expected ANY/A averages those baselines weighted by the QB’s attempts plus sacks in each game. Rank uses actual minus expected before rounding. A standalone chart needs at least two weeks.

## Animated season progression

Run `python -m charts.series --season 2026 --through 14` for one cumulative PNG per week and a looping GIF in `2026/qb/charts/through_w14/` under the output root. Omit `--through` for the latest complete week. The same `--data-dir`, `--out-dir` and `--qb` options apply. The GIF holds each frame for two seconds and the final frame for four.

Each QB keeps the same expected ANY/A for the entire animation. Both the opposing defenses and the QB’s game weights use the **full cutoff window**. Only actual ANY/A, sample size, team, qualification and rank advance with each frame. A QB who qualifies early and later drops out still has a reference based on his full window. Week 1 therefore has a retrospective comparison. The benchmark includes games played later in the season. During a bye, a QB’s point stays put while his rank can change.

Both axes stay fixed. The orange guide follows the highlighted QB’s expected value. Where a logo moves for readability, its dot marks the true coordinates.

## Publishing QB charts

The Thursday task validates the specified cutoff with `update_data.py`, then stages a preview from that same cutoff. A failed update stops the pipeline. A failed render leaves earlier previews intact. Publication requires approval for a specific edition.

### Stage locally

From this checkout, run `python -m publishing stage --season 2026 --through 14` with the intended season and week. This step works offline. It computes the weekly ratings once, draws the standalone chart and animation, validates both and prints the preview ID and page path. If Firefox cannot open the network path, copy the entire preview ID folder to the local computer and open its `qb/index.html`. The links work offline.

Each preview in `temp/nfl/publication/YEAR/wNN/ID/` contains only that cutoff. A new edition gets a different ID if the content changes. The publisher never copies the report tree, datasets or scratch files into the website.

### Release an approved preview

From the repository root, substitute the approved season, week and ID. The GitHub repository is public. Keep unapproved previews outside the checkout.

```text
python -m publishing prepare --season 2026 --through 14 --preview ID
python -m publishing check
```

Prepare updates only `site/public/`. It preserves archived media and regenerates the latest page from the newest cutoff. The same approved edition can be prepared again safely. A different chart for an archived cutoff needs a new URL. For an approved template change, stage again and add `--rebuild-pages` to regenerate HTML, styles and headers without changing archived images.

Review the diff before committing. The Thursday task and Python commands never push or deploy. See [chart hosting](site/README.md) for the release branch and Cloudflare settings.

If a release is interrupted, inspect `site/.prepare.lock` and `site/.previous-public`. Confirm no release is active before clearing a stale lock. If `site/public/` is missing, restore the previous directory first. If both exist, verify the current tree and compare against Git before removing either.

## Team reports

```text
python update_data.py --season 2026 --through 14 --ftn
python nfl_team_report.py --season 2026 --team DEN --weeks 1:14
python nfl_extract.py --season 2026 --team DEN --weeks 1:14
```

Specify weeks when FTN and play-by-play have different cutoffs. The game coverage check requires at least one matching FTN play per selected game. See [team metrics, flags and data credits](team/README.md).

## Checks and credits

Run `python -m unittest discover -s tests` for offline tests. Use `--help` on each root command for file overrides.

The QB reports use nflverse play-by-play built with [nflfastR](https://www.nflfastr.com), schedules, rosters and PFR snap counts. Team reports also use FTN Data via nflverse. The [MIT license](LICENSE) covers the code. Data retains its source terms.
