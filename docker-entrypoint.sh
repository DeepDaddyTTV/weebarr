#!/bin/sh
# Prepare /config, then run Weebarr as PUID:PGID instead of root.
set -eu

if [ "$(id -u)" != "0" ] || [ "${PUID:-1000}" = "0" ]; then
  exec "$@"
fi

config_file="${WEEBARR_CONFIG_PATH:-/config/weebarr.json}"
config_dir="$(dirname "$config_file")"
uid="${PUID:-1000}"
gid="${PGID:-1000}"

run_as_user() {
  setpriv --reuid="$uid" --regid="$gid" --clear-groups "$@"
}

chown "$uid:$gid" "$config_dir" 2>/dev/null || true
for file in "$config_file" "$config_file.bak"; do
  if [ -f "$file" ]; then
    chown "$uid:$gid" "$file" 2>/dev/null || true
  fi
done

if run_as_user test -w "$config_dir" 2>/dev/null &&
  { [ ! -f "$config_file" ] ||
    run_as_user test -r "$config_file"; }; then
  exec setpriv --reuid="$uid" --regid="$gid" --clear-groups "$@"
fi

echo "Weebarr: user $uid:$gid cannot use $config_dir, so it is running as root." >&2
echo "Weebarr: set PUID and PGID to the owner of that folder." >&2
exec "$@"
