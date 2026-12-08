# Object Permission Checklist

Before enabling direct client login:

- [ ] Website querysets filter by owner/client unless user is staff/superuser.
- [ ] Database querysets filter by related website owner/client.
- [ ] SSL querysets filter by related website owner/client.
- [ ] Backup querysets filter by related website owner/client.
- [ ] TaskLog visibility filters by owner/client/resource.
- [ ] File browser is restricted to assigned website paths.
- [ ] Delete/restore/reset operations require staff/admin permission.
- [ ] Admin-only operations are protected in both UI and views.
- [ ] Client dashboard does not expose server filesystem paths unnecessarily.
- [ ] Tests exist for cross-client access denial.
