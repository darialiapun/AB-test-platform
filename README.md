# A/B-test platform

An A/B testing service: deterministic assignment of users to experiment variants, event collection, and statistical significance testing of the results.

**Live demo:** https://ab-test-platform-production.up.railway.app (no password — demo data only)

## Overview

An experiment owner (product manager / analyst / project owner) wants to test a hypothesis ("variant B performs better than variant A"). The service covers the full cycle: create an experiment → deterministically assign a variant to each user → record events → calculate conversion and the statistical significance of the difference between variants, with explicit warnings wherever there is not enough data for a reliable conclusion.

Built during the Agentic Engineering course (MIPT, Fall 2026) using spec-driven development with an AI coding agent: product brief → formal requirements with acceptance criteria → implementation → automated tests.

## Features

* **Dashboard:** `/` — the list of experiments, results with a plain-language conclusion (in Russian), and a creation form. No statistics are computed in the browser.
* **Deterministic bucketing:** a user's variant is computed by hashing (`sha256` of `user_id + experiment_id`), with no stored state — the same user always lands in the same variant.
* **Automatic choice of statistical test:** z-test or Fisher's exact test, depending on the amount of data in the group (Fisher when fewer than 5 conversions or non-conversions are *expected* in some group), so the normal approximation is not trusted on small samples.
* **Honest null:** when there is not enough data for a conclusion (no users or zero conversions in control, an experiment that is too young, too few users for the SRM check), the service returns `status = "insufficient_data"`, `estimated_days_needed = null` or `srm = null` together with the reason.
* **Multiple comparisons correction:** with several treatment variants — Benjamini–Hochberg (FDR), with a comparison "family" that includes every comparison that was actually tested and excludes `insufficient_data` (see REQ-10 in [spec.md](spec.md)).
* **Works for small products:** the platform itself fixes the minimum detectable effect at +20% (no statistics knowledge needed from the owner). Below the required sample size the test is still run (`status = "underpowered"`), with a warning that a significant effect is probably overestimated; every comparison says which uplift is detectable with the data so far (`min_detectable_effect`) and gives a one-sentence plain-language `summary`. See [ADR 0003](docs/adr/0003-platform-chosen-mde-20-and-underpowered-results.md).
* **Sample ratio mismatch detector (optional):** `?check_srm=true` — a chi-square test of whether the actual distribution of users across variants matches the configured weights; strict threshold `p < 0.01`.
* **Test duration estimate:** if there is not yet enough power, `/results` calculates `estimated_days_needed` based on each variant's own enrolment rate.

## API

| Method | Path | What it does |
|---|---|---|
| `GET` | `/` | Dashboard (HTML) |
| `GET` | `/experiments` | All experiments, newest first, with user counts |
| `GET` | `/health` | Liveness check: `{"status": "ok"}` |
| `POST` | `/experiments` | Create an experiment (validation: weights sum to 100, at least 2 variants, unique non-empty names) |
| `GET` | `/experiments/{id}/variant?user_id=` | Get the variant for a user (deterministic) |
| `POST` | `/events` | Record a `conversion` event |
| `GET` | `/experiments/{id}/results?check_srm=` | Conversion per variant + statistical significance, optional SRM check |

The full contract with request/response examples is in [spec.md](spec.md#3-контракт-api) (in Russian).

## Quick start

```bash
make install   # python3 -m pip install -r requirements-dev.txt
make test      # full test suite (excluding the perf test)
make check     # ruff + mypy --strict + tests + maintainability index
make test-ui   # dashboard in the installed Google Chrome (Playwright)
make security  # Bandit, pip-audit, secret scan
make install-hooks  # pre-commit hook that blocks committing tokens and .env
make run       # run locally (uvicorn, --reload)
```

After `make run` the dashboard is at http://127.0.0.1:8000/ and the Swagger documentation at `/docs`.

Or in Docker (data is kept in the `ab-data` volume):

```bash
make docker-run    # docker build + docker run -p 8000:8000 -v ab-data:/data
make docker-smoke  # build, start, walk the main scenario over HTTP, stop (runs in CI)
```

## Demo

`demo/simulate.py` plays the role of a product: it creates an experiment, asks the platform for a variant for each simulated user, sends conversion events with a given probability per variant, and prints `/results`. Without `--base-url` it runs on its own empty database, so each scenario always gives the same output (the same runs are checked by `tests/test_simulator.py`).

```bash
make demo                      # small-business scenario
make demo SCENARIO=ab          # enough users, real effect
make demo SCENARIO=aa          # A/A test, no effect
python3 -m demo.simulate --users 2000 --rates control=0.10,treatment=0.12
python3 -m demo.simulate --scenario ab --base-url http://127.0.0.1:8000   # against `make run`
```

| Scenario | Users | Conversion set in the simulator | `status` | `summary` |
|---|---|---|---|---|
| `small-business` | 1 000 | 10% → 18% | `underpowered` | 'treatment' converts better than 'control' (+102%), and the difference is statistically significant. The sample is still small, so the real effect is probably smaller than observed. |
| `ab` | 10 000 | 10% → 13% | `ok` | 'treatment' converts better than 'control' (+27%), and the difference is statistically significant. |
| `aa` | 10 000 | 10% → 10% | `ok` | No statistically significant difference between 'treatment' and 'control' yet. With the current data only an uplift of +17% or more would be noticed. |

In the small-business run the true uplift is +80%, the platform sees +102% — exactly the overestimation the warning is about.

## How it is verified

370 tests: 359 in `make test`, 10 in a real browser (`make test-ui`) and a separate load test (`make test-perf`), which is excluded from the regular run so as not to make it flaky. The statistical formulas are checked against reference libraries — `statsmodels.stats.proportion.proportions_ztest`, `scipy.stats.fisher_exact`, `statsmodels.stats.multitest.multipletests` — to within 0.001.

Deterministic checks on top of the tests:

* `make lint` — ruff (style, imports, common bugs); `make typecheck` — mypy `--strict` over `app/`, `demo/`, `scripts/` and `tests/`; `make imports` — import-linter (which module may import which); `make check` runs all of them plus the tests.
* Property-based tests (`tests/test_properties.py`, Hypothesis in derandomized mode): bucketing stays in 0–99 and is stable, p-values are in [0, 1], the BH correction never lowers a p-value, and so on.
* `make test-determinism` — the suite twice in a row and once in reverse order, to catch order-dependent tests.
* Mutation testing (`python3 -m mutmut run`, about 15 minutes) over the statistics and bucketing code: 708 of 737 mutants are killed by the suite; the remaining survivors are equivalent mutations (for example `>` → `>=` where equality cannot happen). Gaps it found are closed by `tests/test_mutation_findings.py`.
* `make security` — Bandit (code), pip-audit (known vulnerabilities in the pinned dependencies) and a secret scan of every tracked file and of the git history; the same scanner runs as a pre-commit hook. Threat model and known gaps: [docs/security.md](docs/security.md).

CI (GitHub Actions) runs lint, typecheck, tests, the maintainability index, the dashboard in Chrome, `make security`, Semgrep, the Docker smoke test and the agent sandbox on every push and pull request; `main` accepts only commits whose required CI checks are green.

Every behaviour is formalised as an EARS requirement (REQ-1…27; Ubiquitous / Event-driven / Unwanted behaviour / Optional feature templates) with Gherkin acceptance criteria in [spec.md §3.2](spec.md), and decisions with a non-trivial rationale have separate ADRs in [docs/adr/](docs/adr/) (for example, why the confidence interval is always computed with the Wald method, even when Fisher's test is chosen for the p-value).

## Tech stack

FastAPI · SQLite · scipy · statsmodels · pytest · Hypothesis · Playwright · ruff · mypy · mutmut · Bandit · Semgrep · pip-audit · GitHub Actions · Docker

## Documentation (in Russian)

- Specification: [spec.md](spec.md) — API contract, data model, formal requirements, what the tests prove
- Glossary: [GLOSSARY.md](GLOSSARY.md) — project terms (e.g. what exactly "control" means in this service)
- ADRs: [docs/adr/](docs/adr/) — rationale for non-trivial statistical decisions
- Course map: [docs/course-map.md](docs/course-map.md) — where each lesson of the course lives in the repo
- Testing strategy: [docs/testing/](docs/testing/README.md) — layers of checks, requirement → test map, what is deliberately not tested
- Deployment: [docs/deploy.md](docs/deploy.md) — Railway, step by step
- Security: [docs/security.md](docs/security.md) — what is protected and what is deliberately not
- Agent roles: [docs/agent-roles.md](docs/agent-roles.md)
- Project card: [project-card.md](project-card.md)

## Status

The backend works: experiment creation, bucketing, events, conversion, statistical significance (z-test/Fisher + Wald CI + BH correction), optional SRM check, and a dashboard. Deployed on Railway: https://ab-test-platform-production.up.railway.app. Also runs locally via `make run` or as a Docker container (`make docker-run`).




# A/B-test platform

Сервис A/B-тестирования: детерминированное разделение пользователей по экспериментам, сбор событий и проверка статистической значимости результата.

## Обзор

Владелец эксперимента (продакт/аналитик/владелец проекта) хочет проверить гипотезу («вариант B работает лучше варианта A»). Сервис решает полный цикл: создание эксперимента → детерминированная выдача варианта пользователю → запись событий → расчёт конверсии и статистической значимости разницы между вариантами, с явными предупреждениями там, где данных недостаточно для надёжного вывода.

## Особенности

* **Дашборд:** `/` — список экспериментов, результаты с выводом простыми словами и форма создания. Статистику страница сама не считает.
* **Детерминированный бакетинг:** вариант для пользователя вычисляется хэшем (`sha256` от `user_id + experiment_id`), без хранения состояния — один и тот же пользователь всегда попадает в один и тот же вариант.
* **Автоматический выбор статтеста:** z-test или точный тест Фишера — в зависимости от объёма данных в группе (Фишер, если в какой-то группе *ожидается* меньше 5 конверсий или не-конверсий), чтобы не доверять нормальному приближению на малых выборках.
* **Honest null:** если данных недостаточно для вывода (нет пользователей или конверсий у контроля, слишком юный эксперимент, мало пользователей для проверки SRM) — сервис возвращает `status = "insufficient_data"`, `estimated_days_needed = null` или `srm = null` с объяснением причины.
* **Поправка на множественные сравнения:** при нескольких тестовых вариантах — Бенджамини-Хохберга (FDR), с «семьёй» сравнений, куда входят все реально посчитанные сравнения и не входят `insufficient_data` (см. REQ-10 в [spec.md](spec.md)).
* **Подходит малым продуктам:** минимальный заметный эффект (+20%) задаёт сама платформа, владельцу не нужно разбираться в статистике. Пока объём выборки меньше необходимого, тест всё равно считается (`status = "underpowered"`) с предупреждением, что значимый эффект, скорее всего, завышен; в каждом сравнении есть `min_detectable_effect` (какой прирост заметен на уже собранных данных) и `summary` — вывод одной фразой. См. [ADR 0003](docs/adr/0003-platform-chosen-mde-20-and-underpowered-results.md).
* **Детектор sample ratio mismatch (опционально):** `?check_srm=true` — хи-квадрат тест на соответствие фактического распределения пользователей по вариантам заданным весам; строгий порог `p < 0.01`.
* **Оценка времени теста:** если мощности пока не хватает, `/results` считает `estimated_days_needed` по собственному темпу набора каждого варианта.

## API

| Метод | Путь | Что делает |
|---|---|---|
| `GET` | `/` | Дашборд (HTML) |
| `GET` | `/experiments` | Все эксперименты, новые первыми, с числом пользователей |
| `GET` | `/health` | Проверка, что сервис жив: `{"status": "ok"}` |
| `POST` | `/experiments` | Создать эксперимент (валидация: сумма весов = 100, минимум 2 варианта, названия не пустые и не повторяются) |
| `GET` | `/experiments/{id}/variant?user_id=` | Получить вариант для пользователя (детерминированно) |
| `POST` | `/events` | Записать событие `conversion` |
| `GET` | `/experiments/{id}/results?check_srm=` | Конверсия по вариантам + статзначимость, опционально SRM-проверка |

Полный контракт с примерами запросов/ответов — в [spec.md](spec.md#3-контракт-api).

## Быстрый старт

```bash
make install   # python3 -m pip install -r requirements-dev.txt
make test      # полный набор тестов (без perf-теста)
make check     # ruff + mypy --strict + тесты + индекс поддерживаемости
make test-ui   # дашборд в установленном Google Chrome (Playwright)
make security  # Bandit, pip-audit, поиск секретов
make install-hooks  # pre-commit хук: не даёт закоммитить токен или .env
make run       # запустить локально (uvicorn, --reload)
```

После `make run` дашборд открывается на http://127.0.0.1:8000/, Swagger-документация — на `/docs`.

Или в Docker (данные хранятся в томе `ab-data`):

```bash
make docker-run    # docker build + docker run -p 8000:8000 -v ab-data:/data
make docker-smoke  # собрать, запустить, пройти основной сценарий по HTTP, остановить (идёт в CI)
```

## Демо

`demo/simulate.py` изображает продукт: создаёт эксперимент, запрашивает у платформы вариант для каждого виртуального пользователя, отправляет события конверсии с заданной вероятностью по вариантам и печатает `/results`. Без `--base-url` работает на собственной пустой базе, поэтому каждый сценарий всегда даёт один и тот же результат (те же прогоны проверяет `tests/test_simulator.py`).

```bash
make demo                      # сценарий «малый бизнес»
make demo SCENARIO=ab          # данных достаточно, эффект есть
make demo SCENARIO=aa          # A/A-тест, эффекта нет
python3 -m demo.simulate --users 2000 --rates control=0.10,treatment=0.12
python3 -m demo.simulate --scenario ab --base-url http://127.0.0.1:8000   # против `make run`
```

| Сценарий | Пользователей | Конверсия в имитаторе | `status` | Вывод платформы |
|---|---|---|---|---|
| `small-business` | 1 000 | 10% → 18% | `underpowered` | значимо, +102%, «реальный эффект, вероятно, меньше» |
| `ab` | 10 000 | 10% → 13% | `ok` | значимо, +27% |
| `aa` | 10 000 | 10% → 10% | `ok` | разницы нет; на этих данных заметен прирост от +17% |

В сценарии малого бизнеса заложено +80%, а платформа видит +102% — именно то завышение, о котором предупреждает.

## Как это проверяется

370 тестов: 359 в `make test`, 10 в настоящем браузере (`make test-ui`) и отдельный нагрузочный тест (`make test-perf`, не входит в обычный прогон, чтобы не делать его нестабильным). Статистические формулы сверяются с эталонными библиотеками — `statsmodels.stats.proportion.proportions_ztest`, `scipy.stats.fisher_exact`, `statsmodels.stats.multitest.multipletests` — с точностью до 0.001.

Детерминированные проверки поверх тестов:

* `make lint` — ruff (стиль, импорты, типичные ошибки); `make typecheck` — mypy `--strict` по `app/`, `demo/`, `scripts/` и UI-тестам; `make check` запускает оба и тесты.
* Тесты свойств (`tests/test_properties.py`, Hypothesis в детерминированном режиме): бакет всегда в 0–99 и стабилен, p-value в [0, 1], поправка BH никогда не уменьшает p-value и т. д.
* `make test-determinism` — набор дважды подряд и один раз в обратном порядке, чтобы поймать тесты, зависящие от порядка.
* Мутационное тестирование (`python3 -m mutmut run`, около 15 минут) кода статистики и бакетинга: из 737 мутантов убито 708; оставшиеся выжившие — эквивалентные мутации (например, `>` → `>=` там, где равенство невозможно). Найденные дыры закрыты тестами в `tests/test_mutation_findings.py`.
* `make security` — Bandit (код), pip-audit (известные уязвимости в закреплённых зависимостях) и поиск секретов во всех файлах репозитория и в истории git; тот же сканер работает как pre-commit хук. Модель угроз и известные пробелы — [docs/security.md](docs/security.md).

CI (GitHub Actions) на каждый push и pull request запускает линтер, mypy, тесты, индекс поддерживаемости, дашборд в Chrome, `make security`, Semgrep, smoke-тест Docker-образа и песочницу агента; в `main` попадают только коммиты с зелёными обязательными проверками CI.

Каждое поведение формализовано как EARS-требование (REQ-1…27, шаблоны Ubiquitous / Event-driven / Unwanted behavior / Optional feature) с Гёркин-критериями приёмки в [spec.md §3.2](spec.md), и для решений с нетривиальным обоснованием — отдельные ADR в [docs/adr/](docs/adr/) (например, почему доверительный интервал всегда считается по Wald, даже когда для p-value выбран Фишер).

## Технологии

FastAPI · SQLite · scipy · statsmodels · pytest · Hypothesis · Playwright · ruff · mypy · mutmut · Bandit · Semgrep · pip-audit · GitHub Actions · Docker

## Документация

- Спецификация: [spec.md](spec.md) — контракт API, модель данных, формальные требования, что доказывается тестами
- Глоссарий: [GLOSSARY.md](GLOSSARY.md) — термины проекта (например, что именно значит «контроль» в этом сервисе)
- ADR: [docs/adr/](docs/adr/) — обоснование нетривиальных статистических решений
- Карта курса: [docs/course-map.md](docs/course-map.md) — где в репозитории результат каждого занятия
- Стратегия тестирования: [docs/testing/](docs/testing/README.md) — слои проверок, карта «требование → тест», что сознательно не проверяем
- Деплой: [docs/deploy.md](docs/deploy.md) — Railway по шагам
- Безопасность: [docs/security.md](docs/security.md) — что защищено и что сознательно нет
- Роли агентов: [docs/agent-roles.md](docs/agent-roles.md)
- Карточка проекта: [project-card.md](project-card.md)

## Статус

Бэкенд рабочий: создание эксперимента, бакетинг, события, конверсия, статзначимость (z-test/Фишер + Wald CI + BH-поправка), опциональная SRM-проверка. Есть дашборд. Сервис опубликован на Railway: https://ab-test-platform-production.up.railway.app (без пароля, только демонстрационные данные). Локальный запуск — через `make run` или в Docker-контейнере (`make docker-run`).
