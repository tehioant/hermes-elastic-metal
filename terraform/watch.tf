# Public name, private destination only. Never substitute the public host IP.
resource "scaleway_domain_record" "watch" {
  dns_zone = data.scaleway_domain_zone.root.domain
  name     = "watch"
  type     = "A"
  data     = "100.84.28.18"
  ttl      = 300
}
