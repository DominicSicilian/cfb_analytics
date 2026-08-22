# cfb_analytics

College football stats and analytics.

Backlog of candidate analyses, plus data notes and conventions worth keeping:
[`IDEAS.md`](IDEAS.md).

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

### [`two_point_down_14/`](two_point_down_14) — Down 14: Kick or Go For Two?

Tests the standard claim that a team trailing by 14, having just scored a touchdown,
should go for two rather than kick. Rebuilds every game's score timeline from CFBD
play-by-play across 2008-2025 (excluding 2020), finds all 3,149 down-14 touchdowns,
and compares what teams did against a parameterised model of the decision.

Short version: the arithmetic holds, but the edge is worth ~1-2% of win probability
rather than the ~9% usually quoted, measuring overtime properly makes the case
*stronger* rather than weaker, and the one number that decides the question has only
ever been observed 24 times. Teams that did go for two won 20.4% of the time against
9.6% for kickers across the 4th quarter -- a real gap that survives controls, but one
carried by attempts made too early for the argument to apply.

Methodology and full results: [`two_point_down_14/README.md`](two_point_down_14/README.md).
