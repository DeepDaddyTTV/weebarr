# Docker Desktop on Linux

How to run Weebarr with Docker Desktop on a Linux machine.

## Prerequisites

- Docker Desktop for Linux
- A running Seerr or Sonarr instance
- An API key for the backend you plan to use
- A persistent folder for Weebarr config

## Recommended Folder Layout

Example:

```text
~/docker/weebarr/
├── compose.yml
└── config/
```

## Example Compose File

```yaml
services:
  weebarr:
    image: ghcr.io/deepdaddyttv/weebarr:latest
    container_name: weebarr
    environment:
      TZ: UTC
      WEEBARR_PUBLIC_URL: http://localhost:18080
      SEERR_BASE_URL: http://seerr:5055
      SEERR_API_KEY: change-me
      SEERR_REQUEST_SEASONS: all
    ports:
      - "18080:8888"
    volumes:
      - ./config:/config
    restart: unless-stopped
```

If you plan to use Sonarr Direct, leave out the three `SEERR_` lines and enter your Sonarr details during setup.

## First Startup

```bash
cd ~/docker/weebarr
docker compose up -d
```

Open:

```text
http://localhost:18080
```

Then complete first-run setup: configure access, then choose `Seerr` or `Sonarr Direct`. `Skip Setup` lets you finish the backend later in **Settings**.

## Linux Notes

- Keep the config bind mounted.
- If your backend is containerized on the same Docker network, use its service name rather than a host IP.
- Make sure the mounted config path is writable by Docker.

## Updating

```bash
docker compose pull
docker compose up -d
```

## Backup

Back up:

```text
~/docker/weebarr/config
```

## Public Exposure

When using HTTPS, a reverse proxy, or a tunnel:

- set `WEEBARR_PUBLIC_URL`
- terminate TLS at the proxy
- keep edge rate limits and auth protections enabled

Next: [Backends](Backends.md)
