# SPDX-FileCopyrightText: 2025 Adam Karpierz
# SPDX-License-Identifier: Zlib

from __future__ import annotations

__all__ = ("print", "pprint", "Session")
__dir__ = lambda: __all__

import typing
from typing import Any, NamedTuple
import sys
import os
from pathlib import Path
import importlib.metadata  # noqa: F401
from importlib.metadata import PackageMetadata
from functools import partial  # noqa: F401
import sysconfig
import json
import warnings  # noqa: F401

import nox
import build.util
import packaging.version
import packaging.tags
from packaging.utils import canonicalize_name
from packaging.utils import canonicalize_version

# Nox default configuration

nox.needs_version = ">=2025.11.12"
nox.options.default_venv_backend = "uv|virtualenv"
nox.options.reuse_existing_virtualenvs = True

nox.options.error_on_missing_interpreters = False

# Helpers & Utils

print = print  # noqa: A001
from rich import print as pprint  # noqa: E402


class PackageData(NamedTuple):
    NAME: str
    VERSION: str
    FULLNAME: str
    TOP_LEVELS: list[str]
    version: packaging.version.Version
    metadata: PackageMetadata

def _get_package_data(package_path: Path | str | None = None) -> PackageData:
    pkg_globals = sys._getframe(1).f_globals
    package_path = (Path(pkg_globals["__file__"]).resolve().parents[0]
                    if package_path is None else Path(package_path))
    pkg_metadata = build.util.project_wheel_metadata(package_path)
    return PackageData(
        NAME     = pkg_metadata["Name"],
        VERSION  = pkg_metadata["Version"],
        FULLNAME = "{}-{}".format(
            canonicalize_name(pkg_metadata["Name"] or "UNKNOWN").replace("-", "_"),
            canonicalize_version(pkg_metadata["Version"] or "0.0.0",
                                 strip_trailing_zero=False)),
        TOP_LEVELS = [pkg_metadata["Name"]],
        version  = packaging.version.parse(pkg_metadata["Version"]),
        metadata = pkg_metadata,
    )

# Attach helper to Session class
nox.get_package_data = _get_package_data  # type: ignore[attr-defined] # noqa: E305


class version_info(NamedTuple):
    major: int
    minor: int
    micro: int
    releaselevel: str
    serial: int

class Session(nox.sessions.Session):

    __slots__ = ()

    def install(self, *args: Any, **kwargs: Any) -> Any:
        if self.python_implementation.lower() == "graalvm":
            self.py_quiet("-m", "ensurepip")
            self.py_quiet("-m", "pip", "install", "-U", "setuptools")
            args = ("--no-build-isolation",) + args  # "--no-cache"
        return super().install(*args, **kwargs)

    @staticmethod
    def _set_quiet(kwargs: dict[str, Any]) -> None:
        kwargs.setdefault("silent", True)
        kwargs.setdefault("log", False)

    @staticmethod
    def _set_external(kwargs: dict[str, Any]) -> None:
        kwargs["external"] = True

    @staticmethod
    def _get_sysconfig_paths(venv_dir: Path) -> dict[str, str]:
        return sysconfig.get_paths(vars={"base": str(venv_dir),
                                         "platbase": str(venv_dir)})

    def run_quiet(self, *args: Any, **kwargs: Any) -> str | bool | None:
        """Run a command silently: no 'nox > ...' header and no output."""
        self._set_quiet(kwargs)
        out: str | bool | None = self.run(*args, **kwargs)
        return out

    def py(self, *args: Any, **kwargs: Any) -> str | bool | None:
        """Run session python."""
        out: str | bool | None = self.run("python", *args, **kwargs)
        return out

    def py_quiet(self, *args: Any, **kwargs: Any) -> str | bool | None:
        """Run session python silently: no 'nox > ...' header and no output."""
        self._set_quiet(kwargs)
        return self.py(*args, **kwargs)

    def git(self, *args: Any, **kwargs: Any) -> str | bool | None:
        """Run session git."""
        self._set_external(kwargs)
        out: str | bool | None = self.run("git", *args, **kwargs)
        return out

    def git_quiet(self, *args: Any, **kwargs: Any) -> str | bool | None:
        """Run session git silently: no 'nox > ...' header and no output."""
        self._set_quiet(kwargs)
        return self.git(*args, **kwargs)

    @property
    def is_initial_build(self) -> bool:
        return os.environ.get("PKG_INITIAL_BUILD") == "1"

    @property
    def root_dir(self) -> Path:
        # Be sure to expand variables
        global_config_noxfile = os.path.expandvars(self._runner.global_config.noxfile)
        # Make sure we only expand the parent dir just in case the noxfile is a symlink
        return Path(os.path.realpath(os.path.dirname(global_config_noxfile)))

    @property
    def site_packages(self) -> Path:
        # Monkey-patch: deterministic, explicit, contributor-friendly
        paths = self._get_sysconfig_paths(Path(self.virtualenv.location))
        return Path(paths["purelib"])

    @property
    def python_version_info(self) -> version_info:
        out = typing.cast(str, self.py_quiet(
                  "-c", "import sys, json ; print(json.dumps(sys.version_info))"))
        return version_info(*json.loads(out.strip()))

    @property
    def python_version_nodot(self) -> str:
        out = typing.cast(str, self.py_quiet(
                  "-c", "from sys import version_info as v ; print(f'{v.major}{v.minor}')"))
        return out.strip()

    @property
    def python_implementation(self) -> str:
        out = typing.cast(str, self.py_quiet(
                  "-c", "import platform ; print(platform.python_implementation())"))
        return out.strip()

    @property
    def package_data(self) -> PackageData:
        return _get_package_data(self.root_dir)

    @property
    def PKG_PVER(self) -> str:
        return self.python_version_nodot

    @property
    def PKG_IMPL(self) -> str:
        # from packaging.tags.interpreter_name()
        out = typing.cast(str, self.py_quiet(
                  "-c", "import sys ; print(sys.implementation.name)"))
        name = out.strip()
        return packaging.tags.INTERPRETER_SHORT_NAMES.get(name) or name

# Attach helpers to Session class
nox.sessions.Session = Session  # type: ignore[misc] # noqa: E305
