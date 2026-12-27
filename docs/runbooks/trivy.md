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
A successful scan can contain findings. No patching or report uploads. Aggregate alerts are a separate opt-in.

Inspect `/var/lib/hermes-trivy/scan-*.json` only in a private root session. Compare
host package count with installed dpkg entries and image keys with the distinct
eligible image IDs. Reports omit raw runtime metadata and are pruned on scan start
after 30 days. Cache and reports are sensitive; do not commit, attach or export them.
Both units discard process output; use systemd status and timestamps for failures.

Pause optional reporting first (below). To pause inventory, disable with `sudo systemctl disable --now hermes-trivy-scan.timer`.
Wait for active jobs to finish. To roll back, reinstall a trusted previous revision
or remove only the scanner and DB units plus the scan timer and the managed
`/opt/hermes-trivy` directory, then run `sudo systemctl daemon-reload`. Decide
separately whether to retire private state and cache. For upgrades check the vendor
release digest and checksum list, update the pinned archive, URL and SHA together,
then repeat the manual verification before re-enabling the timer.
## Optional private dashboard and notifications

Requires the existing private Grafana Security file provider, local Loki datasource,
and a dedicated host alert route in `/etc/hermes-host/alerts.env` (root:600).
Never put the route into Git or pass it on the command line. From a trusted checkout:

```sh
sudo bash scripts/install-trivy-report.sh
sudo systemctl start hermes-trivy-report.service
systemctl show hermes-trivy-{reduce,report}.service -p Result
sudo systemctl enable --now hermes-trivy-report.timer
systemctl list-timers hermes-trivy-report.timer
```

Open **Security → Vulnerability Management · Trivy** in private Grafana. Verify
fresh scan and DB dates against the latest private report. No public listener.
Every 15 minutes a network-isolated reducer processes the latest inventory, keeping
only the current hashed comparison index next to the reports. The publisher cannot
read that directory. It emits allowlisted integer counts and timestamps to local
Loki (`job=trivy-summary`). Like other local streams these aggregates are readable
by local clients. Grafana shows no recent data after 35 minutes without a sample.

Counts are unique by scope (host or pooled images), vulnerability ID and package.
Highest severity wins; fixable means a fix exists for at least one occurrence.
Image ranks show the five largest high + critical counts without image identities.
First seen means continuously critical since observation began. A disappearance
can reflect a removed workload or changed advisory, not necessarily a patch.

The first report is a silent baseline. Discord receives only numeric changes for
new or escalated critical/high findings and disappearances after a new scan, a
weekly medium count, and failure/recovery transitions. Failed units, scans older
than 27 hours or DB timestamps older than 72 hours flag health. Check the reporting
timer independently: it cannot alert on its own outage. Successful delivery updates
root-only state under `/var/lib/hermes-trivy-summary`. A failed send is retried on
the next tick; a later scan can supersede an undelivered delta. No Wazuh rules or
host remediation are changed.

Pause with `sudo systemctl disable --now hermes-trivy-report.timer`. Wait for both
oneshots to finish before upgrading or removing the report timer, report and reduce
services, `trivy_report.py`, the managed `trivy.json` dashboard and marker. Reload
systemd. Remove the provisioned dashboard in Grafana if retained. Preserve private
state unless explicitly retiring comparison history and delivery checkpoints.
