from fastapi import Request
from fastapi.responses import JSONResponse

from app.utils.diff_parser import InvalidDiffError


async def invalid_diff_exception_handler(
    request: Request,
    exc: InvalidDiffError,
):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "invalid_diff",
                "message": str(exc),
            }
        },
    )