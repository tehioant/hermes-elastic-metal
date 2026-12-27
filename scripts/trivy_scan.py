"""Local-only vulnerability inventory. Never persist raw Trivy metadata."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, UTC, timedelta
from pathlib import Path

CACHE = Path('/var/cache/hermes-trivy')
STATE = Path('/var/lib/hermes-trivy')
FIELDS = ('VulnerabilityID', 'PkgName', 'InstalledVersion', 'Severity')


def project(report):
    packages = 0
    findings = []
    for result in report['Results']:
        packages += len(result.get('Packages', []))
        for item in result.get('Vulnerabilities', []):
            record = {key: item[key] for key in FIELDS}
            record['FixedVersion'] = item.get('FixedVersion', '')
            findings.append(record)
    if not packages:
        raise ValueError('missing inventory')
    return {'packages': packages, 'findings': findings}


def image_ids(rows):
    images = set()
    for row in rows:
        image, policy = row.split()
        if not re.fullmatch('sha256:[0-9a-f]{64}', image):
            raise ValueError('invalid image')
        if policy != 'no':
            images.add(image)
    if not images:
        raise ValueError('no persistent images')
    return sorted(images)


def scan(mode, *args):
    output = subprocess.check_output([
        '/opt/hermes-trivy/trivy', mode, '--cache-dir', str(CACHE),
        '--disable-telemetry', '--skip-version-check', '--offline-scan',
        '--skip-db-update', '--skip-java-db-update', '--scanners', 'vuln',
        '--no-progress', '--parallel', '2', '--timeout', '15m',
        '--format', 'json', '--list-all-pkgs', *args])
    return project(json.loads(output))


def main():
    now = datetime.now(UTC)
    for old in STATE.glob('scan-*.json'):
        if old.stat().st_mtime < time.time() - 30 * 86400:
            old.unlink()
    meta = json.loads((CACHE / 'db/metadata.json').read_text())
    if not timedelta(0) <= now - datetime.fromisoformat(meta['UpdatedAt']) <= timedelta(hours=48):
        raise ValueError('database not current')

    # Expose only package inventory, never traverse application or home directories.
    with tempfile.TemporaryDirectory() as tmp:
        for name in ('etc/os-release', 'var/lib/dpkg/status'):
            dest = Path(tmp) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile('/' + name, dest)
        host = scan('rootfs', '--pkg-types', 'os', tmp)

    containers = subprocess.check_output(['docker', 'ps', '-q', '--no-trunc'], text=True).split()
    rows = subprocess.check_output([
        'docker', 'container', 'inspect', '--format',
        '{{.Image}} {{.HostConfig.RestartPolicy.Name}}', *containers], text=True)
    images = {image: scan('image', '--image-src', 'docker', image)
              for image in image_ids(rows.splitlines())}
    report = {'started': now.isoformat(), 'db': meta['UpdatedAt'], 'host': host, 'images': images}
    pending = STATE / '.pending'
    pending.write_text(json.dumps(report))
    pending.replace(STATE / now.strftime('scan-%Y%m%dT%H%M%SZ.json'))


if __name__ == '__main__':
    os.umask(0o077)
    main()
