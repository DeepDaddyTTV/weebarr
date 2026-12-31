#!/usr/bin/env python3
"""Weebarr entry point."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import ipaddress
import json
import logging
import secrets
import socket
import zlib
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from threading import RLock
from time import time
from typing import Any, Literal, Optional, Union, cast
from urllib.parse import quote, urlsplit
from zipfile import BadZipFile, ZipFile

import httpx
import uvicorn
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.sessions import SessionMiddleware

from src.version import __version__
from src.weebarr.auth import (
    DEFAULT_REDIRECT_PATH,
    AuthUser,
    api_key_uses_slow_hash,
    build_plex_auth_url,
    build_session_user_payload,
    create_plex_pin,
    credential_fingerprint,
    fetch_plex_pin,
    fetch_plex_user,
    generate_api_key,
    generate_session_secret,
    hash_api_key,
    hash_secret,
    masked_preview,
    plex_account_id,
    plex_auth_user,
    plex_user_allowed,
    verify_api_key,
    verify_bootstrap_token,
    verify_local_credentials,
)
from src.weebarr.runtime import web_root
from src.weebarr.services import MatchTarget, WeebarrService
from src.weebarr.settings import (
    AUTOMATION_BUCKET_KEYS,
    DEFAULT_AUTOMATION_BUCKETS,
    AlreadyClaimedError,
    ConfigFileError,
    Settings,
    SettingsStore,
    normalize_backend_url,
    normalize_imported_theme,
)
from src.weebarr.update_check import DockerHubVersionChecker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("weebarr")
# Request URLs can carry one-time sign-in codes, so keep them out of the log.
logging.getLogger("httpx").setLevel(logging.WARNING)

ROOT = Path(__file__).resolve().parent
WEB_ROOT = web_root()
templates = Jinja2Templates(directory=str(WEB_ROOT / "templates"))

SETUP_PROXY_INDICATOR_HEADERS = (
    "CF-Connecting-IP",
    "Forwarded",
    "X-Forwarded-For",
    "X-Forwarded-Host",
    "X-Forwarded-Port",
    "X-Forwarded-Proto",
    "X-Real-IP",
)
THEME_MANIFEST_MAX_BYTES = 1024 * 1024
THEME_ZIP_MAX_BYTES = 5 * 1024 * 1024
AUTOMATION_RETRY_SECONDS = 3600
AUTOMATION_MAX_RETRIES = 3
AUTOMATION_MIN_MATCH_SCORE = 80
API_KEY_ALLOWED_PATHS = {
    "/api/health",
    "/api/seasonal",
    "/api/request",
}


def season_error_message(exc: Exception) -> str:
    """Explain a failed season lookup without exposing the raw error."""

    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
        return "AniList is getting too many requests. Wait a minute, then try again."
    if isinstance(exc, httpx.TimeoutException):
        return "AniList took too long to answer. Try again in a few minutes."
    if isinstance(exc, httpx.HTTPError):
        return (
            "Weebarr could not get the list from AniList. Try again in a few minutes."
        )
    return "Something went wrong. Try again, and check the Weebarr logs if it keeps happening."


class RequestPayload(BaseModel):
    """Payload accepted by Weebarr before forwarding to Seerr."""

    model_config = ConfigDict(populate_by_name=True)

    media_id: int = Field(..., alias="mediaId")
    anime_id: Optional[int] = Field(default=None, alias="animeId")
    title: str
    tvdb_id: Optional[int] = Field(default=None, alias="tvdbId")
    season: Optional[str] = None
    year: Optional[int] = None
    seasons: Optional[Union[list[int], str]] = None
    options: Optional["SonarrRequestOptionsPayload"] = None
    match_season: Optional[int] = Field(default=None, alias="matchSeason", ge=0)
    match_episode: Optional[int] = Field(default=None, alias="matchEpisode", ge=1)


class SonarrRequestOptionsPayload(BaseModel):
    """Optional Sonarr Direct request controls."""

    model_config = ConfigDict(populate_by_name=True)

    selected_seasons: Optional[list[int]] = Field(
        default=None,
        alias="selectedSeasons",
    )
    monitor_mode: Optional[str] = Field(default=None, alias="monitorMode")
    search_on_add: Optional[bool] = Field(default=None, alias="searchOnAdd")
    season_folder: Optional[bool] = Field(default=None, alias="seasonFolder")


class AnimeMatchPayload(BaseModel):
    """An exact service selection; backend supplies all title metadata."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    backend: Literal["seerr", "sonarr"]
    media_id: int = Field(..., alias="mediaId", gt=0, strict=True)
    season_number: Optional[int] = Field(
        default=None, alias="seasonNumber", ge=0, strict=True
    )
    episode_number: Optional[int] = Field(
        default=None, alias="episodeNumber", gt=0, strict=True
    )

    @model_validator(mode="after")
    def episode_needs_season(self) -> "AnimeMatchPayload":
        if self.episode_number is not None and self.season_number is None:
            raise ValueError("Choose a season for this episode.")
        return self


class ConnectionPayload(BaseModel):
    """Editable Seerr connection settings."""

    model_config = ConfigDict(populate_by_name=True)

    base_url: Optional[str] = Field(default=None, alias="baseUrl")
    api_key: Optional[str] = Field(default=None, alias="apiKey")
    request_seasons: Optional[str] = Field(default=None, alias="requestSeasons")
    sonarr_server_id: Optional[int] = Field(default=None, alias="sonarrServerId")
    profile_id: Optional[int] = Field(default=None, alias="profileId")
    force_quality_profile: Optional[bool] = Field(
        default=None,
        alias="forceQualityProfile",
    )
    series_type: Optional[str] = Field(default=None, alias="seriesType")
    root_folder: Optional[str] = Field(default=None, alias="rootFolder")
    language_profile_id: Optional[int] = Field(default=None, alias="languageProfileId")
    request_user_id: Optional[int] = Field(default=None, alias="requestUserId")
    tags: Optional[list[int]] = None


class SonarrConnectionPayload(BaseModel):
    """Editable Sonarr Direct settings."""

    model_config = ConfigDict(populate_by_name=True)

    base_url: Optional[str] = Field(default=None, alias="baseUrl")
    api_key: Optional[str] = Field(default=None, alias="apiKey")
    root_folder_path: Optional[str] = Field(default=None, alias="rootFolderPath")
    quality_profile_id: Optional[int] = Field(
        default=None,
        alias="qualityProfileId",
    )
    series_type: Optional[str] = Field(default=None, alias="seriesType")
    default_monitor_mode: Optional[str] = Field(
        default=None,
        alias="defaultMonitorMode",
    )
    default_search_on_add: Optional[bool] = Field(
        default=None,
        alias="defaultSearchOnAdd",
    )
    default_season_folder: Optional[bool] = Field(
        default=None,
        alias="defaultSeasonFolder",
    )
    language_profile_id: Optional[int] = Field(default=None, alias="languageProfileId")
    tags: Optional[list[int]] = None


class RequestSettingsPayload(BaseModel):
    """Editable request backend settings."""

    model_config = ConfigDict(populate_by_name=True)

    request_backend: Optional[str] = Field(default=None, alias="requestBackend")
    seerr: Optional[ConnectionPayload] = None
    sonarr: Optional[SonarrConnectionPayload] = None


class RequestBackendSelectionPayload(BaseModel):
    """First-run backend selection payload."""

    model_config = ConfigDict(populate_by_name=True)

    request_backend: Optional[str] = Field(default=None, alias="requestBackend")


class WeebarrSettingsPayload(BaseModel):
    """Editable Weebarr-local settings."""

    model_config = ConfigDict(populate_by_name=True)

    content_filter_mode: Optional[str] = Field(default=None, alias="contentFilterMode")
    strict_monitoring: Optional[bool] = Field(default=None, alias="strictMonitoring")
    automation: Optional[dict[str, Any]] = None
    theme: Optional[dict[str, Any]] = None
    automation_start_current_season: Optional[bool] = Field(
        default=None,
        alias="automationStartCurrentSeason",
    )


class AutomationScanPayload(BaseModel):
    """Manual automation scan payload."""

    model_config = ConfigDict(populate_by_name=True)

    season: Optional[str] = None
    year: Optional[int] = None
    force: bool = False


class ThemeImportUrlPayload(BaseModel):
    """Theme import from a direct URL."""

    url: str = ""


class LocalLoginPayload(BaseModel):
    """Username/password login payload for local auth mode."""

    username: str = ""
    password: str = ""
    next: Optional[str] = None


class AccessSetupPayload(BaseModel):
    """First-run access configuration payload."""

    model_config = ConfigDict(populate_by_name=True)

    username: str = ""
    password: str = ""
    confirm_password: str = Field(default="", alias="confirmPassword")


class LocalAccountPayload(BaseModel):
    """Payload for creating or updating the local account from Settings."""

    model_config = ConfigDict(populate_by_name=True)

    username: str = ""
    password: str = ""
    confirm_password: str = Field(default="", alias="confirmPassword")


def host_is_public(host: str) -> bool:
    """Return whether every address for a host is on the public internet."""

    try:
        addresses = {
            entry[4][0]
            for entry in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        }
        return bool(addresses) and all(
            ipaddress.ip_address(str(address).split("%", 1)[0]).is_global
            for address in addresses
        )
    except (OSError, ValueError):
        return False


async def download_theme(url: str) -> Any:
    """Fetch a small JSON theme manifest from a public address."""

    try:
        host = urlsplit(url).hostname
    except ValueError:
        host = None
    if not host or not await run_in_threadpool(host_is_public, host):
        raise ValueError("Theme URL must point to a public internet address.")
    body = bytearray()
    async with httpx.AsyncClient(timeout=15.0) as client:
        async with client.stream("GET", url) as response:
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > THEME_MANIFEST_MAX_BYTES:
                    raise ValueError("Theme manifest is larger than 1 MB.")
    return json.loads(bytes(body))


def read_theme_zip(payload: bytes) -> Any:
    """Read theme.json from an uploaded archive without expanding large files."""

    with ZipFile(BytesIO(payload)) as archive:
        member = next(
            (
                entry
                for entry in archive.infolist()
                if entry.filename.lower().endswith("theme.json")
            ),
            None,
        )
        if member is None:
            raise ValueError("Theme zip must include a theme.json manifest.")
        with archive.open(member) as handle:
            body = handle.read(THEME_MANIFEST_MAX_BYTES + 1)
    if len(body) > THEME_MANIFEST_MAX_BYTES:
        raise ValueError("Theme manifest is larger than 1 MB.")
    return json.loads(body)


class RateLimiter:
    """Minimal in-memory fixed-window limiter for sensitive auth/setup paths."""

    def __init__(self, *, limit: int, window_seconds: int) -> None:
        self.limit = max(1, limit)
        self.window_seconds = max(1, window_seconds)
        self._lock = RLock()
        self._windows: dict[str, tuple[float, int]] = {}

    def consume(self, key: str) -> int | None:
        """Record an attempt and return retry-after seconds when blocked."""

        now = time()
        with self._lock:
            if len(self._windows) > 1000:
                self._windows = {
                    name: window
                    for name, window in self._windows.items()
                    if now - window[0] < self.window_seconds
                }
            window_started, count = self._windows.get(key, (now, 0))
            if now - window_started >= self.window_seconds:
                window_started, count = now, 0
            if count >= self.limit:
                retry_after = max(
                    1, int(self.window_seconds - max(0, now - window_started))
                )
                self._windows[key] = (window_started, count)
                return retry_after
            self._windows[key] = (window_started, count + 1)
        return None

    def reset(self, key: str) -> None:
        with self._lock:
            self._windows.pop(key, None)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the FastAPI app."""

    base_settings = settings or Settings.from_env()
    settings_store = SettingsStore(base_settings)
    initial_settings = settings_store.get()
    if (
        initial_settings.auth_enabled
        and not initial_settings.session_secret
        and not initial_settings.setup_required
    ):
        raise RuntimeError(
            "A session secret is required when Weebarr authentication is enabled."
        )
    if initial_settings.uses_plex_auth and not initial_settings.public_url:
        raise RuntimeError(
            "WEEBARR_PUBLIC_URL is required when Plex authentication is enabled."
        )
    service = WeebarrService(settings_store.get)
    version_checker = DockerHubVersionChecker(current_version=__version__)
    asset_version = str(int(time()))
    session_secret = initial_settings.session_secret or generate_session_secret()
    login_rate_limiter = RateLimiter(
        limit=initial_settings.login_rate_limit_attempts,
        window_seconds=initial_settings.login_rate_limit_window_seconds,
    )
    setup_rate_limiter = RateLimiter(
        limit=initial_settings.setup_rate_limit_attempts,
        window_seconds=initial_settings.setup_rate_limit_window_seconds,
    )
    plex_rate_limiter = RateLimiter(
        limit=initial_settings.plex_rate_limit_attempts,
        window_seconds=initial_settings.plex_rate_limit_window_seconds,
    )
    api_key_rate_limiter = RateLimiter(limit=10, window_seconds=300)
    # Slow hashes only need checking once per key and process.
    verified_api_key: dict[str, str] = {}
    trusted_proxies = []
    for entry in initial_settings.trusted_proxies or []:
        try:
            trusted_proxies.append(ipaddress.ip_network(entry, strict=False))
        except ValueError as exc:
            raise RuntimeError(
                "WEEBARR_TRUSTED_PROXIES must list IP addresses or CIDR ranges."
            ) from exc

    @contextlib.asynccontextmanager
    async def automation_lifespan(app: FastAPI):
        async def automation_daemon() -> None:
            while True:
                await maybe_run_scheduled_automation()
                await asyncio.sleep(3600)

        app.state.automation_task = asyncio.create_task(automation_daemon())
        try:
            yield
        finally:
            task = getattr(app.state, "automation_task", None)
            app.state.automation_task = None
            if task is None:
                return
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        title="Weebarr",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        lifespan=automation_lifespan,
    )
    app.state.automation_lock = asyncio.Lock()
    app.state.automation_task = None
    app.state.automation_retry_at = 0.0
    app.state.automation_retries = 0
    app.state.version_checker = version_checker

    app.mount(
        "/static",
        StaticFiles(directory=str(WEB_ROOT / "static")),
        name="static",
    )

    @app.exception_handler(ConfigFileError)
    async def config_file_error(_request: Request, exc: ConfigFileError):
        logger.error("%s", exc)
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    def current_settings() -> Settings:
        return settings_store.get()

    def sanitize_next_path(value: str | None) -> str:
        candidate = (value or "").strip()
        # Browsers drop control characters and read a backslash as a slash.
        if (
            not candidate.startswith("/")
            or candidate.startswith("//")
            or "\\" in candidate
            or any(
                ord(character) < 32 or ord(character) == 127 for character in candidate
            )
        ):
            return DEFAULT_REDIRECT_PATH
        return candidate

    def current_auth_user(request: Request) -> AuthUser | None:
        user = AuthUser.from_session(request.session.get("auth_user"))
        if user is None:
            return None
        settings_now = current_settings()
        enabled = (
            settings_now.uses_plex_auth
            if user.mode == "plex"
            else settings_now.uses_local_auth
        )
        session_id = str(request.session.get("session_id") or "")
        fingerprint = str(request.session.get("credentials") or "")
        if (
            enabled
            and session_id
            and not settings_store.session_revoked(session_id)
            and secrets.compare_digest(
                fingerprint.encode(),
                credential_fingerprint(
                    settings_now, user.mode, session_secret
                ).encode(),
            )
        ):
            return user
        # Drop the stale identity so the cookie is not renewed with it.
        clear_auth_session(request)
        return None

    def set_auth_user(request: Request, user: AuthUser) -> None:
        request.session["auth_user"] = build_session_user_payload(user)
        request.session["session_id"] = secrets.token_urlsafe(16)
        request.session["credentials"] = credential_fingerprint(
            current_settings(), user.mode, session_secret
        )
        request.session.pop("plex_pending", None)
        request.state.auth_user = user

    def clear_auth_session(request: Request) -> None:
        for key in ("auth_user", "session_id", "credentials", "plex_pending"):
            request.session.pop(key, None)
        request.state.auth_user = None

    async def api_key_authorized(request: Request) -> bool:
        header_key = request.headers.get("X-API-Key", "").strip()
        bearer = request.headers.get("Authorization", "").strip()
        bearer_key = bearer[7:].strip() if bearer.lower().startswith("bearer ") else ""
        candidates = [key for key in (header_key, bearer_key) if key]
        settings_now = current_settings()
        if not api_key_uses_slow_hash(settings_now):
            return any(verify_api_key(settings_now, key) for key in candidates)

        stored_hash = settings_now.app_api_key_hash
        for key in candidates:
            digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
            if verified_api_key.get(stored_hash) == digest:
                return True
        for key in candidates:
            enforce_rate_limit(
                request,
                api_key_rate_limiter,
                scope="api-key",
                detail="Too many invalid API key attempts. Try again shortly.",
            )
            if await run_in_threadpool(verify_api_key, settings_now, key):
                api_key_rate_limiter.reset(rate_limit_key("api-key", request))
                verified_api_key.clear()
                verified_api_key[stored_hash] = hashlib.sha256(
                    key.encode("utf-8")
                ).hexdigest()
                return True
        return False

    def bootstrap_token_authorized(request: Request) -> bool:
        if request.session.get("bootstrap_authorized") is True:
            return True

        settings_now = current_settings()
        if not settings_now.bootstrap_token_enabled:
            return False

        header_value = request.headers.get("X-Weebarr-Bootstrap-Token", "")
        bearer = request.headers.get("Authorization", "").strip()
        bearer_token = (
            bearer[7:].strip() if bearer.lower().startswith("bearer ") else ""
        )
        query_value = request.query_params.get("bootstrap", "")
        candidate = header_value or query_value or bearer_token
        if not verify_bootstrap_token(settings_now, candidate):
            return False
        request.session["bootstrap_authorized"] = True
        return True

    def api_key_path_allowed(path: str) -> bool:
        if path in API_KEY_ALLOWED_PATHS:
            return True
        if path.startswith("/api/anime/") and path.endswith("/characters"):
            parts = path.strip("/").split("/")
            return (
                len(parts) == 4
                and parts[0] == "api"
                and parts[1] == "anime"
                and parts[2].isdigit()
                and parts[3] == "characters"
            )
        return False

    def connection_summary() -> dict[str, Any]:
        return settings_store.connection_summary()

    def request_settings_summary() -> dict[str, Any]:
        return settings_store.request_settings_summary()

    def weebarr_summary() -> dict[str, Any]:
        return settings_store.weebarr_summary()

    def access_summary() -> dict[str, Any]:
        return settings_store.access_summary()

    def missing_request_backend_fields(settings_now: Settings) -> list[str]:
        if settings_now.active_request_backend == "sonarr":
            missing: list[str] = []
            if not settings_now.sonarr_base_url:
                missing.append("Sonarr Host")
            if not settings_now.sonarr_api_key:
                missing.append("API Key")
            if not settings_now.sonarr_root_folder_path:
                missing.append("Root Folder Path")
            if settings_now.sonarr_quality_profile_id is None:
                missing.append("Quality Profile ID")
            if settings_now.sonarr_series_type is None:
                missing.append("Series Type")
            return missing

        seerr_missing: list[str] = []
        if not settings_now.seerr_base_url:
            seerr_missing.append("Seerr Base URL")
        if not settings_now.seerr_api_key:
            seerr_missing.append("API Key")
        return seerr_missing

    def auth_summary(request: Request) -> dict[str, Any]:
        user = current_auth_user(request)
        settings_now = current_settings()
        if settings_now.uses_local_auth and settings_now.uses_plex_auth:
            access_copy = (
                "Single-admin access allows either the configured local account or "
                "the claimed Plex account."
            )
            signin_copy = "Username/password or Plex"
        elif settings_now.uses_plex_auth:
            access_copy = "Single-admin access is locked to the claimed Plex account."
            signin_copy = "Plex only"
        elif settings_now.uses_local_auth:
            access_copy = (
                "Single-admin access uses the configured local username and password."
            )
            signin_copy = "Username/password"
        else:
            access_copy = "Authentication has not been configured yet."
            signin_copy = "Setup required"
        return {
            "auth_enabled": settings_now.auth_enabled,
            "auth_mode": settings_now.effective_auth_mode,
            "plex_login_enabled": settings_now.plex_login_enabled,
            "local_login_enabled": settings_now.uses_local_auth,
            "auth_user_name": user.display_name if user else None,
            "auth_user_mode": user.mode if user else None,
            "auth_access_copy": access_copy,
            "auth_signin_copy": signin_copy,
        }

    def bucket_label_map() -> dict[str, str]:
        return {
            "s_tier": "S-Tier",
            "canon": "Canon",
            "bingeable": "Bingeable",
            "filler": "Filler",
        }

    def current_theme_summary() -> dict[str, Any]:
        theme_summary = weebarr_summary().get("theme")
        return theme_summary if isinstance(theme_summary, dict) else {}

    def save_imported_theme(manifest: Any) -> Settings:
        try:
            manifest = normalize_imported_theme(manifest)
            theme_id = manifest["id"]
            imported = dict(current_settings().theme_imports or {})
            imported[theme_id] = manifest
            return settings_store.save_weebarr(
                {
                    "theme_imports": imported,
                    "active_theme_id": theme_id,
                }
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    def parse_timestamp(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    def automation_due(settings_now: Settings) -> bool:
        if not settings_now.automation_enabled:
            return False
        if time() < app.state.automation_retry_at:
            return False
        last_scan = parse_timestamp(settings_now.automation_last_scan_at)
        if last_scan is None:
            return True
        if last_scan.tzinfo is None:
            last_scan = last_scan.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - last_scan >= timedelta(
            days=settings_now.automation_scan_interval_days,
            hours=settings_now.automation_scan_interval_hours,
        )

    async def run_automation_scan(
        *,
        season: str | None = None,
        year: int | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        async with app.state.automation_lock:
            settings_now = current_settings()
            target_season, target_year = (
                (season.upper(), year)
                if season and year is not None
                else service.current_season()
            )
            enabled_buckets = settings_now.automation_enabled_buckets or dict(
                DEFAULT_AUTOMATION_BUCKETS
            )
            bucket_labels = bucket_label_map()
            active_labels = {
                bucket_labels[key]
                for key, enabled in enabled_buckets.items()
                if enabled and key in bucket_labels
            }
            matched = 0
            eligible = 0
            requested = 0
            skipped = 0
            failed = 0
            message = ""
            requested_titles: list[str] = []

            def build_result() -> dict[str, Any]:
                return {
                    "success": True,
                    "season": target_season,
                    "year": target_year,
                    "matched": matched,
                    "eligible": eligible,
                    "requested": requested,
                    "skipped": skipped,
                    "failed": failed,
                    "message": message,
                    "requestedTitles": requested_titles,
                }

            if not settings_now.request_backend_configured:
                backend_name = (
                    "Sonarr Direct"
                    if settings_now.active_request_backend == "sonarr"
                    else "Seerr"
                )
                message = f"{backend_name} is not configured."
                return build_result()
            if not active_labels:
                message = "Enable at least one automation bucket first."
                return build_result()
            if not force and not automation_due(settings_now):
                message = "Automation scan is not due yet."
                return build_result()

            payload = annotate_weebarr_requests(
                await service.seasonal_anime(
                    season=target_season,
                    year=target_year,
                    per_page=48,
                ),
                season=target_season,
                year=target_year,
            )
            now_iso = datetime.now(timezone.utc).isoformat()
            items = payload.get("items")
            payload_items = items if isinstance(items, list) else []
            for item_raw in payload_items:
                if not isinstance(item_raw, dict):
                    continue
                item = item_raw
                if item.get("bucket") not in active_labels:
                    continue
                matched += 1
                request_state = dict(item.get("request") or item.get("seerr") or {})
                if request_state.get("state") == "unavailable":
                    failed += 1
                    continue
                score = request_state.get("matchScore")
                if (
                    # A declined title needs a person to ask for it again.
                    request_state.get("state") == "declined"
                    # The chosen season is already being watched by the backend.
                    or request_state.get("targetMonitored")
                    # Without a known season this would request the whole series.
                    or request_state.get("seasonUnresolved")
                    # Seerr would request the whole season for one episode.
                    or (
                        request_state.get("matchEpisode") is not None
                        and settings_now.active_request_backend == "seerr"
                    )
                    or (
                        not request_state.get("manualMatch")
                        and isinstance(score, int)
                        and score < AUTOMATION_MIN_MATCH_SCORE
                    )
                ):
                    skipped += 1
                    continue
                if not request_state.get("requestable"):
                    skipped += 1
                    continue
                media_id = request_state.get("tmdbId") or request_state.get("seriesId")
                if media_id is None:
                    media_id = request_state.get("tvdbId")
                if media_id is None:
                    skipped += 1
                    continue
                eligible += 1
                try:
                    request_options = None
                    if settings_now.active_request_backend == "sonarr":
                        sent_seasons = request_state.get("requestSeasons") or []
                        if sent_seasons:
                            request_options = {"selectedSeasons": sent_seasons}
                    request_result = await service.request_title(
                        media_id=int(media_id),
                        title=str(item.get("title") or "Unknown"),
                        tvdb_id=request_state.get("tvdbId"),
                        seasons=request_state.get("requestSeasons")
                        or settings_now.seerr_request_seasons,
                        options=request_options,
                        **(
                            {"episode": request_state["matchEpisode"]}
                            if request_state.get("matchEpisode") is not None
                            else {}
                        ),
                    )
                    record = settings_store.record_request(
                        {
                            "anilist_id": item.get("id"),
                            "backend": settings_now.active_request_backend,
                            "tmdb_id": request_state.get("tmdbId"),
                            "tvdb_id": request_state.get("tvdbId"),
                            "sonarr_series_id": request_result.get("seriesId")
                            or request_state.get("seriesId"),
                            "title": item.get("title"),
                            "season": target_season,
                            "year": target_year,
                            "requested_at": now_iso,
                            "request_seasons": request_result.get("sentSeasons", []),
                            "request_state": (
                                (request_result.get("requestState") or {}).get("state")
                            ),
                            "request_label": (
                                (request_result.get("requestState") or {}).get("label")
                            ),
                        }
                    )
                    requested += 1
                    requested_titles.append(str(record["title"]))
                except Exception:
                    logger.exception(
                        "Automation request failed for %s",
                        item.get("title") or item.get("id"),
                    )
                    failed += 1

            message = f"Processed {matched} titles across enabled buckets."
            if failed and app.state.automation_retries < AUTOMATION_MAX_RETRIES:
                app.state.automation_retries += 1
                app.state.automation_retry_at = time() + AUTOMATION_RETRY_SECONDS
                message += f" {failed} failed. Scheduled scans retry in about an hour."
            else:
                app.state.automation_retries = 0
                app.state.automation_retry_at = 0.0
                settings_store.save_weebarr(
                    {
                        "automation_last_scan_at": now_iso,
                        "automation_last_processed_season": target_season,
                        "automation_last_processed_year": target_year,
                    }
                )
            service.clear_cache()
            return build_result()

    async def maybe_run_scheduled_automation() -> None:
        settings_now = current_settings()
        if (
            app.state.automation_lock.locked()
            or not settings_now.automation_enabled
            or not automation_due(settings_now)
        ):
            return
        try:
            await run_automation_scan()
        except Exception:
            app.state.automation_retry_at = time() + AUTOMATION_RETRY_SECONDS
            logger.exception("Scheduled automation scan failed")

    def annotate_weebarr_requests(
        payload: dict[str, Any],
        *,
        season: str,
        year: int,
    ) -> dict[str, Any]:
        history = settings_store.request_history(season=season, year=year)
        history_by_anilist = {
            str(record["anilist_id"]): {
                "backend": record["backend"],
                "requestedAt": record["requested_at"],
                "requestSeasons": record["request_seasons"],
                "tmdbId": record["tmdb_id"],
                "tvdbId": record["tvdb_id"],
                "sonarrSeriesId": record["sonarr_series_id"],
                "title": record["title"],
                "requestState": record["request_state"],
                "requestLabel": record["request_label"],
            }
            for record in history
        }
        items = []
        for item in payload.get("items", []):
            enriched = dict(item)
            weebarr_request = history_by_anilist.get(str(item.get("id")))
            enriched["weebarrRequest"] = weebarr_request
            if weebarr_request and weebarr_request.get("backend") == "seerr":
                request_state = dict(
                    enriched.get("request") or enriched.get("seerr") or {}
                )
                assigned_season = request_state.get("matchSeason")
                # An older request may be for a different show or season.
                covers_match = assigned_season is None or (
                    weebarr_request["tmdbId"] == request_state.get("tmdbId")
                    and assigned_season in weebarr_request["requestSeasons"]
                )
                if covers_match and request_state.get("state") in {
                    "missing",
                    "season_missing",
                    "missing_mapping",
                }:
                    request_state["state"] = "requested"
                    request_state["label"] = "Requested"
                    request_state["requestable"] = False
                enriched["request"] = request_state
                enriched["seerr"] = request_state
            items.append(enriched)
        return {**payload, "items": items}

    def is_local_ip(value: str) -> bool:
        candidate = value.strip()
        if not candidate:
            return False
        try:
            address = ipaddress.ip_address(candidate)
        except ValueError:
            return False
        return address.is_private or address.is_loopback or address.is_link_local

    def normalize_host(value: str) -> str:
        host = value.strip().lower()
        if not host:
            return ""
        if "://" in host:
            host = host.split("://", 1)[1]
        host = host.split("/", 1)[0]
        if host.startswith("[") and "]" in host:
            host = host[1 : host.index("]")]
        elif ":" in host:
            host = host.rsplit(":", 1)[0]
        return host

    def is_local_host(value: str) -> bool:
        host = normalize_host(value)
        if not host:
            return False
        if host in {
            "localhost",
            "127.0.0.1",
            "::1",
            "0.0.0.0",
            "testserver",
            "host.docker.internal",
        }:
            return True
        if host.endswith(".local"):
            return True
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return address.is_private or address.is_loopback or address.is_link_local

    def request_uses_proxy_headers(request: Request) -> bool:
        return any(
            request.headers.get(header_name, "").strip()
            for header_name in SETUP_PROXY_INDICATOR_HEADERS
        )

    def direct_client_ip(request: Request) -> str:
        return request.client.host if request.client and request.client.host else ""

    def request_is_direct_local(request: Request) -> bool:
        client_host = direct_client_ip(request)
        if client_host == "testclient":
            return is_local_host(request.url.hostname or "")
        return is_local_ip(client_host)

    def setup_request_allowed(request: Request) -> bool:
        if bootstrap_token_authorized(request):
            return True
        if request_uses_proxy_headers(request):
            return False
        return request_is_direct_local(request)

    def is_trusted_proxy(value: str) -> bool:
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            return False
        return any(address in network for network in trusted_proxies)

    def rate_limit_client(request: Request) -> str:
        """Follow forwarded addresses only as far as trusted proxies report them."""

        client = direct_client_ip(request)
        if not is_trusted_proxy(client):
            return client
        forwarded = ",".join(request.headers.getlist("X-Forwarded-For")).split(",")
        for hop in reversed([value.strip() for value in forwarded]):
            try:
                ipaddress.ip_address(hop)
            except ValueError:
                break
            client = hop
            if not is_trusted_proxy(hop):
                break
        return client

    def rate_limit_key(scope: str, request: Request) -> str:
        return f"{scope}:{rate_limit_client(request) or 'unknown'}"

    def enforce_rate_limit(
        request: Request,
        limiter: RateLimiter,
        *,
        scope: str,
        detail: str,
    ) -> None:
        retry_after = limiter.consume(rate_limit_key(scope, request))
        if retry_after is None:
            return
        raise HTTPException(
            status_code=429,
            detail=detail,
            headers={"Retry-After": str(retry_after)},
        )

    def setup_blocked_response(request: Request) -> HTMLResponse:
        settings_now = current_settings()
        if settings_now.bootstrap_token_enabled:
            hint_html = "<p class='auth-alt-copy'>Finish first-run setup from a direct local/private-network address, or supply the configured bootstrap token for an intentional remote claim.</p>"
        else:
            hint_html = "<p class='auth-alt-copy'>Finish first-run setup from a direct local/private-network address. Setup requests forwarded through a proxy or tunnel are blocked until the app is claimed.</p>"
        content = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Weebarr - Setup Locked</title>
    <meta name="theme-color" content="#08101a" />
    <meta name="apple-mobile-web-app-capable" content="yes" />
    <meta name="apple-mobile-web-app-title" content="Weebarr" />
    <link rel="manifest" href="/manifest.webmanifest?v={asset_version}" />
    <link rel="icon" href="/static/img/weebarr-mark.svg?v={asset_version}" type="image/svg+xml" />
    <link rel="apple-touch-icon" href="/static/img/weebarr-pwa-180.png?v={asset_version}" />
    <link rel="stylesheet" href="/static/css/weebarr.css?v={asset_version}" />
  </head>
  <body data-theme="dark" data-page="setup">
    <main class="auth-screen">
      <section class="auth-panel auth-panel-setup">
        <div class="auth-brand">
          <img class="auth-wordmark" src="/static/img/weebarr-wordmark.svg?v={asset_version}" alt="Weebarr" />
          <p>First-run setup is only available from a trusted bootstrap path.</p>
        </div>
        <div class="auth-banner" data-tone="error">Setup is blocked from this address.</div>
        {hint_html}
      </section>
    </main>
  </body>
</html>"""
        return HTMLResponse(status_code=403, content=content)

    def plex_allowed_user_values(user: dict[str, Any]) -> list[str]:
        candidates = [
            str(user.get("username") or "").strip(),
            str(user.get("email") or "").strip(),
        ]
        seen: set[str] = set()
        normalized: list[str] = []
        for candidate in candidates:
            folded = candidate.casefold()
            if not candidate or folded in seen:
                continue
            seen.add(folded)
            normalized.append(candidate)
        return normalized

    def login_error_message(error: str | None) -> str | None:
        return {
            "invalid_credentials": "That username or password did not match this Weebarr instance.",
            "plex_pending": "The Plex sign-in session expired. Start the Plex auth flow again.",
            "plex_incomplete": "Plex did not finish the sign-in handoff in time. Try again.",
            "plex_not_allowed": "That Plex account is not allowed to access this Weebarr instance.",
            "plex_failed": "Plex sign-in could not be completed. Try again.",
            "plex_public_url_required": "Set WEEBARR_PUBLIC_URL before using Plex sign-in so Weebarr can send Plex a trusted callback URL.",
            "rate_limited": "Too many recent sign-in attempts. Wait a moment and try again.",
        }.get((error or "").strip().lower())

    def setup_error_message(error: str | None) -> str | None:
        return {
            "plex_failed": "Plex sign-in could not be completed. Try again.",
            "plex_public_url_required": "Set WEEBARR_PUBLIC_URL before using Plex setup so Weebarr can send Plex a trusted callback URL.",
            "rate_limited": "Too many recent setup attempts. Wait a moment and try again.",
        }.get((error or "").strip().lower())

    def dashboard_context(
        request: Request,
        *,
        page_name: str,
        page_title: str,
        page_subtitle: str,
        initial_filter: str,
    ) -> dict[str, Any]:
        request_summary = request_settings_summary()
        seerr_summary = connection_summary()
        season, year = service.current_season()
        return {
            "request": request,
            "version": __version__,
            "asset_version": asset_version,
            "default_season": season,
            "default_year": year,
            "seerr_configured": seerr_summary["configured"],
            "seerr_base_url": seerr_summary["baseUrl"],
            "request_settings": request_summary,
            "request_backend": request_summary["requestBackend"],
            "request_backend_configured": request_summary["requestBackendConfigured"],
            "page_name": page_name,
            "page_title": page_title,
            "page_subtitle": page_subtitle,
            "initial_filter": initial_filter,
            "weebarr": weebarr_summary(),
            "access": access_summary(),
            **auth_summary(request),
        }

    def login_context(request: Request) -> dict[str, Any]:
        settings_now = current_settings()
        return {
            "request": request,
            "version": __version__,
            "asset_version": asset_version,
            "auth_mode": settings_now.effective_auth_mode,
            "local_login_enabled": settings_now.uses_local_auth,
            "plex_login_enabled": settings_now.plex_login_enabled,
            "next_path": sanitize_next_path(request.query_params.get("next")),
            "error_message": login_error_message(request.query_params.get("error")),
            "theme_context": current_theme_summary(),
        }

    def setup_context(request: Request) -> dict[str, Any]:
        return {
            "request": request,
            "version": __version__,
            "asset_version": asset_version,
            "setup_required": current_settings().setup_required,
            "error_message": setup_error_message(request.query_params.get("error")),
            "theme_context": current_theme_summary(),
        }

    def backend_setup_context(request: Request) -> dict[str, Any]:
        return {
            "request": request,
            "version": __version__,
            "asset_version": asset_version,
            "request_settings": request_settings_summary(),
            "access": access_summary(),
            "theme_context": current_theme_summary(),
        }

    class AuthGateMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            request.state.auth_user = current_auth_user(request)
            settings_now = current_settings()
            path = request.url.path

            if settings_now.setup_required:
                if path.startswith("/static") or path in {
                    "/api/health",
                    "/manifest.webmanifest",
                    "/service-worker.js",
                }:
                    return await call_next(request)
                if path in {
                    "/setup",
                    "/api/setup/status",
                    "/api/setup/access",
                    "/auth/plex/start",
                    "/auth/plex/callback",
                }:
                    if setup_request_allowed(request):
                        return await call_next(request)
                    if path.startswith("/api/"):
                        return JSONResponse(
                            status_code=403,
                            content={
                                "detail": "First-run setup is only available from a trusted bootstrap path."
                            },
                        )
                    return setup_blocked_response(request)
                if path.startswith("/api/"):
                    return JSONResponse(
                        status_code=409,
                        content={
                            "detail": "Weebarr setup is required before using the API."
                        },
                    )
                if setup_request_allowed(request):
                    return RedirectResponse(url="/setup")
                return setup_blocked_response(request)

            if not settings_now.auth_enabled:
                return await call_next(request)

            if path.startswith("/static") or path in {
                "/api/health",
                "/login",
                "/logout",
                "/api/auth/login",
                "/auth/plex/start",
                "/auth/plex/callback",
                "/manifest.webmanifest",
                "/service-worker.js",
            }:
                return await call_next(request)

            try:
                api_key_valid = path.startswith("/api/") and await api_key_authorized(
                    request
                )
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                    headers=exc.headers,
                )
            if api_key_valid:
                if api_key_path_allowed(path):
                    return await call_next(request)
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": "Automation API keys cannot access this endpoint."
                    },
                )

            if request.state.auth_user is not None:
                return await call_next(request)

            if path.startswith("/api/"):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Authentication required"},
                )

            next_path = request.url.path
            if request.url.query:
                next_path = f"{next_path}?{request.url.query}"
            return RedirectResponse(
                url=f"/login?next={quote(sanitize_next_path(next_path), safe='/%?=&')}"
            )

    class SecurityHeadersMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            nonce = secrets.token_urlsafe(16)
            request.state.csp_nonce = nonce
            response = await call_next(request)
            headers = response.headers
            headers.setdefault("X-Content-Type-Options", "nosniff")
            headers.setdefault("X-Frame-Options", "SAMEORIGIN")
            headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
            # The API explorer loads its own scripts from a public CDN.
            if request.url.path != "/api/docs":
                headers.setdefault(
                    "Content-Security-Policy",
                    "default-src 'self'; "
                    f"script-src 'self' 'nonce-{nonce}'; "
                    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                    "font-src 'self' https://fonts.gstatic.com; "
                    "img-src 'self' data: http: https:; "
                    "frame-src https://www.youtube-nocookie.com "
                    "https://www.dailymotion.com; "
                    "object-src 'none'; base-uri 'self'; form-action 'self'; "
                    "frame-ancestors 'self'",
                )
            return response

    app.add_middleware(AuthGateMiddleware)
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_secret,
        session_cookie=initial_settings.session_cookie_name,
        max_age=initial_settings.session_max_age_seconds,
        same_site="lax",
        https_only=bool(
            initial_settings.public_url
            and initial_settings.public_url.startswith("https://")
        ),
    )
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        if current_settings().setup_required:
            return RedirectResponse(url="/setup")
        return RedirectResponse(url="/seasonal")

    @app.api_route(
        "/manifest.webmanifest",
        methods=["GET", "HEAD"],
        include_in_schema=False,
    )
    async def web_manifest() -> FileResponse:
        return FileResponse(
            WEB_ROOT / "static" / "manifest.webmanifest",
            media_type="application/manifest+json",
        )

    @app.api_route(
        "/service-worker.js",
        methods=["GET", "HEAD"],
        include_in_schema=False,
    )
    async def service_worker() -> FileResponse:
        return FileResponse(
            WEB_ROOT / "static" / "service-worker.js",
            media_type="application/javascript",
            headers={
                "Cache-Control": "no-cache",
                "Service-Worker-Allowed": "/",
            },
        )

    @app.get("/setup", response_class=HTMLResponse, include_in_schema=False)
    async def setup_page(request: Request):
        settings_now = current_settings()
        if not settings_now.setup_required:
            if settings_now.request_backend_required and current_auth_user(request):
                return RedirectResponse(url="/setup/backend")
            if current_auth_user(request):
                return RedirectResponse(url=DEFAULT_REDIRECT_PATH)
            return RedirectResponse(url="/login")
        return templates.TemplateResponse(
            request=request,
            name="setup.html",
            context=setup_context(request),
        )

    @app.get("/setup/backend", response_class=HTMLResponse, include_in_schema=False)
    async def backend_setup_page(request: Request):
        settings_now = current_settings()
        if settings_now.setup_required:
            return RedirectResponse(url="/setup")
        if not current_auth_user(request):
            return RedirectResponse(url="/login?next=/setup/backend")
        if not settings_now.request_backend_required:
            return RedirectResponse(url=DEFAULT_REDIRECT_PATH)
        return templates.TemplateResponse(
            request=request,
            name="setup-backend.html",
            context=backend_setup_context(request),
        )

    @app.get("/api/setup/status")
    async def setup_status() -> dict[str, Any]:
        return access_summary()

    @app.post("/api/setup/access")
    async def complete_setup(
        request: Request,
        payload: AccessSetupPayload,
    ) -> dict[str, Any]:
        if not current_settings().setup_required:
            raise HTTPException(
                status_code=409, detail="Weebarr access is already configured."
            )
        enforce_rate_limit(
            request,
            setup_rate_limiter,
            scope="setup",
            detail="Too many recent setup attempts. Try again shortly.",
        )
        username = payload.username.strip()
        password = payload.password
        if not username:
            raise HTTPException(status_code=400, detail="Username is required.")
        if len(password) < 8:
            raise HTTPException(
                status_code=400,
                detail="Password must be at least 8 characters.",
            )
        if password != payload.confirm_password:
            raise HTTPException(status_code=400, detail="Passwords do not match.")

        password_hash = await run_in_threadpool(hash_secret, password)
        try:
            updated = settings_store.claim(
                {
                    "mode": "local",
                    "username": username,
                    "password_hash": password_hash,
                    "session_secret": session_secret,
                    "plex_allowed_users": None,
                }
            )
        except AlreadyClaimedError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        set_auth_user(
            request,
            AuthUser(
                mode="local",
                username=username,
                display_name=username,
            ),
        )
        setup_rate_limiter.reset(rate_limit_key("setup", request))
        request.session.pop("bootstrap_authorized", None)
        return {
            "success": True,
            "mode": updated.effective_auth_mode,
            "redirectTo": (
                "/setup/backend"
                if updated.request_backend_required
                else DEFAULT_REDIRECT_PATH
            ),
        }

    @app.get("/login", response_class=HTMLResponse, include_in_schema=False)
    async def login_page(request: Request):
        settings_now = current_settings()
        if settings_now.setup_required:
            return RedirectResponse(url="/setup")
        if not settings_now.auth_enabled:
            return RedirectResponse(url=DEFAULT_REDIRECT_PATH)
        if current_auth_user(request):
            if settings_now.request_backend_required:
                return RedirectResponse(url="/setup/backend")
            return RedirectResponse(
                url=sanitize_next_path(request.query_params.get("next"))
            )
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context=login_context(request),
        )

    @app.post("/api/auth/login")
    async def local_login(
        request: Request,
        payload: LocalLoginPayload,
    ) -> dict[str, Any]:
        settings_now = current_settings()
        if not settings_now.local_auth_configured:
            raise HTTPException(
                status_code=404, detail="Local sign-in is not configured."
            )
        limit_key = rate_limit_key("login", request)
        retry_after = login_rate_limiter.consume(limit_key)
        if retry_after is not None:
            raise HTTPException(
                status_code=429,
                detail="Too many recent sign-in attempts. Try again shortly.",
                headers={"Retry-After": str(retry_after)},
            )

        if not await run_in_threadpool(
            verify_local_credentials,
            settings_now,
            username=payload.username,
            password=payload.password,
        ):
            raise HTTPException(status_code=401, detail="Invalid username or password.")

        login_rate_limiter.reset(limit_key)
        user = AuthUser(
            mode="local",
            username=settings_now.auth_username,
            display_name=settings_now.auth_username,
        )
        set_auth_user(request, user)
        return {
            "success": True,
            "redirectTo": (
                "/setup/backend"
                if settings_now.request_backend_required
                else sanitize_next_path(payload.next)
            ),
        }

    @app.get("/auth/plex/start", include_in_schema=False)
    async def plex_auth_start(
        request: Request,
        next: str | None = None,
    ) -> RedirectResponse:
        settings_now = current_settings()
        # Only the saved state decides whether this visit can claim the instance.
        setup_claim = settings_now.setup_required
        if not setup_claim and not settings_now.plex_login_enabled:
            return RedirectResponse(url="/login")
        if not settings_now.public_url:
            error_redirect = "/setup?error=plex_public_url_required"
            if not setup_claim:
                error_redirect = "/login?error=plex_public_url_required"
            return RedirectResponse(url=error_redirect)
        enforce_rate_limit(
            request,
            plex_rate_limiter,
            scope="plex",
            detail="Too many recent Plex sign-in attempts. Try again shortly.",
        )

        pin = await create_plex_pin(settings_now)
        request.session["plex_pending"] = {
            "id": pin.get("id"),
            "code": pin.get("code"),
            "next": sanitize_next_path(next),
            "setup": setup_claim,
        }
        forward_url = f"{settings_now.public_url.rstrip('/')}/auth/plex/callback"
        auth_url = build_plex_auth_url(
            settings_now,
            code=str(pin.get("code") or ""),
            forward_url=forward_url,
        )
        return RedirectResponse(url=auth_url)

    @app.get("/auth/plex/callback", include_in_schema=False)
    async def plex_auth_callback(request: Request) -> RedirectResponse:
        settings_now = current_settings()
        pending = request.session.get("plex_pending")
        setup_claim = settings_now.setup_required
        if setup_claim and not setup_request_allowed(request):
            request.session.pop("plex_pending", None)
            return RedirectResponse(url="/setup")
        if not setup_claim and not settings_now.plex_login_enabled:
            return RedirectResponse(url="/login")

        if (
            not isinstance(pending, dict)
            or not pending.get("id")
            or not pending.get("code")
            or bool(pending.get("setup")) != setup_claim
        ):
            return RedirectResponse(url="/login?error=plex_pending")

        auth_token = None
        for _ in range(8):
            pin_state = await fetch_plex_pin(
                settings_now,
                pin_id=int(pending["id"]),
                code=str(pending["code"]),
            )
            auth_token = pin_state.get("authToken")
            if auth_token:
                break
            await asyncio.sleep(1)

        if not auth_token:
            request.session.pop("plex_pending", None)
            return RedirectResponse(url="/login?error=plex_incomplete")

        user_payload = await fetch_plex_user(settings_now, token=str(auth_token))
        if setup_claim:
            allowed_users = plex_allowed_user_values(user_payload)
            if not allowed_users:
                return RedirectResponse(url="/setup?error=plex_failed")
            try:
                updated = settings_store.claim(
                    {
                        "mode": "plex",
                        "username": None,
                        "password_hash": None,
                        "session_secret": session_secret,
                        "plex_allowed_users": allowed_users,
                        "plex_account_id": plex_account_id(user_payload) or None,
                    }
                )
            except AlreadyClaimedError:
                request.session.pop("plex_pending", None)
                return RedirectResponse(url="/login?error=plex_not_allowed")
            settings_now = updated
            request.session.pop("bootstrap_authorized", None)
        if not plex_user_allowed(settings_now, user_payload):
            request.session.pop("plex_pending", None)
            return RedirectResponse(url="/login?error=plex_not_allowed")
        account_id = plex_account_id(user_payload)
        if (
            settings_now.plex_claimed
            and not settings_now.plex_account_id
            and account_id
        ):
            settings_store.save_auth({"plex_account_id": account_id})

        set_auth_user(request, plex_auth_user(user_payload))
        if settings_now.request_backend_required:
            return RedirectResponse(url="/setup/backend")
        return RedirectResponse(
            url=sanitize_next_path(str(pending.get("next") or DEFAULT_REDIRECT_PATH))
        )

    @app.get("/logout", include_in_schema=False)
    async def logout(request: Request) -> RedirectResponse:
        session_id = str(request.session.get("session_id") or "")
        if current_auth_user(request) is not None:
            try:
                settings_store.revoke_session(
                    session_id, initial_settings.session_max_age_seconds
                )
            except (OSError, ConfigFileError):
                logger.exception("Could not save the signed-out session")
        clear_auth_session(request)
        return RedirectResponse(url="/login")

    @app.get("/seasonal", response_class=HTMLResponse, include_in_schema=False)
    async def seasonal_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context=dashboard_context(
                request,
                page_name="seasonal",
                page_title="Seasonal Anime",
                page_subtitle=(
                    "Track each anime season by popularity, dub signal, airing "
                    "cadence, and backend-aware request status across Seerr or "
                    "Sonarr Direct."
                ),
                initial_filter="all",
            ),
        )

    @app.get("/requests", response_class=HTMLResponse, include_in_schema=False)
    async def requests_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context=dashboard_context(
                request,
                page_name="requests",
                page_title="Requested Anime",
                page_subtitle=(
                    "Review the titles this season that Weebarr has already sent "
                    "through the active request backend."
                ),
                initial_filter="all",
            ),
        )

    @app.get("/settings", response_class=HTMLResponse, include_in_schema=False)
    async def settings_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="settings.html",
            context={
                "request": request,
                "version": __version__,
                "asset_version": asset_version,
                "weebarr": weebarr_summary(),
                "connection": connection_summary(),
                "request_settings": request_settings_summary(),
                "access": access_summary(),
                **auth_summary(request),
            },
        )

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        settings_now = current_settings()
        return {
            "status": "healthy",
            "app": "weebarr",
            "version": __version__,
            "requestBackend": settings_now.active_request_backend,
            "requestBackendConfigured": settings_now.request_backend_configured,
            "seerr_configured": settings_now.seerr_configured,
        }

    @app.get("/api/update-status")
    async def update_status() -> dict[str, Any]:
        status = await app.state.version_checker.status()
        return cast(dict[str, Any], status.as_payload())

    @app.get("/api/config")
    async def public_config() -> dict[str, Any]:
        season, year = service.current_season()
        summary = connection_summary()
        request_summary = request_settings_summary()
        return {
            "version": __version__,
            "defaultSeason": season,
            "defaultYear": year,
            "seasonOptions": service.season_options(year),
            "requestBackend": request_summary["requestBackend"],
            "requestBackendConfigured": request_summary["requestBackendConfigured"],
            "seerrConfigured": summary["configured"],
            "seerrBaseUrl": summary["baseUrl"],
            "hasApiKey": summary["hasApiKey"],
            "apiKeyPreview": summary["apiKeyPreview"],
            "requestSeasons": summary["requestSeasons"],
            "requestSettings": request_summary,
            "weebarr": weebarr_summary(),
            "access": access_summary(),
        }

    def build_seerr_overrides(
        payload: ConnectionPayload,
        current: Settings,
    ) -> dict[str, Any]:
        submitted = payload.model_dump(exclude_unset=True)
        overrides: dict[str, Any] = {}
        if "base_url" in submitted:
            overrides["base_url"] = normalize_backend_url(payload.base_url)
        if "api_key" in submitted:
            overrides["api_key"] = (
                payload.api_key.strip()
                if payload.api_key is not None and payload.api_key.strip()
                else None
            )
        if "request_seasons" in submitted:
            overrides["request_seasons"] = (
                payload.request_seasons.strip()
                if payload.request_seasons is not None
                and payload.request_seasons.strip()
                else None
            )
        if "sonarr_server_id" in submitted:
            overrides["sonarr_server_id"] = payload.sonarr_server_id
        if "profile_id" in submitted:
            overrides["profile_id"] = payload.profile_id
        if "force_quality_profile" in submitted:
            overrides["force_quality_profile"] = bool(payload.force_quality_profile)
        if "series_type" in submitted:
            overrides["series_type"] = (
                payload.series_type.strip()
                if payload.series_type is not None and payload.series_type.strip()
                else None
            )
        if "root_folder" in submitted:
            overrides["root_folder"] = (
                payload.root_folder.strip() if payload.root_folder is not None else None
            ) or None
        if "language_profile_id" in submitted:
            overrides["language_profile_id"] = payload.language_profile_id
        if "request_user_id" in submitted:
            overrides["request_user_id"] = payload.request_user_id
        if "tags" in submitted:
            overrides["tags"] = payload.tags or None

        effective_force_quality_profile = (
            bool(payload.force_quality_profile)
            if "force_quality_profile" in submitted
            else current.seerr_force_quality_profile
        )
        effective_series_type = (
            payload.series_type.strip().lower()
            if "series_type" in submitted
            and payload.series_type is not None
            and payload.series_type.strip()
            else current.seerr_series_type
        )
        if effective_series_type == "default":
            effective_series_type = None
        effective_profile_id = (
            payload.profile_id
            if "profile_id" in submitted
            else current.seerr_profile_id
        )
        if effective_series_type not in (None, "standard", "daily", "anime"):
            raise HTTPException(
                status_code=400,
                detail="Series Type must be one of Seerr default, Standard, Anime / Absolute, or Daily.",
            )
        if effective_force_quality_profile and effective_profile_id is None:
            raise HTTPException(
                status_code=400,
                detail="Quality Profile ID is required when Force Quality Profile is enabled.",
            )
        return overrides

    def build_sonarr_overrides(payload: SonarrConnectionPayload) -> dict[str, Any]:
        submitted = payload.model_dump(exclude_unset=True)
        overrides: dict[str, Any] = {}
        if "base_url" in submitted:
            overrides["sonarr_base_url"] = normalize_backend_url(payload.base_url)
        if "api_key" in submitted:
            overrides["sonarr_api_key"] = (
                payload.api_key.strip()
                if payload.api_key is not None and payload.api_key.strip()
                else None
            )
        if "root_folder_path" in submitted:
            overrides["sonarr_root_folder_path"] = (
                payload.root_folder_path.strip()
                if payload.root_folder_path is not None
                and payload.root_folder_path.strip()
                else None
            )
        if "quality_profile_id" in submitted:
            overrides["sonarr_quality_profile_id"] = payload.quality_profile_id
        if "series_type" in submitted:
            overrides["sonarr_series_type"] = (
                payload.series_type.strip()
                if payload.series_type is not None and payload.series_type.strip()
                else None
            )
        if "default_monitor_mode" in submitted:
            overrides["sonarr_default_monitor_mode"] = (
                payload.default_monitor_mode.strip()
                if payload.default_monitor_mode is not None
                and payload.default_monitor_mode.strip()
                else None
            )
        if "default_search_on_add" in submitted:
            overrides["sonarr_default_search_on_add"] = bool(
                payload.default_search_on_add
            )
        if "default_season_folder" in submitted:
            overrides["sonarr_default_season_folder"] = bool(
                payload.default_season_folder
            )
        if "language_profile_id" in submitted:
            overrides["sonarr_language_profile_id"] = payload.language_profile_id
        if "tags" in submitted:
            overrides["sonarr_tags"] = payload.tags or None
        return overrides

    def persist_request_settings(payload: RequestSettingsPayload) -> Settings:
        requests: dict[str, Any] = {}
        sections: dict[str, dict[str, Any]] = {"request_settings": requests}
        if payload.request_backend is not None:
            requests["backend"] = payload.request_backend.strip()
        if payload.seerr is not None:
            sections["seerr"] = build_seerr_overrides(payload.seerr, current_settings())
        if payload.sonarr is not None:
            requests.update(build_sonarr_overrides(payload.sonarr))
        settings_store.save_sections(sections)
        service.clear_cache()
        return current_settings()

    @app.get("/api/settings/weebarr")
    async def app_settings() -> dict[str, Any]:
        return weebarr_summary()

    @app.get("/api/settings/requests")
    async def request_settings() -> dict[str, Any]:
        return request_settings_summary()

    @app.post("/api/settings/requests/test")
    async def test_request_settings(payload: RequestSettingsPayload) -> dict[str, Any]:
        backend = (
            (payload.request_backend or request_settings_summary()["requestBackend"])
            .strip()
            .lower()
        )
        current = current_settings()
        if backend == "sonarr":
            sonarr_payload = payload.sonarr or SonarrConnectionPayload()
            base_url = (
                sonarr_payload.base_url.strip().rstrip("/")
                if sonarr_payload.base_url and sonarr_payload.base_url.strip()
                else current.sonarr_base_url
            )
            api_key = (
                sonarr_payload.api_key.strip()
                if sonarr_payload.api_key and sonarr_payload.api_key.strip()
                else current.sonarr_api_key
            )
            if not base_url or not api_key:
                raise HTTPException(
                    status_code=400,
                    detail="Sonarr host and API key are required to test Sonarr Direct.",
                )
            result = await service.test_sonarr_connection(base_url, api_key)
            result["requestBackend"] = "sonarr"
            result["connection"] = {"baseUrl": base_url}
            return result

        seerr_payload = payload.seerr or ConnectionPayload()
        base_url = (
            seerr_payload.base_url.strip().rstrip("/")
            if seerr_payload.base_url and seerr_payload.base_url.strip()
            else current.seerr_base_url
        )
        api_key = (
            seerr_payload.api_key.strip()
            if seerr_payload.api_key and seerr_payload.api_key.strip()
            else current.seerr_api_key
        )
        if not base_url or not api_key:
            raise HTTPException(
                status_code=400,
                detail="Base URL and API key are required to test Seerr.",
            )

        result = await service.test_seerr_connection(base_url, api_key)
        result["requestBackend"] = "seerr"
        result["connection"] = {
            "baseUrl": base_url,
            "requestSeasons": seerr_payload.request_seasons
            or current.seerr_request_seasons,
        }
        return result

    @app.put("/api/settings/requests")
    async def save_request_settings(payload: RequestSettingsPayload) -> dict[str, Any]:
        try:
            updated = persist_request_settings(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "success": True,
            "requests": request_settings_summary(),
            "requestBackend": updated.active_request_backend,
            "requestBackendConfigured": updated.request_backend_configured,
        }

    @app.post("/api/setup/backend")
    async def complete_backend_setup(
        request: Request,
        payload: RequestSettingsPayload,
    ) -> dict[str, Any]:
        try:
            updated = persist_request_settings(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        missing = missing_request_backend_fields(updated)
        if missing:
            backend_name = (
                "Sonarr Direct"
                if updated.active_request_backend == "sonarr"
                else "Seerr"
            )
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Add the required {backend_name} fields before continuing: "
                    f"{', '.join(missing)}."
                ),
            )

        updated = settings_store.save_requests({"setup_complete": True})
        request.session.pop("bootstrap_authorized", None)
        return {
            "success": True,
            "redirectTo": DEFAULT_REDIRECT_PATH,
            "requests": request_settings_summary(),
            "requestBackend": updated.active_request_backend,
            "requestBackendConfigured": updated.request_backend_configured,
            "access": access_summary(),
        }

    @app.post("/api/setup/backend/skip")
    async def skip_backend_setup(
        request: Request,
        payload: RequestBackendSelectionPayload,
    ) -> dict[str, Any]:
        try:
            if payload.request_backend is not None:
                settings_store.save_requests(
                    {"backend": payload.request_backend.strip()}
                )
            updated = settings_store.save_requests({"setup_complete": True})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        service.clear_cache()
        request.session.pop("bootstrap_authorized", None)
        return {
            "success": True,
            "redirectTo": DEFAULT_REDIRECT_PATH,
            "requests": request_settings_summary(),
            "requestBackend": updated.active_request_backend,
            "requestBackendConfigured": updated.request_backend_configured,
            "access": access_summary(),
        }

    @app.get("/api/settings/seerr")
    async def seerr_settings() -> dict[str, Any]:
        return connection_summary()

    @app.put("/api/settings/access/local")
    async def save_local_account(
        request: Request,
        payload: LocalAccountPayload,
    ) -> dict[str, Any]:
        username = payload.username.strip()
        password = payload.password
        if not username:
            raise HTTPException(status_code=400, detail="Username is required.")
        if len(password) < 8:
            raise HTTPException(
                status_code=400,
                detail="Password must be at least 8 characters.",
            )
        if password != payload.confirm_password:
            raise HTTPException(status_code=400, detail="Passwords do not match.")

        password_hash = await run_in_threadpool(hash_secret, password)
        # Saving new credentials ends existing sessions, so read this one first.
        active_user = current_auth_user(request)
        settings_now = current_settings()
        next_mode = "both" if settings_now.uses_plex_auth else "local"
        updated = settings_store.save_auth(
            {
                "mode": next_mode,
                "username": username,
                "password_hash": password_hash,
                "session_secret": settings_now.session_secret or session_secret,
            }
        )
        if active_user and active_user.mode == "local":
            set_auth_user(
                request,
                AuthUser(
                    mode="local",
                    username=username,
                    display_name=username,
                ),
            )
        return {
            "success": True,
            "access": settings_store.access_summary(),
            "authMode": updated.effective_auth_mode,
        }

    @app.post("/api/settings/access/api-key/regenerate")
    async def regenerate_app_api_key() -> dict[str, Any]:
        fresh_key = generate_api_key()
        settings_store.save_auth(
            {
                "api_key_hash": hash_api_key(fresh_key),
                "api_key_preview": masked_preview(fresh_key),
            }
        )
        return {
            "success": True,
            "access": settings_store.access_summary(),
            "apiKey": fresh_key,
        }

    @app.put("/api/settings/weebarr")
    async def save_app_settings(payload: WeebarrSettingsPayload) -> dict[str, Any]:
        overrides: dict[str, Any] = {}
        if (
            payload.content_filter_mode is not None
            and payload.content_filter_mode.strip()
        ):
            overrides["content_filter_mode"] = payload.content_filter_mode.strip()
        if payload.strict_monitoring is not None:
            overrides["strict_monitoring"] = payload.strict_monitoring
        if payload.automation is not None:
            enabled = payload.automation.get("enabledBuckets")
            if enabled is not None:
                overrides["automation_enabled_buckets"] = enabled
            current = current_settings()
            interval_days = payload.automation.get("scanIntervalDays")
            interval_hours = payload.automation.get("scanIntervalHours")
            try:
                normalized_days = (
                    int(interval_days)
                    if interval_days is not None
                    else current.automation_scan_interval_days
                )
                normalized_hours = (
                    int(interval_hours)
                    if interval_hours is not None
                    else current.automation_scan_interval_hours
                )
            except (TypeError, ValueError, OverflowError) as exc:
                raise HTTPException(
                    status_code=400,
                    detail="Automation cadence must use whole numbers.",
                ) from exc
            if normalized_days < 0 or normalized_days > 365:
                raise HTTPException(
                    status_code=400,
                    detail="Automation days must be between 0 and 365.",
                )
            if normalized_hours < 0 or normalized_hours > 23:
                raise HTTPException(
                    status_code=400,
                    detail="Automation hours must be between 0 and 23.",
                )
            if normalized_days == 0 and normalized_hours == 0:
                raise HTTPException(
                    status_code=400,
                    detail="Automation cadence must be at least 1 hour.",
                )
            if interval_days is not None:
                overrides["automation_scan_interval_days"] = normalized_days
            if interval_hours is not None:
                overrides["automation_scan_interval_hours"] = normalized_hours
        if payload.theme is not None:
            active_theme_id = payload.theme.get("activeThemeId")
            if active_theme_id is not None:
                overrides["active_theme_id"] = active_theme_id
            color_picker_tokens = payload.theme.get("colorPickerTokens")
            if color_picker_tokens is not None:
                overrides["color_picker_tokens"] = color_picker_tokens

        try:
            updated = settings_store.save_weebarr(overrides)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if overrides.keys() - {"active_theme_id", "color_picker_tokens"}:
            service.clear_cache()
        automation_result = None
        if payload.automation_start_current_season:
            season, year = service.current_season()
            automation_result = await run_automation_scan(
                season=season,
                year=year,
                force=True,
            )
        return {
            "success": True,
            "weebarr": settings_store.weebarr_summary(),
            "strictMonitoring": updated.strict_monitoring,
            "automationResult": automation_result,
        }

    @app.post("/api/automation/scan")
    async def automation_scan(payload: AutomationScanPayload) -> dict[str, Any]:
        season = payload.season.upper() if payload.season else None
        if season is not None and season not in {"WINTER", "SPRING", "SUMMER", "FALL"}:
            raise HTTPException(status_code=400, detail="Invalid season")
        if (season is None) != (payload.year is None):
            raise HTTPException(
                status_code=400, detail="Provide both season and year, or neither."
            )
        if payload.year is not None and not 1970 <= payload.year <= 2100:
            raise HTTPException(status_code=400, detail="Invalid year")
        return await run_automation_scan(
            season=season,
            year=payload.year,
            force=True,
        )

    @app.post("/api/themes/import/url")
    async def import_theme_from_url(payload: ThemeImportUrlPayload) -> dict[str, Any]:
        url = payload.url.strip()
        if not url.startswith(("http://", "https://")):
            raise HTTPException(
                status_code=400, detail="Theme URL must be http or https."
            )
        try:
            body = await download_theme(url)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        updated = save_imported_theme(body)
        return {
            "success": True,
            "weebarr": settings_store.weebarr_summary(),
            "activeThemeId": updated.active_theme_id,
        }

    @app.post("/api/themes/import/zip")
    async def import_theme_from_zip(file: UploadFile = File(...)) -> dict[str, Any]:
        if not file.filename or not file.filename.lower().endswith(".zip"):
            raise HTTPException(status_code=400, detail="Upload a .zip theme pack.")
        payload = await file.read(THEME_ZIP_MAX_BYTES + 1)
        if len(payload) > THEME_ZIP_MAX_BYTES:
            raise HTTPException(
                status_code=413, detail="Theme zip is larger than 5 MB."
            )
        try:
            body = read_theme_zip(payload)
        except (
            BadZipFile,
            OSError,
            RuntimeError,
            NotImplementedError,
            ValueError,
            zlib.error,
        ) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        updated = save_imported_theme(body)
        return {
            "success": True,
            "weebarr": settings_store.weebarr_summary(),
            "activeThemeId": updated.active_theme_id,
        }

    @app.post("/api/settings/seerr/test")
    async def test_seerr_settings(payload: ConnectionPayload) -> dict[str, Any]:
        current = current_settings()
        base_url = (
            payload.base_url.strip().rstrip("/")
            if payload.base_url and payload.base_url.strip()
            else current.seerr_base_url
        )
        api_key = (
            payload.api_key.strip()
            if payload.api_key and payload.api_key.strip()
            else current.seerr_api_key
        )
        if not base_url or not api_key:
            raise HTTPException(
                status_code=400,
                detail="Base URL and API key are required to test Seerr.",
            )

        result = await service.test_seerr_connection(base_url, api_key)
        result["connection"] = {
            "baseUrl": base_url,
            "requestSeasons": payload.request_seasons or current.seerr_request_seasons,
        }
        return result

    @app.put("/api/settings/seerr")
    async def save_seerr_settings(payload: ConnectionPayload) -> dict[str, Any]:
        current = current_settings()
        try:
            updated = settings_store.save_seerr(build_seerr_overrides(payload, current))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        service.clear_cache()
        return {
            "success": True,
            "connection": settings_store.connection_summary(),
            "seerrConfigured": updated.seerr_configured,
        }

    @app.get("/api/seasonal")
    async def seasonal_anime(
        season: str = Query(..., pattern="^(WINTER|SPRING|SUMMER|FALL)$"),
        year: int = Query(..., ge=1970, le=2100),
        per_page: int = Query(default=48, ge=1, le=80, alias="perPage"),
        refresh: bool = False,
    ) -> dict[str, Any]:
        try:
            if refresh:
                service.clear_status_cache()
            await maybe_run_scheduled_automation()
            payload = await service.seasonal_anime(
                season=season.upper(),
                year=year,
                per_page=per_page,
            )
            return annotate_weebarr_requests(
                payload,
                season=season.upper(),
                year=year,
            )
        except ConfigFileError:
            raise
        except Exception as exc:
            logger.exception("seasonal lookup failed")
            raise HTTPException(
                status_code=502, detail=season_error_message(exc)
            ) from exc

    @app.get("/api/anime/{anime_id}/characters")
    async def anime_characters(anime_id: int) -> dict[str, Any]:
        try:
            return await service.anime_characters(anime_id)
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("AniList character lookup failed")
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/matches/search")
    async def search_matches(
        query: str = Query(..., min_length=1, max_length=200),
        backend: str = Query(..., pattern="^(seerr|sonarr)$"),
    ) -> dict[str, Any]:
        query = query.strip()
        if not query:
            raise HTTPException(
                status_code=400, detail="Enter a series title to search."
            )
        try:
            return await service.search_matches(backend, query)
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Series match search failed")
            raise HTTPException(
                status_code=502,
                detail="Match search failed. Check the backend connection and retry.",
            ) from exc

    @app.get("/api/matches/seasons")
    async def match_seasons(
        media_id: int = Query(..., alias="mediaId", gt=0),
        backend: str = Query(..., pattern="^(seerr|sonarr)$"),
    ) -> dict[str, Any]:
        try:
            return await service.match_seasons(backend, media_id)
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Season lookup failed")
            raise HTTPException(
                status_code=502, detail="Seasons could not be loaded. Try again."
            ) from exc

    @app.get("/api/matches/episodes")
    async def match_episodes(
        media_id: int = Query(..., alias="mediaId", gt=0),
        season: int = Query(..., ge=0),
        backend: str = Query(..., pattern="^(seerr|sonarr)$"),
    ) -> dict[str, Any]:
        try:
            return await service.match_episodes(backend, media_id, season)
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Episode lookup failed")
            raise HTTPException(
                status_code=502, detail="Episodes could not be loaded. Try again."
            ) from exc

    @app.put("/api/anime/{anime_id}/match")
    async def save_anime_match(
        anime_id: int, payload: AnimeMatchPayload
    ) -> dict[str, Any]:
        if anime_id <= 0:
            raise HTTPException(status_code=400, detail="AniList ID must be positive.")
        base_url = service.match_target(payload.backend)
        target = (
            MatchTarget(payload.season_number, payload.episode_number)
            if payload.season_number is not None
            else None
        )
        try:
            anime = await service.anime_match_context(anime_id)
            # Revalidate the selection against the server rather than a cached search.
            service.clear_cache()
            state = await service.match_candidate_state(
                anime, payload.backend, payload.media_id, target
            )
            service.ensure_match_target(payload.backend, base_url)
            settings_store.save_manual_match(
                payload.backend,
                base_url,
                anime_id,
                payload.media_id,
                payload.season_number,
                payload.episode_number,
            )
            service.clear_cache()
            return {
                "success": True,
                "backend": payload.backend,
                "requestState": state,
            }
        except HTTPException:
            raise
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(
                    status_code=404, detail="TV match not found."
                ) from exc
            raise HTTPException(
                status_code=502, detail="Match validation failed."
            ) from exc
        except Exception as exc:
            logger.exception("Series match save failed")
            raise HTTPException(
                status_code=502, detail="Match validation failed."
            ) from exc

    @app.delete("/api/anime/{anime_id}/match")
    async def reset_anime_match(
        anime_id: int,
        backend: str = Query(..., pattern="^(seerr|sonarr)$"),
    ) -> dict[str, Any]:
        if anime_id <= 0:
            raise HTTPException(status_code=400, detail="AniList ID must be positive.")
        base_url = service.match_target(backend)
        try:
            anime = await service.anime_match_context(anime_id)
            service.ensure_match_target(backend, base_url)
            settings_store.save_manual_match(backend, base_url, anime_id, None)
            service.clear_cache()
            state = await service.resolve_request_state(anime)
            service.ensure_match_target(backend, base_url)
            return {"success": True, "backend": backend, "requestState": state}
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Series match reset failed")
            raise HTTPException(status_code=502, detail="Match reset failed.") from exc

    @app.post("/api/request")
    async def request_in_backend(payload: RequestPayload) -> dict[str, Any]:
        settings_now = current_settings()
        backend_name = (
            "Sonarr Direct"
            if settings_now.active_request_backend == "sonarr"
            else "Seerr"
        )
        if not settings_now.request_backend_configured:
            raise HTTPException(
                status_code=503,
                detail=f"{backend_name} is not configured",
            )

        try:
            manual_state: dict[str, Any] | None = None
            target: MatchTarget | None = None
            if payload.anime_id is not None:
                manual_id = service._manual_match_id(
                    {"id": payload.anime_id}, settings_now.active_request_backend
                )
                target = service.manual_match_target(
                    {"id": payload.anime_id}, settings_now.active_request_backend
                )
                # Clients that know about assignments say which one they showed.
                if "match_season" in payload.model_fields_set and (
                    payload.match_season,
                    payload.match_episode,
                ) != (target or (None, None)):
                    raise HTTPException(
                        status_code=409,
                        detail="The selected match changed. Refresh before requesting.",
                    )
                if manual_id is not None:
                    selected_id = (
                        payload.tvdb_id
                        if settings_now.active_request_backend == "sonarr"
                        else payload.media_id
                    )
                    if selected_id != manual_id:
                        raise HTTPException(
                            status_code=409,
                            detail="The selected match changed. Refresh before requesting.",
                        )
                    anime = await service.anime_match_context(payload.anime_id)
                    try:
                        manual_state = await service.match_candidate_state(
                            anime,
                            settings_now.active_request_backend,
                            manual_id,
                            target,
                        )
                    except (httpx.HTTPError, HTTPException) as exc:
                        raise HTTPException(
                            status_code=409,
                            detail="The manual match is unavailable. Choose a new match before requesting.",
                        ) from exc
            request_options = (
                payload.options.model_dump(by_alias=True, exclude_none=True)
                if payload.options is not None
                else None
            )
            default_seasons: list[int] | str = (
                settings_now.seerr_request_seasons
                if settings_now.active_request_backend == "seerr"
                else "all"
            )
            seasons = payload.seasons or default_seasons
            if target is not None and (
                target.episode is not None
                or settings_now.active_request_backend == "seerr"
                or not payload.seasons
            ):
                seasons = [target.season]
            result = await service.request_title(
                media_id=payload.media_id,
                title=payload.title,
                tvdb_id=payload.tvdb_id,
                seasons=seasons,
                options=request_options,
                **({"episode": target.episode} if target is not None else {}),
            )
            if (
                target is not None
                and manual_state is not None
                and settings_now.active_request_backend == "sonarr"
            ):
                # The request went through, so a failed refresh must not hide that.
                with contextlib.suppress(httpx.HTTPError, HTTPException):
                    result["requestState"] = await service.match_candidate_state(
                        anime, "sonarr", int(manual_state["tvdbId"]), target
                    )
            request_state = result.get("requestState") or {
                "backend": settings_now.active_request_backend,
                "state": "requested",
                "label": "Requested",
                "requestable": False,
            }
            if manual_state is not None:
                request_state["manualMatch"] = True
                request_state.setdefault("externalUrl", manual_state.get("externalUrl"))
                request_state.setdefault("tmdbId", manual_state.get("tmdbId"))
                request_state.setdefault("tvdbId", manual_state.get("tvdbId"))
            if (
                payload.anime_id is not None
                and payload.season
                and payload.year is not None
            ):
                record = settings_store.record_request(
                    {
                        "anilist_id": payload.anime_id,
                        "backend": settings_now.active_request_backend,
                        "tmdb_id": (
                            payload.media_id
                            if settings_now.active_request_backend == "seerr"
                            else None
                        ),
                        "tvdb_id": payload.tvdb_id,
                        "sonarr_series_id": result.get("seriesId"),
                        "title": payload.title,
                        "season": payload.season,
                        "year": payload.year,
                        "requested_at": datetime.now(timezone.utc).isoformat(),
                        "request_seasons": result.get("sentSeasons", []),
                        "request_state": request_state.get("state"),
                        "request_label": request_state.get("label"),
                    }
                )
                result["weebarrRequest"] = {
                    "backend": record["backend"],
                    "requestedAt": record["requested_at"],
                    "requestSeasons": record["request_seasons"],
                    "tmdbId": record["tmdb_id"],
                    "tvdbId": record["tvdb_id"],
                    "sonarrSeriesId": record["sonarr_series_id"],
                    "title": record["title"],
                    "requestState": record["request_state"],
                    "requestLabel": record["request_label"],
                }
            result["requestState"] = request_state
            return result
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("%s request failed", backend_name)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return app


def cli() -> None:
    settings = Settings.from_env()
    uvicorn.run(
        "src.main:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    cli()
