# Expected counts, not observed ones, decide whether an approximate test is valid

Both approximate tests in the service, the z-test for conversions and the chi-square test for SRM, are valid only when every group has at least 5 **expected** observations (Cochran's rule). Until the course review of 2026-12-18 the code compared the **observed** counts with 5. We switched both checks to expected counts: for the z-test at the pooled conversion rate (what H0 predicts), for SRM at `total users x weight`.

**Status**: accepted

## Why it matters

- **SRM switched itself off exactly when it was needed.** 1000 users in control and 4 in treatment at a 50/50 split is the worst routing bug there is; with 4 observed users the check returned `null` and the dashboard showed a confident verdict. 502 users were expected, so the test is valid and now flags it.
- **False significance on lucky small groups.** 100/1000 against 5/21: five observed conversions looked like enough, the z-test said p = 0.039. Only 2.2 were expected; Fisher's exact test gives p = 0.056.

## Considered Options

- **Expected counts** (chosen): the rule as the textbooks state it, one line of arithmetic in each place.
- **Always Fisher**: exact and simple, but slow on large counts and more conservative than needed there.
- **Observed counts** (previous behaviour): a common shortcut, wrong in both directions.

## Consequences

Fisher is no longer chosen just because one group has an extreme rate: 800/1600 against 1596/1600 now goes to the z-test, where both tests agree. Variants with `weight = 0` can no longer be created (REQ-21); in old experiments they are left out of the chi-square test, and any user found in such a variant counts as a mismatch.
