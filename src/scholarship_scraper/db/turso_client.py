"""Unified client for local SQLite files and remote Turso (libSQL Hrana v2 HTTP pipeline)."""

from __future__ import annotations

import base64
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[dict[str, Any]]
    affected_row_count: int = 0


class DatabaseClient(Protocol):
    def execute(self, sql: str, params: Sequence[Any] = ()) -> QueryResult: ...

    def execute_script(self, sql_script: str) -> None: ...

    def execute_batch(self, statements: Sequence[tuple[str, Sequence[Any]]]) -> list[QueryResult]: ...

    def close(self) -> None: ...


class SqliteDatabaseClient:
    """Local file or in-memory SQLite client with 100% SQL parity with Turso libSQL."""

    def __init__(self, database_url: str) -> None:
        db_path = _resolve_sqlite_path(database_url)
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")

    def execute(self, sql: str, params: Sequence[Any] = ()) -> QueryResult:
        cursor = self._conn.cursor()
        cursor.execute(sql, tuple(params))
        self._conn.commit()
        return _cursor_to_query_result(cursor)

    def execute_script(self, sql_script: str) -> None:
        self._conn.executescript(sql_script)
        self._conn.commit()

    def execute_batch(
        self, statements: Sequence[tuple[str, Sequence[Any]]]
    ) -> list[QueryResult]:
        results: list[QueryResult] = []
        cursor = self._conn.cursor()
        try:
            for sql, params in statements:
                cursor.execute(sql, tuple(params))
                results.append(_cursor_to_query_result(cursor))
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        return results

    def close(self) -> None:
        self._conn.close()


class TursoHttpDatabaseClient:
    """Turso cloud database client using the official Hrana v2 over HTTP pipeline API."""

    def __init__(
        self,
        database_url: str,
        auth_token: str | None = None,
        http_client: httpx.Client | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._pipeline_url = _normalize_turso_pipeline_url(database_url)
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(headers=headers, timeout=timeout_seconds)
        self._headers = headers

    def execute(self, sql: str, params: Sequence[Any] = ()) -> QueryResult:
        results = self.execute_batch([(sql, params)])
        return results[0] if results else QueryResult(columns=[], rows=[])

    def execute_script(self, sql_script: str) -> None:
        statements = _split_sql_statements(sql_script)
        if not statements:
            return
        batch = [(stmt, ()) for stmt in statements]
        self.execute_batch(batch)

    def execute_batch(
        self, statements: Sequence[tuple[str, Sequence[Any]]]
    ) -> list[QueryResult]:
        if not statements:
            return []

        requests_payload: list[dict[str, Any]] = [
            {
                "type": "execute",
                "stmt": {
                    "sql": sql,
                    "args": [_encode_hrana_arg(param) for param in params],
                },
            }
            for sql, params in statements
        ]
        requests_payload.append({"type": "close"})

        response = self._client.post(
            self._pipeline_url,
            headers=self._headers,
            json={"requests": requests_payload},
        )
        if response.status_code in {401, 403}:
            raise RuntimeError(
                f"Turso authentication failed (HTTP {response.status_code}). "
                "Verify that TURSO_AUTH_TOKEN is valid and matches TURSO_DATABASE_URL."
            )
        response.raise_for_status()
        payload = response.json()

        query_results: list[QueryResult] = []
        for entry in payload.get("results", []):
            entry_type = entry.get("type")
            if entry_type == "error":
                error_obj = entry.get("error", {})
                raise RuntimeError(
                    f"Turso query error ({error_obj.get('code', 'UNKNOWN')}): "
                    f"{error_obj.get('message', 'Unknown error')}"
                )
            resp_obj = entry.get("response", {})
            if resp_obj.get("type") != "execute":
                continue
            result_data = resp_obj.get("result", {})
            columns = [col.get("name", "") for col in result_data.get("cols", [])]
            rows: list[dict[str, Any]] = []
            for raw_row in result_data.get("rows", []):
                decoded_values = [_decode_hrana_value(cell) for cell in raw_row]
                rows.append(dict(zip(columns, decoded_values)))
            query_results.append(
                QueryResult(
                    columns=columns,
                    rows=rows,
                    affected_row_count=int(result_data.get("affected_row_count", 0)),
                )
            )
        return query_results

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


def is_remote_database_url(database_url: str) -> bool:
    """Return True when the database URL targets a remote Turso / libSQL HTTP endpoint."""
    lower_url = database_url.strip().lower()
    return lower_url.startswith(("libsql://", "https://", "http://"))


def describe_database_backend(database_url: str) -> str:
    """Return a human-readable database backend label without exposing credentials."""
    cleaned = database_url.strip()
    if is_remote_database_url(cleaned):
        return "Turso Cloud (libSQL)"
    if cleaned in {":memory:", "sqlite:///:memory:", "file::memory:"}:
        return "In-Memory SQLite"
    raw_path = cleaned.removeprefix("sqlite:///").removeprefix("file://").removeprefix("file:")
    return f"Local SQLite ({Path(raw_path).name or 'scholarships.db'})"


def create_database_client(
    database_url: str,
    auth_token: str | None = None,
    http_client: httpx.Client | None = None,
) -> DatabaseClient:
    """Create either a Turso HTTP client or local SQLite client from the database URL."""
    if is_remote_database_url(database_url):
        return TursoHttpDatabaseClient(
            database_url=database_url,
            auth_token=auth_token,
            http_client=http_client,
        )
    return SqliteDatabaseClient(database_url=database_url)


def _resolve_sqlite_path(database_url: str) -> str:
    cleaned = database_url.strip()
    if cleaned in {":memory:", "sqlite:///:memory:", "file::memory:"}:
        return ":memory:"
    if cleaned.startswith("sqlite:///"):
        return cleaned.removeprefix("sqlite:///")
    if cleaned.startswith("file://"):
        return cleaned.removeprefix("file://")
    if cleaned.startswith("file:"):
        return cleaned.removeprefix("file:")
    return cleaned


def _normalize_turso_pipeline_url(database_url: str) -> str:
    cleaned = database_url.strip().rstrip("/")
    if cleaned.startswith("libsql://"):
        cleaned = "https://" + cleaned.removeprefix("libsql://")
    if not cleaned.endswith("/v2/pipeline"):
        cleaned = f"{cleaned}/v2/pipeline"
    return cleaned


def _cursor_to_query_result(cursor: sqlite3.Cursor) -> QueryResult:
    if cursor.description:
        columns = [col[0] for col in cursor.description]
        fetched = cursor.fetchall()
        rows = [dict(zip(columns, tuple(row))) for row in fetched]
    else:
        columns = []
        rows = []
    affected = cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
    return QueryResult(columns=columns, rows=rows, affected_row_count=affected)


def _encode_hrana_arg(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, (bytes, bytearray)):
        return {"type": "blob", "base64": base64.b64encode(bytes(value)).decode("ascii")}
    return {"type": "text", "value": str(value)}


def _decode_hrana_value(cell: dict[str, Any]) -> Any:
    cell_type = cell.get("type")
    if cell_type == "null" or cell_type is None:
        return None
    if cell_type == "integer":
        return int(cell["value"])
    if cell_type == "float":
        return float(cell["value"])
    if cell_type == "blob":
        return base64.b64decode(cell.get("base64", ""))
    return cell.get("value")


def _split_sql_statements(sql_script: str) -> list[str]:
    statements: list[str] = []
    current_lines: list[str] = []
    for raw_line in sql_script.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        current_lines.append(raw_line)
        if stripped.endswith(";"):
            statement = "\n".join(current_lines).strip()
            if statement:
                statements.append(statement)
            current_lines = []
    if current_lines:
        trailing = "\n".join(current_lines).strip()
        if trailing:
            statements.append(trailing)
    return statements
