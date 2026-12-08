from django.db.models import Q
from django.shortcuts import get_object_or_404


def user_is_panel_admin(user):
    """Return True for PlazaPanel users who can see/manage all records."""
    return bool(user and user.is_authenticated and (user.is_superuser or user.is_staff))


def owned_queryset(queryset, user, owner_field='created_by'):
    """Limit a queryset to records owned by the user unless they are staff/superuser."""
    if user_is_panel_admin(user):
        return queryset
    return queryset.filter(**{owner_field: user})


def database_queryset(queryset, user):
    """Databases are accessible to their creator or to the owner of the assigned website."""
    if user_is_panel_admin(user):
        return queryset
    return queryset.filter(Q(created_by=user) | Q(website__created_by=user)).distinct()


def ssl_queryset(queryset, user):
    """SSL records are accessible to their creator or to the owner of the assigned website."""
    if user_is_panel_admin(user):
        return queryset
    return queryset.filter(Q(created_by=user) | Q(website__created_by=user)).distinct()


def backup_queryset(queryset, user):
    """Backups are accessible to their creator or to the owner of linked website/database resources."""
    if user_is_panel_admin(user):
        return queryset
    return queryset.filter(
        Q(created_by=user) | Q(website__created_by=user) | Q(database__created_by=user) | Q(database__website__created_by=user)
    ).distinct()


def owned_object_or_404(queryset, user, owner_field='created_by', **kwargs):
    """Fetch an object only if the requesting user is allowed to access it."""
    return get_object_or_404(owned_queryset(queryset, user, owner_field=owner_field), **kwargs)


def database_object_or_404(queryset, user, **kwargs):
    return get_object_or_404(database_queryset(queryset, user), **kwargs)


def ssl_object_or_404(queryset, user, **kwargs):
    return get_object_or_404(ssl_queryset(queryset, user), **kwargs)


def backup_object_or_404(queryset, user, **kwargs):
    return get_object_or_404(backup_queryset(queryset, user), **kwargs)


def can_access_object(user, obj, owner_field='created_by'):
    if user_is_panel_admin(user):
        return True
    return getattr(obj, owner_field + '_id', None) == getattr(user, 'id', None)
