# Контекст сессий

## 2026-12-18: AI-ревью ветки (занятие 12) и исправления

**Как:** скилл `code-review` по `origin/main...HEAD` — два субагента параллельно: «стандарты» (AGENTS.md + базовые запахи кода по Фаулеру) и «спецификация» (обещания `docs/security.md`, `docs/testing/`, README, `spec.md`).

**Найдено и исправлено (red → green):**
- Сканер секретов пропускал файлы с не-ASCII именами: git по умолчанию экранирует их (`"\320\272..."`), в режиме `--all` файл не открывался и молча считался пустым, в `--staged` хук падал. Тест `test_non_ascii_file_names_are_scanned_in_all_and_staged_modes` упал: `AssertionError: ('--all', '')`. Исправлено чтением путей через `git ... -z`.
- Сканер секретов без аргументов или с опечаткой в пути выходил с 0: `assert 0 == 2` в двух новых тестах → теперь код 2 и «usage» / «cannot read».
- `make mi` с несуществующей папкой печатал «OK: 0 files»: `assert 0 == 2` → теперь код 2 и «no Python files».
- smoke-тест Docker: `trap` до запуска контейнера, порт только на `127.0.0.1`, логи контейнера при ошибке, проверка, что `significance` не `null`, uid проверяется у процесса PID 1. Красный прогон без `USER abtest`: `Docker smoke test failed: the service runs as root inside the container`.
- Проба песочницы проверяет сеть и по имени, и по IP (`1.1.1.1`), а не только DNS; `sandbox.sh` переходит в корень репозитория.
- `pip-audit` теперь проверяет и `requirements-dev.txt` (так было написано в `docs/security.md`, но не делалось).
- `spec.md` REQ-9: вместо «отдельный тест не предлагается» — ссылка на новый тест; описания `make check` и CI в AGENTS.md, README, project-card дополнены `make mi`; формулировка «в `main` только с зелёным CI» уточнена: обязательна задача `check`, `docker` — пока нет.

**Не исправлено (суждения ревью, оставлены сознательно):** одинаковая форма `main()` у двух сканеров (две копии по 6 строк — дешевле, чем общий модуль); `scripts/` не проверяется mypy; у пробы песочницы стена «не root» не показана красной отдельно (пользователь `agent` задан в `sandbox/Dockerfile`); pytest попадает в продовый образ, потому что стоит в `requirements.txt`.

Итог: `make test` 158 passed, `make security`, `make docker-smoke`, `make sandbox-probe` зелёные.

## 2026-12-18: занятие 9 — два агента параллельно в git worktree; песочница агента (занятия 10, 12)

**Оркестрация.** Две независимые задачи отданы двум субагентам одновременно, каждому в свой worktree (записи A и B ниже): A — индекс поддерживаемости (`make mi`), B — проверка зависимостей на typosquatting. Оба работали около 1–2 минут параллельно, оркестратор в это время писал скилл `testing-docs` и песочницу.

**Что пошло не так (урок занятия 9 на практике):**
- worktree создались от `main` (`6901e19`), а работа последних часов была в ещё не слитых ветках (`security-checks` → `testing-docs` → `docker`). Агент B сам заметил, что нет `make security` и `docs/security.md`, и перемотал свою ветку на `docker`; агент A работал на старой базе.
- У агента A коммит отклонил pre-commit хук: `core.hooksPath` общий для всех worktree, а `scripts/check_secrets.py` в старой базе ещё не было — `can't open file '.../scripts/check_secrets.py': [Errno 2] No such file or directory`. Агент не стал обходить хук через `--no-verify` и вернул изменения в индексе.
- Слияние: ветка B влилась автоматически; изменения A наложены как патч (`git apply --3way`) с конфликтами в `Makefile` (`.PHONY`), `requirements-dev.txt` и `CONTEXT.md` — обе стороны сохранены вручную.
- Вывод записан в `AGENTS.md` («Параллельная работа»): проверять базу worktree и резать задачи по непересекающимся файлам.

**Песочница агента.** `scripts/sandbox.sh` + `sandbox/Dockerfile`: `--network none`, репозиторий `:ro`, `--read-only` + tmpfs `/tmp`, `--cap-drop ALL`, `no-new-privileges`, `--memory 2g`, `--pids-limit 256`, пользователь uid 1000. `make sandbox-test`, `make sandbox-probe`.
- Red: `SANDBOX_NETWORK=bridge make sandbox-probe` → `Sandbox is leaking: network: reached pypi.org:443` (запись в репозиторий не прошла и так — файл не появился).
- Green: `Sandbox holds: no network, repository read-only, not root.`; весь набор внутри песочницы — `140 passed` (до слияния веток агентов); после слияния и правок по ревью — `158 passed`.

**Модель угроз для агентов** — раздел в `docs/security.md`: непрямые промпт-инъекции, MCP (`context7`, чек-лист подключения), усталость от подтверждений, самоотключение защит, чужой код, slopsquatting.

## 2026-12-18: индекс поддерживаемости (занятие 9, агент в worktree A)

**Что сделано:** `scripts/check_maintainability.py` считает radon MI (`mi_visit`, `mi_rank`) для всех `.py` в `app/`, `demo/`, `scripts/` (пустые `__init__.py` пропускаются), печатает таблицу «file MI rank» по возрастанию MI и выходит с кодом 1, если у файла MI < 20. Порог 20 — граница ранга A у radon (A ≥ 20, B 10–19, C < 10): любой файл, сползший в B, — сигнал. Опция `--min` и пути в аргументах — для тестов. `make mi` добавлен в `make check`; `radon==6.0.1` закреплён в `requirements-dev.txt`. Тесты — `tests/test_check_maintainability.py` (3).

**Таблица MI (самые низкие):** `app/significance.py` 33.4, `app/schemas.py` 41.7, `app/storage.py` 45.4, `app/main.py` 47.4, `demo/simulate.py` 60.0; все 11 файлов — ранг A, запас до порога ~13 пунктов.

**Red → green:** тесты написаны против заглушки (`main()` возвращает 0 и ничего не печатает) — 3 failed:
- `AssertionError: assert 'simple.py' in ''` (простой файл не попал в таблицу);
- `assert 0 == 1` (при `--min 101` скрипт не упал);
- `AssertionError: assert 'app/significance.py' in ''` (репозиторий не измерен).

После реализации — 3 passed.
## 2026-12-18: проверка зависимостей на typosquatting (занятия 9–10, агент в worktree B)

**Что сделано:** `scripts/check_dependencies.py` разбирает `requirements.txt` и `requirements-dev.txt` (комментарии, пустые строки и `-r` пропускает; extras вроде `uvicorn[standard]` и версии отрезает; имена нормализует по PEP 503) и требует: каждая зависимость закреплена через `==` и есть в явном списке `APPROVED`. Имя не из списка, но на расстоянии Дамерау–Левенштейна ≤ 2 от одобренного или очень популярного пакета (requests, numpy, pandas, django, flask, urllib3, setuptools, pydantic), помечается «looks like '<name>' — possible typosquatting». Расстояние реализовано вручную, без новых зависимостей. Запускается первой строкой `make security`; `radon` внесён в `APPROVED` заранее под параллельную ветку. Тесты — `tests/test_check_dependencies.py` (11). Строка в `docs/security.md` и в таблице слоёв `docs/testing/README.md`.

**Red → green:** тесты написаны против заглушки, которая не находит проблем: 7 failed, 4 passed (чистый файл, extras/комментарии, нормализация `pip_audit`, файлы репозитория проходят и на заглушке). Дословно: `assert 0 == 1` / `+  where 0 = len([])` для `reqeusts==2.0`, `fastapi-utils==1.0`, `scipy>=1.0`; `IndexError: list index out of range` для номера строки; `AssertionError: assert 0 == 1` (код возврата CLI 0 вместо 1). С реализацией: `11 passed`.

**Открытые вопросы:** транзитивные зависимости список не проверяет — только прямые.

## 2026-12-18: Docker-образ и smoke-тест в CI

**Что сделано:** `Dockerfile` (python:3.12-slim, зависимости отдельным слоем, пользователь `abtest` uid 1000, база SQLite в томе `/data` через `AB_TEST_DB_PATH`, HEALTHCHECK на `/health`), `.dockerignore` (в образ попадают только `requirements.txt` и `app/`). `make docker-build`, `make docker-run`, `make docker-smoke`. `scripts/docker_smoke.sh` собирает образ, запускает контейнер и проходит основной сценарий по HTTP: health → создать эксперимент → вариант → событие → результаты; проверяет, что процесс не root. В CI — отдельная задача `docker`. Образ ~780 МБ (scipy, statsmodels).

**Red → green:** с удалённой строкой `USER abtest` smoke-тест прошёл сценарий и упал на проверке пользователя (`+ '[' 0 '!=' 0 ']'`, контейнер работал от root); сообщение сделано явным («the service runs as root inside the container»). С настоящим Dockerfile: `Docker smoke test passed: ab-test-platform:smoke serves the main scenario on port 8765`.

**Открытые вопросы:** задача `docker` в CI пока не обязательная в ruleset (обязательна только `check`); владелец может добавить её в Settings → Rules. Базовый образ закреплён тегом, а не digest.

## 2026-12-18: стратегия тестирования `docs/testing/` (занятие 11)

**Что сделано:** `docs/testing/README.md` — главный риск (уверенно сказать неправду о значимости) и чем он закрыт, таблица слоёв проверок (что ловит, когда запускать, сколько идёт), карта «требование → тесты» для REQ-1…18 и §6.1, порядок добавления проверки, что сознательно не проверяем.

**Находки при составлении карты — два требования не были покрыты тестами:**
- `spec.md` §6.1/§8 и README обещали тест «распределение по вариантам совпадает с весами», но в `tests/test_bucketing.py` был только тест стабильности. Добавлен `test_split_of_10000_users_matches_configured_weights` (70/20/10, допуск 1.5 п.п.).
- REQ-9 (статистика без округления) — API-тест проверял только типы полей. Добавлен `test_api_returns_statistics_without_rounding` (ответ API равен прямому расчёту значение в значение).

**Red → green:** оба теста проверяют существующее поведение, поэтому на настоящем коде сразу зелёные; красное показано на временно сломанном коде (возвращён, `git diff app/` пуст):
- `% 100` → `% 80` в `get_bucket`: `AssertionError: ('control', 0.8751)`.
- `"p_value": round(p_value, 4)`: `assert 0.0057 == 0.005705241226001245`.

Итог: `make test` 140 passed.

## 2026-12-18: CI и безопасность (занятия 9, 12)

**CI:** `.github/workflows/ci.yml` — на каждый push в `main` и pull request: `make install-dev`, `make lint`, `make typecheck`, `make test`, `make security`. Первый прогон (коммит `6901e19`) зелёный. На GitHub включён ruleset для `main` (владелец): обязательная проверка `check` на свежей версии ветки, запрет force push и удаления. Дальше работа идёт ветками через PR.

**Безопасность:**
- Прямые зависимости закреплены по версиям (`requirements.txt`), Bandit и pip-audit — в `requirements-dev.txt`.
- `make security` = Bandit по `app/ demo/ scripts/` + `pip-audit -r requirements.txt` + `scripts/check_secrets.py --all`.
- `scripts/check_secrets.py` ищет известные форматы токенов (GitHub, AWS, Anthropic, Slack, приватные ключи) и файлы-секреты (`.env*`, `*.pem`, `id_rsa`; `.env.example` разрешён). `make install-hooks` ставит его pre-commit хуком (`core.hooksPath = scripts/git-hooks`), CI гоняет по всем файлам.
- `docs/security.md` — модель угроз, подавленные находки, сознательные пробелы (нет аутентификации и rate limiting).

**Red → green:**
- Bandit до изменений: 1 находка, `B311 ... Standard pseudo-random generators are not suitable for security/cryptographic purposes`, `demo/simulate.py:80` — генератор с seed для воспроизводимого демо, подавлен с причиной. После добавления сканера Bandit нашёл в нём `B404`, `B603`, `B607` (subprocess) — запуск `git` списком аргументов без shell, подавлены с причиной.
- pip-audit: `No known vulnerabilities found` — красного прогона не было, уязвимостей в зависимостях на сегодня нет.
- `tests/test_check_secrets.py` против заглушки: 13 failed (например, `Right contains one more item: 'line 1: GitHub classic token'`, `.env` не запрещён); 11 прошли сразу — это проверки «обычный код не флагается» и «в репозитории секретов нет», заглушка их выполняет тривиально. После реализации — 24 passed.
- Живая проверка хука: первая попытка прошла мимо — песочница не дала записать `core.hooksPath` в `.git/config`, и два пробных коммита с поддельным токеном и `.env.local` создались (локально, не запушены, удалены `git reset`). После установки `core.hooksPath` вне песочницы оба коммита заблокированы: `Commit blocked: possible secrets found. leak_probe.py: line 1: GitHub classic token` и `.env.local: file that holds secrets must not be committed`.

**Открытые вопросы:** хук нужно включить один раз после клонирования (`make install-hooks`) — git не переносит настройку хуков вместе с репозиторием; CI страхует.

## 2026-12-18: занятие 7 — детерминированные проверки (ruff, mypy, Hypothesis, порядок тестов, mutmut)

**Что сделано:** четыре сенсора поверх тестов, все детерминированные (одинаковый вход → одинаковый ответ), инструменты закреплены по версиям в `requirements-dev.txt` (`make install-dev`).
- `make lint` — ruff check + format --check. Находка: `zip()` по сравнениям и их скорректированным p-value стал `strict=True` (несовпадение длин там — ошибка, а не повод молча обрезать).
- `make typecheck` — mypy `--strict` по `app/` и `demo/`. Находки: `min_detectable_effect` сравнивал `int | None` с `int` без проверки на `None`; `storage` брал `cursor.lastrowid` (`int | None`) как id. Обе ветки теперь обрабатывают `None` явно. `make check` = lint + typecheck + test.
- `tests/test_properties.py` — 10 тестов свойств на Hypothesis в режиме `derandomize` (бакет в [0, 100) и стабилен; z-test, Фишер и BH совпадают со statsmodels/scipy на сгенерированных данных; любой `null` в `/results` объяснён в `warnings`; и т. д.). Контрпримеров не нашлось.
- `make test-determinism` — набор дважды и один раз в обратном порядке (`--reverse` в `conftest.py`): 91 passed во всех трёх прогонах.
- mutmut по `app/` (без `main.py`, `storage.py`, `schemas.py`; конфиг — `[tool.mutmut]` в `pyproject.toml`).

**Мутационное тестирование:**
- Первый прогон: 718 мутантов, 604 убито, **111 выжили**, 3 таймаута. Главные дыры: Wald CI сравнивался только сам с собой (можно было поменять формулу — никто не замечал); границы порога Фишера; конкретные номера бакетов; точные значения `additional_users_needed` и `estimated_days_needed`; веса в SRM; текст предупреждений.
- Закрыто тестами в `tests/test_mutation_findings.py` (у каждого теста в комментарии — какой мутант он убивает). Wald CI теперь сверяется с `statsmodels.confint_proportions_2indep`, бакеты — с эталонными значениями sha256.
- Мёртвый код: ветка «процентные пункты» в `_summary` была недостижима (у проверенного сравнения конверсия контроля всегда строго между 0 и 1, REQ-6) — её мутанты не могли быть убиты. Удалена.
- Последний прогон: **705 мутантов, 656 убито, 49 выжили, 0 таймаутов**. После него добавлен `test_summary_sentences_are_exact` (полный текст `summary`) — закрывает 4 из оставшихся; проверено вручную: тест падает на каждой мутации (`mde * 101`, строчная «the», «XX…XX»), полный mutmut заново не гонялся.
- Оставшиеся ~45 — эквивалентные или недостижимые: `>` → `>=` там, где равенство невозможно (значимость при равных конверсиях, p == alpha); нижние границы `max(0, …)`, которые не срабатывают; начальные значения в BH; защитные ветки `min_detectable_effect`; значение по умолчанию у порога Фишера.

**Red → green, честно:** тесты из `test_mutation_findings.py` проверяют уже существующее поведение, поэтому на настоящем коде они сразу зелёные. Их «красное» состояние — это выживший мутант: тест добавлялся, только если без него мутант выживал, и после него мутант убит (подтверждено повторным прогоном mutmut: 111 → 49 выживших, плюс ручная проверка для последнего теста). Тесты хуков упали по правильной причине ещё на занятии 6.

**Ещё:** в `verifier.md` добавлен шаг против reward hacking — отклонять изменение, которое ослабляет или удаляет существующий тест или проверку, если карточка этого не просит. В `AGENTS.md` — когда запускать `make check`, `make test-determinism` и mutmut.

**Открытые вопросы:** mutmut долгий (~15 минут), поэтому в `make test` и CI не входит — запускать вручную при изменении статистики или бакетинга.

## 2026-12-18: практика занятия 6 — цепочка ролей на реальной задаче (REQ-6)

**Роли:** `.claude/agents/code-mapper.md`, `implementer.md`, `verifier.md`; матрица прав и хуки — `docs/agent-roles.md`, поведение хуков закреплено `tests/test_agent_hooks.py` (31 тест; при первом прогоне 17 «запрещающих» тестов прошли по ложной причине — скрипта ещё не было, Python выходил с кодом 2, а в тексте ошибки было имя файла; проверка ужесточена до фразы «Blocked for the … role», после этого все 31 были красными по правильной причине).

**Прогон цепочки:**
1. `code-mapper` (без Edit/Write/Bash) вернул карточку: подтвердил расхождение REQ-6 с кодом, нашёл сопутствующее — необъяснённый `min_detectable_effect = null` и ошибочную причину «0 observed conversions» для контроля со 100% конверсией; вынес владельцу два вопроса с рекомендацией.
2. Владелец ответил: вариант A (права спека), 100% — тот же статус со своей причиной.
3. `implementer` реализовал по карточке test-first (red/green — в записи ниже), `git diff --stat` совпал со списком файлов карточки, не коммитил.
4. `verifier` в чистом контексте сам прогнал `make test` (81 passed) и `make test-perf`, сверил diff с карточкой, проверил, что новые тесты упадут при возврате старого поведения: **ACCEPT**, замечаний нет.
5. Коммит и push — владелец (через основную сессию).

**Живая проверка хуков — НЕ прошла.** После прогона `verifier` попросили выполнить `touch hook_probe.txt` (вне белого списка): команда выполнилась, файл появился (удалён). Сам скрипт исправен: команда хука из frontmatter, запущенная вручную, блокирует `touch` (exit 2), и даже при пустом `$CLAUDE_PROJECT_DIR` python завершился бы с кодом 2 — значит, хук в этой сессии не вызывался вовсе. Вероятная причина: сессия запущена через bb (Claude Agent SDK), а хуки из frontmatter проектных агентов работают только после принятия workspace trust в Claude Code. Итог: в этой сессии ограничение Bash для ролей держалось только на промпте; запрет правки файлов для `code-mapper`/`verifier` (нет Edit/Write в `tools`) работает, но Bash у `verifier` может менять файлы.

**Проверено в терминальном Claude Code владельца (v2.1.346), 2026-12-18:** `Use the verifier agent ... touch hook_probe.txt` → `PreToolUse:Bash hook error: ... Blocked for the verifier role: only `make test`, ...`, файл не создан. Хуки ролей работают в Claude Code с доверенной папкой; не работают в сессии через bb. Вывод для работы: цепочку ролей с проверкой прав запускать из терминального Claude Code.

## 2026-12-18: REQ-6 — 0% и 100% базовой конверсии контроля → `insufficient_data`

**Что сделано:** закрыто расхождение REQ-6 с кодом. Решение владельца проекта (вариант A, «спека верна»): если у контроля есть пользователи, но 0 конверсий, сравнение — `insufficient_data` без p-value и с `required_users_per_group = null`; ветка «proceeding with the test anyway» удалена. Новый граничный случай (тоже решение владельца): контроль с конверсией 100% — тоже `insufficient_data`, причина «already converts 100% of its users, so no uplift is possible», а не «0 observed conversions» (в том числе когда у тестового варианта 0 пользователей). `_compare_to_control` теперь считает `required_n` до ветвления и выбирает причину по фактическому основанию. REQ-6 в `spec.md` расширен («не определена или насыщена»), обновлены §3.1 и запись «Недобор» в `GLOSSARY.md`. README не менялся: там уже сказано, что нулевая конверсия контроля даёт `insufficient_data`.

**Red → green:**
- `test_control_with_users_but_zero_conversions_is_insufficient_data` упал с `AssertionError: assert 'ok' == 'insufficient_data'`.
- `test_control_with_full_conversion_is_insufficient_data_with_correct_reason[100]` упал с `AssertionError: assert 'ok' == 'insufficient_data'`; `[0]` упал с `assert not True` (в причине было «0 observed conversions»).
- Реализация → `make test` 81 passed, `make test-perf` 1 passed.

**Открытые вопросы:** нет. Последствие решения, записанное в REQ-6: в эксперименте с несколькими тестовыми вариантами при 0% или 100% у контроля из семьи BH выпадают сразу все сравнения.

## 2026-12-18: скрипт-имитатор продукта `demo/simulate.py` (specs/001-demo-simulator, T1–T4)

**Что сделано:** `simulate(client, experiment_id, n_users, rates, seed)` проходит основной сценарий от лица продукта; CLI `python3 -m demo.simulate` (`--scenario`, `--users`, `--rates`, `--seed`, `--experiment-id`, `--base-url`); `make demo SCENARIO=small-business|ab|aa`; раздел «Демо» в README. API сервиса не менялось.

**Red → green:** 8 тестов `tests/test_simulator.py` упали с `ImportError: cannot import name 'simulate' from 'demo'` → реализация → 8 passed. Тест воспроизводимости CLI упал с `httpx.ConnectError: Connection refused` (CLI шёл на сервер, которого нет) → режим «своя временная база» → зелёный. Итог: `make test` 47 passed.

**Находка:** распределение по вариантам зависит от `experiment_id`. На живом сервере (уже третий эксперимент, `exp_3`) A/A-сценарий дал ложное «значимо», p = 0.029, а в тесте (чистая база, `exp_1`) — нет. Это штатные ~5% ложных срабатываний при alpha 0.05, но демо не должно от этого зависеть. Решение: без `--base-url` имитатор работает на собственной пустой базе, поэтому `make demo` всегда совпадает с тестами.

**Результаты сценариев (seed 42):** small-business — 1000 пользователей, 10% → 18%, `underpowered`, значимо, платформа видит +102% при заложенных +80% (иллюстрация завышения из ADR 0003); ab — 10 000, 10% → 13%, `ok`, значимо, +27%; aa — 10 000, 10% → 10%, `ok`, p = 0.48, не значимо.

**Открытые вопросы:** `make test` вырос с ~17 до ~44 с из-за двух сценариев по 10 000 пользователей. Если станет мешать — вынести их под отдельную метку, как perf-тест.

## 2026-12-18: платформа для малого бизнеса — MDE 20%, `underpowered`, `min_detectable_effect`, `summary` (REQ-2, REQ-10, REQ-16…18, ADR 0003)

**Зачем:** при MDE 10% платформа требовала 14 749 пользователей на группу при конверсии 10%, и малый бизнес видел бы только `insufficient_data`.

**Решения владельца проекта:** (1) MDE выбирает платформа, а не владелец эксперимента — 20%; (2) показывать, какой эффект заметен на текущих данных; (3) вариант «б» — до набора объёма p-value показывается, с предупреждением о завышенном эффекте. Подбор MDE по наблюдаемой разнице отвергнут как порочный круг (post-hoc power). Записано в ADR 0003, ADR 0002 помечен как заменённый.

**Red → green:**
- REQ-2: `test_required_sample_size_uses_20_percent_relative_mde_and_80_percent_power` упал с `assert 6507 == 1680` → `RELATIVE_MDE = 0.20` → зелёный.
- REQ-16 и REQ-10: 7 тестов (3 новых про `underpowered`, переписанный BH-тест, 3 теста `estimated_days_*` со сменой ожидаемого статуса) упали с `assert 'insufficient_data' == 'underpowered'` → реализация → зелёные.
- REQ-17 и REQ-18: 6 новых тестов упали с `KeyError: 'min_detectable_effect'` / `KeyError: 'summary'` → реализация → зелёные.
- `test_min_detectable_effect_null_is_explained_when_too_few_users_for_any_uplift` написан после кода и прошёл сразу; проверен ручной мутацией (текст предупреждения заменён → тест упал → код возвращён → зелёный).
- Итог: `make test` 38 passed, `make test-perf` 1 passed.

**Переписанные тесты:** `test_api_warns_when_sample_size_insufficient` → `test_underpowered_comparison_still_reports_p_value_and_required_size` (на 10 vs 10 пользователей теперь `underpowered` с p-value); `test_bh_family_excludes_insufficient_data_comparisons` → `test_bh_family_includes_underpowered_and_excludes_insufficient_data` (4 варианта: `ok`, `underpowered`, пустой).

**Открытые вопросы:**
- ~~Расхождение REQ-6 с кодом~~ — закрыто (см. запись «REQ-6 — 0% и 100% базовой конверсии контроля» выше, вариант A). Исходная формулировка: REQ-6 говорит, что при 0 конверсий у контроля (и пользователях в обеих группах) статус `insufficient_data`, а код считает тест (`ok`/`underpowered`) с предупреждением «proceeding with the test anyway». Тест покрывает только ветку «у контроля 0 пользователей». Нужно решить, что верно, и привести спеку или код в соответствие.
- Подглядывание (peeking): владелец, который смотрит `/results` каждый день и останавливается на первом значимом `underpowered`, завышает долю ложных открытий. Полное решение — последовательное тестирование, отдельная задача.
- `summary` и `warnings` на английском, как и остальные сообщения API. Если интерфейс будет на русском — переводить на стороне фронтенда или добавлять локализацию.

## 2026-12-18: REQ-15 — `GET /health`, `.env.example` (хвосты занятия 2)

**Что сделано:** добавлен `GET /health` → 200 `{"status": "ok"}` (liveness, без обращения к SQLite). Добавлен `.env.example` с единственной настройкой `AB_TEST_DB_PATH`; `.env` внесён в `.gitignore`; `make run` подхватывает `.env` через `uvicorn --env-file`, если файл существует.

**Тесты:** `tests/test_experiments.py::test_health_endpoint_returns_ok` — red→green подтверждён (упал с `assert 404 == 200`, стал зелёным после добавления маршрута). Полный `make test`: 29 passed. Вручную: `uvicorn --env-file` с `AB_TEST_DB_PATH` во временной папке → `/health` ответил `{"status":"ok"}`, база создалась по пути из env-файла.

**Решение:** readiness-проверка (доступность SQLite) сознательно не делается — понадобится только при деплое, если платформа её потребует.

**Открытые вопросы:** нет.

## 2026-10-30: REQ-14 — отклонение эксперимента с < 2 вариантами в POST /experiments

**Что сделано:** `POST /experiments` теперь отклоняет запрос с 400, если передано меньше двух вариантов (0 или 1). Раньше это проверялось только в `GET /experiments/{id}/results` — теперь проверка перенесена на создание, а проверка в `/results` удалена как недостижимая (создать такой эксперимент стало невозможно).

**Тесты:**
- `tests/test_experiments.py::test_create_experiment_rejects_fewer_than_two_variants` — новый тест, red→green подтверждён (упал с `201 == 400`, стал зелёным после добавления проверки в `app/main.py`).
- `tests/test_significance.py::test_single_variant_experiment_rejected_at_creation` — переписан из `test_single_variant_experiment_returns_error`, который раньше проверял отказ на `/results`; теперь проверяет отказ на `POST /experiments`.
- Полный `make test`: 28 passed.

**Решение, принятое с пользователем:** старый тест на одиночный вариант был переписан (не удалён) под новое поведение, а дублирующая проверка в `/results` удалена, а не оставлена как defensive dead code — пользователь выбрал вариант "переписать тест на POST, проверку в /results удалить".

**Открытые вопросы:** нет.

## 2026-10-30: Практика по занятию "Skills Engineering и MCP"

**Что проверялось:** три пункта практики занятия — работа SKILL.md на реальной задаче, проверка границы применения (out-of-scope), настоящий MCP-вызов.

**1. SKILL.md (`.claude/skills/ears-tdd-requirement/`).** Написан под уже существующую в проекте дисциплину: EARS-классификация → Gherkin (Дано/Когда/Тогда) → один падающий тест → реализация до green → обновление `spec.md`/`GLOSSARY.md` → запись в `CONTEXT.md` → без самостоятельного коммита. Проверен на реальной задаче (REQ-14, см. запись выше) — загрузился корректно (`Skill(ears-tdd-requirement)`), прошёл все шаги, по пути нашёл реальный конфликт с существующим тестом (`test_single_variant_experiment_returns_error` ожидал отказ на `/results`, а не на создании) и **остановился спросить**, а не угадал молча — это и есть шаг 3 скилла в деле, а не просто текст в файле.

**2. Проверка границы (out-of-scope).** В свежей сессии запрос "поправь опечатку в README.md" скилл не подхватил вообще — агент сам разобрался, что опечатки в README на самом деле нет, а есть в `project-card.md:5` ("AB-tect platform"), и исправил её напрямую, без шагов из SKILL.md и без строки `Skill(...)` в начале ответа. Подтверждает, что `description` в SKILL.md сформулирован достаточно узко и не перетягивает на себя несвязанные задачи.

**3. MCP (Context7).** Подключение заняло заметно больше, чем "просто написать `.mcp.json`", и это отдельный полезный урок:
- Первая ручная правка `.mcp.json` была валидным JSON, но Claude Code её не регистрировал — сервер не был виден ни в `/mcp`, ни в `claude mcp list`, без единой ошибки. Причина: регистрация "pending/approved" ведётся отдельно от содержимого файла и создаётся только через `claude mcp add`, а не просто чтением файла.
- Дополнительно мешало по пути: (а) истёкший логин в Claude Code, из-за которого `/login` сначала даже не показывал экран входа; (б) случайный запуск `claude mcp add` не из папки проекта — создал второй, лишний `.mcp.json` в домашней директории; (в) застрявшее состояние "approved/rejected" для этого проекта, оставшееся с первых неудачных попыток — потребовался `claude mcp reset-project-choices`, чтобы approval-экран вообще появился.
- После устранения всего этого approval-экран сработал штатно (New MCP server found → Use this and all future MCP servers in this project), `context7` подключился, и настоящий вызов подтверждён: "Called context7 2 times" — реальный `resolve-library-id` + запрос документации по `scipy.stats.chisquare`, а не текст, придуманный моделью.

**Вывод по трём типам провала из занятия (скилл не выбрался / сработал не туда / вызов только текстом):** в финальном состоянии не произошёл ни один — но по пути к рабочему MCP пришлось пройти через скрытую разновидность первого типа: сервер был в файле, но не "выбран", потому что approval-состояние для него не зарегистрировалось. Урок на будущее: если MCP-сервер не появляется в `/mcp`, первым делом проверять не синтаксис `.mcp.json` (он может быть абсолютно корректным), а именно состояние approval — `claude mcp list` из правильной директории и, при необходимости, `claude mcp reset-project-choices`.
