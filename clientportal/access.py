"""
Client portal access helpers for Phase 49.

This module wraps permissions.enforcement with client-portal-specific naming.
"""

from permissions.enforcement import (
    ADMIN_GROUP,
    STAFF_GROUP,
    CLIENT_GROUP,
    is_panel_admin,
    is_panel_staff,
    is_panel_client,
    filter_queryset_for_user,
    user_can_access_object,
    user_can_perform_destructive_action,
)

__all__ = [
    "ADMIN_GROUP",
    "STAFF_GROUP",
    "CLIENT_GROUP",
    "is_panel_admin",
    "is_panel_staff",
    "is_panel_client",
    "filter_queryset_for_user",
    "user_can_access_object",
    "user_can_perform_destructive_action",
]
