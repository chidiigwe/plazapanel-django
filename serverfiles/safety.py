from __future__ import annotations

import mimetypes
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone

DEFAULT_ALLOWED_ROOTS = ["/etc", "/var", "/home", "/opt", "/usr/local", "/root"]
BLOCKED_PATHS = {
    "/etc/shadow",
    "/etc/gshadow",
    "/etc/security/opasswd",
}
SENSITIVE_NAMES = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "authorized_keys", "known_hosts"}
BINARY_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".tgz", ".xz", ".bz2", ".7z", ".tar", ".bin", ".so", ".pyc", ".sqlite3", ".db", ".mp4", ".mp3", ".ogg", ".woff", ".woff2", ".ttf", ".otf"}
TEXT_EXTENSIONS = {"", ".txt", ".md", ".py", ".html", ".htm", ".css", ".js", ".json", ".xml", ".yml", ".yaml", ".ini", ".conf", ".cfg", ".env", ".service", ".socket", ".timer", ".log", ".sh", ".bash", ".zsh", ".php", ".sql", ".csv"}
MAX_EDIT_BYTES = 1024 * 1024
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


@dataclass(frozen=True)
class ServerFileItem:
    name: str
    path: str
    parent: str
    is_dir: bool
    size: int
    owner: str
    group: str
    mode: str
    modified_at: object | None
    mime_type: str
    editable: bool
    sensitive: bool

    @property
    def display_size(self) -> str:
        if self.is_dir:
            return "—"
        value = float(self.size)
        for unit in ["B", "KB", "MB", "GB"]:
            if value < 1024 or unit == "GB":
                return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            value /= 1024
        return f"{value:.1f} GB"


def allowed_roots() -> list[Path]:
    roots = getattr(settings, "PLAZAPANEL_SERVER_FILE_ALLOWED_ROOTS", DEFAULT_ALLOWED_ROOTS)
    if isinstance(roots, str):
        roots = [r.strip() for r in roots.split(",") if r.strip()]
    return [Path(root).resolve() for root in roots]


def backup_root() -> Path:
    root = getattr(settings, "PLAZAPANEL_SERVER_FILE_BACKUP_ROOT", "/root/plazapanel-server-file-backups")
    return Path(root).resolve()


def require_superuser(user) -> None:
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_superuser", False):
        raise PermissionDenied("Server File Manager is restricted to superusers.")


def resolve_server_path(raw_path: str | None = None) -> Path:
    candidate = Path(raw_path or "/home").expanduser().resolve()
    roots = allowed_roots()
    for root in roots:
        try:
            candidate.relative_to(root)
            return candidate
        except ValueError:
            continue
    raise PermissionDenied(f"Path must stay under one of: {', '.join(str(r) for r in roots)}")


def is_sensitive_path(path: Path) -> bool:
    resolved = path.resolve()
    if str(resolved) in BLOCKED_PATHS:
        return True
    if resolved.name in SENSITIVE_NAMES:
        return True
    if "/.ssh/" in str(resolved) or str(resolved).endswith("/.ssh"):
        return True
    if resolved.suffix.lower() in {".key", ".pem", ".p12", ".pfx"}:
        return True
    return False


def is_editable_text(path: Path) -> bool:
    if not path.is_file():
        return False
    if path.stat().st_size > MAX_EDIT_BYTES:
        return False
    suffix = path.suffix.lower()
    if suffix in BINARY_EXTENSIONS:
        return False
    if suffix in TEXT_EXTENSIONS:
        return True
    mime, _ = mimetypes.guess_type(str(path))
    return bool(mime and mime.startswith("text/"))


def owner_group(path: Path) -> tuple[str, str]:
    try:
        import grp, pwd
        st = path.stat()
        return pwd.getpwuid(st.st_uid).pw_name, grp.getgrgid(st.st_gid).gr_name
    except Exception:
        return "?", "?"


def mode_string(path: Path) -> str:
    try:
        return stat.filemode(path.stat().st_mode)
    except OSError:
        return "??????????"


def list_directory(path: Path) -> list[ServerFileItem]:
    root = resolve_server_path(str(path))
    if not root.exists():
        raise FileNotFoundError("Path does not exist.")
    if not root.is_dir():
        raise NotADirectoryError("Path is not a directory.")
    items: list[ServerFileItem] = []
    for child in sorted(root.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        try:
            st = child.stat()
        except OSError:
            continue
        owner, group = owner_group(child)
        mime, _ = mimetypes.guess_type(str(child))
        items.append(ServerFileItem(
            name=child.name,
            path=str(child),
            parent=str(root),
            is_dir=child.is_dir(),
            size=0 if child.is_dir() else st.st_size,
            owner=owner,
            group=group,
            mode=mode_string(child),
            modified_at=timezone.datetime.fromtimestamp(st.st_mtime, tz=timezone.get_current_timezone()),
            mime_type=mime or ("directory" if child.is_dir() else "application/octet-stream"),
            editable=is_editable_text(child),
            sensitive=is_sensitive_path(child),
        ))
    return items


def make_backup(path: Path, action: str) -> Path | None:
    if not path.exists():
        return None
    stamp = timezone.now().strftime("%Y%m%d-%H%M%S")
    rel = str(path.resolve()).strip("/").replace("/", "__")
    dest_dir = backup_root() / stamp
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{action}__{rel}"
    if path.is_dir():
        shutil.copytree(path, dest, symlinks=True)
    else:
        shutil.copy2(path, dest)
    return dest


def read_text_file(path: Path) -> str:
    resolved = resolve_server_path(str(path))
    if is_sensitive_path(resolved):
        raise PermissionDenied("This sensitive file cannot be opened in the browser editor.")
    if not is_editable_text(resolved):
        raise PermissionDenied("This file is not an editable text file or is too large.")
    return resolved.read_text(encoding="utf-8")


def write_text_file(path: Path, content: str) -> Path:
    resolved = resolve_server_path(str(path))
    if is_sensitive_path(resolved):
        raise PermissionDenied("This sensitive file cannot be edited in the browser editor.")
    if resolved.exists() and not is_editable_text(resolved):
        raise PermissionDenied("This file is not editable text or is too large.")
    make_backup(resolved, "edit")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(content or "", encoding="utf-8")
    return resolved


def create_directory(path: Path) -> Path:
    resolved = resolve_server_path(str(path))
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def delete_path(path: Path) -> Path:
    resolved = resolve_server_path(str(path))
    if is_sensitive_path(resolved):
        raise PermissionDenied("This sensitive path cannot be deleted in the browser.")
    if not resolved.exists():
        raise FileNotFoundError("Path does not exist.")
    make_backup(resolved, "delete")
    if resolved.is_dir():
        shutil.rmtree(resolved)
    else:
        resolved.unlink()
    return resolved


def upload_file(destination: Path, uploaded_file) -> Path:
    resolved = resolve_server_path(str(destination))
    if is_sensitive_path(resolved):
        raise PermissionDenied("Cannot upload over a sensitive path.")
    if uploaded_file.size > MAX_UPLOAD_BYTES:
        raise PermissionDenied("Uploaded file exceeds the server file manager limit.")
    if resolved.exists():
        make_backup(resolved, "upload-overwrite")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with resolved.open("wb") as handle:
        for chunk in uploaded_file.chunks():
            handle.write(chunk)
    return resolved
