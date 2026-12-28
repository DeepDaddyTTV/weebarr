"""Assigning a title to one season or episode of an existing show."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from src.main import create_app
from src.weebarr.settings import Settings, SettingsStore, match_server_key

SHOW = 777
MOVIE = 42


class FakeBackends:
    """AniList, Seerr and Sonarr behind one transport, with Sonarr state."""

    def __init__(self):
        self.writes = []
        self.in_library = True
        self.seerr_status = 201
        self.media_info = {"status": 5, "seasons": [{"seasonNumber": 1, "status": 5}]}
        self.series = {
            "id": 9,
            "tvdbId": SHOW,
            "title": "Existing show",
            "titleSlug": "existing-show",
            "monitored": True,
            "statistics": {"episodeFileCount": 12, "totalEpisodeCount": 24},
            "seasons": [
                {"seasonNumber": 0, "monitored": False, "statistics": {}},
                {
                    "seasonNumber": 1,
                    "monitored": True,
                    "statistics": {
                        "episodeFileCount": 12,
                        "episodeCount": 12,
                        "totalEpisodeCount": 12,
                    },
                },
                {"seasonNumber": 2, "monitored": False, "statistics": {}},
            ],
        }
        self.episodes = [
            {
                "id": 100 + season * 10 + number,
                "seasonNumber": season,
                "episodeNumber": number,
                "title": f"Episode {season}-{number}",
                "airDate": "2026-01-01",
                "airDateUtc": "2026-01-01T00:00:00Z",
                "hasFile": season == 1,
                "monitored": season == 1,
            }
            for season in (0, 1, 2)
            for number in (1, 2, 3)
        ]

    def episode(self, season, number):
        return next(
            item
            for item in self.episodes
            if (item["seasonNumber"], item["episodeNumber"]) == (season, number)
        )

    def __call__(self, request):
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        if request.url.host == "graphql.anilist.co":
            media = {
                "id": MOVIE,
                "title": {"english": "The Movie"},
                "format": "MOVIE",
                "coverImage": {"large": "https://img.example.test/movie.jpg"},
                "startDate": {"year": 2026, "month": 1, "day": 1},
            }
            if "id" in body["variables"]:
                return httpx.Response(200, json={"data": {"Media": media}})
            return httpx.Response(200, json={"data": {"Page": {"media": [media]}}})
        if request.method != "GET":
            self.writes.append((request.method, path, body))
        if "/seerr/" in path:
            return self.seerr(request, path.split("/seerr")[1], body)
        return self.sonarr(request, path, body)

    def seerr(self, request, path, body):
        if path == "/api/v1/request":
            return httpx.Response(self.seerr_status, json={"id": 1})
        if path == "/api/v1/settings/sonarr":
            return httpx.Response(200, json=[])
        if path == f"/api/v1/tv/{SHOW}":
            return httpx.Response(
                200,
                json={
                    "id": SHOW,
                    "name": "Existing show",
                    "posterPath": "/show.jpg",
                    "seasons": [
                        {"seasonNumber": number, "episodeCount": 3}
                        for number in (0, 1, 2)
                    ],
                    "mediaInfo": self.media_info,
                },
            )
        season = int(path.rsplit("/", 1)[1])
        return httpx.Response(
            200,
            json={
                "episodes": [
                    {"episodeNumber": item["episodeNumber"], "name": item["title"]}
                    for item in self.episodes
                    if item["seasonNumber"] == season
                ]
            },
        )

    def sonarr(self, request, path, body):
        if path == "/api/v3/series" and request.method == "GET":
            return httpx.Response(200, json=[self.series] if self.in_library else [])
        if path == "/api/v3/series":
            self.in_library = True
            self.series = {**body, "id": 9}
            return httpx.Response(201, json=self.series)
        if path == "/api/v3/series/lookup":
            candidate = {key: self.series[key] for key in self.series if key != "id"}
            return httpx.Response(200, json=[candidate])
        if path == "/api/v3/series/9":
            if request.method == "PUT":
                self.series = body
            return httpx.Response(200, json=self.series)
        if path == "/api/v3/episode":
            return httpx.Response(200, json=self.episodes)
        if path == "/api/v3/episode/monitor":
            for item in self.episodes:
                if item["id"] in body["episodeIds"]:
                    item["monitored"] = body["monitored"]
            return httpx.Response(202, json=[])
        assert path == "/api/v3/command", path
        return httpx.Response(201, json={})


@pytest.fixture
def fake(monkeypatch):
    backends = FakeBackends()
    original = httpx.AsyncClient

    def client(**kwargs):
        return original(transport=httpx.MockTransport(backends), **kwargs)

    monkeypatch.setattr("src.weebarr.services.httpx.AsyncClient", client)
    return backends


def app_settings(tmp_path, backend):
    return Settings(
        config_path=str(tmp_path / "weebarr.json"),
        auth_mode="local",
        auth_username="match-admin",
        auth_password="example-password",
        session_secret="example-session-secret",
        request_backend=backend,
        request_backend_setup_complete=True,
        seerr_base_url="https://host.example.test/seerr",
        seerr_api_key="example-seerr-key",
        sonarr_base_url="https://host.example.test",
        sonarr_api_key="example-sonarr-key",
        sonarr_root_folder_path="/tv",
        sonarr_quality_profile_id=1,
        sonarr_series_type="anime",
        audio_lookup_enabled=False,
    )


def signed_in(tmp_path, backend):
    client = TestClient(create_app(app_settings(tmp_path, backend)))
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "match-admin", "password": "example-password"},
        ).status_code
        == 200
    )
    return client


def save(client, backend, **target):
    return client.put(
        f"/api/anime/{MOVIE}/match",
        json={"backend": backend, "mediaId": SHOW, **target},
    )


def request_body(state, **extra):
    return {
        "animeId": MOVIE,
        "mediaId": state.get("tmdbId") or state.get("seriesId") or SHOW,
        "tvdbId": state.get("tvdbId"),
        "title": "The Movie",
        "season": "WINTER",
        "year": 2026,
        "seasons": state["requestSeasons"],
        "matchSeason": state.get("matchSeason"),
        "matchEpisode": state.get("matchEpisode"),
        **extra,
    }


def seasonal(client, refresh=False):
    payload = client.get(
        "/api/seasonal",
        params={"season": "WINTER", "year": 2026, "refresh": refresh},
    ).json()
    return payload["items"][0]


def test_pickers_list_seasons_and_episodes_on_both_backends(tmp_path, fake):
    for backend in ("seerr", "sonarr"):
        client = signed_in(tmp_path / backend, backend)
        params = {"backend": backend, "mediaId": SHOW}
        listed = client.get("/api/matches/seasons", params=params).json()
        assert [item["label"] for item in listed["seasons"]] == [
            "Specials",
            "Season 1",
            "Season 2",
        ]
        assert listed["episodesSelectable"] is True
        episodes = client.get(
            "/api/matches/episodes", params={**params, "season": 0}
        ).json()["episodes"]
        assert [item["title"] for item in episodes] == [
            "Episode 0-1",
            "Episode 0-2",
            "Episode 0-3",
        ]
    fake.in_library = False
    client = signed_in(tmp_path / "new", "sonarr")
    params = {"backend": "sonarr", "mediaId": SHOW}
    listed = client.get("/api/matches/seasons", params=params).json()
    assert listed["episodesSelectable"] is False
    assert (
        client.get("/api/matches/episodes", params={**params, "season": 0}).status_code
        == 400
    )


def test_movie_assigned_to_an_episode_requests_only_that_episode(tmp_path, fake):
    client = signed_in(tmp_path, "sonarr")
    assert seasonal(client)["request"]["state"] == "unsupported"
    saved = save(client, "sonarr", seasonNumber=0, episodeNumber=2)
    assert saved.status_code == 200
    state = saved.json()["requestState"]
    assert (state["state"], state["requestable"]) == ("in_library", True)
    assert state["matchLabel"] == "S00E02 · Episode 0-2"
    assert state["targetMonitored"] is False
    assert fake.writes == []

    item = seasonal(client)
    assert item["request"]["matchEpisode"] == 2
    assert item["cover"] == "https://img.example.test/movie.jpg"

    response = client.post(
        "/api/request", json=request_body(state, options={"searchOnAdd": True})
    )
    assert response.status_code == 200
    assert fake.writes == [
        (
            "PUT",
            "/api/v3/episode/monitor",
            {"episodeIds": [102], "monitored": True},
        ),
        (
            "POST",
            "/api/v3/command",
            {"name": "EpisodeSearch", "episodeIds": [102]},
        ),
    ]
    assert response.json()["requestState"]["targetMonitored"] is True
    assert response.json()["weebarrRequest"]["requestSeasons"] == [0]

    fake.episode(0, 2)["hasFile"] = True
    state = seasonal(client, refresh=True)["request"]
    assert (state["state"], state["requestable"]) == ("available", False)


def test_episode_request_monitors_an_unmonitored_series(tmp_path, fake):
    fake.series["monitored"] = False
    client = signed_in(tmp_path, "sonarr")
    state = save(client, "sonarr", seasonNumber=2, episodeNumber=1).json()
    response = client.post(
        "/api/request",
        json=request_body(state["requestState"], options={"searchOnAdd": False}),
    )
    assert response.status_code == 200
    assert [write[1] for write in fake.writes] == [
        "/api/v3/episode/monitor",
        "/api/v3/series/9",
    ]
    assert fake.series["monitored"] is True
    assert fake.series["seasons"][2]["monitored"] is False


@pytest.mark.parametrize(
    "season,expected",
    [(0, "in_library"), (1, "available"), (2, "in_library")],
)
def test_sonarr_season_status_ignores_the_other_seasons(
    tmp_path, fake, season, expected
):
    client = signed_in(tmp_path, "sonarr")
    state = save(client, "sonarr", seasonNumber=season).json()["requestState"]
    assert state["state"] == expected
    assert state["requestSeasons"] == [season]
    assert season in state["catalogSeasons"]


@pytest.mark.parametrize("in_library", [True, False])
def test_sonarr_can_request_an_assigned_specials_season(tmp_path, fake, in_library):
    fake.in_library = in_library
    client = signed_in(tmp_path, "sonarr")
    state = save(client, "sonarr", seasonNumber=0).json()["requestState"]
    response = client.post(
        "/api/request",
        json=request_body(state, options={"selectedSeasons": [0]}),
    )
    assert response.status_code == 200
    assert response.json()["sentSeasons"] == [0]
    assert response.json()["requestState"]["matchSeason"] == 0
    assert fake.series["seasons"][0]["monitored"] is True
    assert fake.series["seasons"][2]["monitored"] is False


@pytest.mark.parametrize(
    "season,media_info,expected",
    [
        (1, None, "available"),
        (2, None, "season_missing"),
        (2, {"status": 5, "seasons": [{"seasonNumber": 2, "status": 4}]}, "partial"),
        (2, {"status": 5, "seasons": [{"seasonNumber": 2, "status": 3}]}, "requested"),
        (
            2,
            {"requests": [{"status": 1, "seasons": [{"seasonNumber": 2}]}]},
            "requested",
        ),
        (
            2,
            {"requests": [{"status": 3, "seasons": [{"seasonNumber": 2}]}]},
            "declined",
        ),
        (2, {}, "missing"),
        (2, {"status": 6}, "blocklisted"),
    ],
)
def test_seerr_season_status(tmp_path, fake, season, media_info, expected):
    if media_info is not None:
        fake.media_info = media_info
    client = signed_in(tmp_path, "seerr")
    state = save(client, "seerr", seasonNumber=season).json()["requestState"]
    assert state["state"] == expected
    assert state["requestSeasons"] == [season]


def test_seerr_episode_requests_its_whole_season(tmp_path, fake):
    client = signed_in(tmp_path, "seerr")
    state = save(client, "seerr", seasonNumber=0, episodeNumber=3).json()[
        "requestState"
    ]
    assert state["matchLabel"] == "S00E03 · Episode 0-3"
    assert fake.writes == []
    response = client.post("/api/request", json=request_body(state))
    assert response.status_code == 200
    assert fake.writes[0][2]["seasons"] == [0]
    assert seasonal(client)["request"]["state"] == "requested"

    # Moving the match elsewhere must not carry the old request along.
    save(client, "seerr", seasonNumber=2)
    assert seasonal(client)["request"]["state"] == "season_missing"


def test_seerr_refusing_specials_is_not_reported_as_a_request(tmp_path, fake):
    fake.seerr_status = 202
    client = signed_in(tmp_path, "seerr")
    state = save(client, "seerr", seasonNumber=0).json()["requestState"]
    response = client.post("/api/request", json=request_body(state))
    assert response.status_code == 409
    assert "Allow Special Episodes" in response.json()["detail"]
    assert seasonal(client)["weebarrRequest"] is None


@pytest.mark.parametrize("backend,writes", [("seerr", 0), ("sonarr", 2)])
def test_automation_only_requests_episodes_sonarr_can_target(
    tmp_path, fake, backend, writes
):
    client = signed_in(tmp_path, backend)
    save(client, backend, seasonNumber=0, episodeNumber=2)
    enabled = client.put(
        "/api/settings/weebarr",
        json={"automation": {"enabledBuckets": {"s_tier": True}}},
    )
    assert enabled.status_code == 200
    for _ in range(2):
        result = client.post(
            "/api/automation/scan", json={"season": "WINTER", "year": 2026}
        ).json()
        assert result["failed"] == 0
        # A second scan leaves the monitored episode alone.
        assert len(fake.writes) == writes


@pytest.mark.parametrize(
    "target,status",
    [
        ({"seasonNumber": 9}, 404),
        ({"seasonNumber": 0, "episodeNumber": 99}, 404),
        ({"episodeNumber": 1}, 422),
        ({"seasonNumber": -1}, 422),
        ({"seasonNumber": True}, 422),
        ({"seasonNumber": 1, "episodeNumber": 0}, 422),
    ],
)
@pytest.mark.parametrize("backend", ["seerr", "sonarr"])
def test_invalid_targets_keep_the_saved_match(tmp_path, fake, backend, target, status):
    client = signed_in(tmp_path, backend)
    assert save(client, backend, seasonNumber=2).status_code == 200
    assert save(client, backend, **target).status_code == status
    assert seasonal(client)["request"]["matchSeason"] == 2


def test_stale_or_removed_targets_are_never_replaced(tmp_path, fake):
    client = signed_in(tmp_path, "sonarr")
    state = save(client, "sonarr", seasonNumber=0, episodeNumber=2).json()[
        "requestState"
    ]
    save(client, "sonarr", seasonNumber=0, episodeNumber=3)
    assert (
        client.post("/api/request", json=request_body(state)).status_code == 409
    ), "another tab changed the episode"
    fake.episodes = [item for item in fake.episodes if item["id"] != 103]
    current = seasonal(client, refresh=True)["request"]
    assert current["manualMatchStale"] is True
    assert current["requestable"] is False
    state["matchEpisode"] = 3
    assert client.post("/api/request", json=request_body(state)).status_code == 409
    assert fake.writes == []


def test_targets_survive_restart_beside_older_matches(tmp_path, fake):
    settings = app_settings(tmp_path, "sonarr")
    store = SettingsStore(settings)
    url = settings.sonarr_base_url
    store.save_manual_match("sonarr", url, 1, 500)
    store.save_manual_match("sonarr", url, 2, 500, 0, 4)
    store.save_manual_match("sonarr", url, 3, 500, 2)
    key = match_server_key(url)
    expected = {
        "1": 500,
        "2": {"media_id": 500, "season": 0, "episode": 4},
        "3": {"media_id": 500, "season": 2},
    }
    assert SettingsStore(settings).get().manual_matches["sonarr"][key] == expected

    path = tmp_path / "weebarr.json"
    payload = json.loads(path.read_text())
    payload["manual_matches"]["sonarr"][key]["2"]["episode"] = "4"
    path.write_text(json.dumps(payload))
    del expected["2"]
    assert SettingsStore(settings).get().manual_matches["sonarr"][key] == expected
    with pytest.raises(ValueError):
        store.save_manual_match("sonarr", url, 4, 500, None, 1)
