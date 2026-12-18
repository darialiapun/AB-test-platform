"""How fast each variant collects users, and how long it still has to."""

MIN_ELAPSED_DAYS_FOR_RATE_ESTIMATE = 1 / 24  # 1 hour


def rate_per_day(users: int, elapsed_days: float) -> float:
    if users > 0 and elapsed_days >= MIN_ELAPSED_DAYS_FOR_RATE_ESTIMATE:
        return users / elapsed_days
    return 0.0


def additional_needed(required_n: int | None, control_users: int, treatment_users: int) -> int | None:
    if required_n is None:
        return None
    return max(required_n - control_users, required_n - treatment_users, 0)


def estimated_days_needed(
    required_n: int | None,
    control_name: str,
    control_users: int,
    treatment_name: str,
    treatment_users: int,
    control_rate_per_day: float,
    treatment_rate_per_day: float,
) -> tuple[float | None, str | None]:
    """Days until BOTH groups reach required_n, using each group's own observed
    enrollment rate. A shared rate would misestimate the lagging group whenever
    traffic is split unevenly between variants.

    Returns (days_needed, warning). warning is set instead of silently
    returning None when a lagging group's enrollment rate isn't measurable yet
    (too new, or no users observed at all) - consistent with how an
    unmeasurable baseline conversion rate is explained elsewhere."""
    if required_n is None:
        return None, None
    deficits = {
        control_name: max(required_n - control_users, 0),
        treatment_name: max(required_n - treatment_users, 0),
    }
    rates = {control_name: control_rate_per_day, treatment_name: treatment_rate_per_day}
    if all(deficit == 0 for deficit in deficits.values()):
        return None, None

    days_needed = []
    unmeasurable = []
    for name, deficit in deficits.items():
        if deficit == 0:
            continue
        rate = rates[name]
        if rate <= 0:
            unmeasurable.append(name)
            continue
        days_needed.append(deficit / rate)

    if unmeasurable:
        names = " and ".join(f"'{n}'" for n in unmeasurable)
        warning = (
            f"Cannot estimate days needed yet: enrollment rate for {names} is not "
            "yet measurable (too new, or no users observed yet)."
        )
        return None, warning

    return max(days_needed), None
