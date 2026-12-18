"""Layer 3, controller: the only file that knows about Playwright's browser and the test server.

Steps are named, so a failed test says which action of the owner broke, not only which selector.
`tests/test_architecture.py` keeps Playwright inside this file."""

import contextlib
import re
import socket
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any, Literal

import uvicorn
from playwright.sync_api import Browser, Dialog, Locator, Page, expect, sync_playwright

from app.main import create_app

__all__ = ["Browser", "Element", "Screen", "chrome", "running_service", "screen", "step"]

Role = Literal["alert", "button", "columnheader"]


_depth = 0


@contextlib.contextmanager
def step(name: str) -> Iterator[None]:
    """Traceable step: printed as a tree (pytest shows it on failure) and added to the error.

    In a test the name is a phrase about the owner; in a page object, the exact thing that is checked."""
    global _depth
    print(f"{'  ' * _depth}step: {name}")
    _depth += 1
    try:
        yield
    except Exception as error:
        error.add_note(f"failed at step: {name}")
        raise
    finally:
        _depth -= 1


class Element:
    """What a page object may do with a part of the page. Nothing else of Playwright leaks out."""

    def __init__(self, locator: Locator) -> None:
        self._locator = locator

    def find(self, css: str) -> "Element":
        return Element(self._locator.locator(css))

    def nth(self, index: int) -> "Element":
        return Element(self._locator.nth(index))

    def click(self) -> None:
        self._locator.click()

    def fill(self, text: str) -> None:
        self._locator.fill(text)

    def wait(self) -> None:
        self._locator.wait_for()

    def should_have_text(self, text: str) -> None:
        expect(self._locator).to_have_text(text)

    def should_contain(self, text: str) -> None:
        expect(self._locator).to_contain_text(text)

    def should_not_contain(self, text: str) -> None:
        expect(self._locator).not_to_contain_text(text)

    def should_have_value(self, value: str) -> None:
        expect(self._locator).to_have_value(value)

    def should_be_visible(self) -> None:
        expect(self._locator).to_be_visible()

    def should_be_hidden(self) -> None:
        expect(self._locator).to_be_hidden()

    def should_be_absent(self) -> None:
        expect(self._locator).to_have_count(0)

    def height(self) -> float:
        box = self._locator.bounding_box()
        assert box is not None, "the element is not on the page"
        return box["height"]

    def lines_of_text(self) -> int:
        return int(
            self._locator.evaluate(
                "node => { const r = document.createRange(); r.selectNodeContents(node);"
                " return new Set([...r.getClientRects()].map(b => b.top)).size; }"
            )
        )

    def overflow(self) -> int:
        """Pixels of content that do not fit in width."""
        return int(self._locator.evaluate("node => node.scrollWidth - node.clientWidth"))


class Screen:
    """One browser tab. The only door from the page objects to Playwright."""

    def __init__(self, page: Page) -> None:
        self._page = page
        self.dialogs: list[str] = []
        page.on("dialog", self._close_dialog)

    def _close_dialog(self, dialog: Dialog) -> None:
        self.dialogs.append(dialog.message)
        dialog.dismiss()

    def open(self, address: str) -> None:
        self._page.goto(address)

    def should_have_address(self, ending: str) -> None:
        expect(self._page).to_have_url(re.compile(re.escape(ending) + "$"))

    def role(self, role: Role, name: str | None = None) -> Element:
        return Element(self._page.get_by_role(role, name=name))

    def heading(self) -> Element:
        return Element(self._page.get_by_role("heading", level=1))

    def label(self, text: str) -> Element:
        return Element(self._page.get_by_label(text))

    def text(self, text: str) -> Element:
        return Element(self._page.get_by_text(text))

    def css(self, selector: str) -> Element:
        return Element(self._page.locator(selector))

    def change_answer(self, address: str, change: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        """The service answers as usual, then `change` edits the answer on its way to the page."""
        self._page.route(address, lambda route: route.fulfill(json=change(route.fetch().json())))


@contextlib.contextmanager
def running_service(db_path: str) -> Iterator[str]:
    """The real service on a free port with its own database; yields its base URL."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(db_path), port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("the service did not start")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


@contextlib.contextmanager
def chrome() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        try:
            yield browser
        finally:
            browser.close()


@contextlib.contextmanager
def screen(browser: Browser, base_url: str, width: int) -> Iterator[Screen]:
    page = browser.new_page(base_url=base_url, viewport={"width": width, "height": 800})
    page.set_default_timeout(5000)
    try:
        yield Screen(page)
    finally:
        page.close()
