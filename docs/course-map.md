# Курс «Инженерия ИИ-агентов» → артефакты проекта

Где в репозитории лежит результат каждого занятия. Подробности и red → green — в `CONTEXT.md` (журнал сессий, новые записи сверху).

| № | Тема | Что сделано в проекте | Где смотреть |
|---|---|---|---|
| 1 | Зачем инженерия | Тема, пользователь, проблема, один сценарий | `project-card.md` |
| 2 | Рабочая среда агента | `make install / test / run`, `.env.example`, `GET /health` (REQ-15), правила для агента | `Makefile`, `.env.example`, `AGENTS.md` (+ `CLAUDE.md` → `@AGENTS.md`) |
| 3 | Intent engineering | Бриф с намерением и разделом «не в работе» | `brief.md` |
| 4 | Spec-Driven Development | Контракт API, требования REQ-1…27 в EARS + Дано/Когда/Тогда, ADR, глоссарий, план и задачи фичи | `spec.md`, `docs/adr/`, `GLOSSARY.md`, `specs/001-demo-simulator/`, `specs/002-dashboard/` (`plan.md`, `tasks.md`) |
| 5 | Skills и MCP | Скилл цикла «требование → падающий тест → код»; MCP `context7` для документации библиотек | `.claude/skills/ears-tdd-requirement/SKILL.md`, `.mcp.json` |
| 6 | Встроенные агенты и передача работы | Три роли с матрицей прав, хуками, лимитом шагов и разными моделями, карточка handoff, одна задача (REQ-6) прошла всю цепочку | `.claude/agents/`, `docs/agent-roles.md`, `scripts/agent_hooks/`, `tests/test_agent_hooks.py` |
| 7 | Детерминированная проверка | ruff, mypy `--strict`, тесты свойств и случайные запросы к API (Hypothesis), Schemathesis, слои импортов (import-linter), правила репозитория, защита тестов от ослабления агентом, три прогона с обратным порядком, мутационное тестирование (из 737 мутантов убито 708) | `make check`, `make test-determinism`, `tests/test_properties.py`, `tests/test_mutation_findings.py`, `tests/test_api_robustness.py`, `tests/test_api_schema.py`, `make imports`, `tests/test_architecture.py`, `[tool.mutmut]` в `pyproject.toml` |
| 8 | Автономные агенты в автотестировании (гость) | Отдельного задания нет; сквозной сценарий проверяет имитатор продукта | `demo/simulate.py`, `tests/test_simulator.py`, `tests/ui/` |
| 9 | Параллельные агенты и git worktree | Два субагента одновременно в отдельных worktree (индекс поддерживаемости и проверка зависимостей), слияние с конфликтами; pre-commit хук против секретов; индекс поддерживаемости radon | `CONTEXT.md` (запись о занятии 9), `AGENTS.md` «Параллельная работа», `scripts/git-hooks/pre-commit`, `make mi` |
| 10 | Безопасность агентов, часть 1 | SAST (Bandit), уязвимости зависимостей (pip-audit), typosquatting/slopsquatting, закреплённые версии, модель угроз для агентов (промпт-инъекции, MCP) | `make security`, `scripts/check_dependencies.py`, `docs/security.md` |
| 11 | Документация тестов (гость) | Стратегия тестирования с картой «требование → тест»; скилл, который держит её правдивой; UI-автотесты в три слоя; правила «как писать можно и нельзя» с примерами кода | `docs/testing/README.md`, `docs/testing/writing-tests.md`, `tests/ui/`, `.claude/skills/testing-docs/SKILL.md` |
| 12 | Безопасность агентов, часть 2 | Конвейер: pre-commit → линтер и типы → тесты → SAST → зависимости → секреты → Docker; песочница для кода агента; AI-ревью ветки двумя субагентами с исправлениями | `.github/workflows/ci.yml`, `make sandbox-test`, `make sandbox-probe`, `sandbox/`, `CONTEXT.md` (запись об AI-ревью) |

## Дашборд

`GET /` (REQ-20, `app/static/`) — список экспериментов, результаты с выводом простыми словами, форма создания; список берётся из `GET /experiments` (REQ-19).

## Автоматизация вокруг проекта

- **CI** (GitHub Actions) на каждый push и pull request: `make lint`, `make typecheck`, `make imports`, `make test`, `make mi`, `make security`, `make test-ui`, Semgrep, `make docker-smoke`, песочница.
- **Защита `main`** (ruleset на GitHub): нельзя удалить ветку и переписать историю, слить можно только с зелёными обязательными проверками `check` и `docker` на свежей версии `main`.
- **Docker**: `make docker-run` — сервис в контейнере не от root, база в томе `/data`.
- **Публичный деплой** на Railway: https://ab-test-platform-production.up.railway.app (`docs/deploy.md`).

## Ревью преподавателя

Что исправлено по каждому замечанию и что оставлено — [review-2026-12-18.md](review-2026-12-18.md).

## Что не сделано

- **Аутентификация и rate limiting** — сервис рассчитан на одного владельца; публичная версия открыта всем и хранит только демонстрационные данные (`docs/security.md`).
