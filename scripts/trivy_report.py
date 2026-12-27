"""Private inventory reduction and separately sandboxed aggregate delivery."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime

REPORTS = Path('/var/lib/hermes-trivy')
STATE = Path('/var/lib/hermes-trivy-summary')
LEVELS = ('unknown', 'low', 'medium', 'high', 'critical')


def inventory(data):
  keyed = {}
  for scope, targets in [('host', [data['host']]), ('images', data['images'].values())]:
    for target in targets:
      for item in target['findings']:
        identity = [scope, item['VulnerabilityID'], item['PkgName']]
        key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        severity = item['Severity'].lower()
        previous, fixed, _ = keyed.get(key, ('unknown', False, scope))
        highest = max(previous, severity, key=LEVELS.index)
        keyed[key] = (highest, fixed or bool(item['FixedVersion']), scope)
  return keyed


def compare(items, previous, stamp):
  counts = {level: 0 for level in LEVELS}
  counts.update(new=0, new_high=0, new_critical=0, new_fixable_high=0,
                resolved=len((previous or {}).keys() - items.keys()),
                fixable=0, host=0, images=0, oldest=0)
  seen = {}
  for key, (level, fixed, scope) in items.items():
    prior, since = (previous or {}).get(key, ('absent', stamp))
    if level != prior:
      since = stamp
    seen[key] = [level, since]
    counts[level] += 1
    counts[scope] += 1
    counts['fixable'] += int(fixed)
    if level == 'critical':
      counts['oldest'] = min(counts['oldest'] or since, since)
    if previous is not None and (prior == 'absent' or LEVELS.index(level) > LEVELS.index(prior)):
      counts['new'] += 1
      if level in ('high', 'critical'):
        counts['new_' + level] += 1
      if level == 'high' and fixed:
        counts['new_fixable_high'] += 1
  counts['unfixed'] = len(items) - counts['fixable']
  return dict(counts, seen=seen)


def notice(stats, sent, failed, now):
  messages = []
  last_weekly = sent.get('weekly', now)
  if failed != sent.get('failed', False):
    messages.append('Scan failed or stale; check locally.' if failed else 'Scanning recovered.')
  stamp = sent.get('stamp', 0)
  if not failed:
    if stats['stamp'] > stamp:
      stamp = stats['stamp']
      if stats['new_critical'] or stats['new_high'] or stats['resolved']:
        messages.append(f"New or escalated: {stats['new_critical']} critical, "
                        f"{stats['new_high']} high ({stats['new_fixable_high']} fixable). "
                        f"No longer detected: {stats['resolved']}.")
    if now - last_weekly >= 7 * 86400:
      messages.append(f"Weekly: {stats['medium']} medium open.")
      last_weekly = now
  return ' '.join(messages), dict(stamp=stamp, weekly=last_weekly, failed=failed)


def load(path):
  return json.loads(path.read_text()) if path.exists() else {}


def save(path, data):
  temp = path.with_suffix('.tmp')
  temp.write_text(json.dumps(data))
  temp.replace(path)


def urgent_count(image):
  return len({(item['VulnerabilityID'], item['PkgName']) for item in image['findings']
              if item['Severity'].lower() in ('high', 'critical')})


def reduce_latest():
  latest = max(REPORTS.glob('scan-*.json'))
  checkpoint = REPORTS / 'comparison.json'
  prior = load(checkpoint)
  if prior.get('file') != latest.name:
    data = json.loads(latest.read_text())
    stamp = int(datetime.fromisoformat(data['started']).timestamp())
    if stamp <= prior.get('stats', {}).get('stamp', 0):
      raise ValueError('inventory time moved backwards')
    stats = compare(inventory(data), prior.get('seen'), stamp)
    seen = stats.pop('seen')
    stats.update(stamp=stamp, db=int(datetime.fromisoformat(data['db']).timestamp()),
                 image_count=len(data['images']))
    ranked = sorted(map(urgent_count, data['images'].values()), reverse=True)
    for rank, count in enumerate(ranked[:5], 1):
      stats[f'rank{rank}'] = count
    prior = dict(file=latest.name, stats=stats, seen=seen)
    save(checkpoint, prior)
  save(STATE / 'counts.json', prior['stats'])


def post(connection, path, body):
  try:
    connection.request('POST', path, json.dumps(body), {'Content-Type': 'application/json',
                                                       'User-Agent': 'TrivySummary/1.0'})
    if connection.getresponse().status not in (200, 204):
      raise RuntimeError('delivery failed')
  finally:
    connection.close()


def discord(message):
  source = Path(os.environ['CREDENTIALS_DIRECTORY']) / 'alerts'
  values = dict(line.split('=', 1) for line in source.read_text().splitlines() if '=' in line)
  url, = shlex.split(values['DISCORD_WEBHOOK_URL'])
  if not re.fullmatch(r'https://discord[.]com/api/webhooks/[0-9]+/[a-zA-Z0-9._-]+', url):
    raise ValueError('invalid route')
  post(http.client.HTTPSConnection('discord.com', timeout=10),
       url.removeprefix('https://discord.com') + '?wait=true',
       {'content': 'Trivy: ' + message, 'allowed_mentions': {'parse': []}})


def validate(stats):
  allowed = set(LEVELS) | {
    'stamp', 'db', 'image_count', 'host', 'images', 'fixable', 'unfixed', 'oldest',
    'new', 'new_high', 'new_critical', 'new_fixable_high', 'resolved',
    'rank1', 'rank2', 'rank3', 'rank4', 'rank5',
  }
  if stats.keys() - allowed or any(type(v) is not int or v < 0 for v in stats.values()):
    raise ValueError('expected counters')


def publish():
  now = int(time.time())
  stats = load(STATE / 'counts.json')
  validate(stats)
  failed = subprocess.run(['systemctl', 'is-failed', '--quiet', 'hermes-trivy-db.service',
                           'hermes-trivy-scan.service', 'hermes-trivy-reduce.service']).returncode == 0
  failed = failed or not stats or now - stats['stamp'] > 27 * 3600 or now - stats['db'] > 72 * 3600
  sent = STATE / 'sent.json'
  message, updated = notice(stats, load(sent), failed, now)
  try:
    if message:
      discord(message)
    save(sent, updated)
  finally:
    stats['failed'] = int(failed)
    post(http.client.HTTPConnection('127.0.0.1', 3100, timeout=10), '/loki/api/v1/push',
         {'streams': [{'stream': {'job': 'trivy-summary'},
                       'values': [[str(time.time_ns()), json.dumps(stats)]]}]})


if __name__ == '__main__':
  {'reduce': reduce_latest, 'publish': publish}[sys.argv[1]]()
