# Phase 54 — PHP Version UI Button and Safer Bulk Apply

## Purpose

Phase 54 prepares panel-based PHP version application.

## Safer command

```bash
python manage.py apply_php_version --all --dry-run --skip-missing
python manage.py apply_php_version --all --skip-missing
```

## UI action

The phase adds `websites.php_actions.apply_php_version_for_website()` and attempts to add a protected website view route:

```text
websites:apply_php_version
```

If the template button is not automatically placed, the backend route and helper can still be called from a later UI polish phase.
