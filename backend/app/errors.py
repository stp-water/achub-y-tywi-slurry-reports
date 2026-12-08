"""One error format for the whole API:
{"error": {"code": "...", "message": "...", "field": "..."}}
"""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .i18n import error_message

log = logging.getLogger("ayt")


class ApiError(Exception):
    def __init__(self, status: int, code: str, field: str | None = None, headers: dict | None = None, **fmt):
        self.status, self.code, self.field, self.headers, self.fmt = status, code, field, headers or {}, fmt


def error_body(code: str, field: str | None = None, lang: str | None = "en", **fmt) -> dict:
    body = {"code": code, "message": error_message(code, lang, **fmt)}
    if field:
        body["field"] = field
    return {"error": body}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(req: Request, exc: ApiError):
        lang = req.query_params.get("lang")  # the public form adds ?lang=cy when in Welsh
        return JSONResponse(error_body(exc.code, exc.field, lang, **exc.fmt), status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(req: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        loc = [str(p) for p in first.get("loc", []) if p not in ("body", "query", "path")]
        return JSONResponse(error_body("VALIDATION_ERROR", ".".join(loc) or None, req.query_params.get("lang")),
                            status_code=400)

    @app.exception_handler(StarletteHTTPException)
    async def _http(req: Request, exc: StarletteHTTPException):
        code = {401: "NOT_LOGGED_IN", 404: "NOT_FOUND", 405: "NOT_FOUND"}.get(exc.status_code, "VALIDATION_ERROR")
        return JSONResponse(error_body(code, None, req.query_params.get("lang")), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unexpected(_req: Request, exc: Exception):
        log.exception("Unexpected error: %s", exc)
        return JSONResponse(error_body("SERVER_ERROR", None, _req.query_params.get("lang")), status_code=500)
