# cfb_analytics

College football stats and analytics.

## Projects

### [`third_and_short/`](third_and_short) — 3rd-and-Short Outcomes

Season-long, team-by-team 3rd-and-short performance built from CFBD play-by-play, with
national rankings for every split.

A team faces a **3rd and short** whenever it snaps the ball on 3rd down with 3 or fewer
yards to go. The situation is scored across both the 3rd- and 4th-down play: a first down
or touchdown on either snap is a **success**; a punt, field goal attempt, turnover, or
turnover on downs is a **failure**. Series resolution keys off the down number of the next
snap by the same offense rather than raw `yardsGained`, so plays negated by penalty or
spotted short of the sticks are scored correctly.

Ten ranked categories per team (`overall`, `rush`/`pass` by 3rd-down call, the four-way
3rd→4th splits, and the `_go` splits restricted to series where the team went for it),
each with attempts, successes, success rate, and a national rank — plus
`fourth_down_go_rate` and `converted_on_third_pct` for context. Run per season, or pool
several seasons to make the thin four-way splits rankable.

```bash
cd third_and_short
export CFBD_API_KEY=...                     # or drop the key in .cfbd_key (gitignored)
python3 third_and_short.py --year 2024
```

Full flag reference, methodology, and deliberate exclusions: [`third_and_short/README.md`](third_and_short/README.md).

#### Output file

`third_and_short/third_and_short_20212025_offense_by_team.xlsx` — the five-season
(2021-2025) offensive workbook, built by `build_workbook.py`:

```bash
python3 build_workbook.py --years 2021 2022 2023 2024 2025
```

One sheet per season, newest year first, every team, all ten categories (Att / Succ /
Rate / Rank each) plus the context columns. Attempts and successes are written as values;
**every rate and rank is a live formula**, so editing a sheet's minimum-attempts cell
(`B2`) re-ranks that season in place, independently of the other sheets. Ranks use
`SUMPRODUCT` min-method ranking over the teams clearing the floor, and only
Excel-2007-era functions are used, so the file opens cleanly in Excel, Google Sheets, and
Numbers.

The attempt floor changes the story: at `B2 = 5`, 2025 is led by New Mexico State at
97.4% on 39 attempts; at `B2 = 40` that drops out and Texas Tech leads at 92.5% on 53.
Add `--side defense` for the defensive workbook.

openpyxl writes formulas with no cached values, so a freshly built workbook needs one
recalculation pass before anything that reads *cached* values (e.g. `pandas.read_excel`)
sees numbers; Excel, Sheets, and Numbers recalculate on open regardless. The workbook
committed here has already been recalculated — see
[the sub-README](third_and_short/README.md#recalculating-after-a-rebuild) for the headless
LibreOffice one-liner.

The workbook is the only generated artifact committed here. The intermediate CSVs
(`third_and_short/output/`) and the HTML results report are untracked — rerun the scripts
to regenerate them.

Pooled 2021-2025: **75.0%** over 31,048 resolved series, with Army, Texas Tech, and Air
Force topping the five-season leaderboard.

## Repo conventions

Not tracked (see [`.gitignore`](.gitignore)): the CFBD API key (`.cfbd_key`), raw API
response caches (`cache/`, hundreds of MB), generated outputs (`output/`, `*.csv`,
`report_*.html`), and `__pycache__/`. Everything ignored is regenerable by rerunning the
scripts; the only generated file committed is the final Excel workbook.
