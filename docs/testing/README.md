# Стратегия тестирования

Что проверяется, чем, когда это запускать и чего мы сознательно не проверяем. Источник истины по поведению — `spec.md`; здесь — как мы убеждаемся, что код ему соответствует. Как писать тесты и как нельзя, с примерами, — [writing-tests.md](writing-tests.md).

## Главный риск и как он закрыт

Платформа отвечает на вопрос «стало ли лучше». Худшая ошибка — **уверенно сказать неправду**: «значимо», когда эффекта нет, или неверный p-value. Упавший сервис заметят сразу, а неверную статистику — нет. Поэтому:

- каждая статистическая формула сверяется с **независимым эталоном** (`scipy.stats`, `statsmodels`), а не сама с собой;
- A/A-сценарий имитатора (эффекта нет) обязан дать «не значимо», A/B (эффект есть) — «значимо» (`tests/test_simulator.py`);
- любое поле, которое не удалось посчитать (`null`), обязано быть объяснено в `warnings` — это проверяется и примерами, и на случайных экспериментах (Hypothesis).

## Слои проверок

| Слой | Где | Что ловит | Когда запускать | Время |
|---|---|---|---|---|
| Примеры (unit + API) | `tests/test_significance.py`, `test_srm.py`, `test_bucketing.py`, `test_experiments.py`, `test_dashboard.py`, `test_data_integrity.py` | Конкретные случаи из требований REQ-1…27 и граничные случаи (0 пользователей, 0% и 100% конверсии, один вариант) | Всегда: `make test` | ~1 мин вместе со всем ниже |
| Сверка с эталоном | там же, функции `*_matches_*_reference` | Ошибку в формуле z-test, Фишера, BH, Wald CI, хи-квадрат | `make test` | — |
| Сквозной сценарий | `tests/test_simulator.py` | Что вся цепочка (создать → вариант → событие → результат) даёт верный вывод на 10 000 пользователей | `make test` | ~30 с |
| Свойства (Hypothesis) | `tests/test_properties.py` | Ошибки на входах, которые мы не придумали: бакет вне 0–99, p-value вне [0, 1], BH уменьшает p-value, необъяснённый `null`; эксперимент, который API принял, хотя его нельзя посчитать | `make test` | — |
| Дашборд в браузере | `tests/ui/` (`make test-ui`, Playwright + установленный Chrome) | То, чего не видно из API: сломанную вёрстку на телефоне, кнопку, которая не должна быть видна, HTML в имени, вывод при сломанном сплите | После правок `app/static/`, `app/pages/`; CI | ~10 с |
| Случайные запросы к API | `tests/test_api_robustness.py` | Ответ 5xx на любой ввод: битый Unicode, управляющие символы, `NaN`, строки в 5000 символов; пропавшие заголовки | `make test` | ~3 с |
| API против своего описания | `tests/test_api_schema.py` (Schemathesis) | Ответ, которого нет в `/openapi.json`: неописанный код, другие поля, 5xx; отказ на запрос, который по описанию верный | `make test` | ~2 с |
| Слои импортов | `make imports` (import-linter, `[tool.importlinter]` в `pyproject.toml`) | Статистика знает про базу или веб, импорт вверх по слоям, новый модуль без места в слоях | `make check`, CI | ~1 с |
| Правила репозитория | `tests/test_architecture.py` | Action не по SHA, образ с `latest` или от root, выключенный или пустой тест, вызов вне шага и Playwright вне контроллера в UI-тестах | `make test` | <1 с |
| Находки мутационного тестирования | `tests/test_mutation_findings.py` | Места, где код можно было сломать незаметно (у каждого теста в комментарии — какой мутант он убивает) | `make test` | — |
| Хуки ролей агентов | `tests/test_agent_hooks.py` | Что `verifier` не может менять файлы, а `implementer` — коммитить, ставить пакеты, править собственные ограничения, ослаблять существующие тесты и читать `.env`; что хук блокирует, если не понял запрос | `make test` | — |
| Сканер секретов | `tests/test_check_secrets.py` | Токены и `.env` в коммите, токен, удалённый позже, в истории git; прямой коммит в `main`; ложные срабатывания на обычном коде | `make test` | — |
| Проверка зависимостей | `tests/test_check_dependencies.py` | Незакреплённую зависимость, пакет не из списка `APPROVED`, имя, похожее на популярный пакет (typosquatting) | `make test` | — |
| Линтер и типы | `make lint`, `make typecheck` | Неиспользуемый код, необработанный `None`, несовпадение типов | `make check`, CI | ~10 с |
| Поддерживаемость | `make mi` (`scripts/check_maintainability.py`, тесты `tests/test_check_maintainability.py`) | Файл, который стал слишком сложным для чтения: индекс поддерживаемости radon ниже 50. Сейчас минимум — `app/main.py`, 50.0. Ruff (C901) отдельно не пускает функции сложнее 10 | `make check`, CI | ~2 с |
| Песочница | `make sandbox-test`, `make sandbox-probe` (`scripts/sandbox.sh`, `sandbox/probe.py`) | Тест или код агента, которому нужна сеть или запись в репозиторий; утечку из самой песочницы (сеть, `.env`, локальная база, история git, запуск файлов из `/tmp`) | CI; перед запуском кода, который написал агент; после изменений в `sandbox/` | ~2–3 мин |
| Порядок и повторяемость | `make test-determinism` | Тесты, зависящие от порядка или от случайности | После изменений в тестах или фикстурах | ~3 мин |
| Безопасность | `make security` | Незакреплённые и неодобренные зависимости, уязвимые зависимости, опасный код, секреты в репозитории | CI (там же Semgrep по Python, JavaScript и Dockerfile) | ~30 с |
| Контейнер | `make docker-smoke` (`scripts/docker_smoke.sh`) | Образ не собирается, сервис не стартует в контейнере, основной сценарий не проходит по HTTP, процесс работает от root | CI (отдельная задача `docker`) | ~2 мин |
| Нагрузка | `make test-perf` (`tests/test_performance.py`) | `/results` медленнее 5 с на 50 000 событий (REQ-11) | Только если трогали `/results` или `app/storage.py` | ~1 мин |
| Мутационное | `python3 -m mutmut run` | Слабые тесты: изменение кода, которое ни один тест не замечает | После новой логики в статистике или бакетинге | ~15 мин |

CI (`.github/workflows/ci.yml`) запускает `lint`, `typecheck`, `imports`, `test`, `mi`, `security`, `test-ui`, Semgrep, `docker-smoke`, `sandbox-probe` и `sandbox-test` на каждый push и pull request; в `main` попадает только код с зелёными обязательными проверками (ruleset на GitHub: обязательна задача `check`; задачу `docker` владелец может сделать обязательной в Settings → Rules).

## Требования → тесты

| Требование | Тесты |
|---|---|
| REQ-1, REQ-7 — контроль = первый вариант в порядке создания | `test_variant_order_is_creation_order_not_alphabetical_or_by_volume` |
| REQ-2 — MDE 20%, power 0.80 | `test_required_sample_size_uses_20_percent_relative_mde_and_80_percent_power`, `test_required_sample_size_shrinks_when_looking_for_a_bigger_effect` (свойство) |
| REQ-3 — CI всегда Wald | `test_confidence_interval_is_wald_even_when_fisher_is_selected`, `test_wald_interval_matches_statsmodels` |
| REQ-4 — темп набора по каждому варианту | `test_estimated_days_uses_each_variants_own_rate_not_averaged`, `test_estimated_days_uses_observed_enrollment_rate` |
| REQ-5 — предупреждение о 0% конверсии | `test_zero_conversion_variant_does_not_crash_and_warns` |
| REQ-6 — контроль с 0 пользователей, 0% или 100% → `insufficient_data` | `test_control_with_zero_users_warns_with_reason_not_silently`, `test_control_with_users_but_zero_conversions_is_insufficient_data`, `test_control_with_full_conversion_is_insufficient_data_with_correct_reason` |
| REQ-8 — темп не измерим → `estimated_days_needed = null` с причиной | `test_estimated_days_is_none_when_experiment_too_young_to_measure_rate` |
| REQ-9 — статистика без округления | `test_api_returns_statistics_without_rounding`, `test_ztest_keeps_tiny_p_values_instead_of_rounding_them_to_zero` |
| REQ-10 — семья BH = `ok` + `underpowered` | `test_bh_family_includes_underpowered_and_excludes_insufficient_data`, `test_multiple_treatments_get_bh_correction`, `test_benjamini_hochberg_matches_statsmodels_reference` |
| REQ-11 — `/results` быстрее 5 с | `tests/test_performance.py` (`make test-perf`) |
| REQ-12 — SRM по запросу | `test_detect_srm_flags_large_skew_from_configured_weights`, `test_detect_srm_not_flagged_when_observed_matches_weights_within_noise`, `test_results_endpoint_includes_srm_when_check_srm_requested`, `test_results_endpoint_omits_srm_by_default` |
| REQ-13 — SRM на малых данных → `null` с причиной | `test_results_endpoint_srm_null_with_warning_when_insufficient_data`, `test_detect_srm_returns_none_when_any_expected_count_is_too_small`, `test_detect_srm_flags_a_group_that_gets_almost_no_traffic` |
| REQ-14 — меньше двух вариантов → 400 | `test_create_experiment_rejects_fewer_than_two_variants`, `test_single_variant_experiment_rejected_at_creation` |
| REQ-15 — `/health` | `test_health_endpoint_returns_ok` |
| REQ-16 — `underpowered` | `test_underpowered_comparison_still_reports_p_value_and_required_size`, `test_underpowered_significant_result_warns_effect_may_be_overestimated`, `test_not_significant_underpowered_result_has_no_overestimation_warning`, `test_underpowered_result_warns_against_stopping_at_the_first_significant_look` |
| REQ-17 — `min_detectable_effect` | `test_min_detectable_effect_*`, `test_min_detectable_effect_is_the_inverse_of_required_sample_size` (свойство) |
| REQ-18 — `summary` | `test_summary_*`, `test_summary_sentences_are_exact` |
| REQ-19 — список экспериментов | `test_list_experiments_is_empty_at_first`, `test_list_experiments_returns_newest_first_with_user_counts` |
| REQ-20 — дашборд | `test_dashboard_page_and_its_files_are_served`, `test_dashboard_forbids_inline_and_foreign_scripts`, `test_dashboard_script_never_builds_html_from_strings`, `test_dashboard_page_has_no_address_without_the_policy`; в браузере — `tests/ui/test_dashboard_ui.py` |
| REQ-21 — повтор названий, пустые названия, нулевой вес | `test_duplicate_variant_names_are_rejected`, `test_blank_names_and_empty_shares_are_rejected`, `test_any_accepted_experiment_is_sound` (свойство) |
| REQ-22 — пустой `user_id`, неизвестный `event_type` | `test_blank_user_id_is_rejected`, `test_unknown_event_type_is_rejected_instead_of_being_dropped` |
| REQ-23 — один id у эксперимента | `test_only_the_canonical_experiment_id_is_found`, `test_id_beyond_the_sqlite_integer_range_is_not_found` |
| REQ-24 — конверсия до выдачи варианта не считается | `test_conversion_before_the_assignment_does_not_count` |
| REQ-25 — Фишер по ожидаемым количествам | `test_fisher_is_chosen_by_expected_counts_not_observed_ones`, `test_fisher_threshold_is_strictly_below_five_expected_successes_and_failures` |
| REQ-26 — нечитаемые и слишком длинные названия и `user_id` | `test_unreadable_names_are_rejected`, `test_ordinary_names_are_still_accepted`, `test_names_that_look_the_same_are_duplicates`, `test_user_id_that_cannot_be_stored_is_rejected`, `test_error_does_not_repeat_the_rejected_value`, `test_no_request_breaks_the_service` (случайные запросы) |
| REQ-27 — заголовки и описанные ошибки | `test_every_response_forbids_type_guessing_and_indexing`, `test_documented_errors_match_the_real_ones`, `test_api_keeps_the_promises_of_its_description` (Schemathesis) |
| `spec.md` §6.1 — бакетинг стабилен и соответствует весам | `test_same_user_gets_same_variant_on_repeated_requests`, `test_split_of_10000_users_matches_configured_weights`, `test_bucket_is_in_range_and_deterministic` (свойство) |

## Как добавить проверку

Документ поддерживает скилл `testing-docs` (`.claude/skills/testing-docs/SKILL.md`): он собирает реальные имена тестов и проверки, обновляет карту и проверяет, что каждый названный тест существует.

1. Изменение поведения — через скилл `ears-tdd-requirement`: требование REQ-N в `spec.md`, Дано/Когда/Тогда, потом тест.
2. Тест сначала должен **упасть по ожидаемой причине**, текст падения записываем в `CONTEXT.md`. Если тест проверяет уже существующее поведение (как после mutmut), красное состояние показываем на сломанной версии кода: временно портим код, видим падение, возвращаем.
3. Новая формула — вместе с тестом против эталонной библиотеки с точностью 0.001.
4. Ослаблять или удалять существующий тест без явной причины нельзя — `verifier` такое изменение отклоняет.

## Чего сознательно не проверяем

- **Дашборд в других браузерах.** UI-тесты идут только в Chrome; Safari и Firefox не проверяются.
- **DAST и политики инфраструктуры (OPA) готовыми инструментами.** Есть случайные запросы к API и правила для образов и CI на обычных тестах, но сканера известных атак (ZAP) нет.
- **Параллельные запросы.** SQLite и один владелец; гонки при одновременной записи событий не тестируются.
- **Реальную скорость на чужом железе.** Порог perf-теста (5 с) взят с запасом над целью 2–3 с, чтобы тест не падал на медленной машине; он не входит в `make test`.
- **Хуки ролей в живой сессии.** Тесты проверяют сами скрипты; срабатывают ли хуки, зависит от Claude Code (в терминале — да, в сессии через bb — нет, см. `docs/agent-roles.md`).
- **Статистическую мощность самих тестов.** A/A и A/B сценарии используют фиксированный seed: они доказывают, что этот прогон даёт верный вывод, а не что доля ложных срабатываний равна ровно 5%.
- **Эквивалентные мутанты.** 29 выживших мутантов из 737 не меняют поведение (например, `>` → `>=` там, где равенство невозможно); тестов на них нет и быть не может.
