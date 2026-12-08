from dataclasses import dataclass
from typing import Sequence

from django.conf import settings
from django.utils import timezone

from server.command_runner import ProvisioningDisabled, provisioning_enabled, run_command
from tasklog.models import ServerTask
from tasklog.services import create_task

from .models import DatabaseAccount, validate_mysql_identifier


class MariaDBProvisioningError(RuntimeError):
    """Raised when an approved MariaDB provisioning action fails."""


@dataclass
class MariaDBResult:
    command: str
    returncode: int
    stdout: str = ''
    stderr: str = ''

    @property
    def ok(self):
        return self.returncode == 0


def database_provisioning_enabled() -> bool:
    """Require both the global provisioning flag and the DB-specific flag."""
    return provisioning_enabled() and bool(getattr(settings, 'PLAZAPANEL_DB_PROVISIONING_ENABLED', False))


def require_database_provisioning_enabled():
    if not database_provisioning_enabled():
        raise ProvisioningDisabled(
            'MariaDB provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True and '
            'PLAZAPANEL_DB_PROVISIONING_ENABLED=True only inside a safe LXD container or test VPS.'
        )


def _mysql_command(*, redacted: bool = False) -> list[str]:
    cmd = ['mysql', '--batch', '--raw']
    host = getattr(settings, 'PLAZAPANEL_MARIADB_HOST', 'localhost')
    port = str(getattr(settings, 'PLAZAPANEL_MARIADB_PORT', '3306'))
    admin_user = getattr(settings, 'PLAZAPANEL_MARIADB_ADMIN_USER', '')
    admin_password = getattr(settings, 'PLAZAPANEL_MARIADB_ADMIN_PASSWORD', '')

    if host:
        cmd.append(f'--host={host}')
    if port:
        cmd.append(f'--port={port}')
    if admin_user:
        cmd.append(f'--user={admin_user}')
    if admin_password:
        cmd.append('--password=********' if redacted else f'--password={admin_password}')
    return cmd


def _quote_identifier(identifier: str) -> str:
    validate_mysql_identifier(identifier)
    return f'`{identifier}`'


def _quote_literal(value: str) -> str:
    value = value or ''
    return "'" + value.replace('\\', '\\\\').replace("'", "''") + "'"


def _run_mysql_sql(sql: str, *, timeout: int = 30) -> MariaDBResult:
    require_database_provisioning_enabled()
    cmd: Sequence[str] = [*_mysql_command(redacted=False), '-e', sql]
    display_cmd: Sequence[str] = [*_mysql_command(redacted=True), '-e', '[approved SQL hidden; see task title/details]']
    result = run_command(
        list(cmd),
        display_command=' '.join(display_cmd),
        timeout=timeout,
        text=True,
    )
    return MariaDBResult(
        command=result.command,
        returncode=result.returncode,
        stdout=result.stdout_text,
        stderr=result.stderr_text,
    )


def _task_for_database(account: DatabaseAccount, *, title: str, task_type: str, created_by=None, command: str):
    return create_task(
        title=title,
        task_type=task_type,
        command=command,
        created_by=created_by,
        status=ServerTask.Status.PENDING,
    )


def provision_database(account: DatabaseAccount, *, created_by=None) -> ServerTask:
    """Create a real MariaDB database/user for an existing PlazaPanel record."""
    account.full_clean()
    task = _task_for_database(
        account,
        title=f'Provision MariaDB database {account.database_name}',
        task_type=ServerTask.TaskType.CREATE_DATABASE,
        created_by=created_by,
        command=f'mariadb:create_database database={account.database_name} user={account.database_user} host={account.database_host}',
    )
    task.mark_running()

    try:
        require_database_provisioning_enabled()
        if account.is_provisioned:
            task.mark_success(output='Database is already marked as provisioned. No MariaDB command was executed.')
            return task

        password = account.get_password()
        if not password:
            raise MariaDBProvisioningError('This record has no stored password. Edit the record and generate/reset the password first.')

        db_name = _quote_identifier(account.database_name)
        db_user = _quote_literal(account.database_user)
        db_host = _quote_literal(account.database_host or 'localhost')
        db_password = _quote_literal(password)

        sql = '\n'.join([
            f'CREATE DATABASE IF NOT EXISTS {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;',
            f'CREATE USER IF NOT EXISTS {db_user}@{db_host} IDENTIFIED BY {db_password};',
            f'ALTER USER {db_user}@{db_host} IDENTIFIED BY {db_password};',
            f'GRANT ALL PRIVILEGES ON {db_name}.* TO {db_user}@{db_host};',
            'FLUSH PRIVILEGES;',
        ])
        result = _run_mysql_sql(sql, timeout=30)
        task.command = result.command + f' database={account.database_name} user={account.database_user}'
        if result.ok:
            account.is_provisioned = True
            account.provisioned_at = timezone.now()
            account.save(update_fields=['is_provisioned', 'provisioned_at', 'updated_at'])
            task.mark_success(output=result.stdout or 'MariaDB database, user, and privileges were created successfully.')
            return task
        raise MariaDBProvisioningError(result.stderr or result.stdout or 'MariaDB command failed.')
    except Exception as exc:
        task.mark_failed(error=str(exc))
        raise


def deprovision_database(account: DatabaseAccount, *, created_by=None, drop_user: bool = True) -> ServerTask:
    """Drop the real MariaDB database and optionally its user, while keeping the Django record."""
    account.full_clean()
    task = _task_for_database(
        account,
        title=f'Delete MariaDB database {account.database_name}',
        task_type=ServerTask.TaskType.DELETE_DATABASE,
        created_by=created_by,
        command=f'mariadb:drop_database database={account.database_name} user={account.database_user} host={account.database_host} drop_user={drop_user}',
    )
    task.mark_running()

    try:
        require_database_provisioning_enabled()
        if not account.is_provisioned:
            task.mark_success(output='Database is not marked as provisioned. No MariaDB command was executed.')
            return task

        db_name = _quote_identifier(account.database_name)
        db_user = _quote_literal(account.database_user)
        db_host = _quote_literal(account.database_host or 'localhost')

        statements = [f'DROP DATABASE IF EXISTS {db_name};']
        if drop_user:
            statements.append(f'DROP USER IF EXISTS {db_user}@{db_host};')
        statements.append('FLUSH PRIVILEGES;')
        sql = '\n'.join(statements)

        result = _run_mysql_sql(sql, timeout=30)
        task.command = result.command + f' database={account.database_name} user={account.database_user} drop_user={drop_user}'
        if result.ok:
            account.is_provisioned = False
            account.provisioned_at = None
            account.save(update_fields=['is_provisioned', 'provisioned_at', 'updated_at'])
            task.mark_success(output=result.stdout or 'MariaDB database was removed successfully.')
            return task
        raise MariaDBProvisioningError(result.stderr or result.stdout or 'MariaDB command failed.')
    except Exception as exc:
        task.mark_failed(error=str(exc))
        raise



def reset_database_password(account: DatabaseAccount, *, new_password: str, created_by=None) -> ServerTask:
    """Replace the stored password and, when provisioned, update the real MariaDB user password."""
    account.full_clean()
    task = _task_for_database(
        account,
        title=f'Reset MariaDB password for {account.database_user}',
        task_type=ServerTask.TaskType.OTHER,
        created_by=created_by,
        command=f'mariadb:reset_password database={account.database_name} user={account.database_user} host={account.database_host}',
    )
    task.mark_running()
    try:
        if not new_password:
            raise MariaDBProvisioningError('New password cannot be empty.')

        # If the database has not been provisioned yet, update the PlazaPanel credential record only.
        if not account.is_provisioned:
            account.set_password(new_password)
            account.save(update_fields=['password_secret', 'updated_at'])
            task.mark_success(output='Database is not yet provisioned. PlazaPanel credential record was updated only.')
            return task

        require_database_provisioning_enabled()
        db_user = _quote_literal(account.database_user)
        db_host = _quote_literal(account.database_host or 'localhost')
        db_password = _quote_literal(new_password)
        sql = '\n'.join([
            f'ALTER USER {db_user}@{db_host} IDENTIFIED BY {db_password};',
            'FLUSH PRIVILEGES;',
        ])
        result = _run_mysql_sql(sql, timeout=30)
        task.command = result.command + f' database={account.database_name} user={account.database_user} action=reset_password'
        task.save(update_fields=['command', 'updated_at'])
        if result.ok:
            account.set_password(new_password)
            account.save(update_fields=['password_secret', 'updated_at'])
            task.mark_success(output=result.stdout or 'MariaDB user password was reset successfully.')
            return task
        raise MariaDBProvisioningError(result.stderr or result.stdout or 'MariaDB password reset failed.')
    except Exception as exc:
        task.mark_failed(error=str(exc))
        raise


def test_database_connection(account: DatabaseAccount, *, created_by=None) -> ServerTask:
    """Test a database connection using the database user credentials stored in PlazaPanel."""
    account.full_clean()
    task = _task_for_database(
        account,
        title=f'Test database connection for {account.database_name}',
        task_type=ServerTask.TaskType.SERVER_CHECK,
        created_by=created_by,
        command=f'mariadb:test_connection database={account.database_name} user={account.database_user} host={account.database_host}',
    )
    task.mark_running()
    try:
        require_database_provisioning_enabled()
        password = account.get_password()
        if not password:
            raise MariaDBProvisioningError('This record has no stored password. Reset the password first.')
        if not account.is_provisioned:
            raise MariaDBProvisioningError('This database is not marked as provisioned in MariaDB yet.')

        validate_mysql_identifier(account.database_name)
        validate_mysql_identifier(account.database_user)
        host = account.database_host or 'localhost'
        cmd = [
            'mysql',
            '--batch',
            '--raw',
            f'--host={host}',
            f'--user={account.database_user}',
            f'--password={password}',
            account.database_name,
            '-e',
            'SELECT 1 AS plazapanel_connection_test;',
        ]
        display_cmd = [
            'mysql',
            '--batch',
            '--raw',
            f'--host={host}',
            f'--user={account.database_user}',
            '--password=********',
            account.database_name,
            '-e',
            'SELECT 1 AS plazapanel_connection_test;',
        ]
        result = run_command(cmd, display_command=' '.join(display_cmd), timeout=15, text=True)
        task.command = result.command + f' database={account.database_name} user={account.database_user} action=test_connection'
        task.save(update_fields=['command', 'updated_at'])
        if result.ok:
            task.mark_success(output=result.stdout or 'Database connection test succeeded.')
            return task
        raise MariaDBProvisioningError(result.stderr or result.stdout or 'Database connection test failed.')
    except Exception as exc:
        task.mark_failed(error=str(exc))
        raise
