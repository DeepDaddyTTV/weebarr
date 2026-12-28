---
title: Troubleshooting
---

# Troubleshooting

Start here when Weebarr is running, but something does not connect, request, import, log in, or display correctly.

When troubleshooting, change one thing at a time.

## Quick Health Check

Open this in your browser:

```text
/api/health
```

For example, if Weebarr is running locally:

```text
http://localhost:18080/api/health
```

The health check should show:

- app status
- current version
- the active request backend
- whether the active request backend is configured

If this does not load, Weebarr itself may not be reachable yet.

## The UI Says The Request Backend Is Not Configured

This usually means Weebarr does not have working connection details saved for whichever backend is active.

Check:

- whether `Seerr` or `Sonarr Direct` is selected
- the saved base URL
- the saved API key
- whether that backend is reachable from inside the Weebarr container

Go to **Settings** → **Connections** and use the backend connection test first.

### Common Cause

The backend URL works from your browser, but not from inside Docker.

If Seerr is also in Docker, try using the Docker service name:

```text
http://seerr:5055
```

If Seerr is outside Docker, use a URL the container can reach.

## A Title Shows `No Seerr match` Or `No Sonarr match`

This means Weebarr could not confidently match the anime to the active backend's TV entry.

Common reasons:

- the anime title does not match cleanly
- Seerr, Sonarr, or TMDb metadata is different from AniList metadata
- an external ID is missing or wrong
- the show exists under a different name

Use `Find match` to search for the correct series:

1. Edit the search title if the backend uses an alternate or localized name.
2. Review the result's title, year, poster, overview, and library status when available.
3. Choose `Use match` for the correct series.

This saves the association and refreshes availability. It does not request the show; use the separate request action afterward if needed.

If the current match is wrong, use `Change match`. If a saved manual choice should return to automatic matching, use `Reset match`.

Search requires a configured, reachable active backend. If search fails, test that backend under **Settings** → **Connections**. If no results appear, try an alternate title and check the backend's own catalog.

Manual choices belong to the AniList ID, backend, and server that were active when saved. After switching backends or changing servers, search and save a choice for that connection if needed. Keep `/config` mounted to preserve choices through updates.

## `Open in Seerr` Or `Open in Sonarr` Does Not Load

The link uses the configured backend address. Check that the saved base URL is reachable from the device running your browser as well as from Weebarr. A Docker-only service hostname may work for API calls inside the container while failing to resolve on your phone or computer.

For Sonarr, a matched title that is not in your library opens the add-series page. That is expected; saving a Weebarr match alone does not add the series to Sonarr.

## Requests Use The Wrong Profile, Root Folder, Or Series Type

Go to **Settings** → **Connections**.

Check which backend is active first, then check whether you are forcing or saving any request values.

Important behavior:

- `Use Seerr default` means Weebarr follows Seerr's saved anime/default behavior.
- Sonarr Direct uses the defaults saved in Weebarr itself.
- Forced values in Weebarr override what gets sent in the request payload.
- Forcing the wrong series type can conflict with your Seerr or Sonarr setup.

For most users, the safest fix is:

1. Set the desired anime defaults in Seerr.
2. Leave Weebarr on `Use Seerr default`.
3. Test a request again.

## Force Series Type Shows an Error

This can happen when Seerr does not expose the expected anime series type metadata for the selected Sonarr server.

Best fallback:

1. Set the desired anime series type in Seerr.
2. In Weebarr, choose `Use Seerr default`.
3. Save and test again.

Only force series type in Weebarr if you know your Seerr or Sonarr setup needs it.

## Automation Is Not Requesting Titles

Check these first:

- at least one popularity group is enabled
- the cadence is valid
- the active request backend is configured
- the title is actually requestable for that backend

Automation intentionally skips:

- handled states such as `Requested`, `Declined`, or `Available`
- movies, unmatched titles, and uncertain automatic matches
- titles whose season is unclear
- seasons Sonarr already monitors

Use `Change match` to confirm the right series for an uncertain title.

That skip behavior prevents duplicate or unnecessary requests.

### Test Automation Manually

Go to the Seasonal page and run a manual automation scan.

If manual scan works but scheduled scan does not, check the cadence settings in **Settings** → **Automation**.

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

## Theme Import Fails

Theme imports must be one of these:

- a direct remote `theme.json`
- a `.zip` file containing `theme.json`

Weebarr does not support importing raw CSS, JavaScript, or random asset folders as themes.

If an import fails, confirm:

- the file is valid JSON
- the file is named `theme.json`
- the zip contains `theme.json`
- the URL points directly to the theme manifest
- the URL uses a public address, not one on your own network
- `theme.json` is no larger than 1 MB, and the zip no larger than 5 MB

Use the [Theme Template](Theme-Template.md) page as your reference shape.

## Plex Login Fails

Check:

- `WEEBARR_PUBLIC_URL` is set correctly
- the public URL matches the address used during sign-in
- your reverse proxy or tunnel forwards to Weebarr correctly
- HTTPS is working if you are using a public address

If you recently changed domains, update `WEEBARR_PUBLIC_URL` and restart the container.

## First-Run Setup Is Blocked Remotely

This is expected unless one of these is true:

- setup is being done from a direct local or private-network connection
- a bootstrap token is configured and used

This protection helps prevent someone else from claiming your new Weebarr instance from the public internet.

Recommended approach:

1. Complete first-run setup locally.
2. Confirm login works.
3. Then expose Weebarr publicly if needed.

## API Key Was Exposed

If the automation API key was posted in a screenshot, log, script, or repo:

1. Open **Settings** → **API**
2. Regenerate the key
3. Update any scripts or integrations that use it

The old key stops working after regeneration.

## Tooltips or Overlays Look Clipped

This is usually a frontend layout issue involving stacking or overflow.

If you report it, include:

1. the page you were on
2. the theme and light/dark mode
3. a screenshot
4. the exact item you hovered or clicked
5. your browser and device type

That makes it much easier to reproduce.

## After an Update, Settings Are Gone

This usually means the config folder was not mounted correctly or the container was started with a different config path.

Check your compose file for:

```yaml
volumes:
  - ./config:/config
```

Then confirm you are starting Weebarr from the expected folder.

Your config folder should be backed up before updates.

## Still Stuck?

Collect these details before asking for help:

- your deployment type, such as Docker Desktop, Docker Engine, or Portainer
- your compose file with secrets removed
- Weebarr version
- whether Seerr is in Docker or outside Docker
- what `/api/health` returns
- the exact error message
- what you already tried

Redact API keys, tokens, public secrets, and private URLs before sharing logs or config.
