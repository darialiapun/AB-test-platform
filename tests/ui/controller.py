"""Layer 3, controller: the only file that knows about Playwright's browser and the test server.

Steps are named, so a failed test says which action of the owner broke, not only which selector."""

import contextlib
import socket
import threading
import time
from collections.abc import Iterator

import uvicorn
from playwright.sync_api import Browser, Page, sync_playwright

from app.main import create_app


@contextlib.contextmanager
def step(name: str) -> Iterator[None]:
    """Traceable step: the name is printed (pytest shows it on failure) and added to the error."""
    print(f"step: {name}")
    try:
        yield
    except Exception as error:
        error.add_note(f"failed at step: {name}")
        raise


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


def new_page(browser: Browser, base_url: str, width: int) -> Page:
    page = browser.new_page(base_url=base_url, viewport={"width": width, "height": 800})
    page.set_default_timeout(5000)
    return page
