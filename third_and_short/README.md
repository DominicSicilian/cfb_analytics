# 3rd-and-Short Outcomes

Season-long, team-by-team 3rd-and-short performance built from CFBD play-by-play, with
national rankings for every split.

## The question it answers

A team faces a **3rd and short** whenever it snaps the ball on 3rd down with **3 or fewer
yards to go**. That situation is scored across both the 3rd- and 4th-down play:

| Outcome | Definition |
|---|---|
| **Success** | First down or touchdown, earned on either the 3rd-down or the 4th-down play |
| **Failure** | Punt, field goal attempt, turnover, or turnover on downs |

So a 3rd-and-2 run stuffed for no gain, followed by a converted 4th-and-2 sneak, is one
**success**. The same stuff followed by a punt is one **failure**.

## Usage

```bash
export CFBD_API_KEY=$(tr -d ' \n\r' < ../.cfbd_key)   # or let it read .cfbd_key directly
python3 third_and_short.py --year 2024
```

| Flag | Purpose |
|---|---|
| `--year` | Season to analyze (required) |
| `--side offense\|defense` | Rank teams on their own 3rd-and-short offense, or on what their defense allowed. Rank direction flips for `defense`, so rank 1 is always the best team |
| `--short-yards N` | Redefine "short" (default 3) |
| `--min-att N` | Attempt floor before a team is ranked in a category (default 5) |
| `--refresh` | Ignore the play cache and re-pull from CFBD |
| `--no-postseason` | Regular season only |
| `--dump-series` | Also write every resolved series with its play text, for auditing |
| `--top N` | Rows printed per category (default 15) |

Raw weekly play pulls are cached under `cache/<year>/`, so only the first run for a season
hits the API. Results land in `output/`, which is untracked — the CSVs are intermediate
and regenerable, and the Excel workbook is the committed deliverable.

## What gets ranked

Each category gets attempts, successes, success rate, and a national rank:

1. **`overall`** — every 3rd-and-short snap
2. **`rush` / `pass`** — split by the **3rd-down** playcall
3. **`rush_rush`, `rush_pass`, `pass_rush`, `pass_pass`** — split by the **3rd-down AND
   4th-down** playcall
4. **`rush_go` / `pass_go` / `go`** — the same 3rd-down splits, restricted to series where
   the team actually went for it on 4th down (any playcall)

Plus two context columns: `fourth_down_go_rate` (share of failed 3rd-and-shorts where the
team went for it rather than kicking) and `converted_on_third_pct` (share of series that
never needed a 4th down).

> **Sample-size warning on the four-way splits.** A team only reaches a 3rd→4th sequence
> when it both fails on 3rd *and* elects to go for it, which is roughly 5–10 series per team
> per season — and passing on 4th-and-short is rarer still. The `pass_rush` and `pass_pass`
> ranks are usually empty or near-empty at the default `--min-att 5`. The `_go` columns
> (grouping all 4th-down playcalls together) are the usable version of this split for
> single-season work; the four-way splits are more meaningful pooled across seasons.

## How a series is resolved

The primary signal is **the down number of the next snap by the same offense** inside the
drive: a 1st down means the series converted, a 4th down means 3rd down failed and the
4th-down play joins the same series. Non-snaps (timeouts, end-of-period markers) are
skipped. If possession flips, the series failed.

`yardsGained >= distance` is only used as a fallback when the drive record ends without a
following snap (turnover, end of half, end of game). It is deliberately *not* the primary
test: it mis-scores plays negated by penalty, plays spotted short of the sticks, and gains
that end in a turnover. Validated against a 2024 sample, the two methods agree on 391 of
398 series, and the next-snap method is correct on the disagreements.

Playcalls come from `playType`, with sacks and interceptions counted as **pass** plays.
Fumbles and safeties don't reveal run-vs-pass in the type, so those fall back to parsing
`playText`.

### Deliberate exclusions

* **Penalties on 3rd-and-short don't start a series.** A flag isn't a playcall, so counting
  it would pollute the run/pass splits. The down usually replays and that snap is counted
  instead. The cost is that a defensive-holding automatic first down goes uncounted.
* **Timeouts, kickoffs, and end-of-period rows** at 3rd-and-short are data artifacts, not
  snaps.
* Because of the above, `overall` attempts equal `rush` + `pass` attempts exactly.
* A drive is scanned so that one 3rd-and-short series is never counted twice, even when a
  penalty produces two qualifying 3rd-down snaps back to back.

## Files

| File | Role |
|---|---|
| `third_and_short.py` | CLI, aggregation, ranking, reporting |
| `tas_logic.py` | Playcall classification and series resolution |
| `tas_fetch.py` | CFBD REST client, retry/backoff, weekly play cache |
| `pool_seasons.py` | Pools resolved series across seasons and ranks on the combined sample |
| `build_workbook.py` | Writes the per-team results to an Excel workbook, one sheet per season |
| `report_2021-2025.html` | Generated five-season results report (untracked; published as an Artifact) |

`tas_fetch.py` follows the raw-REST pattern from the parent project's
`recruiting_ratings.py` (Bearer auth, 429/5xx retry with backoff) rather than the `cfbd`
SDK, since play-by-play work is easier against plain dicts.

## Pooling seasons

The four-way splits need more than one season. Pull each year, then pool:

```bash
for Y in 2021 2022 2023 2024 2025; do python3 third_and_short.py --year $Y --dump-series; done
python3 pool_seasons.py --years 2021 2022 2023 2024 2025
```

`pool_seasons.py` reuses the same category and ranking code, adds a `seasons` column, and
takes the team list as the **union across seasons** so realignment and new FBS members are
kept. It also writes a per-season trend CSV. Raise `--min-att` well above the default on a
pooled run — a five-season table wants 40 attempts for the overall categories, not 5.

At five seasons the four-way splits become rankable: `3rd run → 4th run` 135 teams,
`3rd run → 4th pass` 103, `3rd pass → 4th pass` 76, `3rd pass → 4th run` 50 — against
42 / 4 / 1 / 0 for 2024 alone.

## Excel workbook

```bash
python3 build_workbook.py --years 2021 2022 2023 2024 2025
```

Writes `third_and_short_20212025_offense_by_team.xlsx` to the project root. One sheet per
season **newest year first** (`--oldest-first` to flip), every team, all ten categories
(Att / Succ / Rate / Rank each) plus the context columns. Add `--side defense` for the
defensive workbook, or `--out` for a different path.

Attempts and successes are written as values; **every rate and rank is a live formula**, so
editing a sheet's minimum-attempts cell (`B2`) re-ranks that season on the spot, independent
of the other sheets. Ranks use `SUMPRODUCT` for min-method ranking over teams clearing the
floor. Only Excel-2007-era functions are used (`IF`, `IFERROR`, `MAX`, `SUMPRODUCT`), so no
`_xlfn.` prefixes are needed.

The floor matters: at `B2 = 5`, 2025 is led by New Mexico State's 97.4% on 39 attempts; at
`B2 = 40` that drops out and Texas Tech leads at 92.5% on 53.

### Recalculating after a rebuild

openpyxl writes formulas with **no cached values**, so a freshly built workbook has an
empty result for every rate and rank cell until something opens and recalculates it. Excel,
Google Sheets and Numbers all do that on open, so this only matters for readers that take
the cached value as-is — `pandas.read_excel`, previewers, and most headless parsers.

To bake the values in without opening the file by hand, round-trip it through LibreOffice
(`brew install --cask libreoffice`), which recalculates on load:

```bash
/Applications/LibreOffice.app/Contents/MacOS/soffice --headless --calc --convert-to xlsx --outdir recalculated third_and_short_20212025_offense_by_team.xlsx
```

That writes a recalculated copy into `recalculated/` under the same filename; move it back
over the original if you want the committed file to carry values. The workbook checked in
here has already been through this, so `pandas.read_excel` reads real numbers from it.

## Sanity check

Pooled 2021-2025: **75.0%** over 31,048 resolved series, with the five-season leaderboard
topped by Army, Texas Tech and Air Force — two of the three being option offenses. Single
seasons run 73.4% (2022) to 77.4% (2025).
