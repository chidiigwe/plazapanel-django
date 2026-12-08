# PlazaPanel Phase 55 — PHP Version Form Apply Workflow

Phase 55 improves the admin-facing workflow for selecting and applying PHP versions.

Goal:

Website create/edit form:
- Save Only
- Save & Apply PHP Version

Website detail/edit page:
- show selected PHP version
- show detected PHP-FPM socket
- show apply/rebuild button where possible

This phase keeps backend safety:
- staff/admin only for apply action
- nginx -t before reload
- skips non-PHP/non-vhost sites where appropriate
