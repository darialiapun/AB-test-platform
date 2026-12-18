"""The service keeps the promises of its own /openapi.json (Schemathesis, lesson 7).

For every address Schemathesis builds valid and invalid requests from the description and checks that
the answer has a documented code, the documented fields and is never a 5xx."""

from pathlib import Path
from typing import Any

import pytest
import schemathesis
from fastapi.testclient import TestClient
from schemathesis import Case
from schemathesis.specs.openapi.checks import positive_data_acceptance
from schemathesis.specs.openapi.schemas import OpenApiSchema

from app.main import create_app


@pytest.fixture
def api_schema(tmp_path: Path) -> OpenApiSchema:
    app = create_app(str(tmp_path / "test.db"))
    variants = [{"name": "control", "weight": 50}, {"name": "treatment", "weight": 50}]
    TestClient(app).post("/experiments", json={"name": "exp", "variants": variants})
    return schemathesis.openapi.from_asgi("/openapi.json", app)


schema = schemathesis.pytest.from_fixture("api_schema")


@schema.parametrize()
def test_api_keeps_the_promises_of_its_description(case: Case[Any]) -> None:
    # "Weights add up to 100" and "names differ" cannot be written in OpenAPI, so a request that fits the
    # description may still get a documented 400. Only this check, only for this address.
    cross_field_rules = case.operation.label == "POST /experiments"
    case.call_and_validate(excluded_checks=[positive_data_acceptance] if cross_field_rules else [])
