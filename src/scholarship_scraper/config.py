"""Configuration management for the ScholarshipPH scraper pipeline."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

DEFAULT_DATABASE_URL = "file:scholarships.db"
DEFAULT_TIMEZONE = "Asia/Manila"
DEFAULT_HTTP_TIMEOUT_SECONDS = 25.0
DEFAULT_RATE_LIMIT_DELAY_SECONDS = 1.0
DEFAULT_LLM_MODEL = "gemini"
DEFAULT_LLM_TIMEOUT_SECONDS = 90.0
DEFAULT_LLM_DELAY_SECONDS = 2.0
DEFAULT_LLM_MAX_CHARS = 24_000
DEFAULT_MAX_PAGES_PER_SOURCE = 8
DEFAULT_MAX_CRAWL_DEPTH = 2
DEFAULT_CUSTOM_SOURCES_PATH = "custom_sources.json"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:159.0) "
    "Gecko/20100101 Firefox/159.0"
)


class BrowserEngineMode(StrEnum):
    AUTO = "auto"
    INVISIBLE = "invisible"
    PLAYWRIGHT = "playwright"


class ExtractorMode(StrEnum):
    DYNAMIC = "dynamic"
    DETERMINISTIC = "deterministic"


DEFAULT_EXTRACTOR_MODE = ExtractorMode.DYNAMIC


def supports_invisible_playwright_binary() -> bool:
    """Return True if the host OS/architecture has prebuilt invisible-playwright binaries."""
    system_name = platform.system().lower()
    machine_arch = platform.machine().lower()
    is_x86_64 = machine_arch in {"x86_64", "amd64"}
    return is_x86_64 and system_name in {"linux", "windows"}


@dataclass(frozen=True)
class ProxyConfig:
    server: str
    username: str | None = None
    password: str | None = None

    def to_playwright_dict(self) -> dict[str, str]:
        payload: dict[str, str] = {"server": self.server}
        if self.username:
            payload["username"] = self.username
        if self.password:
            payload["password"] = self.password
        return payload


@dataclass(frozen=True)
class ScraperConfig:
    turso_database_url: str = DEFAULT_DATABASE_URL
    turso_auth_token: str | None = None
    browser_engine_mode: BrowserEngineMode = BrowserEngineMode.AUTO
    headless: bool = True
    timezone: str = DEFAULT_TIMEZONE
    proxy: ProxyConfig | None = None
    http_timeout_seconds: float = DEFAULT_HTTP_TIMEOUT_SECONDS
    rate_limit_delay_seconds: float = DEFAULT_RATE_LIMIT_DELAY_SECONDS
    user_agent: str = DEFAULT_USER_AGENT
    browser_seed: int | None = None
    extractor_mode: ExtractorMode = DEFAULT_EXTRACTOR_MODE
    llm_model: str = DEFAULT_LLM_MODEL
    ghost_base_url: str | None = None
    llm_timeout_seconds: float = DEFAULT_LLM_TIMEOUT_SECONDS
    llm_delay_seconds: float = DEFAULT_LLM_DELAY_SECONDS
    llm_max_chars: int = DEFAULT_LLM_MAX_CHARS
    max_pages_per_source: int = DEFAULT_MAX_PAGES_PER_SOURCE
    max_crawl_depth: int = DEFAULT_MAX_CRAWL_DEPTH
    custom_sources_path: Path = Path(DEFAULT_CUSTOM_SOURCES_PATH)

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> ScraperConfig:
        if env_file and env_file.exists():
            _load_dotenv(env_file)
        elif Path(".env").exists():
            _load_dotenv(Path(".env"))

        raw_mode = os.getenv("SCRAPER_BROWSER_ENGINE", "auto").strip().lower()
        engine_mode = (
            BrowserEngineMode(raw_mode)
            if raw_mode in BrowserEngineMode._value2member_map_
            else BrowserEngineMode.AUTO
        )

        raw_extractor = os.getenv("SCRAPER_EXTRACTOR_MODE", "").strip().lower()
        extractor_mode = (
            ExtractorMode(raw_extractor)
            if raw_extractor in ExtractorMode._value2member_map_
            else DEFAULT_EXTRACTOR_MODE
        )

        proxy_server = os.getenv("SCRAPER_PROXY_SERVER", "").strip()
        proxy = (
            ProxyConfig(
                server=proxy_server,
                username=os.getenv("SCRAPER_PROXY_USERNAME", "").strip() or None,
                password=os.getenv("SCRAPER_PROXY_PASSWORD", "").strip() or None,
            )
            if proxy_server
            else None
        )

        raw_seed = os.getenv("SCRAPER_BROWSER_SEED", "").strip()
        browser_seed = int(raw_seed) if raw_seed.isdigit() else None

        raw_custom_path = os.getenv("SCRAPER_CUSTOM_SOURCES_PATH", "").strip()
        custom_sources_path = Path(raw_custom_path or DEFAULT_CUSTOM_SOURCES_PATH)

        return cls(
            turso_database_url=(
                os.getenv("TURSO_DATABASE_URL", "").strip() or DEFAULT_DATABASE_URL
            ),
            turso_auth_token=os.getenv("TURSO_AUTH_TOKEN", "").strip() or None,
            browser_engine_mode=engine_mode,
            headless=os.getenv("SCRAPER_HEADLESS", "").strip().lower() != "false",
            timezone=os.getenv("SCRAPER_TIMEZONE", "").strip() or DEFAULT_TIMEZONE,
            proxy=proxy,
            http_timeout_seconds=_parse_float_env(
                "SCRAPER_HTTP_TIMEOUT_SECONDS",
                DEFAULT_HTTP_TIMEOUT_SECONDS,
            ),
            rate_limit_delay_seconds=_parse_float_env(
                "SCRAPER_RATE_LIMIT_DELAY_SECONDS",
                DEFAULT_RATE_LIMIT_DELAY_SECONDS,
            ),
            browser_seed=browser_seed,
            extractor_mode=extractor_mode,
            llm_model=os.getenv("SCRAPER_LLM_MODEL", "").strip() or DEFAULT_LLM_MODEL,
            ghost_base_url=os.getenv("GHOST_BASE_URL", "").strip() or None,
            llm_timeout_seconds=_parse_float_env(
                "SCRAPER_LLM_TIMEOUT_SECONDS",
                DEFAULT_LLM_TIMEOUT_SECONDS,
            ),
            llm_delay_seconds=_parse_float_env(
                "SCRAPER_LLM_DELAY_SECONDS",
                DEFAULT_LLM_DELAY_SECONDS,
            ),
            llm_max_chars=_parse_int_env(
                "SCRAPER_LLM_MAX_CHARS",
                DEFAULT_LLM_MAX_CHARS,
                minimum=2_000,
            ),
            max_pages_per_source=_parse_int_env(
                "SCRAPER_MAX_PAGES_PER_SOURCE",
                DEFAULT_MAX_PAGES_PER_SOURCE,
                minimum=1,
            ),
            max_crawl_depth=_parse_int_env(
                "SCRAPER_MAX_CRAWL_DEPTH",
                DEFAULT_MAX_CRAWL_DEPTH,
                minimum=0,
            ),
            custom_sources_path=custom_sources_path,
        )

    def resolve_effective_browser_engine(self) -> BrowserEngineMode:
        if self.browser_engine_mode == BrowserEngineMode.AUTO:
            if supports_invisible_playwright_binary():
                return BrowserEngineMode.INVISIBLE
            return BrowserEngineMode.PLAYWRIGHT
        return self.browser_engine_mode


def _parse_float_env(env_key: str, default: float) -> float:
    raw_value = os.getenv(env_key, "").strip()
    if not raw_value:
        return default
    return float(raw_value)


def _parse_int_env(env_key: str, default: int, *, minimum: int = 0) -> int:
    raw_value = os.getenv(env_key, "").strip()
    if not raw_value:
        return default
    return max(minimum, int(raw_value))


def _load_dotenv(dotenv_path: Path) -> None:
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        clean_key = key.strip()
        clean_val = value.strip().strip("'").strip('"')
        if clean_key and clean_key not in os.environ:
            os.environ[clean_key] = clean_val
