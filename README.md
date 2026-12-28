<div align="center">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="src/web/static/img/weebarr-wordmark-light.png"/>
  <img src="src/web/static/img/weebarr-wordmark.png" alt="Weebarr" width="520"/>
</picture>

**Seasonal anime discovery and request dashboard for Seerr or Sonarr Direct**

[![Version](https://img.shields.io/github/v/release/DeepDaddyTTV/weebarr?label=version&color=b466ff&labelColor=050911)](https://github.com/DeepDaddyTTV/weebarr/releases)
[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-b466ff?labelColor=050911)](LICENSE)
[![Checks](https://img.shields.io/github/actions/workflow/status/DeepDaddyTTV/weebarr/ci.yml?branch=main&label=checks&labelColor=050911)](https://github.com/DeepDaddyTTV/weebarr/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-28c7ff?labelColor=050911)](https://deepdaddyttv.github.io/weebarr/)
[![Docker Hub](https://img.shields.io/badge/image-Docker%20Hub-28c7ff?labelColor=050911)](https://hub.docker.com/r/deepdaddyttv/weebarr)
[![GHCR](https://img.shields.io/badge/image-GHCR-28c7ff?labelColor=050911)](https://github.com/DeepDaddyTTV/weebarr/pkgs/container/weebarr)

</div>

Weebarr is a small self-hosted companion app for anime libraries that use Seerr, Sonarr, or both. It helps you browse the current anime season, see what is already available or tracked, and send new TV anime requests through either Seerr or the new Sonarr Direct flow without bouncing between tabs.

It is built for people who want a simple seasonal anime dashboard that plays nicely with their existing anime stack while keeping the request backend choice flexible. You can run it in Docker like before, or install a native desktop build on Windows, macOS, or Linux that launches the local web UI and keeps the background Weebarr service running like a Sonarr-style app.

## Current Features

- **Seasonal anime discovery** powered by AniList.
- **Simple popularity groups** for easier triage: `S-Tier`, `Canon`, `Bingeable`, and `Filler`.
- **Backend-aware availability** so you can see whether a title is missing, requested, in library, partially available, fully available, or missing a confident backend match.
- **Backend links and manual matching** to open matched titles in Seerr or Sonarr, search for unmatched series, and save or reset a match choice.
- **At-a-glance seasonal metadata** including AniList score, popularity, and total episode count directly on cards and detail views.
- **Two request paths**:
  - one-click TV requests through Seerr using your existing anime defaults unless you override them
  - a Sonarr Direct request modal with season selection, monitor mode, search-on-add, and season-folder controls
- **Expandable cast details** so character voice actors stay readable without overwhelming the spotlight or mobile card layout.
- **Responsive mobile shell** with a centered first-load logo, animated full-screen navigation drawer, mobile Settings section picker, and installable PWA metadata.
- **Optional right-side navigation** for iPhone Duo and other compact windows through **Settings → Weebarr → App Behavior**. It is off by default and saved only in the current browser or installed PWA. See the [setup guide](https://deepdaddyttv.github.io/weebarr/Install-App/#iphone-duo).
- **Home-screen install support** for supported iOS and Android browsers using the included PWA manifest and app icons.
- **Optional automation** for requesting selected popularity groups on a saved schedule.
- **Two-stage first-run setup** so access configuration and request-backend selection stay separate and intentional.
- **Single-admin access** with local login, Plex login, or both.
- **Theme support** with built-in themes and safe token-based theme imports.
- **Docker-friendly setup** with persistent configuration stored in `/config`.

## Preview

<p align="center">
  <img src="docs/assets/img/dark-mode.jpeg" alt="Weebarr dashboard in dark mode" width="100%"/>
  <img src="docs/assets/img/light-mode.jpeg" alt="Weebarr dashboard in light mode" width="100%"/>
</p>

<p align="center"><em>Dark mode</em> and <em>light mode</em> dashboard in v0.3.4, shown with sample data.</p>

## Getting Started

Weebarr is easiest to run with Docker Compose.

You will need:

- Docker or Docker Desktop
- A working Seerr instance if you want Seerr requests
- A working Sonarr instance if you want Sonarr Direct requests
- The API key for whichever backend you plan to use first
- A folder for Weebarr's `/config` data

Create a `compose.yml` file:

```yaml
services:
  weebarr:
    image: ghcr.io/deepdaddyttv/weebarr:latest
    container_name: weebarr
    environment:
      TZ: UTC
      WEEBARR_PUBLIC_URL: http://localhost:18080
      SEERR_BASE_URL: http://seerr:5055
      SEERR_API_KEY: your-seerr-api-key
    ports:
      - "18080:8888"
    volumes:
      - ./config:/config
    restart: unless-stopped
```

If you prefer Docker Hub, use this image instead:

```yaml
image: deepdaddyttv/weebarr:latest
```

Start it:

```bash
docker compose up -d
```

Open Weebarr:

```text
http://localhost:18080
```

The first time you open the app, Weebarr walks you through setup in two stages:

1. Create the local admin login, use Plex login, or enable both.
2. Choose the request backend after auth. If you pick Sonarr Direct, choose `http` or `https`, enter the Sonarr host and port (default `8989`), then validate the API key so Weebarr can load the live root-folder and quality-profile dropdowns before you save. You can still use `Skip Setup` and finish it later in Settings.

## Native Desktop Installers

If you prefer a native install instead of Docker, Weebarr also supports desktop-style releases that behave like a local launcher around the same FastAPI app.

- `Windows`: `Weebarr-<version>-Windows-x64-Setup.exe`
- `macOS`: `Weebarr-<version>-macOS.dmg`
- `Linux`: `Weebarr-<version>-Linux-amd64.deb`, `Weebarr-<version>-Linux-x86_64.rpm`, and a portable `Weebarr-<version>-Linux-amd64.tar.gz`

When launched, the desktop build starts a local Weebarr server on `127.0.0.1`, opens your browser to the local UI, and leaves the background service running for later launches.

Downloads and setup notes live here:

- [GitHub Releases](https://github.com/DeepDaddyTTV/weebarr/releases)
- [Native Desktop Installers](https://deepdaddyttv.github.io/weebarr/Deployment-Native-Installers)

## Documentation

The full documentation site is published from the repo `docs/` folder to GitHub Pages:

- [Docker Hub](https://hub.docker.com/r/deepdaddyttv/weebarr)
- [GitHub Repository](https://github.com/DeepDaddyTTV/weebarr)
- [GitHub Releases](https://github.com/DeepDaddyTTV/weebarr/releases)
- [Documentation Home](https://deepdaddyttv.github.io/weebarr/)
- [Docker Desktop on Windows](https://deepdaddyttv.github.io/weebarr/Deployment-Docker-Desktop-Windows)
- [Docker Desktop on Linux](https://deepdaddyttv.github.io/weebarr/Deployment-Docker-Desktop-Linux)
- [Native Desktop Installers](https://deepdaddyttv.github.io/weebarr/Deployment-Native-Installers)
- [Other Deployment Options](https://deepdaddyttv.github.io/weebarr/Deployment-Other-Options)
- [Update Container](https://deepdaddyttv.github.io/weebarr/Update-Container)
- [Backends](https://deepdaddyttv.github.io/weebarr/Backends)
- [Features](https://deepdaddyttv.github.io/weebarr/Features)
- [Install as an App](https://deepdaddyttv.github.io/weebarr/Install-App)
- [Settings](https://deepdaddyttv.github.io/weebarr/Settings)
- [Theme Template](https://deepdaddyttv.github.io/weebarr/Theme-Template)
- [Troubleshooting](https://deepdaddyttv.github.io/weebarr/Troubleshooting)
- [API Reference](https://deepdaddyttv.github.io/weebarr/API-Reference)

## Public Deployment Notes

If you expose Weebarr outside your home network, put it behind a reverse proxy, tunnel, or similar edge layer.

Recommended basics:

- Use HTTPS.
- Set `WEEBARR_PUBLIC_URL` to the real public URL.
- Set `WEEBARR_TRUSTED_PROXIES` to your proxy's address so sign-in limits apply to each visitor.
- Keep `/config` mounted so settings survive updates.
- Do not expose the raw container port directly to the internet if you can avoid it.
- Use rate limiting and any extra auth protections provided by your proxy or tunnel.

Plex login also depends on `WEEBARR_PUBLIC_URL`, so set it before using Plex auth on a public hostname.

## Update Notices

Weebarr checks Docker Hub for the latest published container version and can surface a yellow sidebar warning card when your running container is behind. That card links directly to the GitHub Pages update guide:

- [Update Container](https://deepdaddyttv.github.io/weebarr/Update-Container)

## How Requests Work

Weebarr now supports two request backends:

- `Seerr`: Weebarr keeps the current one-click request button and forwards TV anime requests through Seerr.
- `Sonarr Direct`: Weebarr opens a Sonarr-specific request modal and adds or updates anime directly in Sonarr.

If you stay on Seerr, your normal Seerr request flow stays in charge, including your anime defaults, Sonarr server, quality profile, root folder, approval behavior, and user rules.

If you switch to Sonarr Direct, Weebarr uses the saved Sonarr defaults you choose in setup or Settings, then tracks Sonarr-native states such as `In Library`, `Partially Available`, `Available`, and `No Sonarr match`.

Matched titles offer `Open in Seerr` or `Open in Sonarr`. Sonarr links open the existing series when it is in your library, or its add-series page when it is only a catalog match.

For a title with no confident match, use `Find match`, edit the search title if needed, review the results, and choose `Use match`. Saving a match updates the title's backend status; use the separate request action when you want to request it. `Change match` replaces a match, and `Reset match` clears a saved manual choice so automatic matching can run again. `Choose season or episode` assigns a movie, special, or separately listed season to part of an existing show. Choices persist in `/config/weebarr.json` for each AniList ID, backend, and server.

## API

Weebarr includes a small API for health checks, seasonal reads, character data, and safe external request creation.

The quickest health check is:

```text
/api/health
```

See the [API Reference](https://deepdaddyttv.github.io/weebarr/API-Reference) for the full route list and auth notes.

## Local Development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
WEEBARR_PORT=18080 SEERR_BASE_URL=http://localhost:5055 SEERR_API_KEY=change-me python -m src.main
```

Run tests:

```bash
pytest tests/unit
```

## Support

Before opening an issue, check the [Troubleshooting](https://deepdaddyttv.github.io/weebarr/Troubleshooting) page. It covers Seerr or Sonarr connection problems, missing matches, automation not running, theme import failures, Plex login issues, and first-run setup behavior.

Bug reports and feature requests go in [GitHub Issues](https://github.com/DeepDaddyTTV/weebarr/issues).

If Weebarr has been useful, you can support the project here:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-B466FF?style=for-the-badge&logo=buymeacoffee&logoColor=white)](https://buymeacoffee.com/DeepDaddyTTV)

## License

GPL-3.0. See [LICENSE](LICENSE).
