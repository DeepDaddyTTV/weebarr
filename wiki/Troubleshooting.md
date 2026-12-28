# Troubleshooting

Fixes for connection, matching, request, automation, theme, and sign-in problems.

## The UI says the request backend is not configured

Check **Settings → Connections**:

- whether `Seerr` or `Sonarr Direct` is selected as the active backend
- the saved address and API key for that backend
- for Sonarr Direct, that a root folder, quality profile, and series type are saved
- whether the backend is reachable from inside the Weebarr container

Run the connection test there first.

## A title shows `No Seerr match` or `No Sonarr match`

This means Weebarr could not confidently map the anime to a TV entry in the active backend.

Possible reasons:

- title naming mismatch
- upstream metadata mismatch
- missing external ID mapping

Use `Find match` to search for the correct series:

1. Edit the search title if the backend uses an alternate or localized name.
2. Review the result's title, year, poster, overview, and library status when available.
3. Choose `Use match` for the correct series.

This saves the association and refreshes availability. It does not request the show; use the separate request action afterward if needed.

If the current match is wrong, use `Change match`. If a saved manual choice should return to automatic matching, use `Reset match`.

Search requires a configured, reachable active backend. If search fails, test that backend under **Settings → Connections**. If no results appear, try an alternate title and check the backend's own catalog.

Manual choices belong to the AniList ID, backend, and server that were active when saved. After switching backends or changing servers, search and save a choice for that connection if needed. Keep `/config` mounted to preserve choices through updates.

## `Open in Seerr` Or `Open in Sonarr` Does Not Load

The link uses the configured backend address. Check that the saved base URL is reachable from the device running your browser as well as from Weebarr. A Docker-only service hostname may work for API calls inside the container while failing to resolve on your phone or computer.

For Sonarr, a matched title that is not in your library opens the add-series page. That is expected; saving a Weebarr match alone does not add the series to Sonarr.

## Requests are using the wrong profile, root folder, or series type

Check the `Connections` tab.

Important points:

- `Use Seerr default` means Weebarr follows Seerr's saved anime/default behavior
- forcing values in Weebarr overrides the request payload
- Sonarr Direct uses the root folder, quality profile, and series type saved in Weebarr
- forcing the wrong series type can cause conflicts with Seerr's Sonarr configuration

## Force Series Type shows an error

Common cause:

- Seerr does not expose the expected anime series type metadata for the selected server

Best fallback:

- set the desired anime series type in Seerr
- leave Weebarr on `Use Seerr default`

## Automation is not requesting titles

Check:

- at least one popularity group is enabled in **Settings → Automation**
- the cadence is valid
- the active request backend is configured
- the title is requestable in that backend:
  - Seerr: `Missing` or `Season Missing`
  - Sonarr Direct: `Missing`, `In Library`, or `Partially Available`

Automation intentionally skips everything else, including `Requested`, `Declined`, `Available`, movies, and unmatched titles. It also skips uncertain matches and seasons Sonarr already monitors. Use `Change match` to confirm the right series. `Partially Available` is skipped in Seerr but not in Sonarr Direct.

## A title shows `Status unavailable`

Seerr or Sonarr did not answer for that title. Choose **Refresh** to try again. If every title shows it, run the connection test under **Settings → Connections**.

## A title shows `Movie`

Weebarr requests TV series, so it does not match movies on its own. If the backend lists the title as a series, choose `Find match` in its details. If the movie is an episode or special of a show, search for that show in `Find match` and use `Choose season or episode`.

## Weebarr says the config file is damaged

Weebarr stops instead of replacing a settings file it cannot read.

1. Stop Weebarr.
2. Keep a copy of `weebarr.json` from your `/config` folder.
3. Replace `weebarr.json` with `weebarr.json.bak`, which holds the settings from before the last save.
4. Start Weebarr.

## The container log says it is running as root

The container user cannot write to `/config`. Set `PUID` and `PGID` to the user and group that own the folder, then recreate the container.

## Sign-in says there were too many attempts

Behind a reverse proxy, all visitors can share one limit. Set `WEEBARR_TRUSTED_PROXIES` to your proxy's address, such as `172.18.0.2` or `172.18.0.0/16`, then restart.

## Theme import fails

Theme imports must be:

- a valid remote `theme.json`
- or a zip containing `theme.json`

Raw CSS, JS, or arbitrary assets are not supported as theme manifests.

## Plex login fails

Check:

- `WEEBARR_PUBLIC_URL` is set correctly
- the public URL matches the URL used for sign-in
- your reverse proxy or tunnel is forwarding to Weebarr correctly

## First-run setup is blocked remotely

That is expected unless one of these is true:

- setup is being done from a direct local/private-network connection
- a bootstrap token is configured and used

## Tooltips or overlays seem clipped

That is usually a frontend stacking or overflow issue.

If it is reproducible:

1. note the page
2. note the theme and mode
3. capture a screenshot
4. report the exact hovered element

## Health Check

The fastest service-level verification is:

```text
/api/health
```

It should return:

- app status
- current version
- the active request backend
- whether that backend is configured

