"""REQ-21…24: what the API refuses and which events count.

Every case here used to be accepted silently and made /results lie to the owner."""

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

VARIANTS = [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]


@pytest.fixture
def db_path(tmp_path: Path) -> str:
    return str(tmp_path / "test.db")


@pytest.fixture
def client(db_path: str) -> TestClient:
    return TestClient(create_app(db_path))


def _create(client: TestClient) -> str:
    response = client.post("/experiments", json={"name": "exp", "variants": VARIANTS})
    assert response.status_code == 201
    experiment_id: str = response.json()["id"]
    return experiment_id


# --- REQ-21: experiment definition ----------------------------------------------


@pytest.mark.parametrize("second_name", ["control", " control "])
def test_duplicate_variant_names_are_rejected(client: TestClient, second_name: str) -> None:
    variants = [{"name": "control", "weight": 50}, {"name": second_name, "weight": 50}]
    response = client.post("/experiments", json={"name": "exp", "variants": variants})
    assert response.status_code == 400
    assert "unique" in response.json()["detail"]
    assert client.get("/experiments").json() == []


@pytest.mark.parametrize(
    ("name", "variants"),
    [
        ("", VARIANTS),
        ("   ", VARIANTS),
        ("exp", [{"name": "", "weight": 50}, {"name": "b", "weight": 50}]),
        ("exp", [{"name": " ", "weight": 50}, {"name": "b", "weight": 50}]),
        ("exp", [{"name": "a", "weight": 100}, {"name": "b", "weight": 0}]),
        ("exp", [{"name": "a", "weight": 50}, {"name": "b", "weight": 50}, {"name": "c", "weight": 0}]),
        ("exp", [{"name": "a", "weight": 110}, {"name": "b", "weight": -10}]),
    ],
)
def test_blank_names_and_empty_shares_are_rejected(
    client: TestClient, name: str, variants: list[dict[str, object]]
) -> None:
    response = client.post("/experiments", json={"name": name, "variants": variants})
    assert response.status_code == 422
    assert client.get("/experiments").json() == []


@pytest.mark.parametrize("weights", [(50, 49), (60, 50)])
def test_weights_that_do_not_sum_to_100_are_rejected(client: TestClient, weights: tuple[int, int]) -> None:
    variants = [{"name": "a", "weight": weights[0]}, {"name": "b", "weight": weights[1]}]
    response = client.post("/experiments", json={"name": "exp", "variants": variants})
    assert response.status_code == 400
    assert "100" in response.json()["detail"]


def test_experiment_stored_before_the_checks_can_still_be_read(client: TestClient, db_path: str) -> None:
    # The public database already holds whatever the old API accepted: reading must not break.
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO experiments (name, variants, created_at, status) VALUES (?, ?, ?, ?)",
            (
                "",
                '[{"name": "a", "weight": 100}, {"name": "", "weight": 0}]',
                "2026-12-18T00:00:00+00:00",
                "running",
            ),
        )
    assert client.get("/experiments").status_code == 200
    assert client.get("/experiments/exp_1/results", params={"check_srm": True}).status_code == 200


# --- REQ-22: users and events -----------------------------------------------------


@pytest.mark.parametrize("user_id", ["", "  "])
def test_blank_user_id_is_rejected(client: TestClient, user_id: str) -> None:
    experiment_id = _create(client)
    variant = client.get(f"/experiments/{experiment_id}/variant", params={"user_id": user_id})
    event = client.post(
        "/events", json={"experiment_id": experiment_id, "user_id": user_id, "event_type": "conversion"}
    )
    assert (variant.status_code, event.status_code) == (422, 422)


@pytest.mark.parametrize("event_type", ["conversoin", "Conversion", ""])
def test_unknown_event_type_is_rejected_instead_of_being_dropped(client: TestClient, event_type: str) -> None:
    experiment_id = _create(client)
    event = {"experiment_id": experiment_id, "user_id": "u1", "event_type": event_type}
    response = client.post("/events", json=event)
    assert response.status_code == 422
    assert "conversion" in response.text


# --- REQ-23: one experiment has exactly one id --------------------------------------


@pytest.mark.parametrize(
    "alias", ["exp_01", "exp_+1", "exp_ 1", "exp_1_0", "exp_١", "1", "exp_", "exp_9" * 9]
)
def test_only_the_canonical_experiment_id_is_found(client: TestClient, alias: str) -> None:
    for _ in range(10):  # exp_1 ... exp_10: every alias above would resolve to one of them
        _create(client)
    event = {"experiment_id": alias, "user_id": "u1", "event_type": "conversion"}
    statuses = [
        client.get(f"/experiments/{alias}/variant", params={"user_id": "u1"}).status_code,
        client.get(f"/experiments/{alias}/results").status_code,
        client.post("/events", json=event).status_code,
    ]
    assert statuses == [404, 404, 404]


def test_an_experiment_that_was_never_created_is_not_found(client: TestClient) -> None:
    event = {"experiment_id": "exp_1", "user_id": "u1", "event_type": "conversion"}
    statuses = [
        client.get("/experiments/exp_1/variant", params={"user_id": "u1"}).status_code,
        client.get("/experiments/exp_1/results").status_code,
        client.post("/events", json=event).status_code,
    ]
    assert statuses == [404, 404, 404]


def test_id_beyond_the_sqlite_integer_range_is_not_found(client: TestClient) -> None:
    assert client.get("/experiments/exp_99999999999999999999/results").status_code == 404


# --- REQ-24: only conversions after the assignment count -----------------------------


def test_conversion_before_the_assignment_does_not_count(client: TestClient) -> None:
    experiment_id = _create(client)
    conversion = {"experiment_id": experiment_id, "user_id": "u1", "event_type": "conversion"}

    assert client.post("/events", json=conversion).status_code == 201  # has not seen any variant yet
    assert client.get(f"/experiments/{experiment_id}/variant", params={"user_id": "u1"}).status_code == 200
    before = client.get(f"/experiments/{experiment_id}/results").json()["variants"]
    assert client.post("/events", json=conversion).status_code == 201
    after = client.get(f"/experiments/{experiment_id}/results").json()["variants"]

    assert sum(v["conversions"] for v in before) == 0
    assert sum(v["conversions"] for v in after) == 1


# --- storage under load ----------------------------------------------------------------


def test_events_are_looked_up_by_index_and_writers_do_not_block_readers(
    client: TestClient, db_path: str
) -> None:
    with sqlite3.connect(db_path) as conn:
        plan = " ".join(
            row[3]
            for row in conn.execute(
                "EXPLAIN QUERY PLAN SELECT COUNT(*) FROM assignments a JOIN events e "
                "ON e.experiment_id = a.experiment_id AND e.user_id = a.user_id "
                "WHERE a.experiment_id = 'exp_1' AND e.event_type = 'conversion'"
            )
        )
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert "SCAN e" not in plan
    assert "idx_events" in plan
    assert journal == "wal"
