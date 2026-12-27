#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
base=/opt/hermes-trivy
board=/etc/hermes-security-dashboard/dashboards/trivy.json
units=(systemd/hermes-trivy-{reduce.service,report.service,report.timer})
[[ $EUID == 0 && -f $base/.managed && -d ${board%/*} ]]
[[ $(stat -c '%U:%a' /etc/hermes-host/alerts.env) == root:600 ]]
if [[ ! -f $base/.report-managed ]]; then
  for path in "$board" "$base/trivy_report.py" /var/lib/hermes-trivy-summary; do
    [[ ! -e $path && ! -L $path ]]
  done
  for unit in "${units[@]}"; do
    [[ ! -e /etc/systemd/system/${unit##*/} && ! -L /etc/systemd/system/${unit##*/} ]]
  done
fi
touch "$base/.report-managed"
install -m 0644 scripts/trivy_report.py "$base/"
install -m 0644 "${units[@]}" /etc/systemd/system/
install -o root -g grafana -m 0640 config/trivy/dashboard.json "$board"
systemctl daemon-reload
systemd-analyze verify hermes-trivy-{reduce.service,report.service,report.timer}
