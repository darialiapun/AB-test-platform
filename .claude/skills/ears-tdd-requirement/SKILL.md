---
name: ears-tdd-requirement
description: Use when adding or changing a functional requirement of the AB-test-platform service (new API behavior, new edge case, new validation rule, new field). Walks through EARS classification, Gherkin acceptance criteria, a failing test first, then implementation, then updating spec.md/GLOSSARY.md. Do NOT use for changes with no behavior change: typo/wording fixes in README or comments, pure refactors, dependency bumps, CI/config changes.
---

# EARS + TDD requirement cycle

Use this procedure whenever asked to add or change observable behavior of the AB-test-platform service.

## Steps

1. Read `spec.md` (current REQ-N list in section 3.2) and `GLOSSARY.md` before writing anything. Understand the existing numbering, which EARS templates are already used, and the terminology already established in this project.
2. Classify the requested behavior into the correct EARS template — Ubiquitous / Event-driven / State-driven / Unwanted behavior / Optional feature. Do not default to Ubiquitous when another template fits better. Check the "Пробелы по шаблонам" note at the end of section 3.2 for which templates currently have no real example — a genuinely new requirement there is a better teaching case than another Ubiquitous one.
3. If the requested behavior is ambiguous or underspecified, STOP and ask for clarification before picking a template or writing anything. Do not guess at scope, thresholds, or edge cases on the agent's own authority — these are project decisions, not implementation details.
4. Write Дано/Когда/Тогда (Gherkin) acceptance criteria for the requirement BEFORE touching any implementation code.
5. Write ONE failing test implementing that Gherkin criterion (in the relevant `tests/test_*.py` file, or a new file if the behavior doesn't belong in an existing one). Run `make test` and confirm it fails for the EXPECTED reason (e.g. a missing function or field) — not an unrelated error. Report the exact failure text; don't paraphrase it.
6. Implement the minimal code change needed to make the test pass. Run `make test` again — the full suite, not just the new test — and confirm nothing else broke.
7. Append the new REQ-N to `spec.md` section 3.2 using the exact existing format: bold REQ number + SHALL/WHERE/IF statement, then Дано/Когда/Тогда, then "Проверяется:" naming the test(s) by exact name. Update the "Пробелы по шаблонам" note if a previously-empty template is now filled. Add any new terms to `GLOSSARY.md` if the requirement introduces new vocabulary.
8. Record what was done in `CONTEXT.md` (create it if it doesn't exist yet): which REQ was added, which test(s) cover it, confirmation of the red→green sequence, and any open questions or gaps still unresolved.
9. Do NOT run `git commit` or `git push`. Stop here and wait for an explicit instruction to commit — this project's discipline is confirm-before-commit, not commit-by-default.

## When NOT to use this skill

- Fixing a typo, formatting, or wording in `README.md` or in comments — no behavior change, nothing to spec.
- A pure refactor that doesn't change observable behavior.
- Dependency version bumps, CI or tooling config changes.
- Anything where the requirement itself is still unclear — that's step 3 above, not a reason to skip this skill.
