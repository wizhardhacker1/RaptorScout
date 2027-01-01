#!/bin/sh
set -eu
# Existing installs wrote /data as uid 999. Take ownership before dropping privileges.
if [ "$(id -u)" = "0" ]; then
  chown -R redis:redis /data
  cmd="/usr/bin/redis-server"
  for arg in "$@"; do
    escaped=$(printf "%s" "$arg" | sed "s/'/'\\\\''/g")
    cmd="$cmd '$escaped'"
  done
  exec su -s /bin/sh redis -c "$cmd"
fi
exec /usr/bin/redis-server "$@"
