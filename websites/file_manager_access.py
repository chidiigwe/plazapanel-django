"""
PlazaPanel Phase 37.3B.7 role-aware website file manager access helpers.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from django.core.exceptions import PermissionDenied, ValidationError


PYTHON_RUNTIME_KEYWORDS = ("python", "django", "flask", "fastapi", "wsgi", "asgi")

PROTECTED_NAMES = {
    ".env",
    ".plazapanel_pg_password",
    ".plazapanel_deployment_status.json",
    ".ssh",
    ".git",
    ".hg",
    ".svn",
}

PROTECTED_DIR_NAMES = {
    "env",
    ".env",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "logs",
    "backups",
}

PROTECTED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".so",
    ".sqlite3",
    ".db",
    ".pem",
    ".key",
    ".crt",
}


@dataclass
class FileManagerRoot:
    mode: str
    root: Path
    root_label: str
    public_only: bool
    can_access_app_root: bool
    warning: str = ""

    @property
    def exists(self) -> bool:
        return self.root.exists() and self.root.is_dir()

    @property
    def display_root(self) -> str:
        return str(self.root)


def user_is_staff_admin(user) -> bool:
    return bool(getattr(user, "is_superuser", False) or getattr(user, "is_staff", False))


def runtime_blob(website) -> str:
    values = [
        getattr(website, "runtime", ""),
        getattr(website, "app_template", ""),
        getattr(website, "site_type", ""),
        getattr(website, "django_project_name", ""),
        getattr(website, "django_project_module", ""),
        getattr(website, "django_wsgi_module", ""),
    ]
    return " ".join(str(v) for v in values if v).lower()


def is_python_django_site(website) -> bool:
    blob = runtime_blob(website)
    return any(keyword in blob for keyword in PYTHON_RUNTIME_KEYWORDS)


def get_app_root(website) -> Optional[Path]:
    app_root = getattr(website, "app_root", "") or ""
    if app_root:
        return Path(app_root).resolve()

    source_path = getattr(website, "source_path", "") or ""
    if source_path:
        source = Path(source_path).resolve()
        return source.parent if source.name == "source" else source

    document_root = getattr(website, "document_root", "") or ""
    if document_root and "/apps/" in document_root:
        doc = Path(document_root).resolve()
        if doc.name == "source":
            return doc.parent
        if doc.parent.name == "source":
            return doc.parent.parent
    return None


def get_source_root(website) -> Optional[Path]:
    source_path = getattr(website, "source_path", "") or ""
    if source_path:
        return Path(source_path).resolve()

    app_root = get_app_root(website)
    if app_root:
        return (app_root / "source").resolve()

    document_root = getattr(website, "document_root", "") or ""
    if document_root:
        return Path(document_root).resolve()

    return None


def resolve_file_manager_root(website, user) -> FileManagerRoot:
    admin = user_is_staff_admin(user)

    if is_python_django_site(website):
        app_root = get_app_root(website)
        source_root = get_source_root(website)

        if admin:
            if not app_root:
                raise ValidationError("Django/Python app root is not configured.")
            return FileManagerRoot(
                mode="django_admin_app_root",
                root=app_root,
                root_label="Django app root",
                public_only=False,
                can_access_app_root=True,
                warning="Admin mode: managing the Django application root. Sensitive paths are protected.",
            )

        if source_root:
            public_root = (source_root / "public").resolve()
            if public_root.exists():
                return FileManagerRoot(
                    mode="django_client_public",
                    root=public_root,
                    root_label="Django public folder",
                    public_only=True,
                    can_access_app_root=False,
                    warning="Client mode: access is restricted to the Django public folder.",
                )

        app_root = app_root or (source_root.parent if source_root else None)
        if app_root:
            media_root = Path(getattr(website, "media_root", "") or app_root / "media").resolve()
            return FileManagerRoot(
                mode="django_client_media",
                root=media_root,
                root_label="Django media folder",
                public_only=True,
                can_access_app_root=False,
                warning="Client mode: access is restricted to the Django media folder.",
            )

        raise ValidationError("No safe Django/Python client file-manager root could be resolved.")

    document_root = getattr(website, "document_root", "") or ""
    if not document_root:
        raise ValidationError("Document root is not configured.")

    return FileManagerRoot(
        mode="website_document_root",
        root=Path(document_root).resolve(),
        root_label="Website document root",
        public_only=not admin,
        can_access_app_root=False,
        warning="Website document root mode.",
    )


def ensure_path_within_root(path: Path, root: Path) -> Path:
    path = path.resolve()
    root = root.resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise PermissionDenied("Blocked unsafe path outside the file-manager root.") from exc
    return path


def is_protected_path(path: Path, *, root: Optional[Path] = None) -> bool:
    parts = set(path.parts)
    name = path.name
    if name in PROTECTED_NAMES:
        return True
    if any(part in PROTECTED_DIR_NAMES for part in parts):
        return True
    if any(name.endswith(suffix) for suffix in PROTECTED_SUFFIXES):
        return True
    if root:
        try:
            rel = path.resolve().relative_to(root.resolve())
        except ValueError:
            return True
        if rel.parts and rel.parts[0] in PROTECTED_DIR_NAMES:
            return True
    return False


def assert_can_modify_path(path: Path, root_info: FileManagerRoot, user, *, allow_admin_protected: bool = False) -> Path:
    path = ensure_path_within_root(path, root_info.root)
    if is_protected_path(path, root=root_info.root):
        if allow_admin_protected and user_is_staff_admin(user):
            return path
        raise PermissionDenied("This file or folder is protected.")
    return path


def suggested_client_public_root(website) -> Optional[Path]:
    if not is_python_django_site(website):
        document_root = getattr(website, "document_root", "") or ""
        return Path(document_root).resolve() if document_root else None

    source = get_source_root(website)
    if source:
        return (source / "public").resolve()

    app_root = get_app_root(website)
    if app_root:
        return (app_root / "media").resolve()
    return None
