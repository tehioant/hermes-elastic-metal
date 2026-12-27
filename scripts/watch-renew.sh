#!/bin/bash
set -euo pipefail
umask 077
cd /etc/caddy/watch
repo=tehioant/hermes-elastic-metal
tail=emeta-01.tail75b2d8.ts.net
host=watch.antelab.eu
api() { runuser -u ops -- /usr/bin/gh api "$@"; }
refresh() {
    if systemctl is-active --quiet watch-proxy; then
        /usr/bin/caddy validate --config watch.caddy --adapter caddyfile
        systemctl restart watch-proxy
    fi
}
if ! openssl x509 -in tail.crt -noout -checkend 1209600 2>/dev/null; then
    tailscale cert --min-validity=336h --cert-file tail.new --key-file tail.key.new "$tail"
    openssl verify -verify_hostname "$tail" -untrusted tail.new tail.new
    install -g caddy -m640 tail.new tail.crt
    install -g caddy -m640 tail.key.new tail.key
    rm tail.new tail.key.new
    refresh
fi
if openssl x509 -in fullchain.pem -noout -checkend 2592000 2>/dev/null; then exit 0; fi
runs="repos/$repo/actions/workflows/watch-cert.yml"
latest() { api "$runs/runs?branch=main&event=workflow_dispatch&per_page=1" --jq '.workflow_runs[0].id // 0'; }
id=$(latest)
# Reuse a recent issuance if delivery was interrupted. Never retry a failed order in a loop.
if [[ $id == 0 ]] || [[ $(api "repos/$repo/actions/runs/$id" --jq '.created_at | fromdateiso8601') -lt $(date -d '2 days ago' +%s) ]]; then
    old=$id
    api -X POST "$runs/dispatches" -f ref=main >/dev/null
    for _ in {1..10}; do
        sleep 4
        id=$(latest)
        if [[ $id != "$old" && $id != 0 ]]; then break; fi
    done
    [[ $id != "$old" && $id != 0 ]]
fi
runuser -u ops -- /usr/bin/gh run watch "$id" -R "$repo" --interval 15 --exit-status
artifact=$(api "repos/$repo/actions/runs/$id/artifacts" --jq '.artifacts[] | select(.name=="watch-chain" and .expired==false) | .id')
[[ $artifact =~ ^[0-9]+$ ]]
api "repos/$repo/actions/artifacts/$artifact/zip" | python3 -c '
import io, sys, zipfile
z = zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read(131072)))
if z.namelist() != ["fullchain.pem"] or z.getinfo("fullchain.pem").file_size > 65536:
    raise SystemExit("unexpected chain archive")
sys.stdout.buffer.write(z.read("fullchain.pem"))' > chain.new
openssl verify -purpose sslserver -verify_hostname "$host" -untrusted chain.new chain.new
openssl x509 -in chain.new -noout -checkend 2592000
cmp <(openssl x509 -in chain.new -pubkey -noout) <(openssl pkey -in privkey.pem -pubout)
chgrp caddy chain.new
chmod 640 chain.new
mv chain.new fullchain.pem
refresh
