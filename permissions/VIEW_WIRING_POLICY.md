# PlazaPanel View Wiring Policy

## General rules

1. All panel views must require authentication.
2. Superusers retain full access.
3. PlazaPanel Admin group retains full access.
4. Staff users may access operational views.
5. Clients see only owned resources.
6. Destructive actions are admin-only by default.

## Client dashboard

The client dashboard should show only the signed-in user's own:

- websites
- databases
- SSL certificates
- backups

## Destructive actions

The default safe rule is:

```python
from permissions.enforcement import user_can_perform_destructive_action
```

Only superusers and PlazaPanel Admin group members pass this check.
