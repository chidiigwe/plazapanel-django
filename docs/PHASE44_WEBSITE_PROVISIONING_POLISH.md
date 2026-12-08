# Phase 44 — Website Provisioning Polish

Phase 44 prepares PlazaPanel's website-management layer for reliable use. It is an audit and polish phase, not an automatic destructive provisioning test.

## Goals

- Confirm the website app is installed and routable.
- Confirm website records use safe document-root paths under `PLAZAPANEL_WEB_ROOT`.
- Confirm Nginx is installed and its configuration validates.
- Confirm website templates, views, URL routes, and deployment helper files are present.
- Prepare manual test checklists for static HTML, PHP, and future Python/Django app workflows.

## Safety rule

This phase does not create, suspend, delete, or rebuild any live website automatically. Those actions should be tested manually on a disposable test domain first.

## Recommended manual test order

1. Create a test static site such as `phase44-test.example.com`.
2. Confirm document root creation.
3. Confirm Nginx vhost creation.
4. Confirm `nginx -t` passes.
5. Confirm site page loads.
6. Disable/suspend the site.
7. Re-enable the site.
8. Create a backup before deletion.
9. Delete the site only after confirming delete behaviour.
10. Review task logs for each action.

## Do not test on important domains first

Use a disposable subdomain before using Phase 44 workflows on production domains.
