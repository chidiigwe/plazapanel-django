#!/usr/bin/env bash
set -euo pipefail

echo "===== PlazaPanel Phase 46 SSL Snapshot ====="
date
echo
echo "----- certbot -----"
command -v certbot || true
certbot --version 2>/dev/null || true
echo
echo "----- openssl -----"
command -v openssl || true
openssl version 2>/dev/null || true
echo
echo "----- nginx status -----"
nginx -t
systemctl status nginx --no-pager || true
echo
echo "----- SSL manager files -----"
find /opt/plazapanel/plazapanel_phase1/sslmanager -maxdepth 2 -type f | sort
echo
echo "----- SSL templates -----"
find /opt/plazapanel/plazapanel_phase1/templates/sslmanager -maxdepth 2 -type f 2>/dev/null | sort || true
