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
