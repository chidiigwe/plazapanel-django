# Phase 52 — PHP Version Manager

This phase supports panel-managed PHP version selection.

It adds a `php_version` field to Website, helper detection for `/run/php/phpX.Y-fpm.sock`, and an audit command.

After this phase, a follow-up phase can wire the selected PHP version directly into every vhost rebuild button/workflow.
