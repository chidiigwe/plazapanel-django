# PlazaPanel Resource Enforcement Policy

| User type | List resources | View detail | Create | Destructive actions |
|---|---:|---:|---:|---:|
| Superuser | All | All | Yes | Yes |
| PlazaPanel Admin | All | All | Yes | Yes |
| PlazaPanel Staff | All | All | Yes | No by default |
| PlazaPanel Client | Owned only | Owned only | Optional | No |

Preferred ownership field order:

1. `created_by`
2. `owner`
3. `user`
4. related `website.created_by` where appropriate

Server file manager access should be staff/admin only by default.
