"""REQ-20 in a real browser: the dashboard as the owner sees it (`make test-ui`).

Every call is inside `step("...")` with a phrase about the owner; locators and exact conditions live in
pages.py. Rules and examples: docs/testing/writing-tests.md."""

import pytest

from tests.ui.controller import step
from tests.ui.owner import Owner

pytestmark = pytest.mark.ui


def test_owner_creates_an_experiment_and_lands_on_its_page(owner: Owner) -> None:
    with step("Владелец открывает форму создания"):
        owner.form.open_form()
    with step("Вводит название эксперимента"):
        owner.form.type_name("Цвет кнопки")
    with step("Нажимает «Создать эксперимент»"):
        owner.form.submit()
    with step("Открылась страница нового эксперимента с его названием"):
        owner.results.check_heading("Цвет кнопки")
    with step("У страницы свой адрес, который можно отправить коллеге"):
        owner.results.check_address("exp_1")


def test_control_and_the_last_treatment_cannot_be_removed(owner: Owner) -> None:
    with step("Владелец открывает форму создания"):
        owner.form.open_form()
    with step("Контроль убрать нельзя"):
        owner.form.check_variant_cannot_be_removed(0)
    with step("Единственный тестовый вариант убрать нельзя"):
        owner.form.check_variant_cannot_be_removed(1)
    with step("Добавляет третий вариант"):
        owner.form.add_variant()
    with step("Контроль по-прежнему убрать нельзя"):
        owner.form.check_variant_cannot_be_removed(0)
    with step("Лишний вариант убрать можно"):
        owner.form.check_variant_can_be_removed(2)


def test_adding_a_variant_keeps_weights_typed_by_hand(owner: Owner) -> None:
    with step("Владелец открывает форму создания"):
        owner.form.open_form()
    with step("Вводит доли 80 и 20"):
        owner.form.type_weights(80, 20)
    with step("Добавляет третий вариант"):
        owner.form.add_variant()
    with step("Введённые доли не изменились"):
        owner.form.check_weights(80, 20)


def test_duplicate_names_are_explained_before_sending(owner: Owner) -> None:
    with step("Владелец открывает форму создания"):
        owner.form.open_form()
    with step("Вводит название эксперимента"):
        owner.form.type_name("Дубликат")
    with step("Называет второй вариант так же, как первый"):
        owner.form.type_variant_name(1, "control")
    with step("Нажимает «Создать эксперимент»"):
        owner.form.submit()
    with step("Видит, что исправить"):
        owner.form.check_error("Названия вариантов должны отличаться.")


def test_name_with_html_is_shown_as_text(owner: Owner) -> None:
    payload = "<img src=x onerror=alert(1)>"
    with step("Кто-то создал эксперимент с HTML в названии"):
        experiment_id = owner.product.has_experiment(payload)
    with step("Владелец открывает его результаты"):
        owner.results.open_results(experiment_id)
    with step("Название показано как текст"):
        owner.results.check_heading(payload)
    with step("Чужой код не выполнился"):
        owner.results.check_no_dialogs()


def test_broken_traffic_split_hides_the_conclusion(owner: Owner) -> None:
    with step("Эксперимент создан"):
        experiment_id = owner.product.has_experiment("Сломанный сплит")
    with step("Пользователи разделились не так, как задано"):
        owner.results.break_traffic_split()
    with step("В продукт пришли 40 пользователей"):
        owner.product.gets_users(experiment_id, 40, {"control": 5, "treatment": 2})
    with step("Владелец открывает результаты"):
        owner.results.open_results(experiment_id)
    with step("Видит предупреждение о разделении трафика"):
        owner.results.check_warning("Вывод пока не показываем")
    with step("Вывода о победителе нет"):
        owner.results.check_no_verdict()


def test_analyst_details_are_in_russian_and_show_the_srm_check(owner: Owner) -> None:
    with step("Эксперимент создан"):
        experiment_id = owner.product.has_experiment("Детали")
    with step("В продукт пришли 60 пользователей"):
        owner.product.gets_users(experiment_id, 60, {"control": 5, "treatment": 4})
    with step("Владелец открывает результаты"):
        owner.results.open_results(experiment_id)
    with step("Видит совет не останавливать тест раньше срока"):
        owner.results.check_verdict("Не останавливайте тест")
    with step("Открывает подробности для аналитика"):
        owner.results.open_details()
    with step("Видит проверку разделения трафика"):
        owner.results.check_details_contain("Разделение трафика")
    with step("Подробности переведены на русский"):
        owner.results.check_details_do_not_contain("Cannot", "sample")


def test_integration_requests_stay_available_and_fit_the_page(phone_owner: Owner) -> None:
    with step("Эксперимент создан"):
        experiment_id = phone_owner.product.has_experiment("Подключение")
    with step("Первый пользователь уже пришёл"):  # the block used to vanish after that
        phone_owner.product.gets_users(experiment_id, 1, {"control": 2, "treatment": 2})
    with step("Владелец открывает результаты на телефоне"):
        phone_owner.results.open_results(experiment_id)
    with step("Открывает инструкцию по подключению"):
        phone_owner.results.open_integration()
    with step("Запросы можно скопировать"):
        phone_owner.results.check_requests_can_be_copied()
    with step("Запросы видны целиком"):
        phone_owner.results.check_requests_fit()


def test_list_stays_readable_on_a_phone(phone_owner: Owner) -> None:
    with step("Эксперимент создан"):
        phone_owner.product.has_experiment("Цвет кнопки")
    with step("Владелец открывает список на телефоне"):
        phone_owner.list.open_list()
    with step("Шапка таблицы читается"):
        phone_owner.list.check_headers_are_not_squeezed()
    with step("Дата создания читается"):
        phone_owner.list.check_date_fits_one_line()
    with step("Страница не уезжает вбок"):
        phone_owner.list.check_page_does_not_scroll_sideways()


def test_results_stay_readable_on_a_phone(phone_owner: Owner) -> None:
    with step("Эксперимент создан"):
        experiment_id = phone_owner.product.has_experiment("Цвет кнопки")
    with step("В продукт пришли 10 пользователей"):
        phone_owner.product.gets_users(experiment_id, 10, {"control": 2, "treatment": 2})
    with step("Владелец открывает результаты на телефоне"):
        phone_owner.results.open_results(experiment_id)
    with step("Шапка таблицы читается"):
        phone_owner.results.check_headers_are_not_squeezed()
    with step("Страница не уезжает вбок"):
        phone_owner.results.check_page_does_not_scroll_sideways()
