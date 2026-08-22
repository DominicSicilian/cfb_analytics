# cfb_analytics

College football stats and analytics.

## Projects

### [`third_and_short/`](third_and_short) — 3rd-and-Short Outcomes

Team-by-team 3rd-and-short performance from CFBD play-by-play, with national ranks across
ten categories. A series is scored over both the 3rd- and 4th-down play: first down or TD
is a success, punt/FG/turnover/turnover-on-downs is a failure.

Output: `third_and_short_20212025_offense_by_team.xlsx` — 2021-2025, one sheet per season,
every team, with live rate and rank formulas that re-rank when you change the
minimum-attempts cell.

Methodology, flags, and usage: [`third_and_short/README.md`](third_and_short/README.md).

---

Not tracked (see [`.gitignore`](.gitignore)): the CFBD API key, the raw play cache,
intermediate CSVs, and generated reports — all regenerable by rerunning the scripts. The
Excel workbook is the one generated file committed.
