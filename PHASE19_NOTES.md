# PlazaPanel Phase 19 — Website File Manager Lite + PHP Readiness

Phase 19 adds a practical file-management layer for PlazaPanel-managed websites after the MVP release candidate proved that website, MariaDB, and backup provisioning work inside LXD/VPS testing.

## Added

- Website File Manager Lite for each website.
- File listing inside the website `public_html` document root.
- Upload safe web files into `public_html`.
- Create editable text files.
- Edit common text/web files:
  - `.html`, `.htm`, `.css`, `.js`, `.txt`, `.md`, `.json`, `.xml`, `.php`, `.ini`, `.conf`
- Delete files and empty folders.
- Deployment information panel on website detail pages.
- PHP readiness checks:
  - PHP CLI availability
  - `pdo_mysql`
  - `mysqli`
  - `mysqlnd`
- Task-log entries for file uploads, file creation, file editing, and file deletion.
- Safety checks blocking:
  - absolute paths
  - `..` path traversal
  - hidden files/folders
  - dangerous upload extensions such as `.sh`, `.py`, `.exe`, `.service`
- Additional tests for file-manager service and views.

## Safety

The file manager only resolves paths under the website's configured `document_root`, and that root must itself remain under `PLAZAPANEL_WEB_ROOT`.

It does not provide unrestricted server file access. It is intentionally a lite deployment helper for web files.

## Test command

```bash
python manage.py check
python manage.py test accounts server tasklog websites databases sslmanager backups
python manage.py plazapanel_version
```

Expected result:

```text
Ran 93 tests
OK
PlazaPanel 0.1.0-mvp-rc2
```
