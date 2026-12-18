from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.ui.controller import Browser, chrome, running_service, screen
from tests.ui.owner import Owner
from tests.ui.pages import ApiClient

DESKTOP, PHONE = 1280, 375


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with chrome() as instance:
        yield instance


@pytest.fixture
def base_url(tmp_path: Path) -> Iterator[str]:
    with running_service(str(tmp_path / "ui.db")) as url:
        yield url


def _owner(browser: Browser, base_url: str, width: int) -> Iterator[Owner]:
    with screen(browser, base_url, width) as tab:
        yield Owner(tab, ApiClient(base_url))


@pytest.fixture
def owner(browser: Browser, base_url: str) -> Iterator[Owner]:
    yield from _owner(browser, base_url, DESKTOP)


@pytest.fixture
def phone_owner(browser: Browser, base_url: str) -> Iterator[Owner]:
    yield from _owner(browser, base_url, PHONE)
