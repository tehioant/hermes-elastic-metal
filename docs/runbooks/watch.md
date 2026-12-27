# VPN-only monitoring

The watch A record identifies the Tailscale address, not the public server.
Only the existing tailnet ACL applies. Never configure Funnel. Keep independent
SSH access throughout. Do not remove the legacy 18081 backend or change 8443.

1. Keep the matching EC key at `/etc/caddy/watch/privkey.pem` (root:caddy 0640,
   parent root:caddy 0750). Only its public CSR belongs in Git. For rotation,
   stage a fresh key and matching CSR together before requesting issuance.
2. Install config/watch units under `/etc/systemd/system`, watch.caddy under
   `/etc/caddy/watch`, and scripts/watch-renew.sh as `/usr/local/sbin/watch-renew`
   (root-owned 0755). Reload systemd. The renewal service uses ops' existing gh
   login to dispatch the main-only workflow. No Scaleway key goes on the host.
   Run watch-renew.service then enable watch-renew.timer. Verify the journal,
   chain and expiry. For a failed issuance fix the cause before manually
   dispatching again; the timer reuses the latest run for two days.
3. Add `https://watch.antelab.eu/oauth2/callback` to the existing Netdata Google
   web client without replacing other URIs. Enable and start watch-login and
   watch-proxy. Check both HTTPS hosts before switching using curl --connect-to
   HOST:443:127.0.0.1:18443. Confirm Grafana login, anonymous API denial,
   Netdata authentication, legacy Hermes and Sonar. Test both logins on VPN.
4. Replace only Serve HTTPS 443 with `tailscale serve --bg --tcp=443 tcp://127.0.0.1:18443`
   after `tailscale serve --https=443 off`. Verify Serve status and both names.
   Roll back with `tailscale serve --tcp=443 off` then
   `tailscale serve --bg --https=443 http://127.0.0.1:18081`.
   Keep the dedicated listener loopback-only. Existing public sites are independent.
