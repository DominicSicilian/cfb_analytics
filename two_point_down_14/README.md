# Down 14 Late: Kick or Go For Two?

Testing the standard analytics claim that a team trailing by 14 late, having just
scored a touchdown, should go for two rather than kick the extra point.

## The claim

Down 14, you score to make it 8. Going for two is supposed to dominate because:

- **Make it** (down 6): the next touchdown plus a kick **wins outright**.
- **Miss it** (down 8): the next touchdown plus a two-point try still **ties**.

Kicking leaves you down 7, where the next touchdown plus a kick only ties. So going
for two buys a chance to win in regulation at no apparent cost, and tells you early
whether you need a two-point conversion later.

## What this project does

Rebuilds every game's score timeline from CFBD play-by-play, finds every moment a
team trailing by 14 scored a touchdown, records what it did with the conversion and
everything that happened afterwards, and compares that against a parameterised model
of the decision.

## Findings

1. **The arithmetic is right.** With league conversion rates and a 50/50 overtime,
   going for two is worth **+9.2%** conditional win probability.
2. **The effect is much smaller than advertised.** It only matters if the defense
   holds *and* the offense scores again — which happens 14.6% of the time. In
   absolute terms the edge is about **+1.3%** of win probability.
3. **The overtime objection backfires.** Teams that trailed by 14+ in the 4th quarter
   and forced overtime won only 45.9% (n=109), not 50%. But *kicking* is the strategy
   that routes its win probability through overtime, so a worse overtime makes going
   for two **better**, not worse.
4. **Only the two-point rate can flip the decision.** Break-even is **36.5%**.
   League-wide it is 45.2%. In this exact spot the observed rate is **37.5% (9/24)** —
   sitting right on the break-even line, on far too few attempts to be decisive.
5. **The decision barely exists historically.** Zero teams went for two in this spot
   in Q4 inside 8:00 before 2019; the rate has since risen to 10-23%.

Full numbers: [`output/report.txt`](output/report.txt).

## Data

CFBD play-by-play, FBS, **2008-2025 excluding 2020** (COVID). Seasons were chosen by
coverage: 2008 onward has >=97% of scheduled games present in the play data, 2005-2007
has 80-90%, and earlier seasons are unusable.

### Reconstruction notes

Two things in the raw data need handling, both verified before use:

- **Stale score rows.** A few rows per game (timeouts, the odd kickoff) report a score
  from earlier in the game. Football scores never decrease, so a running max per team
  repairs them.
- **Two schema eras for conversions.** Through 2013 the extra point is its own play row;
  from 2014 it is folded into the touchdown's text. Worse, pre-2014 *every* failed
  conversion is typed `Extra Point Missed` even when it was a two-point run or pass, so
  the attempt type has to be read from the text, never the play type.

The reconstruction is validated three ways: rebuilt final scores match the official
box score, PAT success comes out at 96-98% and two-point at 42-47% in every season, and
the two-point attempt rate by score margin reproduces the conventional two-point chart
(62-69% when down 8, 62-73% when down 16, and so on). Conversions that cannot be
classified run at 0.4-1.3% per season, except 2014 (3.3%) and 2021 (2.5%).

Win/loss always comes from the `/games` endpoint, not the play data — play-by-play
misses some overtime walk-off scores.

## Running it

```bash
python3 warm_cache.py   # pull plays and games (~1.5 GB, cached on disk)
python3 datasets.py     # build the three analysis tables
python3 analyze.py      # write output/report.txt and output/results.json
```

| file | what it is |
| --- | --- |
| `fetch.py` | CFBD REST client and on-disk cache |
| `logic.py` | score-timeline reconstruction and conversion classification |
| `situations.py` | down-14 touchdown detection and downstream outcomes |
| `datasets.py` | builds `situations`, `conversions`, `comebacks` in one pass |
| `analyze.py` | the analysis and report |
