#!/usr/bin/env bash
set -euo pipefail
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
python manage.py plazapanel_version
python manage.py phase39_launch_audit --strict
python manage.py phase40_product_structure_audit --strict
python manage.py phase41_installer_audit --strict
python manage.py check
