"""Product simulator: walks the platform's main scenario on behalf of a product.

Creates an experiment, asks the platform for a variant for N users, sends a
conversion event with the given probability per variant, and prints /results.
Without --base-url it runs in-process on its own empty temporary database,
so a scenario always gives the same output. With --base-url it talks to a
running service (`make run`).

    python3 -m demo.simulate --scenario small-business
    python3 -m demo.simulate --users 2000 --rates control=0.10,treatment=0.12
    python3 -m demo.simulate --scenario ab --base-url http://127.0.0.1:8000
"""

import argparse
import contextlib
import json
import os
import random
import sys
import tempfile
from collections.abc import Iterator
from typing import Any

import httpx

# Demo scenarios, see specs/001-demo-simulator/plan.md. Each one shows a
# different behaviour of /results with the default seed.
SCENARIOS: dict[str, dict[str, Any]] = {
    # Small product, big effect: test already significant, but underpowered.
    "small-business": {"users": 1000, "rates": {"control": 0.10, "treatment": 0.18}},
    # Enough users and a real effect: status ok, significant.
    "ab": {"users": 10000, "rates": {"control": 0.10, "treatment": 0.13}},
    # A/A test, no effect: status ok, not significant.
    "aa": {"users": 10000, "rates": {"control": 0.10, "treatment": 0.10}},
}

DEFAULT_SEED = 42


def parse_rates(text: str) -> dict[str, float]:
    """'control=0.1,treatment=0.12' -> {'control': 0.1, 'treatment': 0.12}.
    Order is kept: the first variant is the control."""
    rates: dict[str, float] = {}
    for part in text.split(","):
        name, sep, value = part.strip().partition("=")
        if not sep or not name:
            raise argparse.ArgumentTypeError(f"expected name=rate, got '{part}'")
        try:
            rate = float(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"rate for '{name}' is not a number: '{value}'") from None
        if not 0 <= rate <= 1:
            raise argparse.ArgumentTypeError(f"rate for '{name}' must be between 0 and 1, got {rate}")
        rates[name] = rate
    if len(rates) < 2:
        raise argparse.ArgumentTypeError("at least two variants are needed (control first)")
    return rates


def create_experiment(client: httpx.Client, rates: dict[str, float], name: str = "demo") -> str:
    """Create an experiment with the variants from `rates`, in order, with
    weights split as evenly as integers allow (the remainder goes to the first)."""
    names = list(rates)
    base, remainder = divmod(100, len(names))
    variants = [{"name": n, "weight": base + (remainder if i == 0 else 0)} for i, n in enumerate(names)]
    response = client.post("/experiments", json={"name": name, "variants": variants})
    response.raise_for_status()
    return str(response.json()["id"])


def simulate(
    client: httpx.Client,
    experiment_id: str,
    n_users: int,
    rates: dict[str, float],
    seed: int = DEFAULT_SEED,
) -> dict[str, dict[str, int]]:
    """Users u0..u{n-1} get a variant from the platform and convert with
    probability rates[variant]. Returns {variant: {"users": .., "conversions": ..}}."""
    # Seeded on purpose: the demo must be reproducible, not unpredictable (not used for security).
    rng = random.Random(seed)  # nosec B311
    counts = {name: {"users": 0, "conversions": 0} for name in rates}
    for i in range(n_users):
        user_id = f"u{i}"
        response = client.get(f"/experiments/{experiment_id}/variant", params={"user_id": user_id})
        response.raise_for_status()
        variant = response.json()["variant"]
        counts[variant]["users"] += 1
        if rng.random() < rates[variant]:
            event = client.post(
                "/events",
                json={"experiment_id": experiment_id, "user_id": user_id, "event_type": "conversion"},
            )
            event.raise_for_status()
            counts[variant]["conversions"] += 1
    return counts


@contextlib.contextmanager
def _client(base_url: str | None) -> Iterator[httpx.Client]:
    if base_url:
        with httpx.Client(base_url=base_url, timeout=30) as client:
            yield client
        return

    from fastapi.testclient import TestClient

    from app.main import create_app

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        with TestClient(create_app(db_path)) as client:
            yield client
    finally:
        os.remove(db_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--base-url",
        help="URL of a running service; without it the demo runs on its own fresh database",
    )
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), help="ready-made demo scenario")
    parser.add_argument("--users", type=int, help="number of simulated users")
    parser.add_argument("--rates", type=parse_rates, help="conversion rate per variant, control first")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--experiment-id", help="add users to an existing experiment instead of creating one")
    args = parser.parse_args(argv)

    if args.scenario:
        users = args.users or SCENARIOS[args.scenario]["users"]
        rates = args.rates or SCENARIOS[args.scenario]["rates"]
    elif args.users and args.rates:
        users, rates = args.users, args.rates
    else:
        parser.error("give --scenario, or both --users and --rates")

    with _client(args.base_url) as client:
        experiment_id = args.experiment_id or create_experiment(client, rates)
        simulate(client, experiment_id, users, rates, seed=args.seed)
        results = client.get(f"/experiments/{experiment_id}/results").json()

    print(f"experiment_id: {experiment_id}")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
