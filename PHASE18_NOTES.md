# Phase 18 — MVP Release Candidate

Phase 18 packages PlazaPanel as the first MVP release candidate.

## Added in this phase

- Version metadata in `core/version.py`
- Global template context processor for release/version/provisioning status
- Dashboard release-status panel
- Sidebar version badge
- `plazapanel_version` management command
- Updated `plazapanel_check` output with version/stage/phase
- Release checklist documentation
- Testing checklist documentation
- Deployment readiness notes
- Updated README for the current workflow

## Safety position

The MVP is ready for controlled testing, but real server provisioning should remain disabled on the main Ubuntu desktop.

Enable provisioning only in LXD or a disposable VPS.
