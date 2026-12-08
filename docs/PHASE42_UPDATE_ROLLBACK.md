# Phase 42 — Update Script + Rollback Workflow

Phase 42 introduces update tooling for PlazaPanel.

## Purpose

The goal is to allow future PlazaPanel releases to be applied safely without manually copying files one by one.

## What is included

- `updater/update_plazapanel.sh`
- `updater/update.env.example`
- `updater/README.md`
- `scripts/phase42_update_readiness.sh`
- `scripts/phase42_make_release_archive.sh`
- `phase42_update_audit` Django command

## Safety model

The updater:

1. backs up the current app files;
2. stages the release archive;
3. overlays files while preserving `.env`, virtual environment, media, database, and staticfiles;
4. installs requirements;
5. runs migrations;
6. collects static files;
7. restarts PlazaPanel;
8. runs health checks;
9. attempts rollback if a critical step fails.

## Important warning

The updater is not a substitute for external server backups. Before updating production systems, ensure VPS-level backups or snapshots exist.
