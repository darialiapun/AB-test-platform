"""Hypothesis tests, the confidence interval and the multiple-comparison correction.

Every formula here is checked against scipy / statsmodels in tests/."""

import math

from scipy.stats import fisher_exact, norm

from app.sample_size import ALPHA

MIN_EXPECTED_COUNT = 5


def should_use_fisher(x1: int, n1: int, x2: int, n2: int) -> bool:
    """Cochran's rule (REQ-25): the z-test needs at least 5 expected conversions and 5
    expected non-conversions in each group. Expected under H0, i.e. at the pooled rate:
    observed counts look large exactly when a small group got lucky."""
    conversions = x1 + x2
    failures = n1 + n2 - conversions
    smallest_expected = min(n1, n2) * min(conversions, failures) / (n1 + n2)
    return smallest_expected < MIN_EXPECTED_COUNT


def two_proportion_ztest(x1: int, n1: int, x2: int, n2: int) -> float:
    """Two-sided pooled two-proportion z-test p-value."""
    p_pool = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    p1, p2 = x1 / n1, x2 / n2
    z = (p2 - p1) / se
    return float(2 * norm.sf(abs(z)))


def fisher_exact_pvalue(x1: int, n1: int, x2: int, n2: int) -> float:
    table = [[x1, n1 - x1], [x2, n2 - x2]]
    _, p_value = fisher_exact(table, alternative="two-sided")
    return float(p_value)


def wald_confidence_interval(x1: int, n1: int, x2: int, n2: int, alpha: float = ALPHA) -> tuple[float, float]:
    """95% Wald CI for the difference in conversion rate (variant - control), cut to [-1, 1]:
    two shares cannot differ by more than 100 percentage points."""
    p1, p2 = x1 / n1, x2 / n2
    diff = p2 - p1
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    z = float(norm.ppf(1 - alpha / 2))
    margin = z * se
    return max(diff - margin, -1.0), min(diff + margin, 1.0)


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    """Benjamini-Hochberg FDR-adjusted p-values, in the same order as input."""
    m = len(p_values)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted_sorted = [0.0] * m
    running_min = 1.0
    for rank in range(m, 0, -1):
        idx = order[rank - 1]
        q = float(p_values[idx]) * m / rank
        running_min = min(running_min, q)
        adjusted_sorted[rank - 1] = min(running_min, 1.0)
    result = [0.0] * m
    for rank in range(m):
        result[order[rank]] = adjusted_sorted[rank]
    return result
