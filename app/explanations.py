"""Plain-language texts for the experiment owner: why a value is missing, what to doubt, what it means."""

import math
from typing import Any

OVERESTIMATED_EFFECT_WARNING = (
    "The difference is statistically significant, but the sample is still smaller than "
    "the required size, so the observed effect size is likely overestimated: the real "
    "difference is probably smaller than what you see now."
)

PEEKING_WARNING = (
    "The required sample size is not reached yet. Checking the results repeatedly and stopping as soon as "
    "they look significant raises the share of false positives above 5%: decide when the size is reached."
)

MDE_UNKNOWN_WARNING = (
    "Cannot estimate the minimum detectable effect yet: too few users to reliably "
    "detect even an uplift to 100% conversion."
)


def zero_conversion_warnings(variant_results: list[dict[str, Any]]) -> list[dict[str, str]]:
    """REQ-5: names both possible causes, because the service cannot tell them apart."""
    return [
        {
            "variant": variant["name"],
            "message": (
                f"Variant '{variant['name']}' has 0% conversions out of "
                f"{variant['users']} users. This may be a real result or a "
                f"tracking/integration problem - it does not by itself indicate which."
            ),
        }
        for variant in variant_results
        if variant["users"] > 0 and variant["conversions"] == 0
    ]


def why_not_comparable(
    control: dict[str, Any], treatment: dict[str, Any], required_n: int | None
) -> list[str]:
    """REQ-6: the reasons no test was run, one sentence each."""
    reasons = []
    if required_n is None:
        if control["users"] == 0:
            cause = "the control variant has no observed users yet, so the target effect size is undefined"
        elif control["conversions"] == 0:
            cause = "the control variant has 0 observed conversions, so the target effect size is undefined"
        else:
            cause = "the control variant already converts 100% of its users, so no uplift is possible"
        reasons.append(f"Cannot estimate the required sample size yet: {cause}.")
    if treatment["users"] == 0:
        reasons.append(
            f"'{treatment['name']}' has no observed users yet, so it cannot be compared with the control."
        )
    return reasons


def summary(comparison: dict[str, Any], control: dict[str, Any], treatment: dict[str, Any]) -> str:
    """One plain-language sentence for an experiment owner who is not a
    statistician. Details and caveats stay in the structured fields."""
    c_name, t_name = control["name"], treatment["name"]
    if comparison["status"] == "insufficient_data":
        return f"Not enough data to compare '{t_name}' with '{c_name}' yet: see warnings."

    if comparison["significant"]:
        direction = "better" if treatment["conversion_rate"] > control["conversion_rate"] else "worse"
        # A tested comparison always has a control rate strictly between 0 and 1 (REQ-6).
        relative = (treatment["conversion_rate"] - control["conversion_rate"]) / control["conversion_rate"]
        size = f"{relative * 100:+.0f}%"
        text = (
            f"'{t_name}' converts {direction} than '{c_name}' ({size}), and the difference is "
            "statistically significant."
        )
        if comparison["status"] == "underpowered":
            text += " The sample is still small, so the real effect is probably smaller than observed."
        return text

    text = f"No statistically significant difference between '{t_name}' and '{c_name}' yet."
    mde = comparison["min_detectable_effect"]
    if mde is not None:
        text += f" With the current data only an uplift of +{round(mde * 100)}% or more would be noticed."
    days = comparison.get("estimated_days_needed")
    if comparison["status"] == "underpowered" and days is not None:
        text += f" Keep the test running about {math.ceil(days)} more days to reach the required size."
    return text
