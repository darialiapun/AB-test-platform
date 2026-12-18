"""Layer 1, facade: what the experiment owner does, in the words of spec.md. Tests talk only to this
layer and to the locators it exposes through `page`."""

from tests.ui.controller import step
from tests.ui.pages import ApiClient, DashboardPage


class Owner:
    def __init__(self, page: DashboardPage, api: ApiClient) -> None:
        self.page = page
        self.api = api

    def has_experiment(self, name: str, variants: dict[str, int] | None = None) -> str:
        with step(f"experiment «{name}» exists"):
            return self.api.create(name, variants or {"control": 50, "treatment": 50})

    def has_traffic(self, experiment_id: str, users: int, convert_every: dict[str, int]) -> None:
        """`convert_every={"control": 10}`: every 10th user of control converts."""
        with step(f"{users} users came to {experiment_id}"):
            seen: dict[str, int] = {}
            for i in range(users):
                variant = self.api.variant(experiment_id, f"u{i}")
                seen[variant] = seen.get(variant, 0) + 1
                if seen[variant] % convert_every[variant] == 0:
                    self.api.convert(experiment_id, f"u{i}")

    def opens(self, route: str = "") -> None:
        with step(f"opens #/{route}"):
            self.page.open(route)
            self.page.heading.wait_for()

    def fills_in_the_form(self, name: str) -> None:
        with step(f"names the experiment «{name}»"):
            self.page.name.fill(name)

    def submits(self) -> None:
        with step("presses «Создать эксперимент»"):
            self.page.submit.click()
