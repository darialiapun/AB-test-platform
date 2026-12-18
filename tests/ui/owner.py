"""Layer 1, facade: the owner of the experiment, the three screens they see and their product.

A test calls it only inside `step("...")`, whose text is a phrase about the owner from spec.md."""

from tests.ui.controller import Screen
from tests.ui.pages import ApiClient, FormScreen, ListScreen, ResultsScreen


class Product:
    """The owner's product: it asks for variants and sends conversions."""

    def __init__(self, api: ApiClient) -> None:
        self.api = api

    def has_experiment(self, name: str) -> str:
        return self.api.create(name, {"control": 50, "treatment": 50})

    def gets_users(self, experiment_id: str, users: int, convert_every: dict[str, int]) -> None:
        """`convert_every={"control": 10}`: every 10th user of control converts."""
        seen: dict[str, int] = {}
        for i in range(users):
            variant = self.api.variant(experiment_id, f"u{i}")
            seen[variant] = seen.get(variant, 0) + 1
            if seen[variant] % convert_every[variant] == 0:
                self.api.convert(experiment_id, f"u{i}")


class Owner:
    def __init__(self, screen: Screen, api: ApiClient) -> None:
        self.product = Product(api)
        self.list = ListScreen(screen)
        self.form = FormScreen(screen)
        self.results = ResultsScreen(screen)
