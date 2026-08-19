from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.utils.diff_parser import InvalidDiffError


def error_response(
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
            }
        },
    )


async def invalid_diff_exception_handler(
    request: Request,
    exc: InvalidDiffError,
):
    return error_response(
        status_code=422,
        code="invalid_diff",
        message=str(exc),
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
):
    status_code = exc.status_code

    code_map = {
        401: "unauthorized",
        404: "not_found",
        409: "idempotency_conflict",
        413: "payload_too_large",
        429: "rate_limited",
    }

    code = code_map.get(
        status_code,
        "internal",
    )

    message = (
        str(exc.detail)
        if exc.detail
        else "Request failed."
    )

    return error_response(
        status_code=status_code,
        code=code,
        message=message,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):
    errors = exc.errors()

    for error in errors:
        if error.get("type") == "json_invalid":
            return error_response(
                status_code=400,
                code="invalid_json",
                message="Request body contains invalid JSON.",
            )

    return error_response(
        status_code=422,
        code="invalid_diff",
        message="The request contains invalid fields or an invalid diff.",
    )