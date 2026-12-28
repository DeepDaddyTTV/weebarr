# API reference

The routes Weebarr offers for scripts, monitoring, and other tools.

## Auth Model

Weebarr supports two broad API access patterns:

- authenticated browser session
- automation API key for safe API access

> [!NOTE]
> The automation API key is limited. It is not a full admin token.

## Common Response Notes

- most JSON endpoints return standard FastAPI JSON payloads
- health and config routes are read-only
- once access is set up, `/api/health` is the only read route that works without signing in or using an API key
- settings mutation routes require an authenticated admin session

## UI Routes

### `GET /`

Redirects to the current starting page based on auth/setup state.

### `GET /setup`

First-run setup UI.

### `GET /setup/backend`

Request-backend setup UI, shown after access is configured.

### `GET /login`

Login UI.

### `GET /logout`

Clears the active session.

### `GET /seasonal`

Seasonal dashboard UI.

### `GET /requests`

Weebarr-owned request history UI.

### `GET /settings`

Settings UI.

## Setup and Auth API

### `GET /api/setup/status`

Returns whether setup is still required.

### `POST /api/setup/access`

Completes first-run access setup.

### `POST /api/setup/backend`

Saves the first Seerr or Sonarr Direct configuration and finishes backend setup.

### `POST /api/setup/backend/skip`

Finishes setup without a working backend. You can configure one later in Settings.

### `POST /api/auth/login`

Local username/password login.

### `GET /auth/plex/start`

Starts Plex auth.

### `GET /auth/plex/callback`

Plex auth callback.

## Read APIs

### `GET /api/health`

Health check.

Typical output:

- app status
- version
- active request backend
- whether the active request backend is configured
- whether Seerr is configured

### `GET /api/config`

Runtime config used by the frontend. It needs a signed-in session.

Includes:

- current version
- default season/year
- season options
- request backend summary
- Weebarr summary
- access summary

### `GET /api/update-status`

Returns the published-container update status used by the sidebar warning card.

Includes:

- current running version
- latest published Docker Hub version
- whether the running container is outdated
- the update guide URL
- the version source

### `GET /api/settings/weebarr`

Current Weebarr settings summary.

### `GET /api/settings/seerr`

Current Seerr settings summary.

### `GET /api/settings/requests`

Active request backend plus the saved Seerr and Sonarr Direct settings summary.

### `GET /api/seasonal`

Returns the seasonal anime payload.

Query params:

- `season`
- `year`
- `perPage`
- `refresh`: `true` asks the backend for current statuses

### `GET /api/anime/{anime_id}/characters`

Returns AniList character and voice actor information for one anime.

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

## Mutation APIs

### `PUT /api/settings/access/local`

Creates or updates the local account.

### `POST /api/settings/access/api-key/regenerate`

Generates or replaces the automation API key. The full key appears once, in this response.

### `PUT /api/settings/weebarr`

Saves Weebarr settings:

- content filter
- strict monitoring
- automation config
- theme config

### `POST /api/automation/scan`

Runs a manual automation scan.

Payload supports:

- `season`
- `year`

Send both, or neither to scan the current season.

> [!WARNING]
> A manual scan ignores the saved cadence and can create real requests in the active backend.

### `POST /api/themes/import/url`

Imports a theme from a remote JSON manifest URL.

### `POST /api/themes/import/zip`

Imports a theme from a zip upload containing `theme.json`.

### `POST /api/settings/seerr/test`

Tests the supplied Seerr connection info without saving it.

### `PUT /api/settings/seerr`

Saves effective Seerr request settings and overrides.

### `POST /api/settings/requests/test`

Tests Seerr or Sonarr Direct connection details without saving them. For Sonarr Direct, the response includes the live root folders, quality profiles, and language profiles.

### `PUT /api/settings/requests`

Saves the active request backend and its settings.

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

In Sonarr Direct mode, the payload can include an `options` object with `selectedSeasons`, `monitorMode`, `searchOnAdd`, and `seasonFolder`.

For a title assigned to a season or episode, the saved assignment decides what is requested. Send `matchSeason` and `matchEpisode` to confirm it; the route returns `409` if they no longer match.

## Automation API Key Access

Send the key in an `X-API-Key` header or as a Bearer token. It works only for:

- health checks
- seasonal reads
- character reads
- request creation

The key gets a `403` from other API routes, including:

- config reads
- setup
- auth state
- settings writes
- manual match search, save, or reset

## Error Behavior

Common status codes:

- `200` for success
- `400` for invalid inputs
- `401` for missing or invalid auth
- `403` for credentials without access to the route
- `404` for an anime or backend catalog entry not found
- `409` for already-requested cases or backend/server conflicts
- `422` for input validation failures
- `429` for too many setup, sign-in, or failed API key attempts
- `502` when an upstream service fails
- `503` when the active request backend is not configured, or the settings file is damaged

Next: [Troubleshooting](Troubleshooting.md)
