"""
PlazaPanel Phase 50 view-enforcement helpers.

These helpers wrap Phase 49 enforcement logic in Django-view-friendly utilities.
They are safe to import and do not mutate data.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from permissions.enforcement import (
    filter_queryset_for_user,
    user_can_access_object,
    user_can_perform_destructive_action,
    is_panel_staff,
    is_panel_admin,
)


def panel_login_required(view_func):
    """Alias wrapper for panel login protection."""
    return login_required(view_func)


def require_panel_staff(view_func):
    """Allow superuser/admin/staff users only."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_panel_staff(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped


def require_panel_admin(view_func):
    """Allow superuser/admin group users only."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_panel_admin(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped


def get_owned_or_staff_404(model, user, *args, **kwargs):
    """Fetch an object through a queryset filtered for the user."""
    queryset = filter_queryset_for_user(user, model.objects.all())
    return get_object_or_404(queryset, *args, **kwargs)


def protect_object_access(user, obj):
    """Raise PermissionDenied unless user can access the object."""
    if not user_can_access_object(user, obj):
        raise PermissionDenied
    return obj


def protect_destructive_action(user, obj=None):
    """Raise PermissionDenied unless user can perform destructive action."""
    if not user_can_perform_destructive_action(user, obj):
        raise PermissionDenied
    return True
