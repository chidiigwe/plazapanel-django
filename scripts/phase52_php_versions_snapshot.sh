#!/usr/bin/env bash
set -euo pipefail
php -v || true
ls -la /run/php/ || true
systemctl list-units --type=service | grep php || true
grep -R "fastcgi_pass unix:/run/php/php.*-fpm.sock" -n /etc/nginx/sites-available /etc/nginx/sites-enabled 2>/dev/null || true
