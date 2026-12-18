import os
from typing import Any

from fastapi import FastAPI, HTTPException

from app import db, significance, srm, storage, web
from app.bucketing import assign_variant
from app.results_schemas import ResultsOut
from app.schemas import (
    BAD_BODY,
    BAD_VARIANTS,
    NOT_FOUND,
    EventIn,
    EventOut,
    ExperimentCreate,
    ExperimentListItem,
    ExperimentOut,
    UserId,
    VariantOut,
    variants_problem,
)


def existing_experiment(db_path: str, experiment_id: str) -> dict[str, Any]:
    experiment = storage.get_experiment(db_path, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return experiment


def create_app(db_path: str) -> FastAPI:
    app = FastAPI(title="A/B Test Platform")
    app.state.db_path = db_path
    db.init_db(db_path)

    web.add_common_headers(app)
    web.add_validation_errors(app)
    web.add_dashboard(app)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/experiments", response_model=ExperimentOut, status_code=201, responses=BAD_VARIANTS)
    def create_experiment(payload: ExperimentCreate) -> ExperimentOut:
        problem = variants_problem(payload.variants)
        if problem:
            raise HTTPException(status_code=400, detail=problem)
        variants = [v.model_dump() for v in payload.variants]
        experiment = storage.create_experiment(app.state.db_path, payload.name, variants)
        return ExperimentOut.model_validate(experiment)

    @app.get("/experiments", response_model=list[ExperimentListItem])
    def list_experiments() -> list[ExperimentListItem]:
        experiments = storage.list_experiments(app.state.db_path)
        return [ExperimentListItem.model_validate(experiment) for experiment in experiments]

    @app.get("/experiments/{experiment_id}/variant", response_model=VariantOut, responses=NOT_FOUND)
    def get_variant(experiment_id: str, user_id: UserId) -> VariantOut:
        experiment = existing_experiment(app.state.db_path, experiment_id)

        existing = storage.get_assignment(app.state.db_path, experiment_id, user_id)
        if existing is not None:
            return VariantOut(experiment_id=experiment_id, user_id=user_id, variant=existing)

        variant = assign_variant(experiment["variants"], user_id, experiment_id)
        storage.create_assignment(app.state.db_path, experiment_id, user_id, variant)
        return VariantOut(experiment_id=experiment_id, user_id=user_id, variant=variant)

    @app.post("/events", response_model=EventOut, status_code=201, responses=BAD_BODY | NOT_FOUND)
    def record_event(payload: EventIn) -> EventOut:
        existing_experiment(app.state.db_path, payload.experiment_id)
        storage.create_event(app.state.db_path, payload.experiment_id, payload.user_id, payload.event_type)
        return EventOut(status="recorded")

    @app.get("/experiments/{experiment_id}/results", response_model=ResultsOut, responses=NOT_FOUND)
    def get_results(experiment_id: str, check_srm: bool = False) -> ResultsOut:
        experiment = existing_experiment(app.state.db_path, experiment_id)
        variant_names = [v["name"] for v in experiment["variants"]]
        results = storage.get_results(app.state.db_path, experiment_id, variant_names)
        sig = significance.compute_significance(results, experiment["created_at"])

        srm_result = None
        srm_warning = None
        if check_srm:
            weights = [v["weight"] for v in experiment["variants"]]
            srm_result = srm.detect_srm(results, weights)
            srm_warning = srm.TOO_FEW_USERS_WARNING if srm_result is None else None

        return ResultsOut.model_validate(
            {"variants": results, "significance": sig, "srm": srm_result, "srm_warning": srm_warning}
        )

    return app


DEFAULT_DB_PATH = os.environ.get("AB_TEST_DB_PATH", "ab_test.db")
app = create_app(DEFAULT_DB_PATH)
