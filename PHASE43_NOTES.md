# PlazaPanel Phase 43 Notes

**Version:** 0.1.0-mvp-rc27  
**Phase:** Phase 43  
**Stage:** Production Security Hardening

Phase 43 adds audit tooling and security-hardening preparation for PlazaPanel.

## Important

This phase does not automatically change:

- the `plazapanel` systemd service user;
- sudoers configuration;
- firewall rules;
- fail2ban installation;
- public proxy configuration.

Those changes should be tested before being enabled on a live control panel.

## Validation command

```bash
python manage.py phase43_security_audit --strict
```
