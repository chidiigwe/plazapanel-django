#!/usr/bin/env bash
set -euo pipefail

DOMAIN="${1:-}"
if [ -z "$DOMAIN" ]; then
  echo "Usage: phase35_certbot_helper.sh <domain>"
  exit 1
fi

echo "=== Certbot helper for $DOMAIN ==="

if ! command -v certbot >/dev/null 2>&1; then
  echo "Certbot not installed. Installing certbot and python3-certbot-nginx..."
  apt update
  apt install -y certbot python3-certbot-nginx
fi

echo "Checking Nginx syntax..."
nginx -t

echo "Attempting to issue/install certificate for $DOMAIN"
echo "IMPORTANT: DNS must point correctly, and port 80/443 must reach this Nginx instance."

certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email --redirect || {
  echo "Certbot failed. This is usually DNS/routing/port/firewall related."
  echo "Leaving Django strict HTTPS settings unchanged."
  exit 1
}

echo "Certbot completed."
nginx -t
systemctl reload nginx || true
