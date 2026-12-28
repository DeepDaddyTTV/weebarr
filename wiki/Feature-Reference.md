# Feature reference

What each page, status, badge, and automation rule in Weebarr does.

## Seasonal Page

The Seasonal page is the main dashboard.

It provides:

- A season/year picker
- Refresh and manual automation scan actions
- Summary stats for:
  - anime this season
  - requestable titles
  - already requested/tracked titles
  - airing soon
- Filters for text search, status, season, and sort order
- Popularity groups, ranked by AniList popularity:
  - `S-Tier`: ranks 1 through 10
  - `Canon`: ranks 11 through 20
  - `Bingeable`: ranks 21 through 30
  - `Filler`: everything below rank 30

On Seasonal and Requests, **Refresh** reads **Loading…** while Weebarr looks up the selected season. You can change filters or resize the window while you wait. If the lookup fails, check your connection and tap **Refresh** to try again.

The summary cards adapt to the dashboard space available. Labels and subtitles wrap within their own area so they stay separate from the counts. Narrow phone layouts keep the cards in a single column.

Each anime card can show:

- Poster art
- Rank pill
- Audio pill such as `EN Dub` or `EN Sub`
- Main title
- Alternate title
- Season label
- AniList score
- AniList popularity
- Next episode timing
- Availability state
- Request action or AniList link
- Backend link and match actions

## Expanded Detail View

On desktop, selecting a card opens the right-side spotlight panel.

On mobile, selecting a card expands it inline.

The detail view can show:

- Poster/banner art
- Rank and audio pills
- Title and subtitle
- Score and popularity
- Genres
- Trailer embed
- Season summary
- Next airing data
- Audio state
- Overview
- Start date
- Active backend match details
- Availability state
- Full cast and voice actor information from AniList

## Backend Links and Manual Matches

Matched titles offer `Open in Seerr` or `Open in Sonarr` for the active backend. A Sonarr title already in your library opens its series page. A Sonarr catalog match that has not been added opens the add-series page.

If a title shows `No Seerr match` or `No Sonarr match`, use `Find match`:

1. Review or edit the search title. An alternate title can help when the backend uses a different name.
2. Search the active backend's catalog.
3. Compare each result's title, year, poster, overview, and library status when available.
4. Choose `Use match` on the correct series.

`Use match` saves the association and refreshes the title's backend status. It does not create a request or add a series. Use the separate request action when you are ready.

Use `Change match` if an automatic or saved match points to the wrong series. For a saved manual choice, `Reset match` clears the override and returns the title to automatic matching.

Manual choices survive restarts and updates in `/config/weebarr.json`. Each choice belongs to one AniList ID, backend, and server, so a choice for Seerr is separate from a choice for Sonarr or a different server.

### Assign a title to a season or episode

AniList sometimes lists a movie, special, or season on its own when Seerr or Sonarr keeps it inside an existing show. To match it:

1. Open `Find match` or `Change match` and search for the show it belongs to.
2. Choose `Choose season or episode` on that show.
3. Pick the season. `Specials` is season 0, where movies and specials usually are.
4. For a single movie or special, also pick the episode. Leave `Whole season` selected otherwise.
5. Choose `Save season match` or `Save episode match`.

The title's status and requests then follow that season or episode only.

| | Season | Episode |
| --- | --- | --- |
| Sonarr Direct | Requests that season. | Monitors and searches for only that episode. The show must already be in Sonarr. |
| Seerr | Requests that season. | Shows the season's status and requests the whole season, because Seerr cannot request one episode. Automation skips these titles. |

Seerr accepts requests for `Specials` only when **Allow Special Episodes Requests** is on in Seerr.

If the season or episode is later removed or renumbered, the title shows `Manual match unavailable` until you choose again.

## Requests Page

The Requests page only shows requests made through Weebarr.

It is not a full copy of your Seerr request history or Sonarr library history.

Each row shows:

- Poster
- Title and subtitle
- Short description
- Request date
- Air date
- Current Weebarr or backend status

## Availability States

Seerr uses these states:

- `Available`
  - All required seasons are available in Seerr.
- `Partially Available`
  - The show exists in Seerr and required seasons are at least partly covered by availability or request state.
- `Requested`
  - A request exists, but there is not yet enough availability to promote the title to partial or full availability.
- `Missing`
  - No request or usable tracked presence exists yet.
- `Season Missing`
  - Used when strict monitoring is enabled and a later season is not explicitly covered.
- `Blocklisted`
  - The title is blocklisted in Seerr, so Weebarr does not offer a request.
- `No Seerr match`
  - Weebarr could not confidently map the title to Seerr/TMDb.

Sonarr Direct uses:

- `Available`: target season coverage is sufficiently available.
- `Partially Available`: some target coverage exists. You can still request the rest.
- `In Library`: the series is tracked, but target coverage is not sufficiently available. You can still request it.
- `Missing`: the matched series is not in Sonarr yet and can be added.
- `No Sonarr match`: lookup did not produce a confident usable candidate.

Either backend can show `Manual match unavailable` when a saved manual match no longer resolves. Requests stay off for that title until you use `Change match` or `Reset match`.

## Audio Badges

Weebarr uses a best-effort audio badge system.

Possible badges include:

- `EN Dub`
- `EN Sub`

The app uses:

- AniList origin metadata
- cached MAL/Jikan voice actor data when available

If English voice actor data is not found, Weebarr falls back to `EN Sub`.

## Request Behavior

Weebarr sends TV requests through the active backend.

- `Seerr` uses the one-click request flow and Seerr's anime/default settings unless overridden in Weebarr. Seerr controls downstream requests, approvals, and user rules.
- `Sonarr Direct` opens a request modal with season selection, monitor mode, search-on-add, and season-folder controls. It uses the Sonarr defaults saved in Weebarr.

Saving a manual match does not submit a request. The normal request action uses the saved association when you choose to request the title.

## Automation

Automation lets you auto-request seasonal titles by popularity group. The app calls these groups buckets.

Popularity groups:

- `S-Tier`
- `Canon`
- `Bingeable`
- `Filler`

Rules:

- automation requests a title only when the active backend marks it as requestable
- in Seerr, that means `Missing` and `Season Missing`
- in Sonarr Direct, that means `Missing`, `In Library`, and `Partially Available`
- everything else is skipped, including `Requested`, `Declined`, `Available`, `Blocklisted`, movies, unmatched titles, uncertain matches, seasons Sonarr already monitors, and, in Seerr, `Partially Available`
- scans can run:
  - manually
  - on a saved cadence

> [!WARNING]
> **Scan** and **Scan Now** place real requests for eligible titles in the enabled groups.

## Themes

Weebarr supports named themes.

Built-in themes:

- `Neon Lights`
- `Monochrome`
- `Color Picker`

It also supports imported community themes using validated token JSON packs.

## Mobile and PWA

Supported browsers can install Weebarr to the home screen using its PWA manifest and icons. The app still uses your hosted Weebarr URL and its responsive navigation.

For an optional right-side Weebarr rail, open **Settings → Weebarr → App Behavior** and enable **Right-side navigation**. It applies immediately in windows 1024 CSS pixels wide or narrower and provides shortcuts to Seasonal, Requests, Settings, and the existing full menu.

The preference is off by default and stored locally in the current browser or home-screen app. Enable it separately in Safari and the installed PWA if needed. Other phones retain their usual navigation unless you opt in there too. Seasonal and Requests navigation remains available across the 901 to 1024 CSS pixel range as well.

In the iPhone Duo home-screen app, the rail sits in the strip iOS reserves for the clock and camera when iOS allows it. In Safari, the rail stays inside the page because [Safari keeps the strip for its own controls](https://webkit.org/blog/18486/).

## Authentication

Weebarr is designed as a single-admin app.

Supported sign-in modes:

- local account
- Plex auth
- both local and Plex

## Security Model

Weebarr supports:

- first-run setup protection
- public URL pinning for Plex callback behavior
- signed sessions
- optional automation API key
- limited API key scope
- rate limiting for setup/login/Plex auth starts

Next: [Settings reference](Settings-Reference.md)
