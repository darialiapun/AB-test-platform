"""Tests added after mutation testing (lesson 7, `mutmut run`).

Each test here kills mutants that survived the rest of the suite: places
where the code could be changed without any test noticing. The comment on
each test names the surviving mutation it closes.
"""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from statsmodels.stats.proportion import confint_proportions_2indep

from app import significance, srm
from app.bucketing import assign_variant, get_bucket

# --- confidence interval ------------------------------------------------------


@pytest.mark.parametrize(
    ("x1", "n1", "x2", "n2"),
    [(120, 1000, 160, 1000), (5, 40, 18, 60), (300, 2000, 290, 1500), (1, 10, 9, 10)],
)
def test_wald_interval_matches_statsmodels(x1: int, n1: int, x2: int, n2: int) -> None:
    # Survived: `/ n1` -> `* n1`, `(1 - p)` -> `(1 + p)` / `(2 - p)`, alpha/2 -> alpha*2 or alpha/3.
    # The CI was only ever compared with itself; now with an independent reference.
    lower, upper = significance.wald_confidence_interval(x1, n1, x2, n2)
    ref_lower, ref_upper = confint_proportions_2indep(x2, n2, x1, n1, method="wald", compare="diff")
    assert lower == pytest.approx(ref_lower, abs=1e-9)
    assert upper == pytest.approx(ref_upper, abs=1e-9)


# --- choice between z-test and Fisher -------------------------------------------


def test_fisher_threshold_is_strictly_below_five_successes_and_failures() -> None:
    # Survived: `successes < 5` -> `<= 5` and `failures < 5` -> `<= 5` (the boundary itself).
    assert significance.should_use_fisher(5, 100, 50, 100) is False
    assert significance.should_use_fisher(4, 100, 50, 100) is True
    assert significance.should_use_fisher(95, 100, 50, 100) is False  # exactly 5 failures
    assert significance.should_use_fisher(96, 100, 50, 100) is True  # 4 failures


@pytest.mark.parametrize(("x1", "x2"), [(0, 0), (100, 50)])
def test_ztest_without_any_variance_returns_p_value_one(x1: int, x2: int) -> None:
    # Survived: `return 1.0` -> `return 2.0` when the pooled rate is 0% or 100%.
    n1, n2 = (100, 50) if x1 == 100 else (100, 100)
    assert significance.two_proportion_ztest(x1, n1, x2, n2) == 1.0


# --- bucketing --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("user_id", "experiment_id", "bucket"),
    [("u0", "exp_1", 52), ("alice", "exp_42", 16), ("user_123", "button_color", 30)],
)
def test_bucket_formula_is_pinned(user_id: str, experiment_id: str, bucket: int) -> None:
    # Survived: `digest[:8]` -> `digest[:9]`, base 16 -> 17. Any change to the formula
    # silently reassigns every user of every running experiment (spec.md section 5).
    digest = hashlib.sha256(f"{user_id}:{experiment_id}".encode()).hexdigest()
    assert int(digest[:8], 16) % 100 == bucket
    assert get_bucket(user_id, experiment_id) == bucket


def test_bucket_boundaries_follow_the_weights_exactly() -> None:
    # Survived: `bucket < cumulative` -> `<=` (moves one percent of traffic) and the
    # starting `cumulative = 0` -> `1`. Buckets 0..49 are control, 50..99 treatment.
    variants: list[dict[str, Any]] = [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
    for user_id, bucket, expected in [
        ("u252", 0, "control"),
        ("u93", 49, "control"),
        ("u68", 50, "treatment"),
    ]:
        assert get_bucket(user_id, "exp_1") == bucket
        assert assign_variant(variants, user_id, "exp_1") == expected


def test_same_user_can_land_in_different_variants_in_different_experiments() -> None:
    # Survived: `get_bucket(user_id, experiment_id)` -> `get_bucket(user_id, None)`.
    # Without the experiment in the hash, a user would get the same variant everywhere.
    variants: list[dict[str, Any]] = [{"name": "a", "weight": 50}, {"name": "b", "weight": 50}]
    users = [f"u{i}" for i in range(200)]
    first = [assign_variant(variants, u, "exp_1") for u in users]
    second = [assign_variant(variants, u, "exp_2") for u in users]
    assert first != second


# --- sample-size bookkeeping ------------------------------------------------------


def _compare(control: dict[str, Any], treatment: dict[str, Any], days_ago: float = 2.0) -> dict[str, Any]:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    created_at = (now - timedelta(days=days_ago)).isoformat()
    result = significance.compute_significance([control, treatment], created_at, now=now)
    comparison: dict[str, Any] = result["comparisons"][0]
    return comparison


def test_additional_users_needed_is_the_deficit_of_the_lagging_group() -> None:
    # Survived: dropping either group from `max(...)`, `-` -> `+`, floor 0 -> 1.
    control = {"name": "control", "users": 300, "conversions": 30, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 100, "conversions": 12, "conversion_rate": 0.12}
    comparison = _compare(control, treatment)
    required = comparison["required_users_per_group"]
    assert comparison["additional_users_needed"] == required - 100

    swapped = _compare(dict(control, users=100, conversions=10), dict(treatment, users=300, conversions=36))
    assert swapped["additional_users_needed"] == required - 100


def test_estimated_days_ignores_a_group_that_already_has_enough_users() -> None:
    # Survived: deficit floor 0 -> 1, `deficit == 0` -> `== 1`, `continue` -> `break`.
    required = significance.required_sample_size_per_group(0.10)
    assert required is not None
    control = {
        "name": "control",
        "users": required + 500,
        "conversions": (required + 500) // 10,
        "conversion_rate": 0.10,
    }
    # The treatment is 10 users short, so its estimate is tiny; a wrong deficit for the
    # already-complete control (e.g. `required + users`) would dominate the max().
    treatment_users = required - 10
    treatment = {
        "name": "treatment",
        "users": treatment_users,
        "conversions": treatment_users // 10,
        "conversion_rate": 0.10,
    }
    comparison = _compare(control, treatment, days_ago=2.0)
    treatment_rate = treatment_users / 2.0
    assert comparison["estimated_days_needed"] == pytest.approx(10 / treatment_rate)


def test_estimated_days_works_for_traffic_slower_than_one_user_per_day() -> None:
    # Survived: `rate <= 0` -> `rate <= 1`. Small products can get under one user a day.
    control = {"name": "control", "users": 5, "conversions": 1, "conversion_rate": 0.2}
    treatment = {"name": "treatment", "users": 5, "conversions": 2, "conversion_rate": 0.4}
    comparison = _compare(control, treatment, days_ago=10.0)  # 0.5 users per day per group
    required = comparison["required_users_per_group"]
    assert comparison["estimated_days_needed"] == pytest.approx((required - 5) / 0.5)


def test_estimated_days_warning_names_every_unmeasurable_variant() -> None:
    # Survived: `" and ".join` -> other separators / None, name -> None, `rate <= 0` -> `<= 1`.
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 80, "conversions": 9, "conversion_rate": 0.1125}
    comparison = _compare(control, treatment, days_ago=0.01)  # younger than an hour
    assert comparison["estimated_days_needed"] is None
    assert any(
        "enrollment rate for 'control' and 'treatment' is not yet measurable" in w
        for w in comparison["warnings"]
    )


def test_zero_conversion_warning_needs_at_least_one_user() -> None:
    # Survived: `users > 0 and conversions == 0` -> `or` / `>= 0`.
    now = datetime(2026, 12, 1, tzinfo=UTC)
    variants = [
        {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10},
        {"name": "empty", "users": 0, "conversions": 0, "conversion_rate": 0.0},
        {"name": "single", "users": 1, "conversions": 0, "conversion_rate": 0.0},
    ]
    result = significance.compute_significance(variants, (now - timedelta(days=1)).isoformat(), now=now)
    flagged = [w["variant"] for w in result["zero_conversion_warnings"]]
    assert flagged == ["single"]


# --- SRM ------------------------------------------------------------------------------


def _variants(*users: int) -> list[dict[str, Any]]:
    return [
        {"name": f"v{i}", "users": u, "conversions": 0, "conversion_rate": 0.0} for i, u in enumerate(users)
    ]


def test_srm_uses_configured_uneven_weights() -> None:
    # Survived: expected counts -> None (chi-square then assumes equal shares).
    # An 80/20 experiment that really splits 80/20 must not be flagged; a 50/50 split must.
    healthy = srm.detect_srm(_variants(800, 200), [80, 20])
    broken = srm.detect_srm(_variants(500, 500), [80, 20])
    assert healthy is not None and healthy["detected"] is False
    assert broken is not None and broken["detected"] is True


def test_srm_runs_from_exactly_the_minimum_number_of_users() -> None:
    # Survived: `users < MIN_USERS_FOR_VALID_SRM_TEST` -> `<=`.
    minimum = srm.MIN_USERS_FOR_VALID_SRM_TEST
    assert srm.detect_srm(_variants(minimum, minimum), [50, 50]) is not None
    assert srm.detect_srm(_variants(minimum - 1, minimum), [50, 50]) is None


def test_assign_variant_falls_back_to_the_last_variant_if_weights_do_not_reach_100() -> None:
    # Survived: the defensive fallback `variants[-1]["name"]` -> other index / None.
    # The API rejects such weights, but the function must still return a real variant.
    variants: list[dict[str, Any]] = [{"name": "a", "weight": 10}, {"name": "b", "weight": 10}]
    assert get_bucket("u0", "exp_1") == 52  # beyond the 20 buckets the weights cover
    assert assign_variant(variants, "u0", "exp_1") == "b"


# --- summary and the insufficient_data payload -----------------------------------------


def test_summary_says_worse_for_a_significant_drop() -> None:
    # Survived: "worse" -> anything; `>` -> `>=`. Only the "better" direction was tested.
    control = {"name": "control", "users": 1000, "conversions": 200, "conversion_rate": 0.20}
    treatment = {"name": "treatment", "users": 1000, "conversions": 100, "conversion_rate": 0.10}
    comparison = _compare(control, treatment)
    assert comparison["significant"] is True
    assert "'treatment' converts worse than 'control' (-50%)" in comparison["summary"]


def test_summary_sentences_are_exact() -> None:
    # Survived: "XX...XX" around the significance and small-sample sentences, the caveat
    # starting with a lowercase "the", and `mde * 100` -> `mde * 101` (+67% vs +68% here).
    # The summary tests only looked for fragments; the owner reads the whole sentence.
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 100, "conversions": 40, "conversion_rate": 0.40}
    assert _compare(control, treatment)["summary"] == (
        "'treatment' converts better than 'control' (+300%), and the difference is statistically "
        "significant. The sample is still small, so the real effect is probably smaller than observed."
    )

    control = {"name": "control", "users": 400, "conversions": 40, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 400, "conversions": 43, "conversion_rate": 0.1075}
    assert _compare(control, treatment)["summary"] == (
        "No statistically significant difference between 'treatment' and 'control' yet. "
        "With the current data only an uplift of +67% or more would be noticed. "
        "Keep the test running about 18 more days to reach the required size."
    )


def test_insufficient_data_still_reports_how_many_users_are_needed() -> None:
    # Survived: renamed keys "required_users_per_group" / "additional_users_needed" /
    # "estimated_days_needed" in the insufficient_data payload - the schema would turn them
    # into null and the owner would lose the "how much more data" answer.
    control = {"name": "control", "users": 400, "conversions": 40, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 0, "conversions": 0, "conversion_rate": 0.0}
    comparison = _compare(control, treatment, days_ago=2.0)
    required = significance.required_sample_size_per_group(0.10)
    assert comparison["status"] == "insufficient_data"
    assert comparison["required_users_per_group"] == required
    assert comparison["additional_users_needed"] == required
    assert "estimated_days_needed" in comparison
