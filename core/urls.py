from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from accounts.views import dashboard as accounts_dashboard


urlpatterns = [
    path("django-apps/", include("djangoapps.urls")),
    # Release readiness
    path("dashboard/release-readiness/", include("releasecheck.urls")),
    path("dashboard/branding/", include("brandkit.urls")),

    # Compatibility aliases used by existing dashboard templates
    path("profile/", accounts_dashboard, name="profile"),
    path(
        "password/change/",
        auth_views.PasswordChangeView.as_view(
            template_name="accounts/password_change.html",
            success_url="/password/change/done/",
        ),
        name="password_change",
    ),
    path(
        "password/change/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name="accounts/password_change_done.html",
        ),
        name="password_change_done",
    ),

    # Admin
    path("plaza-admin-igwe-2026/", admin.site.urls),

    # Canonical app routes
    path("accounts/", include("accounts.urls")),
    path("client/", include("clientportal.urls")),
    path("dashboard/", include("dashboard.urls")),
    path("server/", include("server.urls")),
    path("websites/", include("websites.urls")),
    path("databases/", include("databases.urls")),
    path("ssl/", include("sslmanager.urls")),
    path("backups/", include("backups.urls")),
    path("tasklog/", include("tasklog.urls")),
    path("serverfiles/", include("serverfiles.urls")),

    # Backward-compatible redirects, without duplicate namespaces
    re_path(
        r"^tasks/(?P<path>.*)$",
        RedirectView.as_view(url="/tasklog/%(path)s", permanent=False),
        name="tasks_redirect",
    ),
    re_path(
        r"^files/(?P<path>.*)$",
        RedirectView.as_view(url="/serverfiles/%(path)s", permanent=False),
        name="files_redirect",
    ),

    # Root dashboard/landing
    path("", RedirectView.as_view(url="/dashboard/", permanent=False), name="root_dashboard"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
