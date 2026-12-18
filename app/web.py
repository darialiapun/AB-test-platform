"""What every HTTP answer has in common: headers, validation errors, the dashboard files."""

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"
# Outside STATIC_DIR on purpose: /static/index.html would be the same page without the CSP below.
DASHBOARD_PAGE = Path(__file__).parent / "pages" / "index.html"

# The dashboard shows names typed by users: only our own files may run or load (REQ-20).
DASHBOARD_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

COMMON_HEADERS = {  # REQ-27
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
    "Referrer-Policy": "no-referrer",
}


def add_common_headers(app: FastAPI) -> None:
    @app.middleware("http")
    async def common_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.update(COMMON_HEADERS)
        return response


def add_validation_errors(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        # Without `input` and `ctx`: broken Unicode in them cannot be sent back (REQ-26), and the
        # rejected value may be personal data that should not land in somebody's log.
        detail = [{field: item[field] for field in ("type", "loc", "msg")} for item in error.errors()]
        return JSONResponse({"detail": detail}, status_code=422)


def add_dashboard(app: FastAPI) -> None:
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(DASHBOARD_PAGE, headers={"Content-Security-Policy": DASHBOARD_CSP})
