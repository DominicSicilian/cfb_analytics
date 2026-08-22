# Project Backlog: Gaps in Public CFB Advanced Stats

Working list of analyses that are genuinely missing from public college football
sources and are computable from CFBD raw data. Written as a handoff — a session
picking this up cold should be able to start from here without re-deriving anything.

**Status:** one item shipped ([`two_point_down_14/`](two_point_down_14)). The rest
are unstarted.

---

## Where the public gaps actually are

The public CFB landscape covers one slice well: **season-level, opponent-adjusted
team ratings**. SP+, FEI, PPA/EPA per play, success rate, explosiveness, havoc,
finishing drives, field position — all readily available from CFBD's own site,
Bill Connelly at ESPN, BCFToys, GameOnPaper, TeamRankings.

What essentially nobody publishes:

1. **Conditional splits** of those same metrics
2. **Distributions** instead of means
3. **Decision-quality** metrics (coaching, not player)
4. **Special teams and penalties** at any real depth
5. **The nflfastR-style derived layer** — CFB has no public equivalent

Both shipped projects sit in category 1. That's the richest vein.

---

## Tier 1 — high value, clearly missing, clean CFBD path

### Run/Pass Rate Over Expectation (RPOE) + play-call predictability
The biggest hole. The NFL has this everywhere via nflfastR; CFB has nothing public.
Model `P(pass | down, distance, field position, score diff, time, quarter)`, then
measure each team's deviation. Pair with a **predictability index** — entropy of the
call distribution given game state — and correlate with EPA. Answers "is this offense
schematically unpredictable, or just running into loaded boxes on 2nd-and-8?"

### A CFB-native 4th-down decision model
Public 4th-down bots are NFL-calibrated. CFB needs its own win-probability model: the
talent gap between teams is enormous, which materially changes optimal aggression (a
three-touchdown underdog should be far more aggressive). Outputs: win probability lost
per team per season to suboptimal decisions, a coach aggression index, and a per-game
"the decision that cost them the game."

> Partially motivated by the two-point project. That work also raised a specific open
> question worth folding in: a coach-level decision-quality metric would separate
> *coach* quality from *team* quality, which Elo alone cannot do. See "Open threads."

### Garbage-time and end-of-half hygiene as a first-class filter
Most public numbers either don't exclude end-of-half kneel-down and hail-mary drives
or use a crude score-differential garbage-time rule. A transparent, tunable possession
filter applied to *every* computed metric would make these splits more trustworthy
than the mainstream sources, and it's a stated differentiator.

### Special teams, properly
Nearly unserved publicly:
- **Kicker field goals over expected**, adjusted for distance *and* venue elevation,
  temperature, wind (CFBD carries venue and weather)
- **Punting net EPA** including return yards, touchback and fair-catch rates, not just
  gross average
- **Kickoff strategy value** after the rule change — touchback vs. return EPA by team
- **Field position margin decomposition**: how much of a team's edge comes from punting
  vs. kick coverage vs. defense vs. turnovers

### Penalty analytics
Almost nothing exists. EPA surrendered to penalties, pre-snap penalty rate (home vs.
road, as a crowd-noise proxy), defensive-holding rate as a coverage-quality signal,
penalty rate by down-and-distance leverage.

---

## Tier 2 — strong, moderately more modeling work

- **Variance / floor-ceiling ratings.** Every public rating is a mean. Nobody publishes
  game-to-game EPA standard deviation, boom-bust play distributions, or a team's 25th
  percentile game. Directly useful for upset prediction.
- **Unit-vs-unit matchup projections.** Opponent-adjusted rush offense EPA against *that
  specific* rush defense, split by down and distance. What a preview should actually contain.
- **Situational EPA grid.** The generalized version of the 3rd-and-short work: a full
  down × distance-bucket × field-zone grid of success rate and EPA, opponent-adjusted,
  per team. Public sites give one number for "3rd down conversion %".
- **Sack rate on true dropbacks, by situation.** Semi-public but never conditioned on
  down/distance/score, and rarely separates scrambles from designed QB runs.
- **Backup/QB-change impact.** Team EPA with and without a given starter; CFBD player
  game stats allow inferring availability. No public injury-adjusted CFB ratings exist.
- **Schedule context effects.** Rest days, travel miles, time-zone crossings, post-bye,
  short weeks, look-ahead spots. Venue coordinates make travel computable. Also
  **per-venue home field advantage** instead of the single league constant everyone uses.
- **Turnover luck and expected turnover margin.** Fumble recovery regression toward 50%,
  interception rate stability, EPA value of actual vs. expected margin.

---

## Tier 3 — differentiated, more speculative

- **Market-derived team ratings** from CFBD betting lines: implied ratings, closing line
  value by team, systematically mispriced teams, expected wins from spreads
- **Metric stability report** — which stats are predictive year-over-year vs. purely
  descriptive. Unpublished for CFB, and it makes every other number more credible.
  (`two_point_down_14/trends.py` is a working seed for this.)
- **Recruiting/portal → EPA conversion** by position and coach, rather than stars vs. wins
- **Drive-level Markov model** — expected points by starting field position, opponent-adjusted
- **Two-point / extra-point decision chart** calibrated to CFB scoring distributions
- **Tempo conditioned on game state** — seconds per play controlling for score and clock,
  since raw plays-per-game is badly confounded

---

## Shipped

### [`third_and_short/`](third_and_short)
Team-by-team 3rd-and-short performance, 2021–2025, scored over both the 3rd- and
4th-down play. Excel output with live re-ranking formulas.

### [`two_point_down_14/`](two_point_down_14)
Tests the claim that a team trailing by 14 should go for two after scoring. 2008–2025
excluding 2020. Verdict: the arithmetic holds, the edge is ~1–2% of absolute win
probability rather than the ~9% usually quoted, the overtime correction *strengthens*
the case, and the deciding parameter (two-point rate in this exact spot) has only 24
observations. See its README for full findings.

**A natural follow-on already identified:** extend to the *full* two-point decision
chart across every score margin, not just down 14. The margin table built for that
project already shows where coaches deviate from the conventional chart.

---

## What to reuse before writing anything new

`two_point_down_14/` contains infrastructure that is not specific to that question.
A new project should read these first rather than rebuild them.

| module | what it gives you |
| --- | --- |
| `fetch.py` | CFBD REST client, strict cache-first, `CFBD_OFFLINE=1` support |
| `logic.py` | score-timeline reconstruction, conversion classification, touchdown events |
| `trends.py` | season-by-season stability testing for **any** binomial rate |
| `stats_helpers.py` | Wilson intervals, two-proportion z, Mantel-Haenszel, Mann-Whitney |

These live inside a project directory for historical reasons. **If a third project needs
them, that's the moment to lift them into a shared top-level package** rather than
symlinking or copying a third time.

Note the existing cache-sharing hack: `two_point_down_14/cache/{2021..2025}` are symlinks
into `third_and_short/cache/`. Fine for two projects, not a pattern to extend.

---

## Hard-won data facts

Things that cost real debugging time. Do not rediscover them.

**Season coverage.** Play-by-play completeness by season, measured as games with plays
÷ games scheduled:
- 2008–2025: ≥97% — usable
- 2005–2007: 80–90% — lossy, potential bias
- 2001–2004: 60–67%, and 2002 is ~1% — unusable

2020 should be excluded from anything longitudinal (COVID schedule).

**Play rows are not returned in order.** Sort by `str(play["id"])` — the CFBD id is
gameId plus a monotonic sequence. `(driveNumber, playNumber)` is *not* reliable.

**Some score rows are stale.** A few rows per game — timeouts and the occasional
kickoff — report a score from earlier in the game. Scores never decrease, so a running
max per team repairs them cleanly. Without this, roughly half of all games look
non-monotonic.

**Conversions have two schema eras.**
- Through 2013: the extra point is its own play row (`Extra Point Good` / `Extra Point
  Missed` / `2pt Conversion`)
- From 2014: it is folded into the touchdown row's text — `... for a TD (Jane Doe KICK)`

**The pre-2014 trap.** Every failed conversion is typed `Extra Point Missed` *even when
it was a two-point run or pass*. The attempt type must be read from the play **text**,
never the play type. Reading the type put 2012's two-point rate at 68% instead of the
real 42%. Pre-2014 failed two-point tries are sometimes worded only as the play they
were: `"Team rush attempt failed"`, `"Landry Jones pass attempt failed"`.

**Failed conversions add zero points**, so they never appear as a scoring event. They
have to be found by looking ahead from the touchdown row to the ensuing kickoff.

**Win/loss must come from `/games`, not play-by-play.** The play stream misses some
overtime walk-off scores, so reconstructed finals disagree with the box score on
roughly 1–6% of games, almost all overtime.

**`homeLineScores` / `awayLineScores`** give quarter-by-quarter points, so overtime is
detectable independently of the play data (length > 4). `homePregameElo` /
`awayPregameElo` are available and are the cheapest available control for team strength.

**Rule changes that matter.** Overtime format changed in 2021 (two-point tries required
from 2OT, alternating two-point plays from 3OT). CFB extra points have always been from
the same spot — unlike the NFL, there is no 2015 discontinuity.

---

## Validation conventions established

Worth keeping. These caught real bugs.

- **Reconstruct, then check against an independent source.** Rebuilt final scores vs.
  the official box score is the single best data-quality gate.
- **Check derived rates against known reality.** CFB extra points run 96–98% and
  two-point tries 42–47%. Any season outside that band means a parsing bug, not a
  finding. This is what surfaced the pre-2014 conversion-type trap.
- **Reproduce a known behavioral pattern.** The two-point attempt rate by score margin
  should reproduce the conventional coaching chart (62–69% when down 8, 62–73% when
  down 16, elevated at −19/−11/−5/−1/+6). Getting that back is strong evidence the
  classifier works.
- **Report the unclassifiable rate**, don't hide it.
- **Test whether pooling seasons is legitimate** before pooling them (`trends.py`).
- **Wilson intervals on every rate.** Sample sizes get thin fast in situational work.
- **Test confounds, don't assert them.** In the two-point project a confound I asserted
  from intuition turned out not to exist when actually measured.

---

## Constraints — what CFBD cannot do

CFBD play-by-play does **not** carry personnel groupings, formation, pre-snap motion,
target or air yards, pressure rate, coverage, or reliable snap-level timing. Anything
PFF- or NGS-shaped is off the table.

Play-text parsing works for direction, sacks, and player attribution, but it is messy
and inconsistent across eras and source feeds. Budget a real validation pass for any
text-derived field.

---

## Open threads

- **Coach quality vs. team quality.** The two-point project controlled for team strength
  via Elo, but a staff aggressive enough to go for two there is plausibly better at
  fourth downs, clock management, and timeouts too — all of which land in the same
  win-rate column. Separating them needs a coach-level decision-quality metric, which is
  essentially the Tier 1 fourth-down aggression index. Building that would close the loop.
- **Shared package.** See "What to reuse" — the third project is the trigger point.
