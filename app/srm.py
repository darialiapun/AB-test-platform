from typing import Any

from scipy.stats import chisquare

# Cochran's rule: the chi-square approximation needs at least 5 EXPECTED users
# in every group, i.e. total * weight. Observed counts must not decide this: a
# routing bug that leaves a group almost empty is exactly what SRM has to catch
# (REQ-13). This is NOT a claim that 5 users is "enough to reliably detect a
# mismatch"; a power analysis is deliberately out of scope, see REQ-12.
MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST = 5

TOO_FEW_USERS_WARNING = (
    "Too few users so far for the SRM chi-square test to be valid: it needs at least "
    f"{MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST} expected users (total users x weight) in every variant."
)

# SRM checks conventionally use a stricter alpha than ordinary significance
# testing (0.01, not 0.05): a false "detected" here means distrusting an
# otherwise-valid experiment, which is costlier than an ordinary false
# positive.
SRM_ALPHA = 0.01


def detect_srm(variant_results: list[dict[str, Any]], weights: list[int]) -> dict[str, Any] | None:
    """Sample Ratio Mismatch check: compares observed per-variant user counts
    against the experiment's configured weights via a chi-square
    goodness-of-fit test.

    variant_results and weights must be in the same variant order (as
    returned by storage.get_results / experiment["variants"]).

    Returns None when the test would not be valid: some variant is expected to
    have fewer than MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST users (REQ-13).
    """
    total_users = sum(v["users"] for v in variant_results)
    cells = [(v["users"], total_users * w / 100) for v, w in zip(variant_results, weights, strict=True)]

    # Zero-weight variants exist only in experiments created before REQ-21 forbade them.
    if any(expected == 0 and observed > 0 for observed, expected in cells):
        return {"detected": True, "p_value": 0.0}
    active = [(observed, expected) for observed, expected in cells if expected > 0]
    if len(active) < 2 or any(expected < MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST for _, expected in active):
        return None

    _, p_value = chisquare(f_obs=[o for o, _ in active], f_exp=[e for _, e in active])
    return {"detected": bool(p_value < SRM_ALPHA), "p_value": float(p_value)}
