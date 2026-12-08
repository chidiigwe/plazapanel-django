# PlazaPanel Managed Hosting Release Notes

PlazaPanel is now organized around Website Plaza's managed-hosting model:

- Website Plaza staff manage technical setup.
- Clients see simple site/status/support concepts.
- Technical runtime details remain admin-facing.

## Supported MVP capabilities

- Static/PHP site provisioning
- Nginx vhost generation
- PHP version detection and selected PHP-FPM socket use
- MariaDB database/user provisioning
- Database credential reset/test/download tools
- File manager and ZIP deployment
- WordPress managed installer
- Laravel/Composer app installer foundation
- Backups and restore/rollback
- Site suspension/maintenance mode
- DNS helper guidance
- Gunicorn/systemd production service for PlazaPanel itself

## Not yet production-final

Before installing for paying clients, complete:

- security hardening and DEBUG=False tests
- non-root service/sudo policy review
- full dark-theme UI cleanup
- fail2ban or web application firewall rules
- update/rollback release discipline
- disaster recovery tests
