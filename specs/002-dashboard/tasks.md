# Задачи: дашборд

План: [plan.md](plan.md).

## T1. Список экспериментов (REQ-19)

- **Вход:** таблицы `experiments` и `assignments`.
- **Выход:** `storage.list_experiments`, `GET /experiments`.
- **Проверка:** `test_list_experiments_*` в `tests/test_dashboard.py`; `make test-perf` (трогаем `app/storage.py`).
- **Граница:** `app/storage.py`, `app/schemas.py`, `app/main.py`; существующие ответы API не меняются.

## T2. Страница (REQ-20)

- **Вход:** T1 и существующие `POST /experiments`, `GET /experiments/{id}/results`.
- **Выход:** `GET /`, `app/static/`.
- **Проверка:** `test_dashboard_*` в `tests/test_dashboard.py`; `make test-ui` — сценарий в настоящем браузере (при сдаче задачи проверялся вручную).
- **Граница:** статистика и бакетинг не трогаются.

## T3. Документы

- **Вход:** готовые T1 и T2, имена их тестов.
- **Выход:** REQ-19, REQ-20 в `spec.md`, карта тестов, README, `docs/security.md`, `CONTEXT.md`.
- **Проверка:** `make check`, `make security`, `make docker-smoke`.
- **Граница:** только документы; если при описании нашлась ошибка в коде — это новая задача.
