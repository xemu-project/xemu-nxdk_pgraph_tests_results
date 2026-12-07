"""Helpers for parsing and ordering xemu version directory names.

Result directories are named after the xemu build that produced them:

* Official releases: ``xemu-0.8.139-aa54c34cae1c09410d74c69a44210a9867fe2d16``
  (legacy releases may include a branch name, e.g.
  ``xemu-0.8.103-master-ff1617d66468abd927f55f7082b3f53610ff26a4``).
* Pre-releases (development builds from master), which follow ``git describe``:
  ``xemu-0.8.139-33-g04ff7fb4a7-04ff7fb4a750496e311498550bfb8ce5f54b7534``
  meaning "33 commits after the 0.8.139 tag".
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterable

_PRERELEASE_RE = re.compile(
    r"^xemu-(\d+)\.(\d+)\.(\d+)-(\d+)-g([0-9a-fA-F]+)-([0-9a-fA-F]{7,40})$"
)
_RELEASE_RE = re.compile(r"^xemu-(\d+)\.(\d+)\.(\d+)(?:-.+)?$")


class XemuVersion(NamedTuple):
    """Parsed representation of an xemu results directory name."""

    name: str
    major: int
    minor: int
    patch: int
    # Number of commits after the release tag. Always 0 for official releases.
    build: int
    is_prerelease: bool

    @property
    def base_version(self) -> tuple[int, int, int]:
        return self.major, self.minor, self.patch

    @property
    def sort_key(self) -> tuple[int, int, int, int, str]:
        """Orders versions oldest to newest.

        A pre-release is newer than the release it was built on top of and older than the next release.
        """
        return self.major, self.minor, self.patch, self.build, self.name


def parse_xemu_version(name: str) -> XemuVersion | None:
    """Parses an xemu results directory name, returning None if it is not recognized."""
    match = _PRERELEASE_RE.match(name)
    if match:
        return XemuVersion(
            name=name,
            major=int(match.group(1)),
            minor=int(match.group(2)),
            patch=int(match.group(3)),
            build=int(match.group(4)),
            is_prerelease=True,
        )

    match = _RELEASE_RE.match(name)
    if match:
        return XemuVersion(
            name=name,
            major=int(match.group(1)),
            minor=int(match.group(2)),
            patch=int(match.group(3)),
            build=0,
            is_prerelease=False,
        )

    return None


def is_prerelease(name: str) -> bool:
    parsed = parse_xemu_version(name)
    return bool(parsed and parsed.is_prerelease)


def version_sort_key(name: str) -> tuple[int, int, int, int, str]:
    """Sort key that places unparseable names before all recognized versions."""
    parsed = parse_xemu_version(name)
    if not parsed:
        return 0, 0, 0, 0, name
    return parsed.sort_key


def find_latest_prerelease(names: Iterable[str]) -> str | None:
    """Returns the newest pre-release in `names`, or None if there are none."""
    prereleases = [
        parsed
        for parsed in (parse_xemu_version(name) for name in names)
        if parsed and parsed.is_prerelease
    ]
    if not prereleases:
        return None
    return max(prereleases, key=lambda v: v.sort_key).name


def find_latest_release(names: Iterable[str]) -> str | None:
    """Returns the newest official (non pre-release) version in `names`, or None if there are none."""
    releases = [
        parsed
        for parsed in (parse_xemu_version(name) for name in names)
        if parsed and not parsed.is_prerelease
    ]
    if not releases:
        return None
    return max(releases, key=lambda v: v.sort_key).name
