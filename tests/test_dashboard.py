"""REQ-19 (list of experiments) and REQ-20 (dashboard page)."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

VARIANTS = [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(str(tmp_path / "test.db")))


def _create(client: TestClient, name: str) -> str:
    response = client.post("/experiments", json={"name": name, "variants": VARIANTS})
    assert response.status_code == 201
    experiment_id: str = response.json()["id"]
    return experiment_id


def test_list_experiments_is_empty_at_first(client: TestClient) -> None:
    response = client.get("/experiments")
    assert response.status_code == 200
    assert response.json() == []


def test_list_experiments_returns_newest_first_with_user_counts(client: TestClient) -> None:
    first, second = _create(client, "first"), _create(client, "second")
    for user_id in ("u1", "u2", "u1"):  # u1 asks twice and still counts once
        assert client.get(f"/experiments/{first}/variant", params={"user_id": user_id}).status_code == 200

    response = client.get("/experiments")

    assert response.status_code == 200
    listed = response.json()
    assert [(e["id"], e["name"], e["users"]) for e in listed] == [(second, "second", 0), (first, "first", 2)]
    assert listed[0]["variants"] == VARIANTS
    assert listed[0]["status"] == "running"
    assert listed[0]["created_at"]


def test_dashboard_page_and_its_files_are_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    files = re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text)
    assert {Path(f).suffix for f in files} == {".js", ".css"}
    for file in files:
        assert client.get(file).status_code == 200, file


def test_dashboard_forbids_inline_and_foreign_scripts(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    policy = page.headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "script-src 'self';" in policy
    assert "unsafe-inline" not in policy
    assert "http" not in policy
    assert re.findall(r"<script(?![^>]*\bsrc=)", page.text) == []


def test_dashboard_script_never_builds_html_from_strings(client: TestClient) -> None:
    # Names come from users: they may only reach the page as text (CWE-79).
    script = client.get("/static/dashboard.js")
    assert script.status_code == 200
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in script.text, sink


def test_dashboard_page_has_no_address_without_the_policy(client: TestClient) -> None:
    # index.html used to lie among the static files: /static/index.html was the same page without CSP.
    assert client.get("/static/index.html").status_code == 404


def test_dashboard_asks_not_to_be_indexed(client: TestClient) -> None:
    # An internal tool without a password: search engines have nothing to do here.
    assert client.get("/").headers["x-robots-tag"] == "noindex, nofollow"
