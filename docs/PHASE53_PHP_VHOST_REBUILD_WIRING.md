# Phase 53 — PHP Version Vhost Rebuild Wiring

Phase 53 connects `Website.php_version` to actual Nginx vhost socket replacement through a management command.

The command finds Nginx vhost files for a domain, replaces PHP-FPM socket references, runs `nginx -t`, and reloads Nginx only if valid.

This package intentionally avoids modifying existing website views/templates automatically. It provides a safe backend command first. A later UI phase can add a button that calls this workflow.
