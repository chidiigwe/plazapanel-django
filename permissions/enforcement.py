"""
PlazaPanel Phase 49 client-portal enforcement helpers.

These helpers are safe to import from views. They do not mutate data.
"""

from __future__ import annotations

from typing import Any

ADMIN_GROUP = "PlazaPanel Admin"
STAFF_GROUP = "PlazaPanel Staff"
CLIENT_GROUP = "PlazaPanel Client"


def user_in_group(user: Any, group_name: str) -> bool:
    """Return True if the authenticated user belongs to the named group."""
    if not getattr(user, "is_authenticated", False):
        return False
    try:
        return user.groups.filter(name=group_name).exists()
    except Exception:
        return False


def is_panel_admin(user: Any) -> bool:
    """Superusers and PlazaPanel Admin group members are panel admins."""
    return bool(
        getattr(user, "is_authenticated", False)
        and (
            getattr(user, "is_superuser", False)
            or user_in_group(user, ADMIN_GROUP)
        )
    )


def is_panel_staff(user: Any) -> bool:
    """Panel staff includes superusers, admin group, staff group, and Django staff."""
    return bool(
        getattr(user, "is_authenticated", False)
        and (
            getattr(user, "is_superuser", False)
            or getattr(user, "is_staff", False)
            or user_in_group(user, ADMIN_GROUP)
            or user_in_group(user, STAFF_GROUP)
        )
    )


def is_panel_client(user: Any) -> bool:
    """Return True for users assigned to the client group."""
    return bool(getattr(user, "is_authenticated", False) and user_in_group(user, CLIENT_GROUP))


def object_owner(obj: Any):
    """Return an object's owner using common ownership fields."""
    for field_name in ("created_by", "owner", "user", "client"):
        if hasattr(obj, field_name):
            return getattr(obj, field_name)
    return None


def user_owns_object(user: Any, obj: Any) -> bool:
    """Return True when the object appears to be owned by the user."""
    if not getattr(user, "is_authenticated", False):
        return False
    owner = object_owner(obj)
    return owner is not None and owner == user


def user_can_access_object(user: Any, obj: Any) -> bool:
    """
    Return True when a user can access an object.

    Policy:
    - superuser/admin/staff can access all;
    - clients can access owned objects;
    - anonymous users cannot access objects.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    if is_panel_staff(user):
        return True
    return user_owns_object(user, obj)


def user_can_perform_destructive_action(user: Any, obj: Any = None) -> bool:
    """
    Return True for destructive actions.

    Default policy:
    - superusers and PlazaPanel Admin group members can perform destructive actions;
    - ordinary staff and clients cannot unless this policy is expanded later.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    return is_panel_admin(user)


def filter_queryset_for_user(user: Any, queryset):
    """
    Filter a queryset for a user.

    If the user is panel staff, return the queryset unchanged.
    If the model has created_by, return only owned objects.
    If ownership cannot be determined, return queryset.none().
    """
    if not getattr(user, "is_authenticated", False):
        return queryset.none()

    if is_panel_staff(user):
        return queryset

    model = getattr(queryset, "model", None)
    field_names = []
    if model is not None:
        try:
            field_names = [field.name for field in model._meta.get_fields()]
        except Exception:
            field_names = []

    if "created_by" in field_names:
        return queryset.filter(created_by=user)

    if "owner" in field_names:
        return queryset.filter(owner=user)

    if "user" in field_names:
        return queryset.filter(user=user)

    return queryset.none()
