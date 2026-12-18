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

from app import enrollment, explanations, sample_size, significance, srm, stat_tests
from app.bucketing import assign_variant, get_bucket

# --- confidence interval ------------------------------------------------------


@pytest.mark.parametrize(
    ("x1", "n1", "x2", "n2"),
    [(120, 1000, 160, 1000), (5, 40, 18, 60), (300, 2000, 290, 1500), (1, 10, 9, 10), (9, 10, 1, 10)],
)
def test_wald_interval_matches_statsmodels(x1: int, n1: int, x2: int, n2: int) -> None:
    # Survived: `/ n1` -> `* n1`, `(1 - p)` -> `(1 + p)` / `(2 - p)`, alpha/2 -> alpha*2 or alpha/3.
    # The CI was only ever compared with itself; now with an independent reference.
    lower, upper = stat_tests.wald_confidence_interval(x1, n1, x2, n2)
    ref_lower, ref_upper = confint_proportions_2indep(x2, n2, x1, n1, method="wald", compare="diff")
    # A difference of two shares cannot leave [-1, 1]: the reference itself says +106% for 1/10 vs 9/10.
    assert lower == pytest.approx(max(ref_lower, -1.0), abs=1e-9)
    assert upper == pytest.approx(min(ref_upper, 1.0), abs=1e-9)


# --- choice between z-test and Fisher -------------------------------------------


def test_fisher_threshold_is_strictly_below_five_expected_successes_and_failures() -> None:
    # Survived: `expected < 5` -> `<= 5` (the boundary itself), for successes and for failures.
    assert stat_tests.should_use_fisher(0, 100, 10, 100) is False  # exactly 5 expected in each
    assert stat_tests.should_use_fisher(0, 100, 9, 100) is True  # 4.5 expected successes
    assert stat_tests.should_use_fisher(100, 100, 90, 100) is False  # exactly 5 expected failures
    assert stat_tests.should_use_fisher(100, 100, 91, 100) is True


@pytest.mark.parametrize(("x1", "x2"), [(0, 0), (100, 50)])
def test_ztest_without_any_variance_returns_p_value_one(x1: int, x2: int) -> None:
    # Survived: `return 1.0` -> `return 2.0` when the pooled rate is 0% or 100%.
    n1, n2 = (100, 50) if x1 == 100 else (100, 100)
    assert stat_tests.two_proportion_ztest(x1, n1, x2, n2) == 1.0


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
    required = sample_size.required_sample_size_per_group(0.10)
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
    # Survived: `expected < MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST` -> `<=`.
    minimum = srm.MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST
    assert srm.detect_srm(_variants(minimum, minimum), [50, 50]) is not None
    assert srm.detect_srm(_variants(minimum - 1, minimum), [50, 50]) is None


def test_srm_is_not_run_when_one_variant_expects_less_than_one_user() -> None:
    # Survived: `expected > 0` -> `expected > 1`: the tiny variant was dropped and the rest was tested.
    assert srm.detect_srm(_variants(10, 10, 0), [48, 48, 4]) is None  # 0.8 users expected in the last one


def test_assign_variant_falls_back_to_the_last_variant_if_weights_do_not_reach_100() -> None:
    # Survived: the defensive fallback `variants[-1]["name"]` -> other index / None.
    # The API rejects such weights, but the function must still return a real variant.
    variants: list[dict[str, Any]] = [{"name": name, "weight": 10} for name in ("a", "x", "b")]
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
    required = sample_size.required_sample_size_per_group(0.10)
    assert comparison["status"] == "insufficient_data"
    assert comparison["required_users_per_group"] == required
    assert comparison["additional_users_needed"] == required
    assert "estimated_days_needed" in comparison


# --- what is still missing, and for how long ----------------------------------------


def test_mde_warning_appears_only_when_the_effect_is_unknown() -> None:
    # Survived: `[MDE_UNKNOWN_WARNING] if mde is None` -> always. A needless warning hides the real ones.
    control = {"name": "a", "users": 5000, "conversions": 500, "conversion_rate": 0.1}
    treatment = {"name": "b", "users": 5000, "conversions": 600, "conversion_rate": 0.12}
    created_at = (datetime.now(UTC) - timedelta(days=10)).isoformat()
    comparison = significance.compute_significance([control, treatment], created_at)["comparisons"][0]
    assert comparison["min_detectable_effect"] is not None
    assert explanations.MDE_UNKNOWN_WARNING not in comparison["warnings"]


def test_one_user_after_exactly_one_hour_is_enough_to_measure_the_rate() -> None:
    # Survived: `users > 0` -> `> 1`, `elapsed >= 1 hour` -> `>`.
    assert enrollment.rate_per_day(1, 1 / 24) == pytest.approx(24)


def test_nothing_more_is_needed_once_both_groups_are_full() -> None:
    # Survived: `max(..., 0)` -> `max(..., 1)` and -> no lower bound (a negative number of users).
    assert enrollment.additional_needed(100, 150, 120) == 0


def test_one_missing_user_still_takes_time() -> None:
    # Survived: `deficit == 0` -> `== 1`, in both places.
    days, reason = enrollment.estimated_days_needed(100, "a", 99, "b", 99, 10, 10)
    assert days == pytest.approx(0.1) and reason is None


def test_a_full_group_does_not_affect_the_estimate() -> None:
    # Survived: `max(required - users, 0)` -> `max(..., 1)`: a full group seemed to miss one user.
    days, reason = enrollment.estimated_days_needed(100, "a", 150, "b", 50, 0, 10)
    assert days == pytest.approx(5) and reason is None
    days, reason = enrollment.estimated_days_needed(100, "a", 50, "b", 150, 10, 0)
    assert days == pytest.approx(5) and reason is None


# --- why there is no comparison -------------------------------------------------------


@pytest.mark.parametrize(
    ("users", "conversions", "cause"),
    [
        (0, 0, "the control variant has no observed users yet, so the target effect size is undefined"),
        (50, 0, "the control variant has 0 observed conversions, so the target effect size is undefined"),
        (50, 50, "the control variant already converts 100% of its users, so no uplift is possible"),
    ],
)
def test_reason_for_an_unusable_control_is_exact(users: int, conversions: int, cause: str) -> None:
    # Survived: changes inside the sentences the owner reads.
    reasons = explanations.why_not_comparable(
        {"name": "a", "users": users, "conversions": conversions}, {"name": "b", "users": 50}, None
    )
    assert reasons == [f"Cannot estimate the required sample size yet: {cause}."]


def test_an_empty_treatment_is_not_blamed_on_the_control() -> None:
    # Survived: why_not_comparable(..., required_n) -> None: a healthy control was said to convert 100%.
    control = {"name": "a", "users": 50, "conversions": 5, "conversion_rate": 0.1}
    treatment = {"name": "b", "users": 0, "conversions": 0, "conversion_rate": 0.0}
    created_at = (datetime.now(UTC) - timedelta(days=10)).isoformat()
    comparison = significance.compute_significance([control, treatment], created_at)["comparisons"][0]
    assert not any("required sample size" in warning for warning in comparison["warnings"])
