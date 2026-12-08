#!/usr/bin/env bash
set -euo pipefail
OUT="${1:-/root/plazapanel-phase44-vhost-snapshot-$(date +%Y%m%d-%H%M%S).txt}"
{
  echo "PlazaPanel Phase 44 vhost snapshot"
  echo "Generated: $(date -Is)"
  echo
  echo "== nginx -t =="
  nginx -t || true
  echo
  echo "== sites-available =="
  ls -la /etc/nginx/sites-available 2>/dev/null || true
  echo
  echo "== sites-enabled =="
  ls -la /etc/nginx/sites-enabled 2>/dev/null || true
  echo
  echo "== PlazaPanel Nginx references =="
  grep -R "plazapanel\|server_name\|root\|proxy_pass\|fastcgi_pass" -n /etc/nginx/sites-available /etc/nginx/sites-enabled 2>/dev/null || true
} | tee "$OUT"
echo "Snapshot saved to: $OUT"
