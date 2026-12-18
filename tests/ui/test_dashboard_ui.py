"""REQ-20 in a real browser: the dashboard as the owner sees it (`make test-ui`)."""

import pytest
from playwright.sync_api import Dialog, expect

from tests.ui.owner import Owner

pytestmark = pytest.mark.ui


def test_owner_creates_an_experiment_and_lands_on_its_page(owner: Owner) -> None:
    owner.opens("new")
    owner.fills_in_the_form("Цвет кнопки")
    owner.submits()
    expect(owner.page.heading).to_have_text("Цвет кнопки")
    expect(owner.page.page).to_have_url(f"{owner.api.http.base_url}/#/exp_1".replace("//#", "/#"))


def test_control_and_the_last_treatment_cannot_be_removed(owner: Owner) -> None:
    owner.opens("new")
    expect(owner.page.remove_button(0)).to_be_hidden()
    expect(owner.page.remove_button(1)).to_be_hidden()
    owner.page.add_variant.click()
    expect(owner.page.remove_button(0)).to_be_hidden()
    expect(owner.page.remove_button(2)).to_be_visible()


def test_adding_a_variant_keeps_weights_typed_by_hand(owner: Owner) -> None:
    owner.opens("new")
    owner.page.weight(0).fill("80")
    owner.page.weight(1).fill("20")
    owner.page.add_variant.click()
    expect(owner.page.weight(0)).to_have_value("80")
    expect(owner.page.weight(1)).to_have_value("20")


def test_duplicate_names_are_explained_before_sending(owner: Owner) -> None:
    owner.opens("new")
    owner.fills_in_the_form("Дубликат")
    owner.page.variant_name(1).fill("control")
    owner.submits()
    expect(owner.page.error).to_have_text("Названия вариантов должны отличаться.")


def test_name_with_html_is_shown_as_text(owner: Owner) -> None:
    payload = "<img src=x onerror=alert(1)>"
    dialogs: list[str] = []

    def close(dialog: Dialog) -> None:
        dialogs.append(dialog.message)
        dialog.dismiss()

    owner.page.page.on("dialog", close)
    experiment_id = owner.has_experiment(payload)
    owner.opens(experiment_id)
    expect(owner.page.heading).to_have_text(payload)
    assert dialogs == []


def test_broken_traffic_split_hides_the_conclusion(owner: Owner) -> None:
    # The API itself assigns users correctly, so the mismatch is put into its answer.
    experiment_id = owner.has_experiment("Сломанный сплит")
    owner.page.page.route(
        "**/results?check_srm=true",
        lambda route: route.fulfill(json=_with_srm(route.fetch().json(), detected=True)),
    )
    owner.has_traffic(experiment_id, 40, {"control": 5, "treatment": 2})
    owner.opens(experiment_id)
    expect(owner.page.notices.first).to_contain_text("Вывод пока не показываем")
    expect(owner.page.verdict).to_have_count(0)


def _with_srm(results: dict[str, object], detected: bool) -> dict[str, object]:
    return {**results, "srm": {"detected": detected, "p_value": 0.00001}, "srm_warning": None}


def test_analyst_details_are_in_russian_and_show_the_srm_check(owner: Owner) -> None:
    experiment_id = owner.has_experiment("Детали")
    owner.has_traffic(experiment_id, 60, {"control": 5, "treatment": 4})
    owner.opens(experiment_id)
    owner.page.details.locator("summary").click()
    expect(owner.page.details).to_contain_text("Разделение трафика")
    expect(owner.page.details).not_to_contain_text("Cannot")
    expect(owner.page.details).not_to_contain_text("sample")
    expect(owner.page.verdict).to_contain_text("Не останавливайте тест")


def test_integration_requests_stay_available_and_fit_the_page(owner: Owner) -> None:
    experiment_id = owner.has_experiment("Подключение")
    owner.api.variant(experiment_id, "u1")  # the block used to vanish after the first user
    owner.opens(experiment_id)
    owner.page.page.get_by_text("Как подключить к продукту").click()
    expect(owner.page.copy).to_be_visible()
    overflow = owner.page.requests.evaluate("node => node.scrollWidth - node.clientWidth")
    assert overflow <= 0


@pytest.mark.parametrize("route", ["list", "results"])
def test_tables_stay_readable_on_a_phone(phone_owner: Owner, route: str) -> None:
    experiment_id = phone_owner.has_experiment("Цвет кнопки", {"control": 50, "treatment": 50})
    phone_owner.has_traffic(experiment_id, 10, {"control": 2, "treatment": 2})
    phone_owner.opens("" if route == "list" else experiment_id)
    header = phone_owner.page.page.get_by_role("columnheader").first
    # One line of text: a header squeezed to a letter per line is several times higher.
    box = header.bounding_box()
    assert box is not None and box["height"] < 60, box
    if route == "list":
        date = phone_owner.page.page.locator("tbody tr").first.locator("td").nth(2)
        lines = date.evaluate(
            "node => { const r = document.createRange(); r.selectNodeContents(node);"
            " return new Set([...r.getClientRects()].map(b => b.top)).size; }"
        )
        assert lines == 1
    page_overflow = phone_owner.page.page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert page_overflow <= 0  # the table scrolls inside its own box, not the whole page
