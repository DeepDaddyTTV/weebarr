---
title: API Reference
---

# API Reference

This page is for users who want to connect Weebarr to health checks, scripts, dashboards, or automation tools.

If you only use the web interface, you probably do not need this page.

## Access Model

Weebarr has two main API access patterns:

- a normal authenticated browser session
- an automation API key for limited external access

The automation API key is intentionally limited. Do not treat it like a full admin token.

## General Notes

Most API routes return JSON.

Health and config routes are read-only. Settings changes require an authenticated admin session.

When writing scripts, expect normal HTTP status codes:

- `200`: success
- `400`: invalid input
- `401`: missing or invalid authentication
- `403`: access is not permitted for the supplied credential
- `404`: anime or backend catalog entry not found
- `409`: already requested or conflict
- `422`: input validation failed
- `429`: too many setup, sign-in, or failed API key attempts
- `502`: upstream service failed
- `503`: the active request backend is not configured or unavailable, or the settings file is damaged

## UI Routes

These routes serve the normal Weebarr web pages.

### `GET /`

Redirects to the correct starting page based on setup and login state.

### `GET /setup`

Shows the first-run setup page.

### `GET /setup/backend`

Shows the request-backend setup page after access is configured.

This page now starts on a backend-choice screen, then branches into the matching Seerr or Sonarr Direct setup form.

If `Sonarr Direct` is selected, the form asks for the Sonarr scheme, host, port, and API key first, then loads the live Sonarr root-folder, quality-profile, and optional language-profile choices after validation.

### `GET /login`

Shows the login page.

### `GET /logout`

Logs out the active session.

### `GET /seasonal`

Shows the Seasonal dashboard.

### `GET /requests`

Shows requests created through Weebarr.

### `GET /settings`

Shows the Settings page.

## Setup and Login API

### `GET /api/setup/status`

Returns whether first-run setup is still required, plus the current request-backend setup state.

### `POST /api/setup/access`

Completes first-run access setup.

### `POST /api/setup/backend`

Completes the first-run backend setup step and marks backend onboarding complete.

Use this when you want to save a real Seerr or Sonarr Direct config during setup before entering the main app.

For Sonarr Direct, the normal UI flow is to validate the Sonarr connection block first so the dropdown-backed folder and profile values come from Sonarr itself.

### `POST /api/setup/backend/skip`

Marks backend onboarding complete without requiring a working backend connection yet.

This lets a user reach the main app and finish backend config later in **Settings**.

### `POST /api/auth/login`

Logs in with the local username and password.

### `GET /auth/plex/start`

Starts Plex login.

### `GET /auth/plex/callback`

Handles the Plex login callback.

## Read APIs

Read APIs are useful for dashboards, checks, and external tools.

### `GET /api/health`

Basic health check.

Typical output includes:

- app status
- version
- the active request backend
- whether the active request backend is configured
- whether Seerr is configured

Use this for uptime checks.

### `GET /api/config`

Returns runtime config used by the frontend. It needs a signed-in session.

This can include:

- current version
- default season and year
- available season options
- request backend summary
- Weebarr summary
- access summary

### `GET /api/update-status`

Returns the published-container update status used by the sidebar warning card.

This can include:

- the running app version
- the latest published Docker Hub version
- whether the running container is outdated
- the GitHub Pages upgrade guide URL
- the source used for the version lookup

If `outdated` is `true`, the sidebar can show a warning card that links users straight to the container update instructions.

### `GET /api/settings/weebarr`

Returns the current Weebarr settings summary.

### `GET /api/settings/seerr`

Returns the current Seerr settings summary.

### `GET /api/settings/requests`

Returns the active request backend summary plus the saved Seerr and Sonarr Direct settings.

### `GET /api/seasonal`

Returns seasonal anime data.

Supported query parameters:

- `season`
- `year`
- `perPage`
- `refresh`: `true` asks the backend for current statuses

Example shape:

```text
/api/seasonal?season=WINTER&year=2026&perPage=50
```

### `GET /api/anime/{anime_id}/characters`

Returns AniList character and voice actor information for one anime.

Replace `{anime_id}` with the anime ID.

### `GET /api/matches/search`

Searches the active backend's TV catalog for manual match candidates.

Query parameters:

- `query`: the title to search
- `backend`: `seerr` or `sonarr`; it must match the current configured backend

Example:

```text
/api/matches/search?query=Blue%20Exorcist&backend=sonarr
```

Returns `backend` and a `results` array. Each result includes:

- `mediaId`: the backend catalog ID used when saving the match
- `title`
- `year`
- `overview`
- `posterUrl`
- `externalUrl`: a link to the backend's detail or add-series page
- `inLibrary`: whether the candidate is already in the backend's library

This route requires an authenticated admin session. Search does not save a choice or create a request.

### `GET /api/matches/seasons`

Lists the seasons of one series. Query parameters: `backend` and `mediaId`.

Returns `seasons`, each with `seasonNumber`, `label`, and `episodeCount`. Season `0` is Specials. `episodesSelectable` is `false` when the series is not in Sonarr yet.

### `GET /api/matches/episodes`

Lists the episodes of one season. Query parameters: `backend`, `mediaId`, and `season`.

Returns `episodes`, each with `episodeNumber`, `title`, and `airDate`.

Both routes require an authenticated admin session.

## Write APIs

These routes change something or trigger an action.

Most write routes require an authenticated admin session.

### `PUT /api/settings/access/local`

Creates or updates the local account.

### `POST /api/settings/access/api-key/regenerate`

Generates or rotates the automation API key.

The new full key is returned once in the response. After that, Weebarr only keeps a masked preview and a secure stored verifier.

### `PUT /api/settings/weebarr`

Saves Weebarr settings, including:

- content filter
- strict monitoring
- automation config
- theme config

### `POST /api/automation/scan`

Runs a manual automation scan.

Payload may include:

- `season`
- `year`

Send both, or neither to scan the current season.

A manual scan always ignores the saved cadence. It can create real requests in the active backend.

### `POST /api/themes/import/url`

Imports a theme from a remote `theme.json` URL.

### `POST /api/themes/import/zip`

Imports a theme from a zip file containing `theme.json`.

### `POST /api/settings/seerr/test`

Tests Seerr connection settings without saving them.

### `PUT /api/settings/seerr`

Saves Seerr request settings and overrides.

### `POST /api/settings/requests/test`

Tests the currently selected request backend without saving changes.

This can test either:

- Seerr connection details
- Sonarr Direct connection details and detected defaults

When testing `Sonarr Direct`, the response also includes the live option lists the UI uses to populate:

- `rootFolders`
- `qualityProfiles`
- `languageProfiles`

### `PUT /api/settings/requests`

Saves the active request backend plus backend-specific settings.

### `PUT /api/anime/{anime_id}/match`

Saves a manual association for an AniList anime ID in the active backend.

Payload:

```json
{
  "backend": "sonarr",
  "mediaId": 12345
}
```

Use a `mediaId` returned by match search. `backend` accepts `seerr` or `sonarr` and must match the current configured backend.

To assign the title to part of the series, add `seasonNumber` (`0` for Specials) and, for one episode, `episodeNumber`. A season or episode the series does not list returns `404`.

Returns `success`, `backend`, and the refreshed `requestState`. The association is persisted in `/config/weebarr.json` for the AniList ID, backend, and server. Saving does not request the title or add it to Sonarr.

### `DELETE /api/anime/{anime_id}/match`

Clears the saved manual association for the current backend and server, then returns to automatic matching.

Supply `backend=seerr` or `backend=sonarr` in the query string. The backend must be current and configured.

Returns `success`, `backend`, and the refreshed `requestState`.

Both match mutation routes require an authenticated admin session. The automation API key cannot save or reset manual choices.

Match routes return `409` if the chosen backend is inactive or the configured server changes during lookup, `503` if the active backend is unconfigured, `404` if the anime or backend catalog entry cannot be found, and `502` if the upstream lookup fails. A whitespace-only search query returns `400`; invalid backend values or media IDs return `422`. Missing authentication returns `401`, and automation-API-key-only access returns `403`.

### `POST /api/request`

Creates a request through the active backend and records a Weebarr request entry when applicable.

In Seerr mode, the existing request payload still works.

In Sonarr Direct mode, the payload can also include an `options` object with:

- `selectedSeasons`
- `monitorMode`
- `searchOnAdd`
- `seasonFolder`

For a title assigned to a season or episode, the saved assignment decides what is requested. Send `matchSeason` and `matchEpisode` to confirm it; the route returns `409` if they no longer match.

## Automation API Key

The automation API key is intended for safer external use.

Send it in an `X-API-Key` header or as a Bearer token. It works only for:

- health checks
- seasonal reads
- character reads
- request creation

The key gets a `403` from other API routes, including:

- config reads
- first-run setup
- auth state
- settings writes
- manual match search, save, or reset

Keep the key private. If you paste it into a public script, repo, issue, screenshot, or log, treat it as compromised and rotate it.

## Practical Starting Points

For monitoring, start with:

```text
/api/health
```

For seasonal data, start with:

```text
/api/seasonal
```

For API key management and connection testing, start with the **Settings** page instead of manually calling routes unless you are automating the flow.
