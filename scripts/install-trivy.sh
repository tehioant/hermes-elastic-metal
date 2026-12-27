#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 && $(uname -m) == x86_64 ]]
base=/opt/hermes-trivy
if [[ -e $base && ! -f $base/.managed ]]; then
    exit 1
fi
units=(systemd/hermes-trivy-{db.service,scan.service,scan.timer})
for unit in "${units[@]}"; do
  if [[ -e /etc/systemd/system/${unit##*/} && ! -f $base/.managed ]]; then exit 1; fi
  if systemctl is-active --quiet "${unit##*/}" && [[ $unit == *.service ]]; then exit 1; fi
done
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
archive=trivy_0.77.0_Linux-64bit.tar.gz
curl -qfsSL --proto '=https' --max-time 300 -o "$stage/$archive" \
    "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/$archive"
(cd "$stage" && printf '%s  %s\n' c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6 "$archive" | sha256sum -c -)
tar -xzf "$stage/$archive" -C "$stage" trivy LICENSE
install -d -m 0755 "$base"
touch "$base/.managed"
install -m 0755 "$stage/trivy" "$base/"
install -m 0644 "$stage/LICENSE" scripts/trivy_scan.py "$base/"
install -m 0644 "${units[@]}" /etc/systemd/system/
systemctl daemon-reload
systemd-analyze verify hermes-trivy-{db.service,scan.service,scan.timer}