"""Starlette HTTP control plane for Playbook UI (loopback + optional Bearer)."""

from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from typing import Any

from dividend_agent.http_api.services import (
    HttpApiError,
    approvals_approve,
    approvals_list,
    approvals_reject,
    broker_status,
    broker_verify_paper,
    health,
    integrations_alpaca,
    jobs_run,
    jobs_status,
    packs_activate,
)

try:
    from starlette.applications import Starlette
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "The HTTP control plane requires the optional 'http' extra. "
        "Install with: uv sync --extra http"
    ) from exc


JsonHandler = Callable[[Request], Awaitable[Response] | Response]


def create_app() -> Starlette:
    routes = [
        Route("/health", endpoint=_health, methods=["GET"]),
        Route("/integrations/alpaca", endpoint=_integrations_alpaca, methods=["GET"]),
        Route("/broker/verify-paper", endpoint=_broker_verify, methods=["GET"]),
        Route("/broker/status", endpoint=_broker_status, methods=["GET"]),
        Route("/packs/activate", endpoint=_packs_activate, methods=["POST"]),
        Route("/jobs/run", endpoint=_jobs_run, methods=["POST"]),
        Route("/jobs/status", endpoint=_jobs_status, methods=["GET"]),
        Route("/approvals", endpoint=_approvals_list, methods=["GET"]),
        Route("/approvals/{approval_id}/approve", endpoint=_approvals_approve, methods=["POST"]),
        Route("/approvals/{approval_id}/reject", endpoint=_approvals_reject, methods=["POST"]),
    ]
    app = Starlette(routes=routes)
    app.add_middleware(BearerAuthMiddleware)
    app.add_middleware(SecFetchSiteMiddleware)
    return app


async def _health(_request: Request) -> Response:
    return JSONResponse(health())


async def _integrations_alpaca(_request: Request) -> Response:
    return JSONResponse(integrations_alpaca())


async def _broker_verify(_request: Request) -> Response:
    return _call(broker_verify_paper)


async def _broker_status(_request: Request) -> Response:
    return _call(broker_status)


async def _packs_activate(request: Request) -> Response:
    try:
        body = await _json_body(request)
    except HttpApiError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)
    return _call(lambda: packs_activate(body))


async def _jobs_run(request: Request) -> Response:
    try:
        body = await _json_body(request)
    except HttpApiError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)
    return _call(lambda: jobs_run(body))


async def _jobs_status(_request: Request) -> Response:
    return _call(jobs_status)


async def _approvals_list(request: Request) -> Response:
    status = request.query_params.get("status", "pending")
    if status == "all":
        status_arg: str | None = None
    else:
        status_arg = status
    return _call(lambda: approvals_list(status=status_arg))


async def _approvals_approve(request: Request) -> Response:
    approval_id = request.path_params["approval_id"]
    return _call(lambda: approvals_approve(str(approval_id)))


async def _approvals_reject(request: Request) -> Response:
    approval_id = request.path_params["approval_id"]
    return _call(lambda: approvals_reject(str(approval_id)))


def _call(fn: Callable[[], Any]) -> Response:
    try:
        data = fn()
    except HttpApiError as exc:
        return JSONResponse({"error": str(exc)}, status_code=exc.status_code)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": f"internal error: {exc}"}, status_code=500)
    return JSONResponse(data)


async def _json_body(request: Request) -> dict[str, Any]:
    if not request.headers.get("content-length") or request.headers.get("content-length") == "0":
        return {}
    try:
        raw = await request.json()
    except json.JSONDecodeError as exc:
        raise HttpApiError("Expected JSON body", status_code=400) from exc
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise HttpApiError("JSON body must be an object", status_code=400)
    return raw


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Require Bearer token when AGENT_API_TOKEN / MCP_AUTH_TOKEN is set.

    Loopback binds remain allowed without a token for SSH-tunnel demos; non-loopback
    without a token refuses to start (see ``run_server``).
    """

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        token = (
            os.environ.get("AGENT_API_TOKEN") or os.environ.get("MCP_AUTH_TOKEN") or ""
        ).strip()
        if not token:
            return await call_next(request)  # type: ignore[no-any-return]
        auth = request.headers.get("authorization", "")
        if auth != f"Bearer {token}":
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)  # type: ignore[no-any-return]


class SecFetchSiteMiddleware(BaseHTTPMiddleware):
    """Refuse cross-site state-changing requests when Sec-Fetch-Site is present."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            site = request.headers.get("sec-fetch-site")
            if site is not None and site not in {"same-origin", "none"}:
                return JSONResponse({"error": "cross-site mutation refused"}, status_code=403)
        return await call_next(request)  # type: ignore[no-any-return]


def run_server() -> None:
    """Entrypoint for ``dividend-agent-api`` / ``python -m dividend_agent.http_api``."""
    host = (os.environ.get("AGENT_API_HOST") or "127.0.0.1").strip()
    port = int(os.environ.get("AGENT_API_PORT") or "8787")
    token = (os.environ.get("AGENT_API_TOKEN") or os.environ.get("MCP_AUTH_TOKEN") or "").strip()
    loopback = host in {"127.0.0.1", "localhost", "::1"}
    if not loopback and not token:
        raise SystemExit(
            "AGENT_API_HOST is not loopback and AGENT_API_TOKEN is empty — refusing to start. "
            "Bind to 127.0.0.1 or set AGENT_API_TOKEN for LAN access."
        )
    try:
        import uvicorn
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("uvicorn required: uv sync --extra http") from exc
    app = create_app()
    uvicorn.run(app, host=host, port=port, log_level="info")
