import os
import tempfile
from typing import Any

from fastapi.testclient import TestClient

from app.main import create_app


def make_client() -> tuple[TestClient, str]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    app = create_app(db_path)
    return TestClient(app), db_path


def test_same_user_gets_same_variant_on_repeated_requests() -> None:
    client, db_path = make_client()
    try:
        response = client.post(
            "/experiments",
            json={
                "name": "button_color",
                "variants": [
                    {"name": "control", "weight": 50},
                    {"name": "treatment", "weight": 50},
                ],
            },
        )
        assert response.status_code == 201
        experiment_id = response.json()["id"]

        variants_seen = set()
        for _ in range(100):
            resp = client.get(
                f"/experiments/{experiment_id}/variant",
                params={"user_id": "u42"},
            )
            assert resp.status_code == 200
            variants_seen.add(resp.json()["variant"])

        assert len(variants_seen) == 1
    finally:
        os.remove(db_path)


def test_split_of_10000_users_matches_configured_weights() -> None:
    # spec.md §6.1 and §8: the real split over many users matches the weights.
    # Bucketing is a hash, not a random draw, so the counts are fixed for these ids;
    # the tolerance (1.5 percentage points) is what a fair split of 10 000 users stays within.
    from collections import Counter

    from app.bucketing import assign_variant

    variants: list[dict[str, Any]] = [
        {"name": "control", "weight": 70},
        {"name": "a", "weight": 20},
        {"name": "b", "weight": 10},
    ]
    counts = Counter(assign_variant(variants, f"user_{i}", "exp_1") for i in range(10_000))

    for variant in variants:
        share = counts[variant["name"]] / 10_000
        assert abs(share - variant["weight"] / 100) < 0.015, (variant["name"], share)
