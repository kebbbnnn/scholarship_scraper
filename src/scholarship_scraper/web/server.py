"""Zero-dependency HTTP server for the ScholarshipPH web application."""

from __future__ import annotations

import json
import logging
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from scholarship_scraper.web.service import (
    ProfileValidationError,
    ScholarshipWebService,
)

LOGGER = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).with_name("static")
MAX_JSON_BODY_BYTES = 16_384

STATIC_ROUTE_MAP: dict[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/tokens.css": ("tokens.css", "text/css; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


class ScholarshipHTTPServer(ThreadingHTTPServer):
    """Multi-threaded HTTP server carrying injected ScholarshipWebService."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        service: ScholarshipWebService,
        static_dir: Path = STATIC_DIR,
    ) -> None:
        self.service = service
        self.static_dir = static_dir
        super().__init__(server_address, ScholarshipRequestHandler)


class ScholarshipRequestHandler(BaseHTTPRequestHandler):
    """Serves static frontend assets and JSON API endpoints for scholarships."""

    server: ScholarshipHTTPServer

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if path in STATIC_ROUTE_MAP:
            filename, content_type = STATIC_ROUTE_MAP[path]
            self._serve_static_file(filename, content_type)
            return

        if path == "/api/scholarships":
            self._handle_list_scholarships(params)
            return

        if path.startswith("/api/scholarships/"):
            cycle_id = unquote(path.removeprefix("/api/scholarships/")).strip("/")
            self._handle_get_scholarship(cycle_id, params)
            return

        if path == "/api/stats":
            self._handle_get_stats(params)
            return

        if path == "/api/sources":
            self._handle_get_sources(params)
            return

        self._send_json(
            {"error": "Resource not found."},
            status=HTTPStatus.NOT_FOUND,
        )

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/match":
            self._handle_match_profile()
            return

        self._send_json(
            {"error": "Endpoint not found."},
            status=HTTPStatus.NOT_FOUND,
        )

    def log_message(self, format: str, *args: Any) -> None:
        LOGGER.info("%s - %s", self.address_string(), format % args)

    def _handle_list_scholarships(self, params: dict[str, list[str]]) -> None:
        try:
            payload = self.server.service.list_scholarships(
                query=_first_param(params, "q"),
                provider_type=_first_param(params, "provider_type"),
                education_level=_first_param(params, "education_level"),
                status=_first_param(params, "status"),
                force_refresh=_is_truthy(_first_param(params, "refresh")),
            )
            self._send_json(payload, status=HTTPStatus.OK)
        except Exception:
            LOGGER.exception("Failed to list scholarships")
            self._send_json(
                {"error": "Unable to load scholarships from database."},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_get_scholarship(self, cycle_id: str, params: dict[str, list[str]]) -> None:
        if not cycle_id or "/" in cycle_id:
            self._send_json({"error": "Invalid scholarship cycle ID."}, status=HTTPStatus.BAD_REQUEST)
            return
        try:
            item = self.server.service.get_scholarship(
                cycle_id=cycle_id,
                force_refresh=_is_truthy(_first_param(params, "refresh")),
            )
            if item is None:
                self._send_json({"error": "Scholarship cycle not found."}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json({"item": item}, status=HTTPStatus.OK)
        except Exception:
            LOGGER.exception("Failed to load scholarship detail")
            self._send_json(
                {"error": "Unable to load scholarship details."},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_get_stats(self, params: dict[str, list[str]]) -> None:
        try:
            payload = self.server.service.get_overview(
                force_refresh=_is_truthy(_first_param(params, "refresh")),
            )
            self._send_json(payload, status=HTTPStatus.OK)
        except Exception:
            LOGGER.exception("Failed to load statistics")
            self._send_json(
                {"error": "Unable to load database statistics."},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_get_sources(self, params: dict[str, list[str]]) -> None:
        try:
            payload = self.server.service.list_sources(
                force_refresh=_is_truthy(_first_param(params, "refresh")),
            )
            self._send_json(payload, status=HTTPStatus.OK)
        except Exception:
            LOGGER.exception("Failed to load source telemetry")
            self._send_json(
                {"error": "Unable to load source telemetry."},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_match_profile(self) -> None:
        body_result = self._read_json_body()
        if body_result is None:
            return
        try:
            result = self.server.service.match_profile(body_result)
            self._send_json(result, status=HTTPStatus.OK)
        except ProfileValidationError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception:
            LOGGER.exception("Failed to evaluate eligibility profile")
            self._send_json(
                {"error": "Unable to evaluate eligibility profile."},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _read_json_body(self) -> dict[str, Any] | None:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send_json(
                {"error": "Missing Content-Length header."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return None
        try:
            length = int(raw_length)
        except ValueError:
            self._send_json(
                {"error": "Invalid Content-Length header."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return None

        if length < 0 or length > MAX_JSON_BODY_BYTES:
            self._send_json(
                {"error": "Request body exceeds maximum allowed size."},
                status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            )
            return None

        raw_bytes = self.rfile.read(length)
        try:
            decoded = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(
                {"error": "Request body must be valid UTF-8 JSON."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return None

        if not isinstance(decoded, dict):
            self._send_json(
                {"error": "JSON payload must be an object."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return None
        return decoded

    def _serve_static_file(self, filename: str, content_type: str) -> None:
        file_path = self.server.static_dir / filename
        if not file_path.is_file():
            self._send_json({"error": "Asset not found."}, status=HTTPStatus.NOT_FOUND)
            return

        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self._send_common_headers(content_type=content_type, content_length=len(data))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._send_common_headers(
            content_type="application/json; charset=utf-8",
            content_length=len(encoded),
        )
        self.end_headers()
        self.wfile.write(encoded)

    def _send_common_headers(self, content_type: str, content_length: int) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(content_length))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")


def create_web_server(
    service: ScholarshipWebService,
    host: str = "127.0.0.1",
    port: int = 8000,
    static_dir: Path = STATIC_DIR,
) -> ScholarshipHTTPServer:
    """Create a configured ScholarshipHTTPServer without starting its loop."""
    return ScholarshipHTTPServer((host, port), service=service, static_dir=static_dir)


def serve_web_app(
    database_url: str,
    auth_token: str | None = None,
    host: str = "127.0.0.1",
    port: int = 8000,
    cache_ttl_seconds: float = 60.0,
) -> None:
    """Start the ScholarshipPH web server and block until interrupted."""
    service = ScholarshipWebService(
        database_url=database_url,
        auth_token=auth_token,
        cache_ttl_seconds=cache_ttl_seconds,
    )
    server = create_web_server(service=service, host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    print(f"ScholarshipPH web app running at http://{bound_host}:{bound_port}")
    print(f"Connected backend: {service.database_label} (press Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ScholarshipPH web app.")
    finally:
        server.server_close()


def _first_param(params: dict[str, list[str]], key: str) -> str:
    values = params.get(key)
    return values[0] if values else ""


def _is_truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes"}
