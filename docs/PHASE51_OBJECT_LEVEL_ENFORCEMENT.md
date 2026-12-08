# Phase 51 — Object-Level Enforcement in Resource Views

## Purpose

Phase 51 begins applying the permission foundation from Phases 49 and 50 to live resource views.

Resources covered:

- websites
- databases
- SSL certificates
- backups
- task logs
- server files

## Enforcement helpers

Phase 51 adds `permissions/resource_access.py`, which provides:

- `resource_queryset_for_user(user, queryset)`
- `get_resource_or_403(user, queryset, **lookup)`
- `ensure_object_access(user, obj)`
- `ensure_destructive_access(user, obj=None)`
- `ensure_backup_restore_access(user, backup=None)`
- `ensure_server_file_access(user)`

## Safety model

Superusers and staff/admin users retain broad access. Clients should see only records connected to their user through `created_by`, `owner`, or `user`.

Destructive actions should be restricted by default to superusers and PlazaPanel Admin group members.

## Important

This phase is designed to be patch-safe. It adds helper imports and local wrapper functions into resource view files so the next phase can wire individual querysets and detail actions more deeply if needed.
