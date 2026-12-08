# PlazaPanel Role Matrix

| Role | Purpose | Typical Access |
|---|---|---|
| Superuser / Owner | Platform owner | Full access to all resources and server operations |
| PlazaPanel Admin | Trusted administrator | Manage all websites, DBs, SSL, backups, clients, and tasks |
| PlazaPanel Staff | Support operator | View/manage assigned resources; destructive actions may be restricted |
| PlazaPanel Client | Hosting client | View/manage only own assigned websites, DBs, SSL, backups, and logs |

## Destructive actions

The following should remain admin-only until explicit client policy is implemented:

- Delete website
- Delete database
- Restore backup
- Delete backup file
- Issue/renew SSL for unverified domains
- File manager operations outside assigned web roots
- Edit server-level configuration
