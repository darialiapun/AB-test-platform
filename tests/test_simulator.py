import os
import tempfile
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from demo import simulate as sim


def make_client() -> tuple[TestClient, str]:
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return TestClient(create_app(db_path)), db_path


def run_in_fresh_db(
    users: int, rates: dict[str, float], seed: int = 42
) -> tuple[dict[str, Any], dict[str, Any]]:
    client, db_path = make_client()
    try:
        experiment_id = sim.create_experiment(client, rates)
        counts = sim.simulate(client, experiment_id, users, rates, seed=seed)
        results = client.get(f"/experiments/{experiment_id}/results").json()
        return counts, results
    finally:
        os.remove(db_path)


# T1: simulator core


def test_simulate_is_deterministic_for_same_seed() -> None:
    rates = {"control": 0.3, "treatment": 0.4}
    first, _ = run_in_fresh_db(200, rates, seed=7)
    second, _ = run_in_fresh_db(200, rates, seed=7)
    assert first == second


def test_simulate_counts_match_results_endpoint() -> None:
    counts, results = run_in_fresh_db(300, {"control": 0.3, "treatment": 0.4})
    reported = {
        v["name"]: {"users": v["users"], "conversions": v["conversions"]} for v in results["variants"]
    }
    assert counts == reported
    assert sum(c["users"] for c in counts.values()) == 300


def test_create_experiment_splits_weights_evenly_and_keeps_order() -> None:
    client, db_path = make_client()
    try:
        experiment_id = sim.create_experiment(client, {"control": 0.1, "b": 0.1, "c": 0.1})
        variants = client.get(f"/experiments/{experiment_id}/results").json()["variants"]
        assert [v["name"] for v in variants] == ["control", "b", "c"]
    finally:
        os.remove(db_path)


# T2: CLI


def test_parse_rates_reads_name_value_pairs_in_order() -> None:
    assert sim.parse_rates("control=0.3,treatment=0.33") == {"control": 0.3, "treatment": 0.33}


def test_parse_rates_rejects_bad_input_with_readable_error() -> None:
    import argparse

    for bad in ("control=abc", "control=1.5,treatment=0.1", "control=0.1", "control0.1,treatment=0.2"):
        with pytest.raises(argparse.ArgumentTypeError):
            sim.parse_rates(bad)


# T3: end-to-end statistics through the real SQLite storage, one test per demo scenario


def _only_comparison(results: dict[str, Any]) -> dict[str, Any]:
    comparison: dict[str, Any] = results["significance"]["comparisons"][0]
    return comparison


def test_small_business_scenario_is_underpowered_with_summary() -> None:
    scenario = sim.SCENARIOS["small-business"]
    _, results = run_in_fresh_db(scenario["users"], scenario["rates"])
    comparison = _only_comparison(results)
    assert comparison["status"] == "underpowered"
    assert comparison["significant"] is True
    assert "statistically significant" in comparison["summary"]
    assert any("overestimated" in w for w in comparison["warnings"])


def test_ab_with_real_effect_is_significant() -> None:
    scenario = sim.SCENARIOS["ab"]
    _, results = run_in_fresh_db(scenario["users"], scenario["rates"])
    comparison = _only_comparison(results)
    assert comparison["status"] == "ok"
    assert comparison["significant"] is True


def test_aa_without_effect_is_not_significant() -> None:
    scenario = sim.SCENARIOS["aa"]
    _, results = run_in_fresh_db(scenario["users"], scenario["rates"])
    comparison = _only_comparison(results)
    assert comparison["status"] == "ok"
    assert comparison["significant"] is False


def test_cli_without_base_url_uses_fresh_db_so_output_is_reproducible(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The variant split depends on experiment_id, so against a shared server
    # the same scenario can come out differently. Without --base-url the demo
    # runs on its own empty database and always matches the tests above.
    assert sim.main(["--scenario", "small-business"]) == 0
    first = capsys.readouterr().out
    assert sim.main(["--scenario", "small-business"]) == 0
    second = capsys.readouterr().out

    assert first == second
    assert first.startswith("experiment_id: exp_1\n")
