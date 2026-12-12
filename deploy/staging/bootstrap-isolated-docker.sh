#!/bin/sh
# Operator-only installation into a new S1-owned directory. No service/firewall edits.
set -eu
base=/opt/lensflow-staging-s1-20261024
test "$(cat "$base/OWNER")" = SYNTHETIC_S1_EXCLUSIVE_20261024
test ! -e "$base/docker.pid"
test "$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)" -ge 400000
mkdir -p "$base/run" "$base/data" "$base/config"
printf '{}\n' > "$base/daemon.json"
export PATH="$base/docker:$PATH"
# Existing operator-managed local proxy; HTTPS verification remains enabled.
export HTTPS_PROXY=http://127.0.0.1:7890 HTTP_PROXY=http://127.0.0.1:7890
export NO_PROXY=127.0.0.1,localhost
nohup "$base/docker/dockerd" --config-file "$base/daemon.json" \
  --host "unix://$base/docker.sock" --data-root "$base/data" --exec-root "$base/run" \
  --pidfile "$base/docker.pid" --bridge none --iptables=false --ip6tables=false \
  --ip-forward=false --ip-masq=false --storage-driver overlay2 --log-level error \
  --max-concurrent-downloads 1 --max-concurrent-uploads 1 \
  > "$base/daemon.log" 2>&1 < /dev/null &
printf 'ISOLATED_DAEMON_START_REQUESTED\n'
