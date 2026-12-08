# Phase 37.3A — Django Deployment Plan Generator

## Purpose

Phase 37.3A prepares PlazaPanel for safe Django deployment by adding a read-only deployment plan preview.

## Adds

- Website detail link: Django Deployment Plan
- Page: `/websites/<id>/django-plan/`
- Management command: `python manage.py phase37_3a_django_plan --domain example.com`
- Version update: `0.1.0-mvp-rc21.3`

## Safety

This phase is read-only. It does not execute deployment commands.

The plan previews:

- target container
- domain and system user
- app paths
- virtual environment
- Django module settings
- PostgreSQL metadata
- Gunicorn service/socket
- Nginx proxy file paths
- likely commands for Phase 37.3B
- missing metadata warnings
