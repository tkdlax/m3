"""Stdlib HTTP server for the Playbook UI control plane."""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from dividend_agent.http_api.config import ApiConfig
from dividend_agent.http_api.service import (
    ApiServiceError,
    approvals_approve,
    approvals_list,
    approvals_reject,
    broker_status,
    broker_verify_paper,
    health,
    integrations_alpaca,
    jobs_run,
    packs_activate,
    packs_active,
    scheduler_status,
)

_APPROVAL_ACTION_RE = re.compile(
    r"^/approvals/(?P<id>[A-Za-z0-9][A-Za-z0-9._:-]{0,127})/(?P<action>approve|reject)$"
)


def _json_bytes(payload: Any, *, status: int = 200) -> tuple[int, bytes, str]:
    body = json.dumps(payload, default=str).encode("utf-8")
    return status, body, "application/json; charset=utf-8"


def _refuse_cross_site_write(headers: Any, method: str) -> str | None:
    """Refuse cross-site state-changing requests when Sec-Fetch-Site is present.

    Missing header is allowed (server-side Next.js / curl). Same posture as the
    Playbook UI CSRF helper.
    """
    if method in {"GET", "HEAD", "OPTIONS"}:
        return None
    site = headers.get("Sec-Fetch-Site")
    if site is None:
        return None
    if site not in {"same-origin", "none"}:
        return "Cross-site write refused."
    return None


class ControlPlaneHandler(BaseHTTPRequestHandler):
    server_version = "dividend-agent-api/0.1"
    config: ApiConfig

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep logs short; never echo Authorization.
        sys_stderr = __import__("sys").stderr
        print(f"[http-api] {self.address_string()} {fmt % args}", file=sys_stderr)

    def _auth_ok(self) -> bool:
        token = self.config.auth_token
        if not token:
            return True
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {token}"

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # Browser direct calls are optional; Next.js proxies server-side.
        origin = self.headers.get("Origin")
        if origin and origin != "null":
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        if length > 256 * 1024:
            raise ApiServiceError("request body too large", status=413)
        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiServiceError("expected JSON body", status=400) from exc
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise ApiServiceError("JSON body must be an object", status=400)
        return data

    def _dispatch(self) -> None:
        # CORS preflight must succeed without Authorization (browsers omit it).
        if self.command == "OPTIONS":
            status, body, ctype = _json_bytes({"ok": True}, status=200)
            self._send(status, body, ctype)
            return

        if not self._auth_ok():
            status, body, ctype = _json_bytes({"error": "unauthorized"}, status=401)
            self._send(status, body, ctype)
            return

        cross = _refuse_cross_site_write(self.headers, self.command)
        if cross:
            status, body, ctype = _json_bytes({"error": cross}, status=403)
            self._send(status, body, ctype)
            return

        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        try:
            payload = self._route(path, qs)
            status, body, ctype = _json_bytes(payload, status=200)
        except ApiServiceError as exc:
            status, body, ctype = _json_bytes({"error": str(exc)}, status=exc.status)
        except Exception as exc:  # noqa: BLE001
            status, body, ctype = _json_bytes(
                {"error": f"internal error: {exc}"},
                status=500,
            )
        self._send(status, body, ctype)

    def _route(self, path: str, qs: dict[str, list[str]]) -> Any:
        method = self.command
        cfg = self.config

        if method == "OPTIONS":
            return {"ok": True}

        if method == "GET" and path in {"/", "/health"}:
            return health(config=cfg)
        if method == "GET" and path == "/integrations/alpaca":
            return integrations_alpaca()
        if method == "GET" and path == "/broker/verify-paper":
            return broker_verify_paper()
        if method == "GET" and path == "/broker/status":
            return broker_status(config=cfg)
        if method == "GET" and path == "/approvals":
            status_filter = (qs.get("status") or ["pending"])[0]
            return approvals_list(config=cfg, status=status_filter)
        if method == "GET" and path == "/scheduler/status":
            return scheduler_status(config=cfg)

        if method == "GET" and path == "/packs/active":
            return packs_active(config=cfg)
        if method == "POST" and path == "/packs/activate":
            return packs_activate(self._read_json(), config=cfg)
        if method == "POST" and path == "/jobs/run":
            return jobs_run(self._read_json(), config=cfg)

        m = _APPROVAL_ACTION_RE.match(path)
        if method == "POST" and m:
            approval_id = m.group("id")
            action = m.group("action")
            if action == "approve":
                # Force no-submit: ignore any client submit flag.
                body = self._read_json()
                if body.get("submit") is True or body.get("no_submit") is False:
                    raise ApiServiceError(
                        "UI/HTTP approvals are always --no-submit",
                        status=400,
                    )
                return approvals_approve(approval_id, config=cfg)
            return approvals_reject(approval_id, config=cfg)

        raise ApiServiceError(f"not found: {method} {path}", status=404)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch()

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch()

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._dispatch()

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch()


def make_handler(config: ApiConfig) -> type[ControlPlaneHandler]:
    class BoundHandler(ControlPlaneHandler):
        pass

    BoundHandler.config = config
    return BoundHandler


def serve(config: ApiConfig | None = None) -> None:
    cfg = config or ApiConfig.from_env()
    cfg.assert_bind_allowed()
    handler = make_handler(cfg)
    httpd = ThreadingHTTPServer((cfg.host, cfg.port), handler)
    print(
        f"dividend-agent HTTP control plane on http://{cfg.host}:{cfg.port} "
        f"(loopback={cfg.loopback}, auth={'on' if cfg.auth_token else 'off'})",
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("shutting down", flush=True)
    finally:
        httpd.server_close()
