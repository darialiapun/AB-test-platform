"""Builds the `significance` block of GET /results out of the statistics modules."""

from datetime import UTC, datetime
from typing import Any

from app import explanations
from app.enrollment import additional_needed, estimated_days_needed, rate_per_day
from app.sample_size import ALPHA, min_detectable_effect, required_sample_size_per_group
from app.stat_tests import (
    benjamini_hochberg,
    fisher_exact_pvalue,
    should_use_fisher,
    two_proportion_ztest,
    wald_confidence_interval,
)

# Statuses of comparisons for which a test was actually run (have a p-value).
TESTED_STATUSES = ("ok", "underpowered")


def compute_significance(
    variant_results: list[dict[str, Any]],
    created_at: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """variant_results[0] is treated as control; the rest are treatments
    compared only against it. Control is positional: whichever variant was
    first in the experiment's variant list at creation time, by name."""
    control, *treatments = variant_results
    elapsed = (now or datetime.now(UTC)) - datetime.fromisoformat(created_at)
    elapsed_days = elapsed.total_seconds() / 86400

    comparisons = [_compare_to_control(control, treatment, elapsed_days) for treatment in treatments]
    _apply_bh_correction(comparisons)
    for comparison, treatment in zip(comparisons, treatments, strict=True):
        comparison["summary"] = explanations.summary(comparison, control, treatment)

    return {
        "alpha": ALPHA,
        "comparisons": comparisons,
        "zero_conversion_warnings": explanations.zero_conversion_warnings(variant_results),
    }


def _apply_bh_correction(comparisons: list[dict[str, Any]]) -> None:
    """BH family: every comparison that actually ran a test (see REQ-10)."""
    tested = [c for c in comparisons if c["status"] in TESTED_STATUSES]
    adjusted = benjamini_hochberg([c["p_value"] for c in tested])
    for comparison, adjusted_p in zip(tested, adjusted, strict=True):
        comparison["adjusted_p_value"] = adjusted_p
        comparison["significant"] = bool(adjusted_p < ALPHA)
        if comparison["status"] == "underpowered" and comparison["significant"]:
            comparison["warnings"].append(explanations.OVERESTIMATED_EFFECT_WARNING)


def _compare_to_control(
    control: dict[str, Any], treatment: dict[str, Any], elapsed_days: float
) -> dict[str, Any]:
    # REQ-6: None when the control's baseline is undefined (no users, 0
    # conversions) or saturated (100% conversion) - no test is run then.
    required_n = required_sample_size_per_group(control["conversion_rate"])
    names = {"variant": treatment["name"], "control": control["name"]}

    if required_n is None or treatment["users"] == 0:
        missing = _missing_data(required_n, control, treatment, elapsed_days)
        missing["warnings"] = (
            explanations.why_not_comparable(control, treatment, required_n) + missing["warnings"]
        )
        return {**names, "status": "insufficient_data", "min_detectable_effect": None, **missing}

    result = {**names, "status": "ok", **_run_test(control, treatment)}
    if min(control["users"], treatment["users"]) < required_n:
        missing = _missing_data(required_n, control, treatment, elapsed_days)
        warnings = result["warnings"] + missing["warnings"] + [explanations.PEEKING_WARNING]
        result.update(missing, status="underpowered", warnings=warnings)
    return result


def _run_test(control: dict[str, Any], treatment: dict[str, Any]) -> dict[str, Any]:
    counts = (control["conversions"], control["users"], treatment["conversions"], treatment["users"])
    use_fisher = should_use_fisher(*counts)
    lower, upper = wald_confidence_interval(*counts)
    mde = min_detectable_effect(control["conversion_rate"], min(control["users"], treatment["users"]))
    return {
        "min_detectable_effect": mde,
        "method": "fisher_exact" if use_fisher else "z-test",
        "p_value": fisher_exact_pvalue(*counts) if use_fisher else two_proportion_ztest(*counts),
        "confidence_interval": {"lower": lower, "upper": upper},
        "warnings": [explanations.MDE_UNKNOWN_WARNING] if mde is None else [],
    }


def _missing_data(
    required_n: int | None, control: dict[str, Any], treatment: dict[str, Any], elapsed_days: float
) -> dict[str, Any]:
    """How far the comparison is from the required size, and how long it will take."""
    days_needed, days_warning = estimated_days_needed(
        required_n,
        control["name"],
        control["users"],
        treatment["name"],
        treatment["users"],
        rate_per_day(control["users"], elapsed_days),
        rate_per_day(treatment["users"], elapsed_days),
    )
    return {
        "required_users_per_group": required_n,
        "additional_users_needed": additional_needed(required_n, control["users"], treatment["users"]),
        "estimated_days_needed": days_needed,
        "warnings": [days_warning] if days_warning else [],
    }
