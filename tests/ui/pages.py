"""Layer 2, Page Objects and the API client: where things are on each screen and what is checked there.

Every check sits right under a technical step that names the exact condition, so a check that does not
match its description is visible in review. Only `Screen` and `Element` from the controller are used."""

from typing import Any

import httpx

from tests.ui.controller import Screen, step


class DashboardScreen:
    """What all three screens share."""

    def __init__(self, screen: Screen) -> None:
        self.screen = screen

    def open(self, route: str) -> None:
        with step(f"go to /#/{route} and wait for the heading"):
            self.screen.open(f"/#/{route}")
            self.screen.heading().wait()

    def check_heading(self, text: str) -> None:
        with step(f"h1 has exactly the text «{text}»"):
            self.screen.heading().should_have_text(text)

    def check_headers_are_not_squeezed(self) -> None:
        # A header squeezed to a letter per line is several times higher than one line of text.
        with step("the first column header is lower than 60 px"):
            height = self.screen.role("columnheader").nth(0).height()
            assert height < 60, height

    def check_page_does_not_scroll_sideways(self) -> None:
        # A wide table scrolls inside its own box.
        with step("the page is not wider than the window"):
            assert self.screen.css("html").overflow() <= 0


class ListScreen(DashboardScreen):
    def open_list(self) -> None:
        self.open("")

    def check_date_fits_one_line(self) -> None:
        with step("the date of the first experiment takes one line"):
            assert self.screen.css("tbody tr").nth(0).find("td").nth(2).lines_of_text() == 1


class FormScreen(DashboardScreen):
    def open_form(self) -> None:
        self.open("new")

    def type_name(self, name: str) -> None:
        with step(f"fill the field «Название» with «{name}»"):
            self.screen.label("Название").fill(name)

    def type_variant_name(self, row: int, name: str) -> None:
        with step(f"fill the name of variant {row} with «{name}»"):
            self.screen.css(".variant").nth(row).find(".variant-name").fill(name)

    def type_weights(self, *weights: int) -> None:
        for row, weight in enumerate(weights):
            with step(f"fill the share of variant {row} with {weight}"):
                self.screen.css(".variant").nth(row).find(".weight").fill(str(weight))

    def add_variant(self) -> None:
        with step("click the button «Добавить вариант»"):
            self.screen.role("button", "Добавить вариант").click()

    def submit(self) -> None:
        with step("click the button «Создать эксперимент»"):
            self.screen.role("button", "Создать эксперимент").click()

    def check_weights(self, *weights: int) -> None:
        for row, weight in enumerate(weights):
            with step(f"the share of variant {row} has the value {weight}"):
                self.screen.css(".variant").nth(row).find(".weight").should_have_value(str(weight))

    def check_variant_can_be_removed(self, row: int) -> None:
        with step(f"the button «Убрать» of variant {row} is visible"):
            self.screen.css(".variant").nth(row).find("button").should_be_visible()

    def check_variant_cannot_be_removed(self, row: int) -> None:
        with step(f"the button «Убрать» of variant {row} is hidden"):
            self.screen.css(".variant").nth(row).find("button").should_be_hidden()

    def check_error(self, text: str) -> None:
        with step(f"the alert has exactly the text «{text}»"):
            self.screen.role("alert").should_have_text(text)


class ResultsScreen(DashboardScreen):
    def open_results(self, experiment_id: str) -> None:
        self.open(experiment_id)

    def break_traffic_split(self) -> None:
        # The API itself assigns users correctly, so the mismatch is put into its answer.
        def with_srm(results: dict[str, Any]) -> dict[str, Any]:
            return {**results, "srm": {"detected": True, "p_value": 0.00001}, "srm_warning": None}

        with step("replace `srm` in the answer of /results with a detected mismatch"):
            self.screen.change_answer("**/results?check_srm=true", with_srm)

    def open_details(self) -> None:
        with step("click «Подробности для аналитика»"):
            self.screen.text("Подробности для аналитика").click()

    def open_integration(self) -> None:
        with step("click «Как подключить к продукту»"):
            self.screen.text("Как подключить к продукту").click()

    def check_address(self, experiment_id: str) -> None:
        with step(f"the address ends with /#/{experiment_id}"):
            self.screen.should_have_address(f"/#/{experiment_id}")

    def check_no_dialogs(self) -> None:
        with step("the page opened no dialogs"):
            assert self.screen.dialogs == []

    def check_warning(self, text: str) -> None:
        with step(f"the first warning contains «{text}»"):
            self.screen.css(".notice.warn").nth(0).should_contain(text)

    def check_verdict(self, text: str) -> None:
        with step(f"the conclusion contains «{text}»"):
            self.screen.css(".verdict").should_contain(text)

    def check_no_verdict(self) -> None:
        with step("there is no conclusion on the page"):
            self.screen.css(".verdict").should_be_absent()

    def check_details_contain(self, text: str) -> None:
        with step(f"the details contain «{text}»"):
            self.screen.css('details:has-text("Подробности для аналитика")').should_contain(text)

    def check_details_do_not_contain(self, *words: str) -> None:
        for word in words:
            with step(f"the details do not contain «{word}»"):
                self.screen.css('details:has-text("Подробности для аналитика")').should_not_contain(word)

    def check_requests_can_be_copied(self) -> None:
        with step("the button «Скопировать» is visible"):
            self.screen.role("button", "Скопировать").should_be_visible()

    def check_requests_fit(self) -> None:
        with step("the block with requests has no horizontal overflow"):
            assert self.screen.css("pre").overflow() <= 0


class ApiClient:
    def __init__(self, base_url: str) -> None:
        self.http = httpx.Client(base_url=base_url, trust_env=False)

    def create(self, name: str, variants: dict[str, int]) -> str:
        body = {"name": name, "variants": [{"name": n, "weight": w} for n, w in variants.items()]}
        with step(f"POST /experiments {variants}"):
            response = self.http.post("/experiments", json=body)
            response.raise_for_status()
        return str(response.json()["id"])

    def variant(self, experiment_id: str, user_id: str) -> str:
        response = self.http.get(f"/experiments/{experiment_id}/variant", params={"user_id": user_id})
        response.raise_for_status()
        return str(response.json()["variant"])

    def convert(self, experiment_id: str, user_id: str) -> None:
        event = {"experiment_id": experiment_id, "user_id": user_id, "event_type": "conversion"}
        self.http.post("/events", json=event).raise_for_status()
