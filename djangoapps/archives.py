"""Bounded ZIP extraction into a new, private release directory.

Two classes of entries are treated differently:

* Unsafe entries reject the whole package with a specific error: path
  traversal, absolute paths, backslashes, drive colons, NUL bytes,
  duplicate extracted paths, non-regular file types (symlinks and
  friends), secret files (.env*, *.pem, *.key), a bundled database
  (db.sqlite3) and the reserved runtime settings module.
* Generated junk that users commonly bundle by accident (virtual
  environments, .git, __pycache__) is skipped, counted and reported --
  never extracted, and it does not count against the limits.

Deployment #1 (Oct 2026) died on the old behaviour: a single combined
"10,000 entries or 2 GiB" check counted every file in the package,
including any bundled virtual environment, and the error did not say
which limit tripped or by how much. Limits now apply to what will
actually be extracted, and errors state the measured numbers.
"""
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath

MAX_ENTRIES = 50_000
MAX_UNPACKED = 2 * 1024 * 1024 * 1024  # 2 GiB of extracted content
SKIP_DIRS = {'.git', '.venv', 'venv', 'env', '__pycache__'}


class DeployError(ValueError):
    pass


def _classify(member):
    """Return 'skip' for generated junk, None for a normal entry.

    Raises DeployError for unsafe entries.
    """
    name = member.filename
    path = PurePosixPath(name)
    mode = member.external_attr >> 16
    if ('\\' in name or path.is_absolute() or '..' in path.parts or
            ':' in name or '\x00' in name or not path.parts):
        raise DeployError(f'Unsafe ZIP entry: {name}')
    if any(part in SKIP_DIRS for part in path.parts):
        return 'skip'
    if (any(part.startswith('.env') for part in path.parts) or
            path.name in {'db.sqlite3', 'plazapanel_runtime_settings.py'} or
            path.suffix in {'.pem', '.key'}):
        raise DeployError(f'Unsafe or excluded ZIP entry: {name}')
    if stat.S_IFMT(mode) not in {0, stat.S_IFREG, stat.S_IFDIR}:
        raise DeployError(f'Unsafe ZIP entry (not a regular file or directory): {name}')
    return None


def extract_package(package, destination, report=None):
    destination = Path(destination)
    with zipfile.ZipFile(package) as archive:
        members = []
        seen = set()
        skipped = 0
        skipped_bytes = 0
        total_bytes = 0
        for member in archive.infolist():
            if _classify(member) == 'skip':
                skipped += 1
                skipped_bytes += member.file_size
                continue
            normalized = PurePosixPath(member.filename).as_posix()
            if normalized in seen:
                raise DeployError('ZIP contains duplicate paths.')
            seen.add(normalized)
            total_bytes += member.file_size
            members.append(member)
        if len(members) > MAX_ENTRIES or total_bytes > MAX_UNPACKED:
            raise DeployError(
                f'ZIP is too large to deploy: {len(members):,} files totalling '
                f'{total_bytes / 2**30:.2f} GiB unpacked (after skipping {skipped:,} '
                f'generated files such as virtual environments and caches). '
                f'Limits are {MAX_ENTRIES:,} files and {MAX_UNPACKED // 2**30} GiB unpacked. '
                'Repackage with only the project source, manage.py and requirements.txt.')
        if report is not None and skipped:
            report.append(
                f'Skipped {skipped:,} generated files in the package (virtual '
                f'environments, caches; {skipped_bytes / 2**20:.1f} MiB) — not extracted.')
        destination.mkdir(parents=True, exist_ok=False)
        for member in members:
            target = destination.joinpath(*PurePosixPath(member.filename).parts)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o640)
    candidates = [destination] if (destination / 'manage.py').is_file() else [
        child for child in destination.iterdir() if child.is_dir() and (child / 'manage.py').is_file()]
    if len(candidates) != 1 or not (candidates[0] / 'requirements.txt').is_file():
        raise DeployError('ZIP must contain one Django project with manage.py and requirements.txt at its root.')
    return candidates[0]
