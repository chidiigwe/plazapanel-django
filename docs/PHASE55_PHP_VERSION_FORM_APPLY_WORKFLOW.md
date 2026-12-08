# Phase 55 — PHP Version Form Apply Workflow

## Purpose

Phase 55 connects the PHP version selection field in the managed website form to a clear admin workflow.

## Intended admin behaviour

When creating or editing a website, PlazaPanel should let the admin:

```text
PHP version: 8.1 / 8.2 / 8.3 / 8.4
[Save Only]
[Save & Apply PHP Version]
```

## Why not always apply automatically?

Saving a website record and rebuilding Nginx are different actions. An admin may only be updating notes, flags, or service level. Rebuilding Nginx should be intentional.

## What this phase adds

- `websites/php_form_workflow.py`
- `phase55_php_form_workflow_audit`
- scripts for readiness and form inspection
- conservative patcher for `websites/forms.py`, `websites/views.py`, `websites/urls.py`
- backend helpers for:
  - installed PHP version choices
  - selected socket status
  - save-and-apply workflow detection

## Command fallback

The command remains available:

```bash
python manage.py apply_php_version --domain example.com
python manage.py apply_php_version --all --skip-missing
```
