# Задачи: скрипт-имитатор продукта

План: [plan.md](plan.md). Каждая задача делается через TDD: сначала проверка падает по ожидаемой причине, потом реализация, потом весь `make test` зелёный.

Сценарии демо и их числа — в разделе «Сценарии демо» плана.

## T1. Ядро имитатора

- **Вход:** HTTP-клиент, `experiment_id`, `n_users`, словарь `rates` (`{"control": 0.30, "treatment": 0.33}`), `seed`.
- **Выход:** функция `simulate(client, experiment_id, n_users, rates, seed) -> dict[str, dict]` в `demo/simulate.py`: для каждого пользователя `u0..u{N-1}` вызывает `GET /experiments/{id}/variant`, с вероятностью `rates[variant]` шлёт `POST /events` с `event_type="conversion"`; возвращает счётчики `{variant: {"users": int, "conversions": int}}`.
- **Проверка:** `tests/test_simulator.py::test_simulate_is_deterministic_for_same_seed` — два прогона с одним seed в две чистые БД дают одинаковые счётчики; `test_simulate_counts_match_results_endpoint` — счётчики совпадают с `users`/`conversions` из `/results`.
- **Граница:** только `demo/__init__.py`, `demo/simulate.py`, `tests/test_simulator.py`. Код в `app/` не трогаем.

## T2. CLI

- **Вход:** аргументы `--base-url` (необязательный; без него — своя временная база), `--users`, `--rates control=0.30,treatment=0.33`, `--seed`, `--experiment-id` (необязательный).
- **Выход:** `python3 -m demo.simulate ...` создаёт эксперимент (если нет `--experiment-id`, равные веса по `--rates`), прогоняет `simulate`, печатает id эксперимента и JSON ответа `/results`.
- **Проверка:** `test_cli_parses_rates` — `"control=0.3,treatment=0.33"` → `{"control": 0.3, "treatment": 0.33}`; некорректная строка (`"control=abc"`, ставка вне [0, 1]) → понятная ошибка `argparse`, не traceback.
- **Граница:** только `demo/simulate.py` и `tests/test_simulator.py`.

## T3. Сквозная проверка статистики

- **Вход:** T1 готов.
- **Выход:** три теста на реальном SQLite через `TestClient`.
- **Проверка:** по одному тесту на каждый сценарий из плана: `test_small_business_scenario_is_underpowered_with_summary`, `test_ab_with_real_effect_is_significant` (`status="ok"`, `significant=true`), `test_aa_without_effect_is_not_significant` (`significant=false`). Все три с фиксированным seed, поэтому не флакают.
- **Граница:** только `tests/test_simulator.py`. Если тест показывает расхождение со статистикой — это находка, её записываем в `CONTEXT.md` и решаем отдельно, `app/significance.py` в этой задаче не правим.

## T4. Демо для человека

- **Вход:** T1–T3 зелёные.
- **Выход:** цель `make demo SCENARIO=...` (без сервера, на чистой временной базе; против `make run` — через `--base-url`), раздел «Демо» в `README.md` с командой и примером ответа, запись в `CONTEXT.md`.
- **Проверка:** `test_cli_without_base_url_uses_fresh_db_so_output_is_reproducible`; вручную — `make demo` для трёх сценариев и прогон против живого сервера через `--base-url`.
- **Граница:** `Makefile`, `README.md`, `CONTEXT.md`.

## Порядок и параллельность

T1 → (T2 и T3 можно параллельно: оба трогают `tests/test_simulator.py`, но разные функции; при работе двумя агентами — разные worktree и слияние по очереди) → T4.

## Статус

T1–T4 сделаны 2026-12-18, см. `CONTEXT.md`.
