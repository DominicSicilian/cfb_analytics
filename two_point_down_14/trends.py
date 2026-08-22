"""Check whether a rate is stable enough to pool across seasons.

Pooling seventeen seasons into one number is only honest if the underlying rate
is not drifting. This module answers that for any binomial rate in the project:
give it per-season (successes, trials) and it reports whether the seasons look
like draws from one process, whether there is a monotone trend, and what the rate
looks like era by era -- so a drifting parameter can be replaced with a recent one
rather than a seventeen-year average.

Three tests, because they catch different things:

  homogeneity   chi-square across seasons. Catches any season-to-season variation,
                trend or not.
  trend         Cochran-Armitage. Catches a monotone drift specifically, and has
                far more power against it than the chi-square does.
  era split     the practical question -- does the recent era differ enough from
                the older one to change a conclusion?
"""

import collections
import math

from scipy import stats

from stats_helpers import wilson

# The eras the project reports against. 2020 is absent throughout.
ERAS = [
    ("2008-2013", range(2008, 2014)),
    ("2014-2019", range(2014, 2020)),
    ("2021-2025", range(2021, 2026)),
]
RECENT_ERA = "2021-2025"


def season_series(rows, predicate, success, season_key="season"):
    """Collapse rows into [(season, successes, trials)], ascending by season.

    `predicate` selects the rows that count as an attempt; `success` says whether
    an attempt succeeded.
    """
    counts = collections.defaultdict(lambda: [0, 0])
    for row in rows:
        if not predicate(row):
            continue
        counts[row[season_key]][1] += 1
        if success(row):
            counts[row[season_key]][0] += 1
    return [(season, counts[season][0], counts[season][1]) for season in sorted(counts)]


def homogeneity(series):
    """Chi-square test that every season shares one underlying rate."""
    usable = [(s, made, att) for s, made, att in series if att > 0]
    if len(usable) < 2:
        return {"chi2": 0.0, "dof": 0, "p": 1.0}
    table = [[made, att - made] for _, made, att in usable]
    # Drop columns that are structurally zero, which chi2_contingency rejects.
    if all(row[1] == 0 for row in table) or all(row[0] == 0 for row in table):
        return {"chi2": 0.0, "dof": len(usable) - 1, "p": 1.0}
    chi2, p, dof, _ = stats.chi2_contingency(table, correction=False)
    return {"chi2": chi2, "dof": dof, "p": p}


def cochran_armitage(series):
    """Test for a monotone trend across seasons, scoring seasons 0, 1, 2, ...

    Returns the z statistic, its two-sided p-value, and a weighted least-squares
    slope in rate-points per season for interpretation.
    """
    usable = [(s, made, att) for s, made, att in series if att > 0]
    if len(usable) < 3:
        return {"z": 0.0, "p": 1.0, "slope_per_season": 0.0, "slope_per_decade": 0.0}

    scores = list(range(len(usable)))
    trials = [att for _, _, att in usable]
    successes = [made for _, made, _ in usable]
    total_trials, total_successes = sum(trials), sum(successes)
    if total_trials == 0 or total_successes in (0, total_trials):
        return {"z": 0.0, "p": 1.0, "slope_per_season": 0.0, "slope_per_decade": 0.0}

    p_bar = total_successes / total_trials
    statistic = sum(t * (x - n * p_bar) for t, x, n in zip(scores, successes, trials))
    weighted = sum(n * t for n, t in zip(trials, scores))
    variance = p_bar * (1 - p_bar) * (
        sum(n * t * t for n, t in zip(trials, scores)) - weighted * weighted / total_trials
    )
    z = statistic / math.sqrt(variance) if variance > 0 else 0.0
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))

    # Weighted least squares on the season proportions, for a readable slope.
    rates = [x / n for x, n in zip(successes, trials)]
    weight_total = sum(trials)
    mean_x = sum(n * t for n, t in zip(trials, scores)) / weight_total
    mean_y = sum(n * r for n, r in zip(trials, rates)) / weight_total
    numerator = sum(n * (t - mean_x) * (r - mean_y) for n, t, r in zip(trials, scores, rates))
    denominator = sum(n * (t - mean_x) ** 2 for n, t in zip(trials, scores))
    slope = numerator / denominator if denominator else 0.0

    return {"z": z, "p": p_value, "slope_per_season": slope, "slope_per_decade": slope * 10}


def by_era(series, eras=ERAS):
    """Collapse a season series into the project's eras."""
    out = []
    for label, years in eras:
        years = set(years)
        made = sum(m for s, m, a in series if s in years)
        att = sum(a for s, m, a in series if s in years)
        rate, lo, hi = wilson(made, att)
        out.append({"era": label, "made": made, "att": att, "rate": rate, "lo": lo, "hi": hi})
    return out


def recent_vs_rest(series, recent_years=range(2021, 2026)):
    """Two-proportion comparison of the recent era against everything before it."""
    recent_years = set(recent_years)
    r_made = sum(m for s, m, a in series if s in recent_years)
    r_att = sum(a for s, m, a in series if s in recent_years)
    o_made = sum(m for s, m, a in series if s not in recent_years)
    o_att = sum(a for s, m, a in series if s not in recent_years)
    if r_att == 0 or o_att == 0:
        return {"recent": (r_made, r_att), "earlier": (o_made, o_att), "diff": 0.0, "p": 1.0}
    result = stats.fisher_exact([[r_made, r_att - r_made], [o_made, o_att - o_made]])
    return {
        "recent": (r_made, r_att), "earlier": (o_made, o_att),
        "recent_rate": r_made / r_att, "earlier_rate": o_made / o_att,
        "diff": r_made / r_att - o_made / o_att, "p": result.pvalue,
    }


def assess(name, series, alpha=0.01):
    """Full stability assessment for one rate.

    `alpha` is deliberately strict: with tens of thousands of conversions, a
    trivial drift is statistically detectable without being large enough to change
    any conclusion, so the verdict weighs the size of the era gap as well.
    """
    hom = homogeneity(series)
    trend = cochran_armitage(series)
    eras = by_era(series)
    recent = recent_vs_rest(series)
    pooled_made = sum(m for _, m, _ in series)
    pooled_att = sum(a for _, _, a in series)
    pooled = wilson(pooled_made, pooled_att)

    drifting = trend["p"] < alpha
    material = abs(recent.get("diff", 0.0)) >= 0.02  # two rate points
    if drifting and material:
        verdict = "DRIFTING -- use era-specific rates"
    elif drifting:
        verdict = "trend detected but small; pooling is acceptable"
    elif hom["p"] < alpha:
        verdict = "varies between seasons without a trend; pooling is acceptable"
    else:
        verdict = "stable; pooling is fine"

    return {
        "name": name, "series": series,
        "pooled": {"made": pooled_made, "att": pooled_att, "rate": pooled[0],
                   "lo": pooled[1], "hi": pooled[2]},
        "homogeneity": hom, "trend": trend, "eras": eras, "recent_vs_rest": recent,
        "drifting": drifting, "material": material, "verdict": verdict,
    }
