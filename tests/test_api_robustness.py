"""REQ-26, REQ-27: whatever a client sends, the service answers with a reason and never breaks.

The random part plays the role of an API fuzzer: it sends text nobody would type by hand
(broken Unicode, control and invisible characters, very long strings, wrong types) to every endpoint."""

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from app.main import create_app

VARIANTS = [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
HALF_OF_AN_EMOJI = "\ud83d"  # valid in JSON as an escape, impossible to store as UTF-8


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(str(tmp_path / "test.db")), raise_server_exceptions=False)


def _post(client: TestClient, url: str, body: object) -> Any:
    # json.dumps escapes broken Unicode the way a real client would; httpx's json= refuses to send it.
    return client.post(url, content=json.dumps(body), headers={"Content-Type": "application/json"})


# --- REQ-26: text that cannot be stored or read ---------------------------------------


@pytest.mark.parametrize(
    "name",
    [HALF_OF_AN_EMOJI, "a\x00b", "line\nbreak", "\u200b", "x" * 201],
    ids=["broken unicode", "zero byte", "line break", "invisible", "too long"],
)
def test_unreadable_names_are_rejected(client: TestClient, name: str) -> None:
    variant = {"name": name, "weight": 50}
    as_experiment = _post(client, "/experiments", {"name": name, "variants": VARIANTS})
    as_variant = _post(client, "/experiments", {"name": "exp", "variants": [VARIANTS[0], variant]})
    assert (as_experiment.status_code, as_variant.status_code) == (422, 422)
    assert as_experiment.json()["detail"][0]["loc"] == ["body", "name"]
    assert client.get("/experiments").json() == []


@pytest.mark.parametrize("name", ["Цвет кнопки", "👨‍👩‍👧 семья", "x" * 200, "!"])
def test_ordinary_names_are_still_accepted(client: TestClient, name: str) -> None:
    assert _post(client, "/experiments", {"name": name, "variants": VARIANTS}).status_code == 201


def test_names_that_look_the_same_are_duplicates(client: TestClient) -> None:
    variants = [{"name": "кнопка", "weight": 50}, {"name": "кнопка\u200b", "weight": 50}]
    response = _post(client, "/experiments", {"name": "exp", "variants": variants})
    assert response.status_code == 400
    assert "unique" in response.json()["detail"]


@pytest.mark.parametrize("user_id", [HALF_OF_AN_EMOJI, "x" * 201], ids=["broken unicode", "too long"])
def test_user_id_that_cannot_be_stored_is_rejected(client: TestClient, user_id: str) -> None:
    _post(client, "/experiments", {"name": "exp", "variants": VARIANTS})
    event = {"experiment_id": "exp_1", "user_id": user_id, "event_type": "conversion"}
    assert _post(client, "/events", event).status_code == 422


def test_error_does_not_repeat_the_rejected_value(client: TestClient) -> None:
    event = {"experiment_id": "exp_1", "user_id": "ivan@example.com", "event_type": "oops"}
    response = _post(client, "/events", event)
    assert response.status_code == 422
    assert "oops" not in response.text
    assert "'conversion'" in response.json()["detail"][0]["msg"]


# --- random requests to every endpoint --------------------------------------------------

known_bad_text = st.sampled_from([HALF_OF_AN_EMOJI, "\x00", "\u200b", "\u202e", " ", "", "x" * 5000])
any_text = st.one_of(known_bad_text, st.text(st.characters(exclude_categories=()), max_size=30))
anything = st.one_of(any_text, st.none(), st.booleans(), st.integers(), st.floats())
variant_bodies = st.fixed_dictionaries({"name": anything, "weight": st.one_of(st.just(50), anything)})
experiment_bodies = st.fixed_dictionaries(
    {"name": anything, "variants": st.lists(variant_bodies, max_size=4)}
)
event_bodies = st.fixed_dictionaries(
    {
        "experiment_id": st.one_of(st.just("exp_1"), anything),
        "user_id": anything,
        "event_type": st.one_of(st.just("conversion"), anything),
    }
)


@given(experiment_bodies, event_bodies, st.text(max_size=30))
def test_no_request_breaks_the_service(experiment: dict[str, Any], event: dict[str, Any], text: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        client = TestClient(create_app(f"{folder}/t.db"), raise_server_exceptions=False)
        _post(client, "/experiments", {"name": "exp", "variants": VARIANTS})
        responses = [
            _post(client, "/experiments", experiment),
            _post(client, "/events", event),
            client.get("/experiments/exp_1/variant", params={"user_id": text}),
            client.get("/experiments/exp_1/results", params={"check_srm": text}),
            client.get("/experiments"),
            client.get("/experiments/exp_1/results"),
        ]
    assert [r.status_code for r in responses if r.status_code >= 500] == []
    assert [r.status_code for r in responses[-2:]] == [200, 200]  # nothing it accepted spoils the reading


# --- REQ-27: headers ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "path", ["/", "/static/dashboard.js", "/health", "/experiments", "/experiments/exp_9/results"]
)
def test_every_response_forbids_type_guessing_and_indexing(client: TestClient, path: str) -> None:
    headers = client.get(path).headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Robots-Tag"] == "noindex, nofollow"
    assert headers["Referrer-Policy"] == "no-referrer"


def test_documented_errors_match_the_real_ones(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "400" in paths["/experiments"]["post"]["responses"]
    for path, method in [
        ("/experiments/{experiment_id}/variant", "get"),
        ("/experiments/{experiment_id}/results", "get"),
        ("/events", "post"),
    ]:
        assert "404" in paths[path][method]["responses"], path
