"""Property-based checks (lesson 7): invariants that must hold for any input,
not only for the hand-picked examples in the other test files. Hypothesis
runs derandomized (see conftest.py), so the suite stays deterministic."""

import math
import tempfile
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from hypothesis import assume, given
from hypothesis import strategies as st
from scipy.stats import fisher_exact as scipy_fisher_exact
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest

from app import sample_size, significance, stat_tests
from app.bucketing import assign_variant, get_bucket
from app.main import create_app

ids = st.text(min_size=1, max_size=20)


@st.composite
def weights_summing_to_100(draw: st.DrawFn) -> list[int]:
    n = draw(st.integers(min_value=2, max_value=6))
    cuts = sorted(draw(st.lists(st.integers(0, 100), min_size=n - 1, max_size=n - 1)))
    bounds = [0, *cuts, 100]
    return [bounds[i + 1] - bounds[i] for i in range(n)]


# --- bucketing ---------------------------------------------------------------


@given(ids, ids)
def test_bucket_is_in_range_and_deterministic(user_id: str, experiment_id: str) -> None:
    bucket = get_bucket(user_id, experiment_id)
    assert 0 <= bucket < 100
    assert get_bucket(user_id, experiment_id) == bucket


@given(weights_summing_to_100(), ids, ids)
def test_assigned_variant_exists_and_never_has_zero_weight(
    weights: list[int], user_id: str, experiment_id: str
) -> None:
    variants: list[dict[str, Any]] = [{"name": f"v{i}", "weight": w} for i, w in enumerate(weights)]
    name = assign_variant(variants, user_id, experiment_id)
    chosen = next(v for v in variants if v["name"] == name)
    assert chosen["weight"] > 0


# --- statistics against reference libraries ----------------------------------


@st.composite
def two_groups(draw: st.DrawFn, max_users: int = 5000) -> tuple[int, int, int, int]:
    n1 = draw(st.integers(1, max_users))
    n2 = draw(st.integers(1, max_users))
    return draw(st.integers(0, n1)), n1, draw(st.integers(0, n2)), n2


@given(two_groups())
def test_ztest_matches_statsmodels_and_is_a_probability(groups: tuple[int, int, int, int]) -> None:
    x1, n1, x2, n2 = groups
    p_pool = (x1 + x2) / (n1 + n2)
    assume(0 < p_pool < 1)  # statsmodels divides by zero when there is no variance at all
    p_value = stat_tests.two_proportion_ztest(x1, n1, x2, n2)
    _, reference = proportions_ztest([x1, x2], [n1, n2])
    assert 0.0 <= p_value <= 1.0
    assert math.isclose(p_value, reference, abs_tol=1e-3)


@given(two_groups(max_users=200))
def test_fisher_matches_scipy(groups: tuple[int, int, int, int]) -> None:
    x1, n1, x2, n2 = groups
    _, reference = scipy_fisher_exact([[x1, n1 - x1], [x2, n2 - x2]], alternative="two-sided")
    assert math.isclose(stat_tests.fisher_exact_pvalue(x1, n1, x2, n2), reference, abs_tol=1e-3)


@given(two_groups())
def test_ztest_is_symmetric_in_groups(groups: tuple[int, int, int, int]) -> None:
    x1, n1, x2, n2 = groups
    assert math.isclose(
        stat_tests.two_proportion_ztest(x1, n1, x2, n2),
        stat_tests.two_proportion_ztest(x2, n2, x1, n1),
        abs_tol=1e-12,
    )


@given(two_groups())
def test_wald_interval_contains_the_observed_difference(groups: tuple[int, int, int, int]) -> None:
    x1, n1, x2, n2 = groups
    lower, upper = stat_tests.wald_confidence_interval(x1, n1, x2, n2)
    diff = x2 / n2 - x1 / n1
    assert lower <= diff + 1e-12 and diff - 1e-12 <= upper


@given(st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=1, max_size=20))
def test_benjamini_hochberg_matches_statsmodels_and_never_lowers_p(p_values: list[float]) -> None:
    adjusted = stat_tests.benjamini_hochberg(p_values)
    _, reference, _, _ = multipletests(p_values, method="fdr_bh")
    for raw, adj, ref in zip(p_values, adjusted, reference, strict=True):
        assert raw - 1e-12 <= adj <= 1.0
        assert math.isclose(adj, ref, abs_tol=1e-9)


# --- sample size and minimum detectable effect --------------------------------

baselines = st.floats(min_value=0.01, max_value=0.9)


@given(baselines, st.floats(min_value=0.05, max_value=1.0), st.floats(min_value=1.05, max_value=3.0))
def test_required_sample_size_shrinks_when_looking_for_a_bigger_effect(
    baseline: float, mde: float, factor: float
) -> None:
    small_effect = sample_size.required_sample_size_per_group(baseline, mde)
    big_effect = sample_size.required_sample_size_per_group(baseline, mde * factor)
    assert small_effect is not None and big_effect is not None
    assert big_effect <= small_effect


@given(baselines, st.integers(min_value=1, max_value=200_000))
def test_min_detectable_effect_is_the_inverse_of_required_sample_size(baseline: float, users: int) -> None:
    mde = sample_size.min_detectable_effect(baseline, users)
    if mde is None:
        # Not even an uplift to 100% conversion is detectable with this many users.
        required_at_max = sample_size.required_sample_size_per_group(baseline, 1 / baseline - 1)
        assert required_at_max is not None and required_at_max > users
        return
    required = sample_size.required_sample_size_per_group(baseline, mde)
    assert required is not None and required <= users
    slightly_smaller = sample_size.required_sample_size_per_group(baseline, mde * 0.99)
    assert slightly_smaller is not None and slightly_smaller > users


# --- whole /results computation: every null is explained ----------------------


@st.composite
def experiments(draw: st.DrawFn) -> list[dict[str, Any]]:
    n_variants = draw(st.integers(2, 4))
    variants = []
    for i in range(n_variants):
        users = draw(st.integers(0, 20_000))
        conversions = draw(st.integers(0, users))
        rate = conversions / users if users else 0.0
        variants.append(
            {"name": f"v{i}", "users": users, "conversions": conversions, "conversion_rate": rate}
        )
    return variants


@given(experiments(), st.floats(min_value=0.0, max_value=60.0))
def test_every_null_in_a_comparison_is_explained(variants: list[dict[str, Any]], age_days: float) -> None:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    created_at = (now - timedelta(days=age_days)).isoformat()
    result = significance.compute_significance(variants, created_at, now=now)

    for comparison in result["comparisons"]:
        assert comparison["status"] in ("ok", "underpowered", "insufficient_data")
        assert comparison["summary"]
        explained = bool(comparison["warnings"])
        if comparison["status"] == "insufficient_data":
            assert explained
            assert comparison.get("p_value") is None
        else:
            assert 0.0 <= comparison["p_value"] <= 1.0
            assert comparison["significant"] == (comparison["adjusted_p_value"] < sample_size.ALPHA)
        if comparison["min_detectable_effect"] is None:
            assert explained
        if comparison["status"] == "underpowered" and comparison["estimated_days_needed"] is None:
            assert explained


# --- API: whatever is sent, the service answers and stores only sound experiments ------------

loose_variant = st.fixed_dictionaries(
    {"name": st.sampled_from(["a", "b", " a", "", " "]) | st.text(max_size=3), "weight": st.integers(-1, 101)}
)
sound_weights = weights_summing_to_100()


@given(st.text(max_size=3), st.lists(loose_variant, max_size=4), st.none() | sound_weights)
def test_any_accepted_experiment_is_sound(
    name: str, variants: list[dict[str, Any]], weights: list[int] | None
) -> None:
    if weights is not None:  # random weights rarely add up to 100, so help some of the examples
        variants = [{"name": v["name"], "weight": w} for v, w in zip(variants, weights, strict=False)]
    with tempfile.TemporaryDirectory() as folder:
        client = TestClient(create_app(f"{folder}/test.db"), raise_server_exceptions=False)
        response = client.post("/experiments", json={"name": name, "variants": variants})
        assert response.status_code in (201, 400, 422)
        stored = client.get("/experiments").json()
    if response.status_code != 201:
        assert stored == []
        return
    saved = stored[0]["variants"]
    assert stored[0]["name"].strip() and all(v["name"].strip() for v in saved)
    assert len({v["name"] for v in saved}) == len(saved) >= 2
    assert all(v["weight"] > 0 for v in saved) and sum(v["weight"] for v in saved) == 100
