# Local Trivy inventory

From a trusted checkout on an x86-64 Ubuntu Docker host, with no scan in progress:

```sh
sudo bash scripts/install-trivy.sh
sudo systemctl start hermes-trivy-scan.service
systemctl show hermes-trivy-{db,scan}.service -p Result -p MemoryPeak -p CPUUsageNSec
sudo stat -c '%U %a %y' /var/lib/hermes-trivy
```

Only after verifying a fresh complete report, enable scheduling:

```sh
sudo systemctl enable --now hermes-trivy-scan.timer
systemctl list-timers hermes-trivy-scan.timer
```

One persistent daily timer at 04:15 UTC sequences the database refresh and scan.
Only the refresh unit needs registry access. The scanner uses local Docker via its
privileged Unix socket; treat the scanner, installer and checkout as root-trusted.
Do not add untrusted plugins. The scanner has no IP network and disables telemetry.
The Docker daemon itself is not sandboxed by these units.

Coverage: host dpkg status plus OS identity, and local immutable images of running
containers with restart policy other than `no`, once per image. No container writable
layers, mounted volumes, home directories or host language environments. Review
policy `no` manually when adding persistent workloads. A failed refresh, main DB
older than 48 hours, empty inventory or failed scan prevents a new complete report.
Check both unit results and report freshness; a previous report is not a clean run.
A successful scan can contain findings. No patching, external alerts or uploads.

Inspect `/var/lib/hermes-trivy/scan-*.json` only in a private root session. Compare
host package count with installed dpkg entries and image keys with the distinct
eligible image IDs. Reports omit raw runtime metadata and are pruned on scan start
after 30 days. Cache and reports are sensitive; do not commit, attach or export them.
Both units discard process output; use systemd status and timestamps for failures.

To pause, disable with `sudo systemctl disable --now hermes-trivy-scan.timer`.
Wait for active jobs to finish. To roll back, reinstall a trusted previous revision
or remove only the three installed `hermes-trivy-` unit files and the managed
`/opt/hermes-trivy` directory, then run `sudo systemctl daemon-reload`. Decide
separately whether to retire private state and cache. For upgrades check the vendor
release digest and checksum list, update the pinned archive, URL and SHA together,
then repeat the manual verification before re-enabling the timer.
