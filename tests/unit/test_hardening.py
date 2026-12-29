"""Regression tests for access control, storage, matching and request safety."""

import asyncio
import json
import os
import subprocess
import sys
import time
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import src.main as main_module
import src.weebarr.services as services_module
from src import desktop
from src.main import create_app
from src.weebarr.auth import hash_secret
from src.weebarr.services import (
    WeebarrService,
    candidate_score,
    extract_installment_info,
)
from src.weebarr.settings import ConfigFileError, Settings, SettingsStore

PASSWORD = "example-password"
LAN = ("192.168.1.50", 1234)
SONARR = {
    "request_backend": "sonarr",
    "sonarr_base_url": "http://sonarr.test",
    "sonarr_api_key": "key",
    "sonarr_root_folder_path": "/tv",
    "sonarr_quality_profile_id": 1,
    "sonarr_series_type": "anime",
    "audio_lookup_enabled": False,
}
SEERR = {
    "seerr_base_url": "http://seerr.test",
    "seerr_api_key": "key",
    "audio_lookup_enabled": False,
}


def settings_for(tmp_path, **overrides):
    values = {
        "config_path": str(tmp_path / "weebarr.json"),
        "auth_username": "owner",
        "auth_password": PASSWORD,
        "session_secret": "example-session-secret",
    }
    values.update(overrides)
    return Settings(**values)


def unclaimed(tmp_path, **overrides):
    return Settings(config_path=str(tmp_path / "weebarr.json"), **overrides)


def client_for(app, peer=LAN, **kwargs):
    return TestClient(
        app,
        client=peer,
        base_url="http://192.168.1.10",
        follow_redirects=False,
        **kwargs,
    )


def login(client, username="owner", password=PASSWORD, **extra):
    return client.post(
        "/api/auth/login",
        json={"username": username, "password": password, **extra},
    )


def claim(client):
    return client.post(
        "/api/setup/access",
        json={
            "username": "owner",
            "password": PASSWORD,
            "confirmPassword": PASSWORD,
        },
    )


def stub_plex(monkeypatch, user):
    async def create(_settings):
        return {"id": 1, "code": "code"}

    async def fetch(_settings, **_kwargs):
        return {"authToken": "token"}

    async def account(_settings, **_kwargs):
        return user

    monkeypatch.setattr(main_module, "create_plex_pin", create)
    monkeypatch.setattr(main_module, "fetch_plex_pin", fetch)
    monkeypatch.setattr(main_module, "fetch_plex_user", account)


@pytest.fixture
def backend(monkeypatch):
    """Serve stub responses by URL prefix and record every request."""

    class Backend:
        def __init__(self):
            self.routes = {}
            self.calls = []

        def sent(self, method, suffix):
            return [
                json.loads(body)
                for verb, path, body in self.calls
                if verb == method and path.endswith(suffix)
            ]

    stub = Backend()

    class Transport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            body = (await request.aread()).decode()
            path = f"{request.url.host}{request.url.path}"
            stub.calls.append((request.method, path, body))
            await asyncio.sleep(0)
            for prefix, answer in stub.routes.items():
                if path.startswith(prefix):
                    answer = answer(request, body) if callable(answer) else answer
                    if isinstance(answer, Exception):
                        raise answer
                    if isinstance(answer, httpx.Response):
                        return answer
                    return httpx.Response(200, json=answer)
            return httpx.Response(404, json={})

    original = httpx.AsyncClient.__init__
    monkeypatch.setattr(
        httpx.AsyncClient,
        "__init__",
        lambda self, *args, **kwargs: original(
            self, *args, **{"transport": Transport(), **kwargs}
        ),
    )
    return stub


def media(anime_id, title, media_format="TV", **extra):
    return {
        "id": anime_id,
        "idMal": anime_id,
        "title": {"english": title},
        "format": media_format,
        "season": "FALL",
        "seasonYear": 2026,
        "startDate": {"year": 2026, "month": 10, "day": 4},
        **extra,
    }


def anilist(*entries):
    return {"data": {"Page": {"media": list(entries)}}}


# Access


def test_configured_instance_cannot_be_reclaimed_through_plex(tmp_path, monkeypatch):
    app = create_app(unclaimed(tmp_path, public_url="http://localhost:18080"))
    assert claim(client_for(app)).status_code == 200
    stub_plex(monkeypatch, {"id": 9, "username": "someone"})

    visitor = client_for(app)
    start = visitor.get("/auth/plex/start?setup=true")
    visitor.get("/auth/plex/callback")

    assert start.headers["location"] == "/login"
    assert visitor.get("/api/settings/requests").status_code == 401
    assert login(client_for(app)).status_code == 200


def test_plex_claim_started_before_setup_finishes_is_refused(tmp_path, monkeypatch):
    app = create_app(unclaimed(tmp_path, public_url="http://localhost:18080"))
    stub_plex(monkeypatch, {"id": 9, "username": "someone"})
    visitor = client_for(app)
    visitor.get("/auth/plex/start?setup=true")
    assert claim(client_for(app)).status_code == 200

    visitor.get("/auth/plex/callback")

    assert visitor.get("/api/settings/requests").status_code == 401
    assert login(client_for(app)).status_code == 200


def plex_client(tmp_path, monkeypatch, user, **auth):
    settings = unclaimed(
        tmp_path, public_url="http://localhost", session_secret="secret"
    )
    SettingsStore(settings).save_auth({"mode": "plex", **auth})
    stub_plex(monkeypatch, user)
    client = client_for(create_app(settings))
    client.get("/auth/plex/start")
    client.get("/auth/plex/callback")
    return client


@pytest.mark.parametrize(
    "user",
    [
        {"id": 2, "username": "other", "friendlyName": "Owner Name"},
        {"id": 2, "username": "other", "title": "owner"},
        {"id": 2, "username": "Owner Name"},
    ],
)
def test_plex_display_names_do_not_grant_access(tmp_path, monkeypatch, user):
    client = plex_client(
        tmp_path,
        monkeypatch,
        user,
        plex_allowed_users=["owner", "owner@example.test", "Owner Name"],
    )
    assert client.get("/api/settings/requests").status_code == 401


def test_existing_plex_claim_is_pinned_to_the_account_id(tmp_path, monkeypatch):
    client = plex_client(
        tmp_path,
        monkeypatch,
        {"id": 1, "username": "owner"},
        plex_allowed_users=["owner"],
    )
    assert client.get("/api/settings/requests").status_code == 200
    saved = json.loads((tmp_path / "weebarr.json").read_text())
    assert saved["auth"]["plex_account_id"] == "1"

    impostor = plex_client(tmp_path, monkeypatch, {"id": 2, "username": "owner"})
    assert impostor.get("/api/settings/requests").status_code == 401


def test_logout_ends_copied_cookies_but_not_other_sessions(tmp_path):
    settings = settings_for(tmp_path)
    app = create_app(settings)
    first, second = client_for(app), client_for(app)
    login(first)
    login(second)
    cookie = first.cookies["weebarr_session"]
    first.get("/logout")

    for current in (app, create_app(settings)):
        copied = client_for(current)
        copied.cookies.set("weebarr_session", cookie)
        assert copied.get("/api/settings/requests").status_code == 401
    assert second.get("/api/settings/requests").status_code == 200


def test_password_change_ends_other_sessions(tmp_path):
    app = create_app(settings_for(tmp_path))
    current, other = client_for(app), client_for(app)
    login(current)
    login(other)

    response = current.put(
        "/api/settings/access/local",
        json={
            "username": "owner",
            "password": "another-password",
            "confirmPassword": "another-password",
        },
    )

    assert response.status_code == 200
    assert current.get("/api/settings/requests").status_code == 200
    assert other.get("/api/settings/requests").status_code == 401


def test_setup_session_survives_a_restart(tmp_path):
    settings = unclaimed(tmp_path)
    client = client_for(create_app(settings))
    claim(client)
    restarted = client_for(create_app(settings))
    restarted.cookies.set("weebarr_session", client.cookies["weebarr_session"])
    assert restarted.get("/api/settings/requests").status_code == 200


@pytest.mark.parametrize("target", ["/\\evil.test", "/\t/evil.test", "//evil.test"])
def test_sign_in_never_redirects_to_another_site(tmp_path, target):
    client = client_for(create_app(settings_for(tmp_path, **SEERR)))
    assert login(client, next=target).json()["redirectTo"] == "/seasonal"


def test_non_ascii_usernames_can_sign_in(tmp_path):
    client = client_for(create_app(settings_for(tmp_path, auth_username="José")))
    assert login(client, "é").status_code == 401
    assert login(client, "José").status_code == 200


def test_slow_api_key_failures_are_limited_without_blocking_a_known_key(tmp_path):
    app = create_app(settings_for(tmp_path, app_api_key_hash=hash_secret("right")))
    client = client_for(app)
    path = "/api/anime/x/characters"
    assert client.get("/api/config", headers={"X-API-Key": "right"}).status_code == 403
    statuses = [
        client.get(path, headers={"X-API-Key": "wrong"}).status_code for _ in range(11)
    ]
    assert statuses[0] == 401
    assert statuses[-1] == 429
    assert client.get("/api/config", headers={"X-API-Key": "right"}).status_code == 403


def test_generated_api_key_is_accepted(tmp_path):
    app = create_app(settings_for(tmp_path))
    client = client_for(app)
    login(client)
    key = client.post("/api/settings/access/api-key/regenerate").json()["apiKey"]
    caller = client_for(app)
    assert caller.get("/api/config", headers={"X-API-Key": key}).status_code == 403
    assert (
        caller.get("/api/config", headers={"X-API-Key": "é".encode()}).status_code
        == 401
    )


@pytest.mark.parametrize("trusted, expected", [(None, 429), (["172.18.0.0/16"], 200)])
def test_trusted_proxy_gives_each_visitor_a_login_limit(tmp_path, trusted, expected):
    app = create_app(settings_for(tmp_path, trusted_proxies=trusted))
    proxy = ("172.18.0.2", 1)
    noisy = client_for(app, proxy, headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.9"})
    for _ in range(5):
        login(noisy, password="wrong")
    # The first entry is supplied by the visitor and must not reset the limit.
    spoofed = client_for(
        app, proxy, headers={"X-Forwarded-For": "8.8.8.8, 203.0.113.9"}
    )
    assert login(spoofed).status_code == 429
    owner = client_for(app, proxy, headers={"X-Forwarded-For": "198.51.100.7"})
    assert login(owner).status_code == expected


def test_security_headers_allow_only_nonced_inline_scripts(tmp_path):
    response = client_for(create_app(settings_for(tmp_path))).get("/login")
    policy = response.headers["content-security-policy"]
    nonce = policy.split("'nonce-")[1].split("'")[0]
    assert f'<script nonce="{nonce}">' in response.text
    assert "<script>" not in response.text
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["x-content-type-options"] == "nosniff"


# Storage


@pytest.mark.parametrize(
    "path, body",
    [
        ("/api/settings/requests", {"requestBackend": "unknown"}),
        ("/api/settings/requests", {"sonarr": {"seriesType": "unknown"}}),
        ("/api/settings/requests", {"sonarr": {"defaultMonitorMode": "unknown"}}),
        ("/api/settings/requests", {"seerr": {"baseUrl": "http://seerr:port"}}),
        ("/api/settings/weebarr", {"contentFilterMode": "unknown"}),
        (
            "/api/settings/weebarr",
            {"theme": {"colorPickerTokens": {"dark": {"bg": "red"}}}},
        ),
        ("/api/settings/weebarr", {"automation": {"scanIntervalDays": "soon"}}),
    ],
)
def test_rejected_settings_are_not_saved(tmp_path, path, body):
    settings = settings_for(tmp_path)
    client = client_for(create_app(settings))
    login(client)
    assert client.put(path, json=body).status_code == 400
    assert (
        client.put("/api/settings/weebarr", json={"strictMonitoring": True}).status_code
        == 200
    )
    assert SettingsStore(settings).get().strict_monitoring is True


def test_startup_recovers_from_invalid_values_saved_by_older_releases(tmp_path):
    path = tmp_path / "weebarr.json"
    path.write_text(
        json.dumps(
            {
                "request_settings": {"backend": "unknown", "sonarr_api_key": "kept"},
                "weebarr": {"theme_imports": {"Bad Id": {"id": "Bad Id"}}},
            }
        )
    )
    settings = SettingsStore(settings_for(tmp_path)).get()
    assert settings.request_backend == "seerr"
    assert settings.sonarr_api_key == "kept"


@pytest.mark.parametrize("content", ['{"auth": {"username": "own', "[]"])
def test_damaged_config_stops_startup_and_is_preserved(tmp_path, content):
    path = tmp_path / "weebarr.json"
    path.write_text(content)
    with pytest.raises(ConfigFileError, match="weebarr.json.bak"):
        create_app(settings_for(tmp_path))
    assert path.read_text() == content


def test_config_damaged_while_running_is_not_overwritten(tmp_path):
    app = create_app(settings_for(tmp_path))
    client = client_for(app)
    login(client)
    path = tmp_path / "weebarr.json"
    path.write_text("{broken")
    response = client.put("/api/settings/weebarr", json={"strictMonitoring": True})
    assert response.status_code == 503
    assert path.read_text() == "{broken"


def test_config_is_private_and_keeps_the_previous_copy(tmp_path):
    store = SettingsStore(settings_for(tmp_path))
    store.save_requests({"sonarr_api_key": "first"})
    store.save_requests({"sonarr_api_key": "second"})
    path, backup = tmp_path / "weebarr.json", tmp_path / "weebarr.json.bak"
    assert "second" in path.read_text()
    assert "first" in backup.read_text()
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
        assert backup.stat().st_mode & 0o777 == 0o600
    assert sorted(entry.name for entry in tmp_path.iterdir()) == [
        "weebarr.json",
        "weebarr.json.bak",
    ]


def test_sample_seerr_key_counts_as_unset(monkeypatch):
    monkeypatch.setenv("SEERR_BASE_URL", "http://seerr:5055")
    monkeypatch.setenv("SEERR_API_KEY", "change-me")
    assert Settings.from_env().seerr_configured is False


# Themes and automation settings


@pytest.mark.parametrize(
    "manifest", [[1], {"id": "Bad Id", "name": "x"}, {"id": "neon-lights", "name": "x"}]
)
def test_invalid_theme_archives_are_rejected(tmp_path, manifest):
    settings = settings_for(tmp_path)
    client = client_for(create_app(settings))
    login(client)
    archive = BytesIO()
    with ZipFile(archive, "w") as handle:
        handle.writestr("theme.json", json.dumps(manifest))
    response = client.post(
        "/api/themes/import/zip", files={"file": ("theme.zip", archive.getvalue())}
    )
    assert response.status_code == 400
    assert not SettingsStore(settings).get().theme_imports


def test_theme_archive_expansion_is_limited():
    archive = BytesIO()
    with ZipFile(archive, "w", compression=8) as handle:
        handle.writestr("theme.json", b" " * (main_module.THEME_MANIFEST_MAX_BYTES + 1))
    with pytest.raises(ValueError, match="larger than 1 MB"):
        main_module.read_theme_zip(archive.getvalue())


def test_theme_download_refuses_private_addresses_and_large_files(backend, monkeypatch):
    for url in ("http://127.0.0.1/theme.json", "http://169.254.169.254/", "http://"):
        with pytest.raises(ValueError, match="public"):
            asyncio.run(main_module.download_theme(url))
    assert backend.calls == []

    monkeypatch.setattr(main_module, "host_is_public", lambda _host: True)
    backend.routes["themes.test"] = {"id": "ok"}
    assert asyncio.run(main_module.download_theme("https://themes.test/a")) == {
        "id": "ok"
    }
    backend.routes["themes.test"] = httpx.Response(
        200, content=b" " * (main_module.THEME_MANIFEST_MAX_BYTES + 1)
    )
    with pytest.raises(ValueError, match="larger than 1 MB"):
        asyncio.run(main_module.download_theme("https://themes.test/a"))


def test_bucket_changes_keep_the_schedule_and_scans_need_a_full_season(tmp_path):
    client = client_for(create_app(settings_for(tmp_path)))
    login(client)
    client.put(
        "/api/settings/weebarr",
        json={"automation": {"scanIntervalDays": 2, "scanIntervalHours": 5}},
    )
    saved = client.put(
        "/api/settings/weebarr", json={"automation": {"enabledBuckets": {}}}
    ).json()["weebarr"]["automation"]
    assert (saved["scanIntervalDays"], saved["scanIntervalHours"]) == (2, 5)
    response = client.post("/api/automation/scan", json={"season": "SPRING"})
    assert response.status_code == 400


# Matching


@pytest.mark.parametrize(
    "title, candidate, accepted",
    [
        ("Kagurabachi", "K", False),
        ("The Apothecary Diaries", "Apothecary", False),
        ("The Apothecary Diaries", "The Office", False),
        ("Bleach: Thousand-Year Blood War", "Bleach", True),
        ("Frieren", "Frieren: Beyond Journey's End", True),
        ("Attack on Titan Final Season", "Attack on Titan", True),
    ],
)
def test_candidate_scores_use_whole_leading_words(title, candidate, accepted):
    score = candidate_score([title], {"name": candidate}, None)
    assert (score >= services_module.MATCH_SCORE_THRESHOLD) is accepted


def test_exact_sonarr_lookup_beats_a_loose_library_match(backend):
    library = [{"id": 3, "tvdbId": 333, "title": "Monster", "seasons": []}]
    backend.routes.update(
        {
            "sonarr.test/api/v3/series/lookup": [
                {
                    "tvdbId": 999,
                    "title": "Monster Eater",
                    "seasons": [{"seasonNumber": 1}],
                }
            ],
            "sonarr.test/api/v3/series": library,
        }
    )
    service = WeebarrService(Settings(**SONARR))
    state = asyncio.run(
        service.resolve_request_state(
            service._shape_anime(media(1, "Monster Eater"), 1)
        )
    )
    assert state["tvdbId"] == 999
    assert state["state"] == "missing"


@pytest.mark.parametrize("options", [SEERR, SONARR])
def test_movies_are_not_matched_to_series(backend, options):
    service = WeebarrService(Settings(**options))
    state = asyncio.run(
        service.resolve_request_state(
            service._shape_anime(media(1, "A Film", "MOVIE"), 1)
        )
    )
    assert state["state"] == "unsupported"
    assert state["requestable"] is False
    assert backend.calls == []


@pytest.mark.parametrize(
    "title, number, explicit",
    [
        ("Kaiju No. 8", None, False),
        ("Mob Psycho 100", None, False),
        ("Girls Band 2026", None, False),
        ("Attack on Titan Final Season Part 3", None, False),
        ("Spy x Family Cour 2", None, False),
        ("Show Season 2 Part 2", 2, True),
        ("Show 3rd Season", 3, True),
        ("Overlord IV", 4, False),
        ("Mushoku Tensei 2", 2, False),
    ],
)
def test_installment_numbers_need_season_wording(title, number, explicit):
    info = extract_installment_info([title])
    assert info["seasonNumber"] == number
    assert info["explicit"] is explicit


@pytest.mark.parametrize(
    "title, seasons, year, expected",
    [
        # The premiere date decides when the title names no usable season.
        ("Saga Final Season", {1: "2020-01-05", 2: "2026-10-03"}, 2020, 2),
        ("Overlord IV", {1: "", 4: ""}, 2015, 4),
        ("Overlord IV", {1: "", 2: ""}, 2015, None),
        ("Show Season 5", {1: "", 2: ""}, 2015, None),
        ("Fresh Show", {1: "", 2: ""}, 2026, 1),
    ],
)
def test_target_season_agrees_with_the_catalog(title, seasons, year, expected):
    service = WeebarrService(Settings())
    details = {
        "firstAirDate": f"{year}-01-05",
        "seasons": [
            {"seasonNumber": number, "airDate": aired}
            for number, aired in seasons.items()
        ],
    }
    anime = service._shape_anime(media(1, title), 1)
    assert service._resolve_target_season(anime, details)[0] == expected


def seerr_state(season_statuses, requests, target=1, status=1):
    details = {
        "id": 5,
        "name": "Show",
        "seasons": [{"seasonNumber": number} for number in range(1, target + 1)],
        "mediaInfo": {
            "status": status,
            "seasons": [
                {"seasonNumber": number, "status": value}
                for number, value in season_statuses.items()
            ],
            "requests": [
                {"status": value, "seasons": [{"seasonNumber": number}]}
                for number, value in requests
            ],
        },
    }
    service = WeebarrService(Settings(**SEERR))
    anime = {"installment": {"seasonNumber": target, "label": f"Season {target}"}}
    state = service._classify_seerr_state(anime, details, details, 100)
    return state["state"], state["requestable"]


def test_seerr_status_reflects_the_target_season():
    assert seerr_state({}, [(1, 3)]) == ("declined", True)
    assert seerr_state({}, [(1, 3), (1, 2)]) == ("requested", False)
    assert seerr_state({1: 3}, [], status=3) == ("requested", False)
    assert seerr_state({}, [(1, 2)], target=3, status=3) == ("missing", True)
    assert seerr_state({1: 5}, [(2, 2)], target=2, status=4) == ("requested", False)


# Season loading


def test_one_failed_title_does_not_hide_the_season(backend):
    def search(request, _body):
        broken = "Broken" in str(request.url)
        return httpx.Response(500 if broken else 200, json={"results": []})

    backend.routes.update(
        {
            "graphql.anilist.co": anilist(media(1, "Broken"), media(2, "Working")),
            "api.ids.moe": httpx.Response(200, text="<html>"),
            "seerr.test/api/v1/search": search,
        }
    )
    service = WeebarrService(Settings(**SEERR))
    result = asyncio.run(service.seasonal_anime("FALL", 2026, 48))
    assert [item["request"]["state"] for item in result["items"]] == [
        "unavailable",
        "missing_mapping",
    ]


@pytest.mark.parametrize(
    "status, expected", [(500, "unavailable"), (404, "missing_mapping")]
)
def test_failed_seerr_details_are_not_reported_as_no_match(backend, status, expected):
    backend.routes.update(
        {
            "graphql.anilist.co": anilist(media(1, "A")),
            "api.ids.moe": {"themoviedb": 5},
            "seerr.test/api/v1/tv/5": httpx.Response(status, json={}),
            "seerr.test/api/v1/search": {"results": []},
        }
    )
    service = WeebarrService(Settings(**SEERR))
    result = asyncio.run(service.seasonal_anime("FALL", 2026, 48))
    assert result["items"][0]["request"]["state"] == expected


def test_backend_outage_stops_further_lookups(backend):
    backend.routes.update(
        {
            "graphql.anilist.co": anilist(
                *[media(number, f"Title {number}") for number in range(40, 70)]
            ),
            "sonarr.test": httpx.ConnectError("down"),
        }
    )
    service = WeebarrService(Settings(**SONARR))
    result = asyncio.run(service.seasonal_anime("FALL", 2026, 48))
    assert {item["request"]["state"] for item in result["items"]} == {"unavailable"}
    assert sum(path.startswith("sonarr") for _, path, _ in backend.calls) <= 8


def test_status_refreshes_without_reloading_the_season_list(backend, monkeypatch):
    details = {"id": 5, "name": "A", "seasons": [{"seasonNumber": 1}]}
    backend.routes.update(
        {
            "graphql.anilist.co": anilist(media(1, "A")),
            "api.ids.moe": {"themoviedb": 5},
            "seerr.test/api/v1/tv/5": details,
        }
    )
    service = WeebarrService(Settings(**SEERR))

    def state():
        result = asyncio.run(service.seasonal_anime("FALL", 2026, 48))
        return result["items"][0]["request"]["state"]

    assert state() == "missing"
    details["mediaInfo"] = {
        "status": 5,
        "seasons": [{"seasonNumber": 1, "status": 5}],
    }
    assert state() == "missing"
    now = time.time()
    monkeypatch.setattr(services_module.time, "time", lambda: now + 1000)
    assert state() == "available"
    details["mediaInfo"] = {}
    service.clear_status_cache()
    assert state() == "missing"
    assert sum(path == "graphql.anilist.co/" for _, path, _ in backend.calls) == 1


# Sonarr requests


def library_series(**overrides):
    return {
        "id": 3,
        "tvdbId": 333,
        "title": "Airing Show",
        "monitored": True,
        "seasonFolder": True,
        "seasons": [
            {"seasonNumber": 0, "monitored": False},
            {"seasonNumber": 1, "monitored": True},
            {"seasonNumber": 2, "monitored": False},
            {"seasonNumber": 3, "monitored": False},
        ],
        "statistics": {},
        **overrides,
    }


def request_existing(backend, **options):
    series = library_series()
    backend.routes.update(
        {
            "sonarr.test/api/v3/series/3": series,
            "sonarr.test/api/v3/series": [series],
            "sonarr.test/api/v3/episode/monitor": {},
            "sonarr.test/api/v3/episode": [
                {"id": 31, "seasonNumber": 3, "airDateUtc": "2020-01-01T00:00:00Z"},
                {"id": 32, "seasonNumber": 3, "airDateUtc": "2999-01-01T00:00:00Z"},
                {"id": 11, "seasonNumber": 1, "airDateUtc": "2020-01-01T00:00:00Z"},
            ],
            "sonarr.test/api/v3/command": {},
        }
    )
    service = WeebarrService(Settings(**SONARR))
    return asyncio.run(service.request_in_sonarr(3, "Airing Show", 333, "all", options))


def test_requesting_a_season_leaves_other_seasons_alone(backend):
    request_existing(backend, selectedSeasons=[3])
    (update,) = backend.sent("PUT", "/series/3")
    assert {
        season["seasonNumber"]: season["monitored"] for season in update["seasons"]
    } == {0: False, 1: True, 2: False, 3: True}
    assert backend.sent("POST", "/command") == [
        {"name": "SeasonSearch", "seriesId": 3, "seasonNumber": 3}
    ]
    assert backend.sent("POST", "/seasonpass") == []


def test_episode_modes_only_touch_the_chosen_season(backend):
    request_existing(backend, selectedSeasons=[3], monitorMode="future")
    assert backend.sent("PUT", "/episode/monitor") == [
        {"episodeIds": [32], "monitored": True}
    ]


def test_an_empty_season_choice_is_rejected(backend):
    with pytest.raises(HTTPException) as error:
        request_existing(backend, selectedSeasons=[])
    assert error.value.status_code == 400
    assert all(method == "GET" for method, _, _ in backend.calls)


@pytest.mark.parametrize("selected, mode", [([2], None), ([1, 2], "all")])
def test_new_series_keep_the_season_choice(backend, selected, mode):
    lookup = {
        "tvdbId": 999,
        "title": "New",
        "seasons": [{"seasonNumber": n, "monitored": True} for n in (0, 1, 2)],
    }
    backend.routes.update(
        {
            "sonarr.test/api/v3/series/lookup": [lookup],
            "sonarr.test/api/v3/series": lambda request, body: (
                {**json.loads(body), "id": 8} if request.method == "POST" else []
            ),
        }
    )
    service = WeebarrService(Settings(**SONARR))
    asyncio.run(
        service.request_in_sonarr(999, "New", 999, "all", {"selectedSeasons": selected})
    )
    (added,) = backend.sent("POST", "/series")
    assert [
        season["seasonNumber"] for season in added["seasons"] if season["monitored"]
    ] == selected
    assert added["addOptions"].get("monitor") == mode


# Automation


def automation_app(tmp_path, **options):
    return create_app(
        settings_for(tmp_path, automation_enabled_buckets={"s_tier": True}, **options)
    )


def test_simultaneous_page_loads_run_one_scan(tmp_path, backend):
    def series(_request, _body):
        monitored = bool(backend.sent("PUT", "/series/3"))
        return library_series(
            seasons=[{"seasonNumber": 1, "monitored": monitored}], monitored=monitored
        )

    backend.routes.update(
        {
            "graphql.anilist.co": anilist(media(1, "Airing Show")),
            "sonarr.test/api/v3/series/lookup": lambda *args: [series(*args)],
            "sonarr.test/api/v3/series/3": series,
            "sonarr.test/api/v3/series": lambda *args: [series(*args)],
            "sonarr.test/api/v3/command": {},
        }
    )
    app = automation_app(tmp_path, **SONARR)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            await client.post(
                "/api/auth/login", json={"username": "owner", "password": PASSWORD}
            )
            await asyncio.gather(
                *[client.get("/api/seasonal?season=FALL&year=2026") for _ in range(3)]
            )
            first = len(backend.sent("POST", "/command"))
            rescan = await client.post("/api/automation/scan", json={})
            return first, rescan.json(), len(backend.sent("POST", "/command"))

    first, rescan, total = asyncio.run(run())
    assert first == 1
    assert rescan["requested"] == 0
    assert rescan["skipped"] == 1
    assert total == 1


def test_failed_scans_retry_before_the_next_interval(tmp_path, backend):
    backend.routes.update(
        {
            "graphql.anilist.co": anilist(media(1, "A")),
            "api.ids.moe": {"themoviedb": 5},
            "seerr.test/api/v1/tv/5": {
                "id": 5,
                "name": "A",
                "seasons": [{"seasonNumber": 1}],
            },
            "seerr.test/api/v1/request": httpx.Response(500, text="failed"),
            "seerr.test/api/v1/settings": [],
        }
    )
    app = automation_app(tmp_path, **SEERR)
    client = client_for(app)
    login(client)

    for _ in range(main_module.AUTOMATION_MAX_RETRIES):
        result = client.post("/api/automation/scan", json={}).json()
        assert result["failed"] == 1
        status = client.get("/api/settings/weebarr").json()["automation"]
        assert status["lastScanAt"] is None
        assert app.state.automation_retry_at > time.time()

    client.post("/api/automation/scan", json={})
    status = client.get("/api/settings/weebarr").json()["automation"]
    assert status["lastScanAt"]


@pytest.mark.parametrize(
    "state",
    [
        {"state": "declined"},
        {"matchScore": 65},
        {"seasonUnresolved": True},
        {"targetMonitored": True},
    ],
)
def test_scans_leave_uncertain_titles_for_the_owner(tmp_path, monkeypatch, state):
    async def seasonal(self, season, year, per_page):
        request = {"state": "missing", "requestable": True, "tmdbId": 5, **state}
        return {
            "items": [{"id": 1, "title": "A", "bucket": "S-Tier", "seerr": request}]
        }

    async def forbidden(self, **_kwargs):
        raise AssertionError("should not be requested")

    monkeypatch.setattr(WeebarrService, "seasonal_anime", seasonal)
    monkeypatch.setattr(WeebarrService, "request_title", forbidden)
    client = client_for(automation_app(tmp_path, **SEERR))
    login(client)
    result = client.post("/api/automation/scan", json={}).json()
    assert (result["skipped"], result["failed"]) == (1, 0)


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx.Response(429, text="slow down"), "AniList is getting too many requests"),
        (httpx.Response(500, text="<html>"), "Weebarr could not get the list"),
        ({"errors": [{"message": "raw failure"}]}, "Something went wrong"),
    ],
)
def test_season_list_failures_use_plain_messages(tmp_path, backend, failure, message):
    backend.routes["graphql.anilist.co"] = failure
    client = client_for(create_app(settings_for(tmp_path, **SEERR)))
    login(client)
    response = client.get("/api/seasonal?season=FALL&year=2026")
    assert response.status_code == 502
    detail = response.json()["detail"]
    assert detail.startswith(message)
    for raw in ("http", "<", "raw failure", "error '"):
        assert raw not in detail


# Desktop


def test_stop_leaves_an_unrelated_process_running(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, "desktop_state_path", lambda: tmp_path / "state.json")
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        desktop.save_state(desktop.DesktopState("127.0.0.1", 9, pid=process.pid))
        assert desktop.stop_running_server() is False
        assert process.poll() is None
        assert desktop.load_state() is None
    finally:
        process.kill()
        process.wait()


def test_plex_codes_stay_out_of_the_log():
    assert not main_module.logging.getLogger("httpx").isEnabledFor(
        main_module.logging.INFO
    )
