"""Small statistics helpers. Sample sizes here get thin, so every rate is
reported with a Wilson interval rather than a bare percentage."""

import math

Z95 = 1.959963985


def wilson(successes, trials, z=Z95):
    """Wilson score interval. Behaves sensibly at 0/n and n/n, unlike the normal
    approximation, which matters because several cells here have single digits."""
    if trials == 0:
        return (0.0, 0.0, 0.0)
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    spread = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return p, max(0.0, center - spread), min(1.0, center + spread)


def rate_text(successes, trials, width=0):
    if trials == 0:
        return f"{'--':>{width}}"
    p, lo, hi = wilson(successes, trials)
    return f"{p:6.1%} [{lo:5.1%}-{hi:5.1%}]"


def two_proportion_z(s1, n1, s2, n2):
    """Two-sided z-test for a difference in proportions. Returns (diff, z, p)."""
    if n1 == 0 or n2 == 0:
        return (0.0, 0.0, 1.0)
    p1, p2 = s1 / n1, s2 / n2
    pooled = (s1 + s2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return (p1 - p2, 0.0, 1.0)
    z = (p1 - p2) / se
    return (p1 - p2, z, 2 * (1 - _normal_cdf(abs(z))))


def _normal_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def mantel_haenszel(strata):
    """Mantel-Haenszel pooled odds ratio and test across 2x2 strata.

    Each stratum is (exposed_yes, exposed_no, unexposed_yes, unexposed_no). Use
    this instead of a single pooled comparison when the two groups might differ
    on something that also drives the outcome: it compares like with like inside
    each stratum, then pools.

    Returns the pooled odds ratio, the continuity-corrected chi-square, its
    p-value, and the number of strata that carried information.
    """
    numerator = denominator = 0.0
    observed = expected = variance = 0.0
    used = 0

    for exposed_yes, exposed_no, unexposed_yes, unexposed_no in strata:
        n_exposed = exposed_yes + exposed_no
        n_unexposed = unexposed_yes + unexposed_no
        yes = exposed_yes + unexposed_yes
        no = exposed_no + unexposed_no
        total = n_exposed + n_unexposed
        # A stratum with an empty row or column contributes nothing either way.
        if total < 2 or n_exposed == 0 or n_unexposed == 0 or yes == 0 or no == 0:
            continue
        used += 1
        numerator += exposed_yes * unexposed_no / total
        denominator += exposed_no * unexposed_yes / total
        observed += exposed_yes
        expected += n_exposed * yes / total
        variance += n_exposed * n_unexposed * yes * no / (total * total * (total - 1))

    if used == 0 or variance <= 0:
        return {"odds_ratio": None, "chi2": 0.0, "p": 1.0, "strata": used}

    odds_ratio = numerator / denominator if denominator > 0 else None
    chi2 = (abs(observed - expected) - 0.5) ** 2 / variance
    p = 2 * (1 - _normal_cdf(math.sqrt(chi2)))
    return {"odds_ratio": odds_ratio, "chi2": chi2, "p": p, "strata": used,
            "observed": observed, "expected": expected}


def mann_whitney(sample_a, sample_b):
    """Two-sided Mann-Whitney U, for comparing two distributions of a continuous
    quantity (here: how much time was left when each choice was made)."""
    from scipy import stats as _stats
    if not sample_a or not sample_b:
        return {"u": 0.0, "p": 1.0}
    result = _stats.mannwhitneyu(sample_a, sample_b, alternative="two-sided")
    return {"u": float(result.statistic), "p": float(result.pvalue)}
