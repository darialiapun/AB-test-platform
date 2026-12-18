"""Layer 2, Page Object and API client: where things are on the page and in the API. No checks here."""

import httpx
from playwright.sync_api import Locator, Page


class DashboardPage:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.heading = page.get_by_role("heading", level=1)
        self.name = page.get_by_label("Название")
        self.variant_rows = page.locator(".variant")
        self.add_variant = page.get_by_role("button", name="Добавить вариант")
        self.submit = page.get_by_role("button", name="Создать эксперимент")
        self.error = page.get_by_role("alert")
        self.verdict = page.locator(".verdict")
        self.notices = page.locator(".notice.warn")
        self.details = page.locator("details", has_text="Подробности для аналитика")
        self.requests = page.locator("pre")
        self.copy = page.get_by_role("button", name="Скопировать")

    def open(self, route: str = "") -> None:
        self.page.goto(f"/#/{route}")

    def remove_button(self, row: int) -> Locator:
        return self.variant_rows.nth(row).locator("button")

    def variant_name(self, row: int) -> Locator:
        return self.variant_rows.nth(row).locator(".variant-name")

    def weight(self, row: int) -> Locator:
        return self.variant_rows.nth(row).locator(".weight")

    def cell(self, text: str) -> Locator:
        return self.page.get_by_role("cell", name=text, exact=True)


class ApiClient:
    def __init__(self, base_url: str) -> None:
        self.http = httpx.Client(base_url=base_url, trust_env=False)

    def create(self, name: str, variants: dict[str, int]) -> str:
        body = {"name": name, "variants": [{"name": n, "weight": w} for n, w in variants.items()]}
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
