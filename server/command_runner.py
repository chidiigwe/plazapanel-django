"""Central approved command runner for PlazaPanel.

All real server commands must pass through this file.  The runner never uses
shell=True, refuses unapproved executables, redacts sensitive values for logs,
and is guarded by PLAZAPANEL_PROVISIONING_ENABLED.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import Mapping, Sequence

from django.conf import settings

from .safety import sanitize_command_for_log


class ProvisioningDisabled(RuntimeError):
    """Raised when a real server action is attempted while provisioning is disabled."""


class CommandNotApproved(RuntimeError):
    """Raised when code attempts to run a command outside the allowlist."""


@dataclass
class CommandResult:
    command: str
    returncode: int
    stdout: str | bytes = ''
    stderr: str | bytes = ''

    @property
    def ok(self):
        return self.returncode == 0

    @property
    def stdout_text(self) -> str:
        if isinstance(self.stdout, bytes):
            return self.stdout.decode(errors='replace').strip()
        return (self.stdout or '').strip()

    @property
    def stderr_text(self) -> str:
        if isinstance(self.stderr, bytes):
            return self.stderr.decode(errors='replace').strip()
        return (self.stderr or '').strip()


APPROVED_COMMANDS = {
    'nginx_test': ['nginx', '-t'],
    'nginx_reload': ['systemctl', 'reload', 'nginx'],
}

APPROVED_EXECUTABLES = {
    'nginx',
    'systemctl',
    'mysql',
    'mysqldump',
    'certbot',
}


def provisioning_enabled() -> bool:
    return bool(getattr(settings, 'PLAZAPANEL_PROVISIONING_ENABLED', False))


def require_provisioning_enabled():
    if not provisioning_enabled():
        raise ProvisioningDisabled(
            'Real server provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True only inside a safe LXD container or test VPS.'
        )


def _validate_command(command: Sequence[object]) -> list[str]:
    if not command:
        raise CommandNotApproved('Command cannot be empty.')
    cmd = [str(part) for part in command]
    executable = cmd[0].split('/')[-1]
    if executable not in APPROVED_EXECUTABLES:
        raise CommandNotApproved(f'Executable is not approved: {executable}')
    for part in cmd:
        if '\x00' in part:
            raise CommandNotApproved('Command contains unsafe NUL character.')
    return cmd


def run_command(
    command: Sequence[object],
    *,
    display_command: Sequence[object] | str | None = None,
    timeout: int = 30,
    env: Mapping[str, str] | None = None,
    text: bool = True,
    input_data: str | bytes | None = None,
) -> CommandResult:
    """Run an approved command list with no shell.

    Use this for dynamic but still approved commands, for example certbot,
    mysql, or mysqldump.  Callers must validate domains, paths, and identifiers
    before reaching this function.
    """
    require_provisioning_enabled()
    cmd = _validate_command(command)
    if bool(getattr(settings, 'PLAZAPANEL_COMMAND_DRY_RUN', False)):
        safe_display = sanitize_command_for_log(cmd) if display_command is None else (display_command if isinstance(display_command, str) else sanitize_command_for_log(display_command))
        return CommandResult(
            command=str(safe_display),
            returncode=0,
            stdout='DRY RUN: command approved but not executed.' if text else b'DRY RUN: command approved but not executed.',
            stderr='' if text else b'',
        )

    completed = subprocess.run(
        cmd,
        input=input_data,
        capture_output=True,
        text=text,
        timeout=timeout,
        check=False,
        env=dict(env) if env is not None else None,
    )
    if display_command is None:
        safe_display = sanitize_command_for_log(cmd)
    elif isinstance(display_command, str):
        safe_display = display_command
    else:
        safe_display = sanitize_command_for_log(display_command)
    return CommandResult(
        command=safe_display,
        returncode=completed.returncode,
        stdout=completed.stdout if completed.stdout is not None else ('' if text else b''),
        stderr=completed.stderr if completed.stderr is not None else ('' if text else b''),
    )


def run_approved_command(action: str, *, timeout: int = 30) -> CommandResult:
    """Run one predefined approved system command by action key."""
    if action not in APPROVED_COMMANDS:
        raise CommandNotApproved(f'Command action is not approved: {action}')
    return run_command(APPROVED_COMMANDS[action], timeout=timeout)
