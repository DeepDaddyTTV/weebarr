# Other deployment options

How to run Weebarr with Docker Engine, Portainer, a reverse proxy, a tunnel, or plain Python.

If you want to skip Docker entirely and install Weebarr like a local desktop app, use [Native Desktop Installers](Deployment-Native-Installers.md). That path covers the Windows `.exe`, macOS `.dmg`, and Linux package releases that start Weebarr locally and open the browser for you.

## 1. Native Docker Compose on Linux

If you do not use Docker Desktop, Weebarr works the same way with standard Docker Engine plus Compose.

Minimal pattern:

```yaml
services:
  weebarr:
    image: ghcr.io/deepdaddyttv/weebarr:latest
    environment:
      WEEBARR_PUBLIC_URL: https://weebarr.example.com
      SEERR_BASE_URL: http://seerr:5055
      SEERR_API_KEY: change-me
    ports:
      - "18080:8888"
    volumes:
      - /opt/weebarr/config:/config
    restart: unless-stopped
```

### Container user

Weebarr runs as user and group `1000`, and makes that user the owner of `/config` when it starts. To use another user, add its IDs to `environment`:

```yaml
      PUID: 1001
      PGID: 1001
```

## 2. Portainer Stack

Weebarr can be deployed as a normal Portainer stack service.

Recommended approach:

- keep the image generic
- mount `/config`
- store secrets in stack env vars or Portainer secrets
- set `WEEBARR_PUBLIC_URL` when exposing through a public hostname

## 3. Reverse Proxy Deployment

Common reverse proxy choices:

- Nginx Proxy Manager
- Caddy
- Traefik

Recommended edge behavior:

- HTTPS only
- HSTS if you want strict TLS
- rate limiting
- optional extra auth in front of Weebarr

Set `WEEBARR_TRUSTED_PROXIES` to the address of your proxy, as an IP or a range such as `172.18.0.0/16`. Without it, everyone behind the proxy shares one sign-in limit. List only proxies you control.

## 4. Cloudflare Tunnel

Weebarr works behind Cloudflare Tunnel.

If you do this:

- set `WEEBARR_PUBLIC_URL` to the real public URL
- keep the app behind Cloudflare TLS
- keep Cloudflare rate limiting and abuse protections on

## 5. Bare Python Runtime

This is mainly for development, not the primary production target.

Example:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
WEEBARR_PUBLIC_URL=http://localhost:18080 \
SEERR_BASE_URL=http://localhost:5055 \
SEERR_API_KEY=change-me \
python -m src.main
```

## 6. Custom Images or Forked Builds

If you build your own image:

- keep runtime configuration environment-driven
- do not bake private URLs or keys into the image
- still mount `/config` for persistence

## Upgrade Strategy

Regardless of platform:

1. back up the config volume
2. pull the new image
3. recreate the container
4. verify `/api/health`
5. confirm the UI loads and the active request backend still connects

For a dedicated update walkthrough, use [Update Container](Update-Container.md). The sidebar warning card opens that page automatically when a newer Docker Hub image is available.

Next: [Backends](Backends.md)
