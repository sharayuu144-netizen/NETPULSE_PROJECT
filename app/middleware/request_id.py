import re
import time
import traceback
import uuid

import structlog
from fastapi import Request
from starlette.responses import Response


REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
logger = structlog.get_logger("netpulse.middleware")


async def request_id_middleware(request: Request, call_next):
    structlog.contextvars.clear_contextvars()
    supplied_id = request.headers.get("X-Request-ID")
    request_id = supplied_id if supplied_id and REQUEST_ID_PATTERN.fullmatch(supplied_id) else uuid.uuid4().hex
    structlog.contextvars.bind_contextvars(request_id=request_id)

    started_at = time.perf_counter()
    status_code = 500
    try:
        response: Response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception as exc:
        stack_trace = "\n".join(
            f'File "{frame.filename}", line {frame.lineno}, in {frame.name}'
            for frame in traceback.extract_tb(exc.__traceback__)
        )
        logger.exception(
            "unhandled_exception",
            exception_type=type(exc).__name__,
            stack_trace=stack_trace,
        )
        status_code = 500
        raise
    finally:
        route = request.scope.get("route")
        path_template = getattr(route, "path", None)
        path = path_template if path_template else request.url.path
        duration_ms = round((time.perf_counter() - started_at) * 1000, 3)
        logger.info(
            "request_completed",
            request_id=request_id,
            method=request.method,
            path=path,
            status_code=status_code,
            duration_ms=duration_ms,
        )
        structlog.contextvars.clear_contextvars()
