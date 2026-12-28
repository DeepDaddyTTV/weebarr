# Settings reference

What each Weebarr setting does, what it starts as, and where it is saved.

Settings has 5 tabs: **Weebarr**, **Automation**, **Authentication**, **API**, and **Connections**. On mobile, a single **Settings Section** dropdown replaces the tabs.

## Weebarr

| Setting | What it does | Default |
| --- | --- | --- |
| **Right-side navigation** | Adds shortcuts along the right edge in windows 1024 CSS pixels wide or narrower. Saved in the current browser or home-screen app. | Off |
| **Theme Mode** | Switches this browser between **Dark**, **System**, and **Light**. | **Dark** |
| **Named Theme** | Sets the palette for the whole instance: **Neon Lights**, **Monochrome**, **Color Picker**, or an imported theme. | **Neon Lights** |
| **Import Theme From URL** | Imports a theme from a direct link to a `theme.json` file. | None |
| **Import Theme Zip** | Imports a theme from a `.zip` file that contains `theme.json`. | None |
| **Content Filter** | **Hide NSFW** hides titles AniList marks as adult-only. **Show all** keeps them. | **Hide NSFW** |
| **Strict Monitoring** | Marks a later season as `Season Missing` in Seerr unless that season is explicitly available or requested. It does not change Sonarr Direct states. | Off |

> [!NOTE]
> Theme imports accept validated token manifests only. CSS and scripts are not supported. Links must point to a public address. A `theme.json` can be up to 1 MB and a zip up to 5 MB.

With **Strict Monitoring** off, a later season can count as `Partially Available` when Seerr already has the base show.

## Automation

Automation requests seasonal titles for you, one popularity group at a time.

| Setting | What it does | Default |
| --- | --- | --- |
| **Auto-Request Buckets** | Chooses which popularity groups automation can request: **S-Tier**, **Canon**, **Bingeable**, and **Filler**. | All off |
| **Days** | Days between scheduled scans, from `0` to `365`. | `30` |
| **Hours** | Extra hours between scheduled scans, from `0` to `23`. | `0` |

**Days** and **Hours** cannot both be `0`.

> [!WARNING]
> **Scan Now** ignores the schedule and places real requests for eligible titles in the enabled groups.

When you enable the first group, Weebarr asks whether to start with the current season.

### What automation requests

Automation requests a title only when the active backend marks it as requestable.

| Status | Seerr | Sonarr Direct |
| --- | --- | --- |
| `Missing` | Requested | Requested |
| `Season Missing` | Requested | Not used |
| `In Library` | Not used | Requested |
| `Partially Available` | Skipped | Requested |
| `Requested` | Skipped | Not used |
| `Declined` | Skipped | Not used |
| `Available` | Skipped | Skipped |
| `Blocklisted` | Skipped | Not used |
| `No Seerr match` or `No Sonarr match` | Skipped | Skipped |
| `Movie` or `Status unavailable` | Skipped | Skipped |

Automation also skips uncertain automatic matches, titles whose season is unclear, and seasons Sonarr already monitors. Check those titles yourself, or save the right series with **Change match**.

If a request fails, Weebarr tries the scan again after 1 hour, up to 3 times.

The summary below the form shows the enabled groups, scan interval, last scan, and last processed season.

## Authentication

Weebarr has one admin. You can sign in with a local account, Plex, or both.

| Setting | What it does | Default |
| --- | --- | --- |
| **Username** | Names the local account. | Not set |
| **Password** | Sets the local password. Use at least 8 characters. | Not set |
| **Confirm Password** | Must match **Password**. | Not set |

Saving a local account keeps Plex sign-in working. If both are configured, the sign-in page offers both.

Changing the password signs out your other browsers. Plex sign-in belongs to the Plex account that claimed Weebarr.

## API

The automation API key is for scripts and other tools. It only allows health checks, seasonal reads, character reads, and request creation.

| Action | What it does | Default |
| --- | --- | --- |
| **Generate API Key** | Creates the key and shows it once. | No key |
| **Regenerate API Key** | Replaces the key. The old one stops working. | Not applicable |

> [!TIP]
> Copy the new key right away. After that, Weebarr only shows a masked preview.

## Connections

| Setting | What it does | Default |
| --- | --- | --- |
| **Active Backend** | Sends requests through **Seerr** or **Sonarr Direct**. Requests, automation, and statuses follow this choice. | **Seerr** |

Weebarr keeps the saved settings for both backends, so you can switch back without entering them again.

### Seerr settings

| Setting | What it does | Default |
| --- | --- | --- |
| **Seerr Base URL** | Address Weebarr uses to reach Seerr. Required. | Not set |
| **API Key** | Your Seerr API key. Required. Leave it blank later to keep the saved key. | Not set |
| **Request Seasons** | Seasons to request when a title has no specific season: all, first, or latest. | All seasons |
| **Sonarr Server ID** | Picks a specific Sonarr server in Seerr. | Seerr default |
| **Force Series Type** | Overrides the series type: **Standard**, **Anime / Absolute**, or **Daily**. | **Use Seerr default** |
| **Force Quality Profile** | Uses **Profile ID** instead of Seerr's anime profile. | Off |
| **Profile ID** | Quality profile to use when **Force Quality Profile** is on. | Not set |
| **Root Folder** | Overrides the root folder sent with requests. | Seerr default |
| **Language Profile ID** | Overrides the language profile. | Seerr default |
| **Request User ID** | Creates requests as a specific Seerr user. | Not set |
| **Tag IDs** | Comma-separated Sonarr tag IDs to attach. | Seerr default |

### Sonarr Direct settings

1. Choose `http` or `https`.
2. Enter the Sonarr host and port. The usual port is `8989`.
3. Enter the Sonarr API key.
4. Choose **Validate Sonarr**. Weebarr loads the live folders and profiles.
5. Set the request defaults below, then save.

| Setting | What it does | Default |
| --- | --- | --- |
| **Root Folder** | Where Sonarr puts new series. Required. | Not set |
| **Quality Profile** | Quality profile for new series. Required. | Not set |
| **Series Type** | **Anime / Absolute**, **Standard**, or **Daily**. Required. | **Anime / Absolute** |
| **Default Monitor Mode** | Which episodes Sonarr monitors. | **All episodes** |
| **Search On Add** | Searches as soon as a title is added or updated. | On |
| **Season Folder** | Uses season folders. | On |
| **Language Profile** | Only needed if your Sonarr still uses language profiles. | Sonarr default |
| **Tag IDs** | Comma-separated Sonarr tag IDs to attach. | None |

If you change the scheme, host, port, or API key, validate again before you save.

## Where settings are saved

Weebarr saves settings, sign-in details, imported themes, request history, and manual matches as JSON in the mounted `/config` folder. **Theme Mode** and **Right-side navigation** stay in the browser.

> [!TIP]
> Back up `/config` before you update.

Weebarr also keeps the previous version of its settings in `weebarr.json.bak`. Both files hold keys and sign-in details, so keep them private.

Next: [Troubleshooting](Troubleshooting.md)
