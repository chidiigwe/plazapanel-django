# PlazaPanel Phase 53 — PHP Version Vhost Rebuild Wiring

This phase adds safe command-based vhost PHP switching.

Use:

```bash
python manage.py apply_php_version --domain example.com --dry-run
python manage.py apply_php_version --domain example.com
python manage.py apply_php_version --all --dry-run
python manage.py apply_php_version --all
```
