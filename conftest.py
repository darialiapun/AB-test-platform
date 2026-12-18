import pytest
from hypothesis import settings

# Derandomized: Hypothesis draws the same examples on every run, so the suite
# is deterministic (lesson 7). No example database, so no hidden state on disk.
settings.register_profile("deterministic", derandomize=True, database=None, deadline=None)
settings.load_profile("deterministic")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--reverse",
        action="store_true",
        help="run tests in reverse order (determinism check: no test may depend on another's side effects)",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--reverse"):
        items.reverse()
