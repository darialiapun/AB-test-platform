"""How many users a comparison needs, and what the users collected so far can detect."""

import math

from scipy.stats import norm

ALPHA = 0.05
POWER = 0.80
RELATIVE_MDE = 0.20

_Z_ALPHA = norm.ppf(1 - ALPHA / 2)
_Z_BETA = norm.ppf(POWER)


def required_sample_size_per_group(baseline_rate: float, relative_mde: float = RELATIVE_MDE) -> int | None:
    """Required users per group (power=0.8, alpha=0.05, two-sided) to detect a
    relative_mde relative uplift over baseline_rate. None if not estimable
    (baseline_rate is 0, so the target effect size is undefined)."""
    if baseline_rate <= 0:
        return None
    target_rate = min(baseline_rate * (1 + relative_mde), 1.0)
    effect = target_rate - baseline_rate
    if effect <= 0:
        return None
    variance = baseline_rate * (1 - baseline_rate) + target_rate * (1 - target_rate)
    n = ((_Z_ALPHA + _Z_BETA) ** 2 * variance) / (effect**2)
    return int(math.ceil(n))


def min_detectable_effect(baseline_rate: float, users_per_group: int) -> float | None:
    """Smallest relative uplift over baseline_rate that users_per_group users
    in each group can detect (same power/alpha as the sample-size gate): the
    inverse of required_sample_size_per_group. None if baseline_rate is 0, a
    group is empty, or even an uplift to 100% conversion is not detectable."""
    if baseline_rate <= 0 or baseline_rate >= 1 or users_per_group <= 0:
        return None
    max_mde = 1 / baseline_rate - 1  # uplift that takes the target rate to 100%
    required_at_max = required_sample_size_per_group(baseline_rate, max_mde)
    if required_at_max is None or required_at_max > users_per_group:
        return None
    low, high = 0.0, max_mde  # invariant: high is detectable, low is not
    for _ in range(60):
        mid = (low + high) / 2
        required = required_sample_size_per_group(baseline_rate, mid)
        if required is not None and required <= users_per_group:
            high = mid
        else:
            low = mid
    return high
