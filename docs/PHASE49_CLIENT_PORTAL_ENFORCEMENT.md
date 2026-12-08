# Phase 49 — Client Portal Enforcement

## Purpose

Phase 49 prepares PlazaPanel for safer multi-user and client-facing operation.

The goal is to ensure that:

1. superusers can see and manage everything;
2. staff users can manage operational resources according to delegated permissions;
3. clients can only see and act on resources they own;
4. destructive actions are protected;
5. task logs are filtered safely;
6. the client portal has a clear dashboard route.

## What this phase adds

- `permissions/enforcement.py`
- `clientportal/access.py`
- `dashboard/management/commands/phase49_client_portal_enforcement_audit.py`
- `scripts/phase49_enforcement_readiness.sh`
- `scripts/phase49_permission_groups_snapshot.sh`
- `permissions/CLIENT_PORTAL_ENFORCEMENT_MATRIX.md`
- `permissions/VIEW_ENFORCEMENT_SNIPPETS.md`

## What this phase does not do automatically

This phase does **not** automatically rewrite live views or lock down querysets. That is deliberate.

Live object-level enforcement should be applied after checking the audit output and confirming the intended roles.

## Recommended role model

| Role | Django status | Intended access |
|---|---|---|
| Superuser | `is_superuser=True` | Full access |
| PlazaPanel Admin | Group | Full panel access, non-root administrative role |
| PlazaPanel Staff | Group or `is_staff=True` | Operational access |
| PlazaPanel Client | Group | Client-owned resources only |

## Object ownership rule

For client-owned resources, use the `created_by` field when available.

Resources checked by Phase 49:

- `websites.Website`
- `databases.DatabaseAccount`
- `sslmanager.SSLCertificate`
- `backups.BackupJob`

## Suggested enforcement policy

For listing views:

```python
from permissions.enforcement import filter_queryset_for_user

queryset = filter_queryset_for_user(request.user, Model.objects.all())
```

For detail/change/delete views:

```python
from permissions.enforcement import user_can_access_object

if not user_can_access_object(request.user, obj):
    raise PermissionDenied
```

For destructive actions:

```python
from permissions.enforcement import user_can_perform_destructive_action

if not user_can_perform_destructive_action(request.user, obj):
    raise PermissionDenied
```

## Future Phase 50 candidate

After this phase, the next phase should either:

1. actually wire these helpers into all relevant views; or
2. create a full release-candidate audit and installation rehearsal.
