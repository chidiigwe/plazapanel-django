# View Enforcement Snippets

## List view filtering

```python
from permissions.enforcement import filter_queryset_for_user

def index(request):
    queryset = filter_queryset_for_user(request.user, Website.objects.all())
```

## Detail view protection

```python
from django.core.exceptions import PermissionDenied
from permissions.enforcement import user_can_access_object

if not user_can_access_object(request.user, obj):
    raise PermissionDenied
```

## Destructive action protection

```python
from django.core.exceptions import PermissionDenied
from permissions.enforcement import user_can_perform_destructive_action

if not user_can_perform_destructive_action(request.user, obj):
    raise PermissionDenied
```

## Group checks

```python
from permissions.enforcement import user_in_group

if user_in_group(request.user, "PlazaPanel Client"):
    ...
```
