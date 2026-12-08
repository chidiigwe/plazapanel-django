"""
PlazaPanel Phase 51 object-level resource access helpers.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from permissions.enforcement import (
    filter_queryset_for_user,
    user_can_access_object,
    user_can_perform_destructive_action,
    is_panel_staff,
    is_panel_admin,
)


def resource_queryset_for_user(user: Any, queryset):
    """Return a queryset filtered according to panel user access rules."""
    return filter_queryset_for_user(user, queryset)


def ensure_object_access(user: Any, obj: Any):
    """Raise PermissionDenied if user cannot access the object."""
    if not user_can_access_object(user, obj):
        raise PermissionDenied("You do not have permission to access this resource.")
    return obj


def ensure_destructive_access(user: Any, obj: Any = None) -> bool:
    """Raise PermissionDenied if user cannot perform destructive action."""
    if not user_can_perform_destructive_action(user, obj):
        raise PermissionDenied("You do not have permission to perform this action.")
    return True


def get_resource_or_403(user: Any, queryset, **lookup):
    """Fetch object using a user-filtered queryset, raising 404 if inaccessible."""
    filtered = resource_queryset_for_user(user, queryset)
    return get_object_or_404(filtered, **lookup)


def user_can_restore_backup(user: Any, backup: Any = None) -> bool:
    """Backup restore is treated as a destructive action."""
    return user_can_perform_destructive_action(user, backup)


def ensure_backup_restore_access(user: Any, backup: Any = None) -> bool:
    """Raise PermissionDenied unless user can restore a backup."""
    if not user_can_restore_backup(user, backup):
        raise PermissionDenied("You do not have permission to restore backups.")
    return True


def user_can_manage_server_files(user: Any) -> bool:
    """Server file management is staff/admin only."""
    return is_panel_staff(user)


def ensure_server_file_access(user: Any) -> bool:
    """Raise PermissionDenied unless user can manage server files."""
    if not user_can_manage_server_files(user):
        raise PermissionDenied("You do not have permission to access the file manager.")
    return True


def user_can_manage_resource(user: Any, obj: Any = None) -> bool:
    """Return True if user has broad resource-management access."""
    return is_panel_admin(user) or is_panel_staff(user)


def ensure_resource_management_access(user: Any, obj: Any = None) -> bool:
    """Raise PermissionDenied unless user can manage the resource broadly."""
    if not user_can_manage_resource(user, obj):
        raise PermissionDenied("You do not have permission to manage this resource.")
    return True
