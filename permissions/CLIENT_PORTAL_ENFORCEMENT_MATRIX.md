# PlazaPanel Client Portal Enforcement Matrix

| Area | Superuser | Admin group | Staff group | Client group |
|---|---:|---:|---:|---:|
| Server dashboard | Yes | Yes | Limited | No |
| Websites list | All | All | All or assigned | Owned only |
| Website detail | All | All | All or assigned | Owned only |
| Website create | Yes | Yes | Yes | Optional |
| Website delete | Yes | Yes | No by default | No |
| Databases list | All | All | All or assigned | Owned only |
| Database password reset | Yes | Yes | Yes | Owned only, optional |
| Database delete | Yes | Yes | No by default | No |
| SSL issue/renew | Yes | Yes | Yes | Owned only, optional |
| SSL delete | Yes | Yes | No by default | No |
| Backups list | All | All | All or assigned | Owned only |
| Backup restore | Yes | Yes | Staff with permission | No by default |
| Server files | Yes | Yes | Limited | No by default |
| Task logs | All | All | Relevant logs | Owned/relevant only |
