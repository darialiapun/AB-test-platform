---
name: testing-docs
description: Use when a test is added, removed or renamed in AB-test-platform, when a new check (make target, CI step, scanner) appears, or when asked whether a requirement is covered by tests. Keeps docs/testing/README.md true - the layers table, the REQ -> tests map and the "not tested" list - and proves every claim against the code. Do NOT use for test-only refactors that keep the same test names and coverage.
---

# Keeping the testing strategy true

`docs/testing/README.md` is the map a reviewer (or the next agent) uses to answer "what proves this works?". A map that names a missing test is worse than no map, so every edit is checked against the code.

## Steps

1. Read `docs/testing/README.md`, then `spec.md` §3.2 (REQ-1…N) and §6.
2. Collect the facts, do not recall them:
   - `python3 -m pytest --collect-only -q` — real test names and counts per file;
   - `grep -n "^[a-z-]*:" Makefile` and `.github/workflows/ci.yml` — real checks and what CI runs.
3. Update the layers table: a new check gets a row with **what it catches**, **when to run it**, **how long it takes** (measure it once, do not guess).
4. Update the REQ → tests map. For each REQ name at least one test that would fail if the behaviour were reverted — read the test body, not only its name. A REQ with no such test is a gap: report it to the owner and write the test via the `ears-tdd-requirement` cycle; never map a REQ to a test that only checks types or status codes.
5. If a test checks behaviour that already exists (it is green at once), show it red on deliberately broken code: break the code temporarily, run the test, quote the failure verbatim, restore, confirm `git diff app/` is empty.
6. Update "Чего сознательно не проверяем" when a limitation appears or disappears.
7. Filter proposed cases before adding them, using "Какие кейсы не брать" in `docs/testing/writing-tests.md`: drop a case that names no REQ or concrete bug, stays green on deliberately broken code, takes its expected value from the program's own output, repeats an existing boundary, or depends on time, order, network or unseeded randomness. List the dropped cases with the reason.
8. Verify every test name the document mentions exists:
   ```bash
   for t in $(grep -oE "test_[a-z0-9_]+[a-z0-9]" docs/testing/README.md | sort -u); do
     grep -rqE "def $t\b" tests/ || echo "MISSING $t"; done
   ```
   Only file names (`test_significance`) and prefixes written with `*` may be reported; anything else is a broken link — fix it.
9. Sync the totals in README (EN and RU) and `project-card.md` with the collected count, and add a `CONTEXT.md` entry (newest on top) with the gaps found and the red→green evidence.
