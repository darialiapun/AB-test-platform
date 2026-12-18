import math
import os
import tempfile
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from scipy.stats import fisher_exact as scipy_fisher_exact
from scipy.stats import norm
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest

from app import sample_size, significance, stat_tests
from app.bucketing import assign_variant
from app.main import create_app


def make_client() -> tuple[TestClient, str]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    app = create_app(db_path)
    return TestClient(app), db_path


def create_experiment(client: TestClient, variants: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    response = client.post("/experiments", json={"name": "exp", "variants": variants})
    assert response.status_code == 201
    body = response.json()
    return body["id"], body["variants"]


_user_counter = 0


def _next_user_id_for_variant(variants: list[dict[str, Any]], experiment_id: str, variant: str) -> str:
    global _user_counter
    while True:
        _user_counter += 1
        candidate = f"user_{_user_counter}"
        if assign_variant(variants, candidate, experiment_id) == variant:
            return candidate


def populate(
    client: TestClient,
    experiment_id: str,
    variants: list[dict[str, Any]],
    variant: str,
    users: int,
    conversions: int,
) -> None:
    for i in range(users):
        user_id = _next_user_id_for_variant(variants, experiment_id, variant)
        resp = client.get(f"/experiments/{experiment_id}/variant", params={"user_id": user_id})
        assert resp.json()["variant"] == variant
        if i < conversions:
            ev = client.post(
                "/events",
                json={"experiment_id": experiment_id, "user_id": user_id, "event_type": "conversion"},
            )
            assert ev.status_code == 201


def test_ztest_matches_statsmodels_reference() -> None:
    x1, n1, x2, n2 = 120, 1000, 160, 1000
    p_value = stat_tests.two_proportion_ztest(x1, n1, x2, n2)
    _, ref_p_value = proportions_ztest([x1, x2], [n1, n2])
    assert abs(p_value - ref_p_value) < 0.001


def test_fisher_matches_scipy_reference() -> None:
    x1, n1, x2, n2 = 3, 5, 2, 5
    p_value = stat_tests.fisher_exact_pvalue(x1, n1, x2, n2)
    _, ref_p_value = scipy_fisher_exact([[x1, n1 - x1], [x2, n2 - x2]], alternative="two-sided")
    assert abs(p_value - ref_p_value) < 0.001


def test_switches_to_fisher_for_small_samples() -> None:
    assert stat_tests.should_use_fisher(3, 5, 2, 5) is True
    assert stat_tests.should_use_fisher(120, 1000, 160, 1000) is False


def test_confidence_interval_is_wald_even_when_fisher_is_selected() -> None:
    # REQ-3: the CI formula must stay Wald regardless of which test picked
    # the p-value. Chosen so the sample-size gate passes while the pooled
    # failure rate (2%) leaves only 4 expected failures per group, so Fisher
    # is selected. If the CI method is ever made method-dependent (see ADR
    # 0001), this test must change along with it.
    control = {"name": "control", "users": 200, "conversions": 192, "conversion_rate": 0.96}
    treatment = {"name": "treatment", "users": 200, "conversions": 200, "conversion_rate": 1.0}

    created_at = (datetime.now(UTC) - timedelta(days=365)).isoformat()
    result = significance.compute_significance([control, treatment], created_at)
    comparison = result["comparisons"][0]

    assert comparison["status"] == "ok"
    assert comparison["method"] == "fisher_exact"

    expected_lower, expected_upper = stat_tests.wald_confidence_interval(192, 200, 200, 200)
    assert comparison["confidence_interval"]["lower"] == pytest.approx(expected_lower)
    assert comparison["confidence_interval"]["upper"] == pytest.approx(expected_upper)


def test_fisher_is_chosen_by_expected_counts_not_observed_ones() -> None:
    # REQ-25. 5 conversions of 21 look like "enough", but under H0 only 2.2 are expected:
    # the z-test calls this significant (p = 0.039), the exact test does not (p = 0.056).
    control = {"name": "control", "users": 1000, "conversions": 100, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 21, "conversions": 5, "conversion_rate": 5 / 21}
    created_at = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    comparison = significance.compute_significance([control, treatment], created_at)["comparisons"][0]
    _, reference = scipy_fisher_exact([[100, 900], [5, 16]])
    assert comparison["method"] == "fisher_exact"
    assert comparison["p_value"] == pytest.approx(reference)
    assert comparison["significant"] is False


def test_ztest_keeps_tiny_p_values_instead_of_rounding_them_to_zero() -> None:
    # REQ-9: 1 - cdf(z) is exactly 0.0 beyond z = 8.3, which also ties BH ranks.
    x1, n1, x2, n2 = 1000, 10000, 1500, 10000
    _, reference = proportions_ztest([x1, x2], [n1, n2])
    p_value = stat_tests.two_proportion_ztest(x1, n1, x2, n2)
    assert p_value > 0
    assert p_value == pytest.approx(reference, rel=1e-6)


def test_underpowered_result_warns_against_stopping_at_the_first_significant_look() -> None:
    # REQ-16: peeking inflates false positives (ADR 0003) - the owner has to be told.
    created_at = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    for conversions in (11, 40):
        treatment = {
            "name": "treatment",
            "users": 100,
            "conversions": conversions,
            "conversion_rate": conversions / 100,
        }
        comparison = significance.compute_significance([control, treatment], created_at)["comparisons"][0]
        assert comparison["status"] == "underpowered"
        assert any("stopping as soon as" in w for w in comparison["warnings"]), conversions


def test_overestimation_warning_does_not_call_a_drop_an_uplift() -> None:
    created_at = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    control = {"name": "control", "users": 100, "conversions": 40, "conversion_rate": 0.40}
    treatment = {"name": "treatment", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    comparison = significance.compute_significance([control, treatment], created_at)["comparisons"][0]
    warning = next(w for w in comparison["warnings"] if "overestimated" in w)
    assert "uplift" not in warning


def test_benjamini_hochberg_matches_statsmodels_reference() -> None:
    p_values = [0.001, 0.02, 0.03, 0.4, 0.5, 0.75]
    adjusted = stat_tests.benjamini_hochberg(p_values)
    _, ref_adjusted, _, _ = multipletests(p_values, method="fdr_bh")
    for a, ref in zip(adjusted, ref_adjusted, strict=True):
        assert abs(a - ref) < 0.001


def test_underpowered_comparison_still_reports_p_value_and_required_size() -> None:
    # REQ-16: below the required sample size the test is still run (the
    # p-value is valid at any n), but the comparison is marked
    # "underpowered" and keeps telling how much more data is needed.
    client, db_path = make_client()
    try:
        experiment_id, variants = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate(client, experiment_id, variants, "control", 10, 1)
        populate(client, experiment_id, variants, "treatment", 10, 2)

        response = client.get(f"/experiments/{experiment_id}/results")
        assert response.status_code == 200
        comparison = response.json()["significance"]["comparisons"][0]
        assert comparison["status"] == "underpowered"
        assert comparison["method"] == "fisher_exact"
        assert isinstance(comparison["p_value"], float)
        assert isinstance(comparison["significant"], bool)
        assert comparison["required_users_per_group"] is not None
        assert comparison["additional_users_needed"] > 0
    finally:
        os.remove(db_path)


def test_underpowered_significant_result_warns_effect_may_be_overestimated() -> None:
    # REQ-16: a significant result on an underpowered sample is a valid
    # rejection at alpha, but the observed effect size is biased upwards
    # (winner's curse) - the owner must be told so in plain words.
    created_at = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 100, "conversions": 40, "conversion_rate": 0.40}
    comparison = significance.compute_significance([control, treatment], created_at)["comparisons"][0]

    assert comparison["status"] == "underpowered"
    assert comparison["significant"] is True
    assert any("overestimated" in w for w in comparison["warnings"])


def test_not_significant_underpowered_result_has_no_overestimation_warning() -> None:
    created_at = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 100, "conversions": 11, "conversion_rate": 0.11}
    comparison = significance.compute_significance([control, treatment], created_at)["comparisons"][0]

    assert comparison["status"] == "underpowered"
    assert comparison["significant"] is False
    assert not any("overestimated" in w for w in comparison["warnings"])


def test_control_with_zero_users_warns_with_reason_not_silently() -> None:
    # REQ-6: when the control has no observed users at all (not just 0
    # conversions), required_users_per_group can't be estimated - but the
    # comparison must still explain why, not return an empty warnings list.
    # Before this was fixed, this exact branch returned insufficient_data
    # with warnings == [].
    client, db_path = make_client()
    try:
        experiment_id, variants = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate(client, experiment_id, variants, "treatment", 10, 2)
        # control intentionally gets no users assigned at all.

        response = client.get(f"/experiments/{experiment_id}/results")
        assert response.status_code == 200
        comparison = response.json()["significance"]["comparisons"][0]

        assert comparison["status"] == "insufficient_data"
        assert comparison["required_users_per_group"] is None
        assert comparison["additional_users_needed"] is None
        assert comparison["warnings"] != []
        assert any("no observed users yet" in w for w in comparison["warnings"])
    finally:
        os.remove(db_path)


def test_api_computes_significance_with_enough_data() -> None:
    client, db_path = make_client()
    try:
        experiment_id, variants = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate(client, experiment_id, variants, "control", 1000, 800)
        populate(client, experiment_id, variants, "treatment", 1000, 850)

        response = client.get(f"/experiments/{experiment_id}/results")
        assert response.status_code == 200
        body = response.json()
        comparison = body["significance"]["comparisons"][0]
        assert comparison["status"] == "ok"
        assert comparison["method"] in ("z-test", "fisher_exact")
        assert isinstance(comparison["p_value"], float)
        assert isinstance(comparison["significant"], bool)
        assert "lower" in comparison["confidence_interval"]
        assert "upper" in comparison["confidence_interval"]
    finally:
        os.remove(db_path)


def test_api_returns_statistics_without_rounding() -> None:
    # REQ-9: p_value, adjusted_p_value, confidence_interval and conversion_rate
    # reach the client exactly as computed - the API layer rounds nothing.
    client, db_path = make_client()
    try:
        experiment_id, variants = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate(client, experiment_id, variants, "control", 300, 100)
        populate(client, experiment_id, variants, "treatment", 300, 133)
        body = client.get(f"/experiments/{experiment_id}/results").json()
        comparison = body["significance"]["comparisons"][0]

        # The functions are checked against scipy/statsmodels elsewhere; here: exact equality.
        p_value = stat_tests.two_proportion_ztest(100, 300, 133, 300)
        lower, upper = stat_tests.wald_confidence_interval(100, 300, 133, 300)
        assert comparison["method"] == "z-test"
        assert comparison["p_value"] == p_value
        assert comparison["adjusted_p_value"] == p_value  # a single comparison: BH leaves it as is
        assert comparison["confidence_interval"] == {"lower": lower, "upper": upper}
        assert body["variants"][0]["conversion_rate"] == 100 / 300
    finally:
        os.remove(db_path)


def test_zero_conversion_variant_does_not_crash_and_warns() -> None:
    client, db_path = make_client()
    try:
        experiment_id, variants = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate(client, experiment_id, variants, "control", 1000, 100)
        populate(client, experiment_id, variants, "treatment", 1000, 0)

        response = client.get(f"/experiments/{experiment_id}/results")
        assert response.status_code == 200
        body = response.json()

        treatment_result = next(v for v in body["variants"] if v["name"] == "treatment")
        assert treatment_result["conversion_rate"] == 0.0

        warnings = body["significance"]["zero_conversion_warnings"]
        assert any(w["variant"] == "treatment" for w in warnings)

        # REQ-5: the message must name both possible causes and must not
        # assert that it IS a technical problem (the system can't know that).
        message = next(w["message"] for w in warnings if w["variant"] == "treatment")
        assert "real result" in message
        assert "tracking/integration problem" in message
        assert "possible tracking problem" not in message
    finally:
        os.remove(db_path)


def test_single_variant_experiment_rejected_at_creation() -> None:
    client, db_path = make_client()
    try:
        response = client.post(
            "/experiments", json={"name": "exp", "variants": [{"name": "control", "weight": 100}]}
        )
        assert response.status_code == 400
        assert "detail" in response.json()
    finally:
        os.remove(db_path)


def test_variant_order_is_creation_order_not_alphabetical_or_by_volume() -> None:
    client, db_path = make_client()
    try:
        # "zeta" is created first (so it's control) and gets fewer users than
        # "alpha", which sorts first alphabetically. If order were alphabetical
        # or driven by volume, "alpha" would end up as control instead.
        experiment_id, variants = create_experiment(
            client, [{"name": "zeta", "weight": 50}, {"name": "alpha", "weight": 50}]
        )
        populate(client, experiment_id, variants, "zeta", 10, 1)
        populate(client, experiment_id, variants, "alpha", 20, 2)

        response = client.get(f"/experiments/{experiment_id}/results")
        assert response.status_code == 200
        body = response.json()

        assert [v["name"] for v in body["variants"]] == ["zeta", "alpha"]

        comparison = body["significance"]["comparisons"][0]
        assert comparison["control"] == "zeta"
        assert comparison["variant"] == "alpha"
    finally:
        os.remove(db_path)


def test_multiple_treatments_get_bh_correction() -> None:
    client, db_path = make_client()
    try:
        experiment_id, variants = create_experiment(
            client,
            [
                {"name": "control", "weight": 34},
                {"name": "treatment_a", "weight": 33},
                {"name": "treatment_b", "weight": 33},
            ],
        )
        populate(client, experiment_id, variants, "control", 1000, 800)
        populate(client, experiment_id, variants, "treatment_a", 1000, 850)
        populate(client, experiment_id, variants, "treatment_b", 1000, 810)

        response = client.get(f"/experiments/{experiment_id}/results")
        assert response.status_code == 200
        comparisons = response.json()["significance"]["comparisons"]
        assert len(comparisons) == 2
        ok_comparisons = [c for c in comparisons if c["status"] == "ok"]
        assert len(ok_comparisons) == 2
        p_values = [c["p_value"] for c in ok_comparisons]
        adjusted_expected = stat_tests.benjamini_hochberg(p_values)
        for c, expected in zip(ok_comparisons, adjusted_expected, strict=True):
            assert abs(c["adjusted_p_value"] - expected) < 1e-9
            assert c["significant"] == (expected < 0.05)
    finally:
        os.remove(db_path)


def test_bh_family_includes_underpowered_and_excludes_insufficient_data() -> None:
    # REQ-10: every comparison that actually produced a p-value ("ok" or
    # "underpowered") is part of the BH family; "insufficient_data" (no test
    # was run, a group has 0 users) is not.
    client, db_path = make_client()
    try:
        experiment_id, variants = create_experiment(
            client,
            [
                {"name": "control", "weight": 25},
                {"name": "treatment_a", "weight": 25},
                {"name": "treatment_b", "weight": 25},
                {"name": "treatment_c", "weight": 25},
            ],
        )
        populate(client, experiment_id, variants, "control", 1000, 800)
        populate(client, experiment_id, variants, "treatment_a", 1000, 850)
        populate(client, experiment_id, variants, "treatment_b", 20, 15)
        # treatment_c intentionally gets no users.

        response = client.get(f"/experiments/{experiment_id}/results")
        assert response.status_code == 200
        comparisons = {c["variant"]: c for c in response.json()["significance"]["comparisons"]}

        assert comparisons["treatment_a"]["status"] == "ok"
        assert comparisons["treatment_b"]["status"] == "underpowered"
        assert comparisons["treatment_c"]["status"] == "insufficient_data"
        assert comparisons["treatment_c"]["adjusted_p_value"] is None

        p_values = [comparisons["treatment_a"]["p_value"], comparisons["treatment_b"]["p_value"]]
        _, expected, _, _ = multipletests(p_values, method="fdr_bh")
        assert comparisons["treatment_a"]["adjusted_p_value"] == pytest.approx(expected[0])
        assert comparisons["treatment_b"]["adjusted_p_value"] == pytest.approx(expected[1])
    finally:
        os.remove(db_path)


def test_required_sample_size_is_deterministic() -> None:
    a = sample_size.required_sample_size_per_group(0.1)
    b = sample_size.required_sample_size_per_group(0.1)
    assert a == b
    assert a is not None and a > 0


def test_required_sample_size_none_when_baseline_zero() -> None:
    assert sample_size.required_sample_size_per_group(0.0) is None


def test_required_sample_size_uses_20_percent_relative_mde_and_80_percent_power() -> None:
    # REQ-2: pins the exact constants (not just "it's deterministic"). This
    # reconstructs the formula independently from scipy primitives, so it
    # fails if RELATIVE_MDE or POWER drift away from 20%/0.80 (see ADR 0003).
    baseline = 0.2
    required_n = sample_size.required_sample_size_per_group(baseline)

    z_alpha = norm.ppf(1 - 0.05 / 2)
    z_beta = norm.ppf(0.80)
    target = baseline * 1.20
    effect = target - baseline
    variance = baseline * (1 - baseline) + target * (1 - target)
    expected = math.ceil(((z_alpha + z_beta) ** 2 * variance) / (effect**2))

    assert required_n == expected


def test_estimated_days_uses_observed_enrollment_rate() -> None:
    created_at = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    control = {"name": "control", "users": 20, "conversions": 2, "conversion_rate": 0.1}
    treatment = {"name": "treatment", "users": 20, "conversions": 3, "conversion_rate": 0.15}
    result = significance.compute_significance([control, treatment], created_at)
    comparison = result["comparisons"][0]
    assert comparison["status"] == "underpowered"
    assert comparison["estimated_days_needed"] is None or comparison["estimated_days_needed"] > 0


def test_estimated_days_is_none_when_experiment_too_young_to_measure_rate() -> None:
    created_at = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    control = {"name": "control", "users": 2000, "conversions": 200, "conversion_rate": 0.1}
    treatment = {"name": "treatment", "users": 2000, "conversions": 220, "conversion_rate": 0.11}
    result = significance.compute_significance([control, treatment], created_at)
    comparison = result["comparisons"][0]
    assert comparison["status"] == "underpowered"
    assert comparison["estimated_days_needed"] is None
    assert any("enrollment rate" in w for w in comparison["warnings"])


def test_estimated_days_scales_with_actual_elapsed_time_not_pinned_to_one_day() -> None:
    control = {"name": "control", "users": 2000, "conversions": 200, "conversion_rate": 0.1}
    treatment = {"name": "treatment", "users": 2000, "conversions": 220, "conversion_rate": 0.11}

    created_at_6h = (datetime.now(UTC) - timedelta(hours=6)).isoformat()
    created_at_12h = (datetime.now(UTC) - timedelta(hours=12)).isoformat()

    days_at_6h = significance.compute_significance([control, treatment], created_at_6h)["comparisons"][0][
        "estimated_days_needed"
    ]
    days_at_12h = significance.compute_significance([control, treatment], created_at_12h)["comparisons"][0][
        "estimated_days_needed"
    ]

    # Same user count observed over twice the elapsed time implies half the
    # enrollment rate, so the 12h estimate should be ~2x the 6h one, not equal.
    assert days_at_6h < days_at_12h
    assert days_at_12h == pytest.approx(2 * days_at_6h, rel=0.01)


def test_estimated_days_uses_each_variants_own_rate_not_averaged() -> None:
    # REQ-4: control has 10x the users of treatment. A regression to an
    # averaged/combined rate (total_users / elapsed_days applied to both
    # groups) would silently pass every OTHER estimated_days test, because
    # they all use symmetric populations where averaged == per-variant.
    now = datetime.now(UTC)
    created_at = (now - timedelta(days=2)).isoformat()
    control: dict[str, Any] = {"name": "control", "users": 1000, "conversions": 100, "conversion_rate": 0.1}
    treatment: dict[str, Any] = {"name": "treatment", "users": 100, "conversions": 10, "conversion_rate": 0.1}

    result = significance.compute_significance([control, treatment], created_at, now=now)
    comparison = result["comparisons"][0]
    assert comparison["status"] == "underpowered"

    required_n = comparison["required_users_per_group"]
    assert required_n is not None
    assert required_n > control["users"] and required_n > treatment["users"]

    control_rate = control["users"] / 2  # users / elapsed_days (exactly 2 days, pinned via `now`)
    treatment_rate = treatment["users"] / 2
    expected = max(
        (required_n - control["users"]) / control_rate,
        (required_n - treatment["users"]) / treatment_rate,
    )
    # What a combined/averaged rate would have produced instead - used only
    # to prove the actual result is NOT this (wrong) number.
    combined_rate = (control["users"] + treatment["users"]) / 2
    wrong_if_averaged = max(required_n - control["users"], required_n - treatment["users"]) / combined_rate

    assert comparison["estimated_days_needed"] == pytest.approx(expected, rel=1e-9)
    assert comparison["estimated_days_needed"] > wrong_if_averaged * 3


def _compare(control: dict[str, Any], treatment: dict[str, Any], days_ago: float = 7) -> dict[str, Any]:
    created_at = (datetime.now(UTC) - timedelta(days=days_ago)).isoformat()
    comparison: dict[str, Any] = significance.compute_significance([control, treatment], created_at)[
        "comparisons"
    ][0]
    return comparison


def test_min_detectable_effect_is_inverse_of_required_sample_size() -> None:
    # REQ-17: min_detectable_effect is the smallest relative uplift that the
    # current (smaller) group size can detect with power 0.80 / alpha 0.05,
    # i.e. the same formula as required_sample_size_per_group solved for MDE.
    control = {"name": "control", "users": 500, "conversions": 50, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 600, "conversions": 55, "conversion_rate": 55 / 600}
    mde = _compare(control, treatment)["min_detectable_effect"]

    assert mde is not None
    enough = sample_size.required_sample_size_per_group(0.10, relative_mde=mde)
    too_small = sample_size.required_sample_size_per_group(0.10, relative_mde=mde * 0.99)
    assert enough is not None and enough <= 500
    assert too_small is not None and too_small > 500


def test_min_detectable_effect_reaches_platform_mde_at_required_size() -> None:
    required_n = sample_size.required_sample_size_per_group(0.10)
    assert required_n is not None
    control = {
        "name": "control",
        "users": required_n,
        "conversions": round(required_n * 0.10),
        "conversion_rate": 0.10,
    }
    treatment = dict(control, name="treatment")
    comparison = _compare(control, treatment)

    assert comparison["status"] == "ok"
    assert comparison["min_detectable_effect"] <= sample_size.RELATIVE_MDE + 1e-6


def test_min_detectable_effect_null_is_explained_when_a_group_has_no_users() -> None:
    # REQ-17 + "null is always explained": treatment has no users yet.
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 0, "conversions": 0, "conversion_rate": 0.0}
    comparison = _compare(control, treatment)

    assert comparison["status"] == "insufficient_data"
    assert comparison["min_detectable_effect"] is None
    assert any("'treatment' has no observed users yet" in w for w in comparison["warnings"])


def test_summary_for_significant_underpowered_result_names_direction_and_caveat() -> None:
    # REQ-18: one plain-language sentence for a non-statistician.
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 100, "conversions": 40, "conversion_rate": 0.40}
    summary = _compare(control, treatment)["summary"]

    assert "'treatment' converts better than 'control'" in summary
    assert "+300%" in summary
    assert "statistically significant" in summary
    assert "probably smaller" in summary


def test_summary_for_not_significant_result_names_detectable_effect_and_days() -> None:
    control = {"name": "control", "users": 300, "conversions": 30, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 300, "conversions": 33, "conversion_rate": 0.11}
    comparison = _compare(control, treatment, days_ago=3)
    summary = comparison["summary"]

    assert comparison["significant"] is False
    assert "No statistically significant difference" in summary
    assert f"+{round(comparison['min_detectable_effect'] * 100)}%" in summary
    assert f"{math.ceil(comparison['estimated_days_needed'])} more days" in summary


def test_summary_for_insufficient_data_says_comparison_is_not_possible_yet() -> None:
    control = {"name": "control", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    treatment = {"name": "treatment", "users": 0, "conversions": 0, "conversion_rate": 0.0}
    assert (
        "Not enough data to compare 'treatment' with 'control' yet" in _compare(control, treatment)["summary"]
    )


def test_min_detectable_effect_null_is_explained_when_too_few_users_for_any_uplift() -> None:
    control = {"name": "control", "users": 2, "conversions": 1, "conversion_rate": 0.5}
    treatment = {"name": "treatment", "users": 2, "conversions": 1, "conversion_rate": 0.5}
    comparison = _compare(control, treatment)

    assert comparison["min_detectable_effect"] is None
    assert any("minimum detectable effect" in w for w in comparison["warnings"])


def test_control_with_users_but_zero_conversions_is_insufficient_data() -> None:
    # REQ-6: 0% baseline - the relative effect and MDE are undefined, so no
    # test is run even though both groups have users.
    control = {"name": "control", "users": 100, "conversions": 0, "conversion_rate": 0.0}
    treatment = {"name": "treatment", "users": 100, "conversions": 10, "conversion_rate": 0.10}
    comparison = _compare(control, treatment)

    assert comparison["status"] == "insufficient_data"
    assert comparison.get("required_users_per_group") is None
    assert comparison.get("p_value") is None
    assert any("the control variant has 0 observed conversions" in w for w in comparison["warnings"])
    assert not any("proceeding with the test anyway" in w for w in comparison["warnings"])
    assert "Not enough data to compare 'treatment' with 'control' yet" in comparison["summary"]


@pytest.mark.parametrize("treatment_users", [100, 0])
def test_control_with_full_conversion_is_insufficient_data_with_correct_reason(treatment_users: int) -> None:
    # REQ-6: 100% baseline - no uplift is possible, so the target effect is
    # undefined. The reason must name the saturated baseline, never "0
    # observed conversions" (the old else-branch did that whenever the
    # control had users).
    control = {"name": "control", "users": 100, "conversions": 100, "conversion_rate": 1.0}
    treatment = {
        "name": "treatment",
        "users": treatment_users,
        "conversions": treatment_users // 2,
        "conversion_rate": 0.5 if treatment_users else 0.0,
    }
    comparison = _compare(control, treatment)

    assert comparison["status"] == "insufficient_data"
    assert comparison.get("required_users_per_group") is None
    assert comparison.get("p_value") is None
    assert not any("0 observed conversions" in w for w in comparison["warnings"])
    assert any("100%" in w for w in comparison["warnings"])
