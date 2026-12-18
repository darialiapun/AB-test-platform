import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import significance, srm, storage
from app.bucketing import assign_variant
from app.schemas import (
    EventIn,
    EventOut,
    ExperimentCreate,
    ExperimentListItem,
    ExperimentOut,
    ResultsOut,
    VariantOut,
)

STATIC_DIR = Path(__file__).parent / "static"

# The dashboard shows names typed by users: only our own files may run or load (REQ-20).
DASHBOARD_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def create_app(db_path: str) -> FastAPI:
    app = FastAPI(title="A/B Test Platform")
    app.state.db_path = db_path
    storage.init_db(db_path)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Content-Security-Policy": DASHBOARD_CSP})

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/experiments", response_model=ExperimentOut, status_code=201)
    def create_experiment(payload: ExperimentCreate) -> ExperimentOut:
        if len(payload.variants) < 2:
            raise HTTPException(
                status_code=400,
                detail="At least two variants (control + one treatment) are required to create an experiment",
            )
        total_weight = sum(v.weight for v in payload.variants)
        if total_weight != 100:
            raise HTTPException(status_code=400, detail="Sum of variant weights must equal 100")
        variants = [v.model_dump() for v in payload.variants]
        experiment = storage.create_experiment(app.state.db_path, payload.name, variants)
        return ExperimentOut.model_validate(experiment)

    @app.get("/experiments", response_model=list[ExperimentListItem])
    def list_experiments() -> list[ExperimentListItem]:
        experiments = storage.list_experiments(app.state.db_path)
        return [ExperimentListItem.model_validate(experiment) for experiment in experiments]

    @app.get("/experiments/{experiment_id}/variant", response_model=VariantOut)
    def get_variant(experiment_id: str, user_id: str) -> VariantOut:
        experiment = storage.get_experiment(app.state.db_path, experiment_id)
        if experiment is None:
            raise HTTPException(status_code=404, detail="Experiment not found")

        existing = storage.get_assignment(app.state.db_path, experiment_id, user_id)
        if existing is not None:
            return VariantOut(experiment_id=experiment_id, user_id=user_id, variant=existing)

        variant = assign_variant(experiment["variants"], user_id, experiment_id)
        storage.create_assignment(app.state.db_path, experiment_id, user_id, variant)
        return VariantOut(experiment_id=experiment_id, user_id=user_id, variant=variant)

    @app.post("/events", response_model=EventOut, status_code=201)
    def record_event(payload: EventIn) -> EventOut:
        experiment = storage.get_experiment(app.state.db_path, payload.experiment_id)
        if experiment is None:
            raise HTTPException(status_code=404, detail="Experiment not found")
        storage.create_event(app.state.db_path, payload.experiment_id, payload.user_id, payload.event_type)
        return EventOut(status="recorded")

    @app.get("/experiments/{experiment_id}/results", response_model=ResultsOut)
    def get_results(experiment_id: str, check_srm: bool = False) -> ResultsOut:
        experiment = storage.get_experiment(app.state.db_path, experiment_id)
        if experiment is None:
            raise HTTPException(status_code=404, detail="Experiment not found")
        variant_names = [v["name"] for v in experiment["variants"]]
        results = storage.get_results(app.state.db_path, experiment_id, variant_names)
        sig = significance.compute_significance(results, experiment["created_at"])

        srm_result = None
        srm_warning = None
        if check_srm:
            weights = [v["weight"] for v in experiment["variants"]]
            srm_result = srm.detect_srm(results, weights)
            if srm_result is None:
                srm_warning = (
                    "Not enough observed users in at least one variant for the SRM "
                    f"chi-square test to be valid (fewer than {srm.MIN_USERS_FOR_VALID_SRM_TEST} users)."
                )

        return ResultsOut.model_validate(
            {"variants": results, "significance": sig, "srm": srm_result, "srm_warning": srm_warning}
        )

    return app


DEFAULT_DB_PATH = os.environ.get("AB_TEST_DB_PATH", "ab_test.db")
app = create_app(DEFAULT_DB_PATH)
