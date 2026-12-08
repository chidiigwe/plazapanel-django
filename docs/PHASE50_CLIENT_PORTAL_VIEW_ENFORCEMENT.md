# Phase 50 — Client Portal View Enforcement Wiring

## Purpose

Phase 50 moves PlazaPanel from permission-readiness into practical view wiring.

This phase focuses on adding the missing dashboard routes that were identified in Phase 49:

- `clientportal:dashboard`
- `accounts:dashboard`

It also adds reusable enforcement tools that future phases can apply consistently across:

- websites
- databases
- SSL certificates
- backups
- task logs
- server files

## Safe rollout approach

This phase avoids aggressive automatic rewrites. The reason is simple: PlazaPanel is live, and the safest approach is to introduce enforcement layers gradually.

## Added modules

### `permissions/viewmixins.py`

Reusable decorators/helpers for view protection.

### `clientportal/views.py`

Adds or replaces safe dashboard views.

### `clientportal/urls.py`

Adds dashboard route while keeping index route.

### `accounts/urls.py`

Adds a dashboard route if accounts app exists.

### `accounts/views.py`

Adds a dashboard redirect/helper if accounts app exists.

## Recommended next stage

After Phase 50 passes, Phase 51 should apply object filtering directly to live index/detail/action views in a controlled way.
