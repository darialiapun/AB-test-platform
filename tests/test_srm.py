import os
import tempfile
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.main import create_app
from app.srm import MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST, detect_srm


def make_client() -> tuple[TestClient, str]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    app = create_app(db_path)
    return TestClient(app), db_path


def create_experiment(client: TestClient, variants: list[dict[str, Any]]) -> str:
    response = client.post("/experiments", json={"name": "exp", "variants": variants})
    assert response.status_code == 201
    return str(response.json()["id"])


def populate_assignments(db_path: str, experiment_id: str, variant: str, count: int) -> None:
    for i in range(count):
        storage.create_assignment(db_path, experiment_id, f"{variant}_user_{i}", variant)


# --- REQ-12: direct unit tests for app.srm.detect_srm ---


def test_detect_srm_flags_large_skew_from_configured_weights() -> None:
    variant_results = [
        {"name": "control", "users": 600, "conversions": 0, "conversion_rate": 0.0},
        {"name": "treatment", "users": 400, "conversions": 0, "conversion_rate": 0.0},
    ]
    weights = [50, 50]
    result = detect_srm(variant_results, weights)
    assert result is not None
    assert result["detected"] is True
    assert result["p_value"] < 0.01


def test_detect_srm_not_flagged_when_observed_matches_weights_within_noise() -> None:
    variant_results = [
        {"name": "control", "users": 520, "conversions": 0, "conversion_rate": 0.0},
        {"name": "treatment", "users": 480, "conversions": 0, "conversion_rate": 0.0},
    ]
    weights = [50, 50]
    result = detect_srm(variant_results, weights)
    assert result is not None
    assert result["detected"] is False
    assert result["p_value"] >= 0.01


# --- REQ-13: floor below which the test is not valid (expected counts, not observed) ---


def _users(*counts: int) -> list[dict[str, Any]]:
    return [
        {"name": f"v{i}", "users": n, "conversions": 0, "conversion_rate": 0.0} for i, n in enumerate(counts)
    ]


def test_detect_srm_returns_none_when_any_expected_count_is_too_small() -> None:
    floor = MIN_EXPECTED_USERS_FOR_VALID_SRM_TEST
    assert detect_srm(_users(floor, floor - 1), [50, 50]) is None  # expected 4.5 in each group
    assert detect_srm(_users(40, 5), [90, 10]) is None  # expected 4.5 in the 10% group


@pytest.mark.parametrize(("control", "treatment"), [(1000, 4), (1000, 0), (3, 100)])
def test_detect_srm_flags_a_group_that_gets_almost_no_traffic(control: int, treatment: int) -> None:
    # The worst routing bug must not switch the check off: the expected counts are large.
    result = detect_srm(_users(control, treatment), [50, 50])
    assert result is not None
    assert result["detected"] is True


def test_zero_weight_variant_does_not_switch_srm_off_for_the_others() -> None:
    # Such experiments can no longer be created (REQ-21), but the database may hold old ones.
    result = detect_srm(_users(600, 400, 0), [50, 50, 0])
    assert result == detect_srm(_users(600, 400), [50, 50])
    assert result is not None and result["detected"] is True


def test_users_in_a_zero_weight_variant_are_a_mismatch() -> None:
    assert detect_srm(_users(50, 50, 1), [50, 50, 0]) == {"detected": True, "p_value": 0.0}


# --- API-level tests wiring REQ-12 / REQ-13 into /results ---


def test_results_endpoint_includes_srm_when_check_srm_requested() -> None:
    client, db_path = make_client()
    try:
        experiment_id = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate_assignments(db_path, experiment_id, "control", 600)
        populate_assignments(db_path, experiment_id, "treatment", 400)

        resp = client.get(f"/experiments/{experiment_id}/results", params={"check_srm": True})
        assert resp.status_code == 200
        body = resp.json()
        assert body["srm"] is not None
        assert body["srm"]["detected"] is True
        assert body["srm_warning"] is None
    finally:
        os.remove(db_path)


def test_results_endpoint_srm_null_with_warning_when_insufficient_data() -> None:
    client, db_path = make_client()
    try:
        experiment_id = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate_assignments(db_path, experiment_id, "control", 3)
        populate_assignments(db_path, experiment_id, "treatment", 4)

        resp = client.get(f"/experiments/{experiment_id}/results", params={"check_srm": True})
        assert resp.status_code == 200
        body = resp.json()
        assert body["srm"] is None
        assert body["srm_warning"] is not None
        assert "valid" in body["srm_warning"].lower()
    finally:
        os.remove(db_path)


def test_results_endpoint_omits_srm_by_default() -> None:
    client, db_path = make_client()
    try:
        experiment_id = create_experiment(
            client, [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
        )
        populate_assignments(db_path, experiment_id, "control", 3)
        populate_assignments(db_path, experiment_id, "treatment", 3)

        resp = client.get(f"/experiments/{experiment_id}/results")
        assert resp.status_code == 200
        body = resp.json()
        assert body["srm"] is None
        assert body["srm_warning"] is None
    finally:
        os.remove(db_path)
