# Как писать тесты (и как нельзя)

Правила для человека и агента. Что уже проверяется — в [README.md](README.md).

## UI-тесты: три слоя

```text
tests/ui/test_dashboard_ui.py   сценарии и проверки: что видит владелец
        │
tests/ui/owner.py               1. Фасад: действия владельца словами из spec.md («открывает», «создаёт»)
        │
tests/ui/pages.py               2. Page Object и клиент API: где что лежит на странице, без проверок
        │
tests/ui/controller.py          3. Контроллер: Chrome, запуск сервиса, именованные шаги
```

Изменилась вёрстка — правим только `pages.py`. Меняем Playwright на другой инструмент — `controller.py` и `pages.py`.

Каждое действие фасада обёрнуто в `step("...")`: имя шага печатается и добавляется к ошибке, поэтому из упавшего теста видно, на каком действии владельца он сломался.

## Примеры

### Проверяем то, что видит владелец, а не устройство страницы

```python
# ✅ Можно: действие и результат словами продукта
def test_duplicate_names_are_explained_before_sending(owner: Owner) -> None:
    owner.opens("new")
    owner.fills_in_the_form("Дубликат")
    owner.page.variant_name(1).fill("control")
    owner.submits()
    expect(owner.page.error).to_have_text("Названия вариантов должны отличаться.")
```

```python
# ❌ Нельзя: селектор в тесте, пауза наугад, проверка «что-то появилось»
def test_form(page):
    page.goto("http://127.0.0.1:8000/#/new")
    page.locator("main > form > div > div:nth-child(2) input").fill("control")
    page.locator("button").last.click()
    time.sleep(2)
    assert page.locator(".error").count() > 0
```

Сломается от любой правки вёрстки, зависит от скорости компьютера и пройдёт с любым текстом ошибки.

### Сверяем с независимым эталоном, а не с собой

```python
# ✅ Можно: ответ даёт другая библиотека
_, reference = proportions_ztest([x1, x2], [n1, n2])
assert p_value == pytest.approx(reference, rel=1e-6)
```

```python
# ❌ Нельзя: та же формула с обеих сторон, ошибка в ней останется незамеченной
assert p_value == stat_tests.two_proportion_ztest(x1, n1, x2, n2)
```

### Проверяем значение, а не тип

```python
# ✅ Можно
assert comparison["method"] == "fisher_exact"
assert comparison["significant"] is False
```

```python
# ❌ Нельзя: верно для любого ответа, в том числе неправильного
assert comparison["method"] in ("z-test", "fisher_exact")
assert isinstance(comparison["significant"], bool)
```

### Проверяем отказ целиком: код, причина, отсутствие следов

```python
# ✅ Можно
assert response.status_code == 400
assert "unique" in response.json()["detail"]
assert client.get("/experiments").json() == []
```

```python
# ❌ Нельзя: пройдёт и при падении сервиса (500), и если эксперимент всё-таки создался
assert response.status_code != 201
```

### Данные создаёт сам тест

```python
# ✅ Можно: своя пустая база на каждый тест
@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(str(tmp_path / "test.db")))
```

```python
# ❌ Нельзя: общая база. Тест зависит от порядка запуска и от того, что осталось на диске
client = TestClient(app)
assert len(client.get("/experiments").json()) == 3
```

## Данные и среды

| Слой | База | Данные | Сеть | Где идёт |
|---|---|---|---|---|
| Формулы (`test_significance.py`, `test_properties.py`) | нет | числа в тесте; случайные — Hypothesis с фиксированным зерном | нет | локально, CI, песочница |
| API (`test_data_integrity.py`, `test_srm.py`, `test_dashboard.py`) | своя временная на каждый тест | через API; прямая запись в базу — только для того, что API уже не пропускает | нет | локально, CI, песочница |
| Сквозной (`test_simulator.py`) | временная | имитатор, seed 42 | нет | локально, CI, песочница |
| UI (`tests/ui/`) | временная, настоящий сервис на свободном порту | через `ApiClient` | только `127.0.0.1` | локально (нужен Google Chrome), CI |
| Нагрузка (`test_performance.py`) | временная | 50 000 назначений и 50 000 событий одной вставкой | нет | вручную |
| Контейнер (`docker_smoke.sh`) | внутри контейнера | три запроса `curl` | порт на `127.0.0.1` | локально, CI |

Публичный сайт — не тестовая среда: автотесты на него не ходят.

## Какие кейсы не брать

Кейс, который предложил агент или человек, отбрасываем, если:

1. он не называет требование REQ-N или конкретную ошибку, которую ловит;
2. он не падает на сломанном коде (проверяем: временно портим код и смотрим);
3. ожидаемый результат взят из ответа самой программы, а не из `spec.md` или эталона;
4. он повторяет существующий тест с другими числами, не задевая новую границу;
5. он зависит от времени, порядка, сети или случайности без фиксированного зерна.
