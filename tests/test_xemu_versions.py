from __future__ import annotations

import sys
from pathlib import Path

scripts_dir = str(Path(__file__).parent.parent / ".github" / "scripts")
if scripts_dir not in sys.path:
    sys.path.insert(0, scripts_dir)

from xemu_versions import (
    find_latest_prerelease,
    find_latest_release,
    is_prerelease,
    parse_xemu_version,
    version_sort_key,
)

RELEASE_138 = "xemu-0.8.138-bf817de2b0354b7afe5e70efcd4f9c53bc7d4c67"
RELEASE_139 = "xemu-0.8.139-aa54c34cae1c09410d74c69a44210a9867fe2d16"
LEGACY_RELEASE = "xemu-0.8.103-master-ff1617d66468abd927f55f7082b3f53610ff26a4"
PRE_139_27 = "xemu-0.8.139-27-g7632d78ea8-7632d78ea83ba3f0aa0eeeeae40a66b87714857a"
PRE_139_33 = "xemu-0.8.139-33-g04ff7fb4a7-04ff7fb4a750496e311498550bfb8ce5f54b7534"
PRE_139_100 = "xemu-0.8.139-100-g1111111111-1111111111111111111111111111111111111111"


def test_parse_prerelease() -> None:
    parsed = parse_xemu_version(PRE_139_33)
    assert parsed is not None
    assert parsed.is_prerelease
    assert parsed.base_version == (0, 8, 139)
    assert parsed.build == 33


def test_parse_release() -> None:
    for name in (RELEASE_139, LEGACY_RELEASE):
        parsed = parse_xemu_version(name)
        assert parsed is not None
        assert not parsed.is_prerelease
        assert parsed.build == 0

    assert not is_prerelease(RELEASE_139)
    assert is_prerelease(PRE_139_27)


def test_parse_unknown() -> None:
    assert parse_xemu_version("results") is None
    assert not is_prerelease("results")


def test_sort_orders_prereleases_after_their_release_by_build_number() -> None:
    names = [
        PRE_139_100,
        RELEASE_138,
        PRE_139_33,
        LEGACY_RELEASE,
        RELEASE_139,
        PRE_139_27,
    ]
    assert sorted(names, key=version_sort_key) == [
        LEGACY_RELEASE,
        RELEASE_138,
        RELEASE_139,
        PRE_139_27,
        PRE_139_33,
        PRE_139_100,
    ]


def test_find_latest() -> None:
    names = [RELEASE_138, RELEASE_139, PRE_139_27, PRE_139_100, PRE_139_33]
    assert find_latest_prerelease(names) == PRE_139_100
    assert find_latest_release(names) == RELEASE_139
    assert find_latest_prerelease([RELEASE_139]) is None
    assert find_latest_release([PRE_139_27]) is None
