"""Small, testable systemd/oomd query and activation layer."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from .cli import Mode
from .errors import PreflightError
from .process import CommandRunner


class SystemdClient:
    def __init__(self, logger: logging.Logger, mode: Mode, *, user: bool = True) -> None:
        self.runner = CommandRunner(logger, mode)
        self.user = user

    def _systemctl(self, *args: str, check: bool = True):
        command = ["systemctl"]
        if self.user:
            command.append("--user")
        command.extend(["--no-pager", *args])
        return self.runner.run(command, check=check)

    def version(self) -> int:
        result = self.runner.run(["systemctl", "--no-pager", "--version"])
        first = result.stdout.splitlines()[0] if result.stdout else ""
        match = re.search(r"\bsystemd\s+(\d+)", first)
        if not match:
            raise PreflightError(f"Could not parse systemd version: {first!r}")
        return int(match.group(1))

    def show(self, unit: str, *properties: str) -> dict[str, str]:
        args = ["show", "--", unit]
        if properties:
            args = ["show", *[item for prop in properties for item in ("-p", prop)], "--", unit]
        result = self._systemctl(*args)
        values: dict[str, str] = {}
        for line in result.stdout.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value
        return values

    def list_units(self, unit_type: str) -> list[str]:
        result = self._systemctl("list-units", "--all", f"--type={unit_type}", "--no-legend", "--plain")
        units: list[str] = []
        for line in result.stdout.splitlines():
            fields = line.split()
            if fields:
                units.append(fields[0])
        return units

    def daemon_reload(self) -> None:
        self._systemctl("daemon-reload")

    def start(self, unit: str) -> None:
        self._systemctl("start", unit)

    def is_active(self, unit: str) -> bool:
        result = self._systemctl("is-active", "--quiet", unit, check=False)
        return result.returncode == 0

    def show_environment(self) -> None:
        self._systemctl("show-environment")


class OomdClient:
    def __init__(self, logger: logging.Logger, mode: Mode) -> None:
        self.runner = CommandRunner(logger, mode)

    def active(self) -> bool:
        result = self.runner.run(["systemctl", "--no-pager", "is-active", "--quiet", "systemd-oomd"], check=False)
        return result.returncode == 0

    def dump(self) -> str:
        return self.runner.run(["oomctl", "--no-pager", "dump"]).stdout


def get_cgroup_path(unit_properties: dict[str, str]) -> Path:
    value = unit_properties.get("ControlGroup", "")
    if not value.startswith("/"):
        raise PreflightError(f"Unit has no active ControlGroup: {unit_properties}")
    return Path(value)


def cgroup_file(unit_properties: dict[str, str], filename: str, root: Path = Path("/sys/fs/cgroup")) -> Path:
    relative = get_cgroup_path(unit_properties).relative_to("/")
    return root / relative / filename
