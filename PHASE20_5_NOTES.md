# PlazaPanel Phase 20.5 — Managed Hosting UX Transition

This transition phase aligns PlazaPanel with Website Plaza's managed-hosting business model.

## Added

- Client-friendly managed website categories:
  - Business Website
  - Landing Page
  - WordPress Website
  - Online Store
  - Custom Web Application
  - Managed Migration
- Admin-facing technical configuration:
  - Runtime: Static, PHP, Python, Node.js, Managed by Website Plaza
  - Framework/app template: WordPress, Joomla, Drupal, Laravel, CodeIgniter, Django, Flask, FastAPI, Express, Custom, etc.
- Managed service level field.
- Managed-by-team flag.
- Client permission flags for file manager and ZIP deployment.
- Website list filters for client category and runtime.
- Website detail page now separates client-facing service from admin technical setup.
- File Manager and Deploy ZIP are now admin-first. Non-staff clients need explicit per-site permission.

## Important

This phase does not yet implement Python/Node runtime provisioning. It records the admin technical plan so later phases can add framework-specific runners and installers safely.

Existing Static/PHP provisioning continues to work.
