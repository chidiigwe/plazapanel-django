"""Bounded ZIP extraction into a new, private release directory."""
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath


class DeployError(ValueError):
    pass


def extract_package(package, destination):
    destination = Path(destination)
    with zipfile.ZipFile(package) as archive:
        members = archive.infolist()
        if len(members) > 10000 or sum(m.file_size for m in members) > 2 * 1024 * 1024 * 1024:
            raise DeployError('ZIP exceeds 10,000 entries or 2 GiB unpacked.')
        seen = set()
        for member in members:
            name = member.filename
            path = PurePosixPath(name)
            mode = member.external_attr >> 16
            if ('\\' in name or path.is_absolute() or '..' in path.parts or
                    ':' in name or '\x00' in name or not path.parts or
                    any(part in {'.git', '.venv', 'venv', 'env', '__pycache__'} for part in path.parts) or
                    any(part.startswith('.env') for part in path.parts) or
                    path.name in {'db.sqlite3', 'plazapanel_runtime_settings.py'} or
                    path.suffix in {'.pem', '.key'} or
                    (stat.S_IFMT(mode) not in {0, stat.S_IFREG, stat.S_IFDIR})):
                raise DeployError(f'Unsafe or excluded ZIP entry: {name}')
            normalized = path.as_posix()
            if normalized in seen:
                raise DeployError('ZIP contains duplicate paths.')
            seen.add(normalized)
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
