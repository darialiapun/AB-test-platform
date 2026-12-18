# Задачи: скрипт-имитатор продукта

План: [plan.md](plan.md). Каждая задача делается через TDD: сначала проверка падает по ожидаемой причине, потом реализация, потом весь `make test` зелёный.

Перед T3 нужно закрыть открытый вопрос из плана (число пользователей и базовая конверсия по умолчанию).

## T1. Ядро имитатора

- **Вход:** HTTP-клиент, `experiment_id`, `n_users`, словарь `rates` (`{"control": 0.30, "treatment": 0.33}`), `seed`.
- **Выход:** функция `simulate(client, experiment_id, n_users, rates, seed) -> dict[str, dict]` в `demo/simulate.py`: для каждого пользователя `u0..u{N-1}` вызывает `GET /experiments/{id}/variant`, с вероятностью `rates[variant]` шлёт `POST /events` с `event_type="conversion"`; возвращает счётчики `{variant: {"users": int, "conversions": int}}`.
- **Проверка:** `tests/test_simulator.py::test_simulate_is_deterministic_for_same_seed` — два прогона с одним seed в две чистые БД дают одинаковые счётчики; `test_simulate_counts_match_results_endpoint` — счётчики совпадают с `users`/`conversions` из `/results`.
- **Граница:** только `demo/__init__.py`, `demo/simulate.py`, `tests/test_simulator.py`. Код в `app/` не трогаем.

## T2. CLI

- **Вход:** аргументы `--base-url` (по умолчанию `http://127.0.0.1:8000`), `--users`, `--rates control=0.30,treatment=0.33`, `--seed`, `--experiment-id` (необязательный).
- **Выход:** `python3 -m demo.simulate ...` создаёт эксперимент (если нет `--experiment-id`, равные веса по `--rates`), прогоняет `simulate`, печатает id эксперимента и JSON ответа `/results`.
- **Проверка:** `test_cli_parses_rates` — `"control=0.3,treatment=0.33"` → `{"control": 0.3, "treatment": 0.33}`; некорректная строка (`"control=abc"`, ставка вне [0, 1]) → понятная ошибка `argparse`, не traceback.
- **Граница:** только `demo/simulate.py` и `tests/test_simulator.py`.

## T3. Сквозная проверка статистики

- **Вход:** T1 готов, решение по числу пользователей принято.
- **Выход:** два теста на реальном SQLite через `TestClient`.
- **Проверка:** `test_ab_with_real_effect_is_significant` — при заметной разнице ставок и достаточном N сравнение имеет `status="ok"` и `significant=true`; `test_aa_without_effect_is_not_significant` — при одинаковых ставках `significant=false`. Оба с фиксированным seed, поэтому не флакают.
- **Граница:** только `tests/test_simulator.py`. Если тест показывает расхождение со статистикой — это находка, её записываем в `CONTEXT.md` и решаем отдельно, `app/significance.py` в этой задаче не правим.

## T4. Демо для человека

- **Вход:** T1–T3 зелёные.
- **Выход:** цель `make demo` (запускает CLI против `make run`), раздел «Демо» в `README.md` с командой и примером ответа, запись в `CONTEXT.md`.
- **Проверка:** вручную: `make run` в одном терминале, `make demo` в другом → в выводе есть `comparisons` со `status` и `p_value`.
- **Граница:** `Makefile`, `README.md`, `CONTEXT.md`.

## Порядок и параллельность

T1 → (T2 и T3 можно параллельно: оба трогают `tests/test_simulator.py`, но разные функции; при работе двумя агентами — разные worktree и слияние по очереди) → T4.
