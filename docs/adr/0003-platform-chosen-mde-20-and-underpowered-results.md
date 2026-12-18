# Platform-chosen MDE of 20% and test results below the required sample size

Supersedes [ADR 0002](0002-fixed-mde-and-power-for-sample-size-gate.md).

The platform's audience is small businesses and startups. With the 10% relative MDE from ADR 0002 the sample-size gate asked for 14 749 users per group at a 10% baseline conversion (31 231 at 5%), so most owners would only ever see `insufficient_data`. We changed three things together:

1. **Relative MDE = 20%, chosen by the platform.** Power stays 0.80, alpha stays 0.05. The owner does not pick the MDE: many owners are not statisticians, and a per-experiment parameter is easy to set wrongly (an MDE of 1% silently asks for millions of users). 20% also matches what a small business can act on — smaller uplifts are rarely visible in its revenue. At a 10% baseline this needs 3 839 users per group instead of 14 749.
2. **`min_detectable_effect` in every comparison**: the same power formula solved for the MDE, using the control's conversion rate and the smaller group's size. It is computed from the sample size, never from the observed difference: choosing the MDE from the observed effect ("post-hoc power") is circular and would let almost any experiment pass the gate.
3. **Status `underpowered`**: below the required size, but with users in both groups, the test is still run and its p-value, CI and `significant` are returned. A significant result stays valid at alpha = 0.05 at any sample size, but on small samples the significant estimates are biased upwards (the winner's curse), so a significant `underpowered` result carries a warning that the real effect is probably smaller. These comparisons are part of the Benjamini–Hochberg family, because the owner sees and acts on their p-values.

**Status**: accepted

## Considered Options

- **Owner sets the MDE per experiment**: most flexible, rejected — most owners cannot choose it well, and a wrong value silently breaks the gate.
- **Choose the MDE from the observed difference**: rejected — circular (post-hoc power), defeats the purpose of the gate.
- **Lower alpha or power to shrink the sample size**: rejected — makes "significant" less trustworthy, which is the one thing the platform promises.
- **Keep hiding the p-value until the required size is reached** (previous behaviour): rejected for this audience — the required size can take months, and the p-value itself is valid earlier.
- **Sequential testing (always-valid p-values)**: the principled way to allow early stopping; postponed as a separate, larger task.

## Consequences

`RELATIVE_MDE` remains the single source of truth for the gate (`required_sample_size_per_group`) and for what "enough data" means in `min_detectable_effect`. Changing it again needs a new ADR, not a quiet retune. Owners who look at `/results` every day and stop at the first significant `underpowered` result still inflate their false-positive rate (peeking); the `summary` and the overestimation warning mitigate this but do not remove it — sequential testing would.
