from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

scripts_dir = str(Path(__file__).parent.parent / ".github" / "scripts")
if scripts_dir not in sys.path:
    sys.path.insert(0, scripts_dir)

import purge_results
from purge_results import (
    PurgeError,
    build_path_regex,
    select_versions,
    split_patterns,
)

RELEASE_138 = "xemu-0.8.138-bf817de2b0354b7afe5e70efcd4f9c53bc7d4c67"
RELEASE_139 = "xemu-0.8.139-aa54c34cae1c09410d74c69a44210a9867fe2d16"
PRE_138_5 = "xemu-0.8.138-5-g2222222222-2222222222222222222222222222222222222222"
PRE_139_27 = "xemu-0.8.139-27-g7632d78ea8-7632d78ea83ba3f0aa0eeeeae40a66b87714857a"
PRE_139_33 = "xemu-0.8.139-33-g04ff7fb4a7-04ff7fb4a750496e311498550bfb8ce5f54b7534"

ALL_VERSIONS = [RELEASE_138, RELEASE_139, PRE_138_5, PRE_139_27, PRE_139_33]


def test_select_old_prereleases_keeps_newest() -> None:
    assert select_versions(ALL_VERSIONS, "old-prereleases") == [PRE_138_5, PRE_139_27]


def test_select_superseded_prereleases() -> None:
    assert select_versions(ALL_VERSIONS, "superseded-prereleases") == [PRE_138_5]


def test_select_all_prereleases() -> None:
    assert select_versions(ALL_VERSIONS, "all-prereleases") == [
        PRE_138_5,
        PRE_139_27,
        PRE_139_33,
    ]


def test_select_none_with_patterns() -> None:
    assert select_versions(ALL_VERSIONS, "none") == []
    assert select_versions(ALL_VERSIONS, "none", ["xemu-0.8.138-*"]) == [
        RELEASE_138,
        PRE_138_5,
    ]
    assert select_versions(ALL_VERSIONS, "old-prereleases", [RELEASE_138]) == [
        RELEASE_138,
        PRE_138_5,
        PRE_139_27,
    ]


def test_select_rejects_unmatched_pattern() -> None:
    with pytest.raises(PurgeError):
        select_versions(ALL_VERSIONS, "none", ["xemu-9.9.9-*"])


def test_select_rejects_unknown_selection() -> None:
    with pytest.raises(PurgeError):
        select_versions(ALL_VERSIONS, "bogus")


def test_select_rejects_unsafe_names() -> None:
    with pytest.raises(PurgeError):
        select_versions(["xemu-0.8.1-[abc]"], "none", ["xemu-0.8.1-?abc?"])


def test_split_patterns() -> None:
    assert split_patterns("") == []
    assert split_patterns(" a, b\nc ,,") == ["a", "b", "c"]


def test_build_path_regex_matches_whole_components_only() -> None:
    import re

    regex = re.compile(build_path_regex([PRE_139_27]))
    assert regex.search(f"results/{PRE_139_27}/Linux/x.png")
    assert regex.search(f".github/site/compare/{PRE_139_27}/index.html")
    assert regex.search(f"compare-results/{PRE_139_27}")
    assert not regex.search(f"results/{PRE_139_27}-other/x.png")
    assert not regex.search(f"results/{RELEASE_139}/x.png")


# --- End to end -----------------------------------------------------------------------------------------------------


def _has_filter_repo() -> bool:
    try:
        purge_results.find_filter_repo()
    except PurgeError:
        return False
    return True


requires_tools = pytest.mark.skipif(
    shutil.which("git") is None or not _has_filter_repo(),
    reason="git and git-filter-repo are required",
)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


@pytest.fixture
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty_config = tmp_path / "gitconfig"
    empty_config.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for prefix in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{prefix}_NAME", "Test")
        monkeypatch.setenv(f"{prefix}_EMAIL", "test@example.com")


def _make_origin(tmp_path: Path) -> Path:
    """Builds an origin repository resembling the real layout."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))

    work = tmp_path / "work"
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))

    # main: each run lands in its own commit, then images are removed.
    for version in (RELEASE_139, PRE_139_27, PRE_139_33):
        _write(work / "results" / version / "Linux" / "summary.json", version)
        _write(work / "results" / version / "Linux" / "image.png", f"png {version}")
        _git(work, "add", "-A")
        _git(work, "commit", "--quiet", "-m", f"Add results for {version}")
        if version == RELEASE_139:
            _git(work, "tag", "scripts-v1")
    for png in (work / "results").rglob("*.png"):
        png.unlink()
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "Remove processed result images")
    _git(work, "push", "--quiet", str(origin), "main", "scripts-v1")

    # github_pages: results plus generated site content.
    _git(work, "checkout", "--quiet", "--orphan", "github_pages")
    _git(work, "rm", "-r", "--quiet", "--cached", ".")
    shutil.rmtree(work / "results")
    for version in (RELEASE_139, PRE_139_27, PRE_139_33):
        _write(work / "results" / version / "Linux" / "image.png", f"png {version}")
        _write(work / "compare-results" / version / "Linux" / "diff.png", version)
        _write(work / ".github" / "site" / "results" / version / "index.html", version)
        _write(work / ".github" / "site" / "compare" / version / "index.html", version)
    _write(work / ".github" / "site" / "index.html", "index")
    _git(work, "add", "-A")
    _git(work, "commit", "--quiet", "-m", "Update site")
    _git(work, "push", "--quiet", str(origin), "github_pages")

    # Archive branches.
    for version in (RELEASE_139, PRE_139_27, PRE_139_33):
        _git(work, "checkout", "--quiet", "--orphan", f"archive/{version}")
        _git(work, "rm", "-r", "--quiet", "--cached", ".")
        shutil.rmtree(work / "results", ignore_errors=True)
        shutil.rmtree(work / "compare-results", ignore_errors=True)
        shutil.rmtree(work / ".github", ignore_errors=True)
        _write(work / "results" / version / "Linux" / "image.png", f"png {version}")
        _git(work, "add", "-A")
        _git(work, "commit", "--quiet", "-m", f"Archive {version}")
        _git(work, "push", "--quiet", str(origin), f"archive/{version}")

    return origin


def _all_paths(repo: Path) -> set[str]:
    output = _git(repo, "log", "--all", "--format=", "--name-only")
    return {line for line in output.splitlines() if line}


def _refs(repo: Path) -> dict[str, str]:
    output = _git(repo, "for-each-ref", "--format=%(refname) %(objectname)")
    return dict(line.split(" ") for line in output.splitlines())


@requires_tools
@pytest.mark.usefixtures("isolated_git")
def test_purge_dry_run_does_not_modify_origin(tmp_path: Path) -> None:
    origin = _make_origin(tmp_path)
    refs_before = _refs(origin)

    ret = purge_results.main(
        [
            "--repo-url",
            str(origin),
            "--work-dir",
            str(tmp_path / "purge"),
            "--selection",
            "old-prereleases",
        ]
    )

    assert ret == 0
    assert _refs(origin) == refs_before


@requires_tools
@pytest.mark.usefixtures("isolated_git")
def test_purge_removes_version_from_all_history(tmp_path: Path) -> None:
    origin = _make_origin(tmp_path)
    refs_before = _refs(origin)
    purged_blob = _git(
        origin, "rev-parse", f"github_pages:results/{PRE_139_27}/Linux/image.png"
    )

    ret = purge_results.main(
        [
            "--repo-url",
            str(origin),
            "--work-dir",
            str(tmp_path / "purge"),
            "--selection",
            "old-prereleases",
            "--push",
        ]
    )
    assert ret == 0

    refs_after = _refs(origin)
    assert f"refs/heads/archive/{PRE_139_27}" not in refs_after
    # Untouched archive branches keep their exact commits.
    for version in (RELEASE_139, PRE_139_33):
        ref = f"refs/heads/archive/{version}"
        assert refs_after[ref] == refs_before[ref]
    assert refs_after["refs/heads/main"] != refs_before["refs/heads/main"]
    assert (
        refs_after["refs/heads/github_pages"] != refs_before["refs/heads/github_pages"]
    )
    # The tag predates the purged run, so its commit is unchanged.
    assert refs_after["refs/tags/scripts-v1"] == refs_before["refs/tags/scripts-v1"]

    paths = _all_paths(origin)
    assert not [p for p in paths if PRE_139_27 in p]
    assert any(PRE_139_33 in p for p in paths)
    assert any(RELEASE_139 in p for p in paths)
    assert _git(
        origin, "ls-tree", "--name-only", "main:results"
    ).splitlines() == sorted([RELEASE_139, PRE_139_33])
    # The commit that only added the purged run is dropped.
    assert f"Add results for {PRE_139_27}" not in _git(
        origin, "log", "--format=%s", "main"
    )

    _git(origin, "reflog", "expire", "--expire=now", "--all")
    _git(origin, "gc", "--quiet", "--prune=now")
    missing = subprocess.run(
        ["git", "cat-file", "-e", purged_blob], cwd=origin, check=False
    )
    assert missing.returncode != 0


@requires_tools
@pytest.mark.usefixtures("isolated_git")
def test_purge_aborts_if_origin_moved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origin = _make_origin(tmp_path)
    real_rewrite = purge_results.rewrite_history

    def rewrite_then_race(repo: Path, versions: list[str]) -> purge_results.PurgeResult:
        result = real_rewrite(repo, versions)
        # Simulate another workflow pushing to main while the purge was running.
        racer = tmp_path / "racer"
        _git(tmp_path, "clone", "--quiet", "-b", "main", str(origin), str(racer))
        _write(racer / "new.txt", "new")
        _git(racer, "add", "-A")
        _git(racer, "commit", "--quiet", "-m", "Concurrent change")
        _git(racer, "push", "--quiet", "origin", "main")
        return result

    monkeypatch.setattr(purge_results, "rewrite_history", rewrite_then_race)
    refs_before_purge = _refs(origin)

    ret = purge_results.main(
        [
            "--repo-url",
            str(origin),
            "--work-dir",
            str(tmp_path / "purge"),
            "--selection",
            "old-prereleases",
            "--push",
        ]
    )

    assert ret == 1
    refs_after = _refs(origin)
    # The atomic push must not have deleted the archive branch or rewritten github_pages.
    assert f"refs/heads/archive/{PRE_139_27}" in refs_after
    assert (
        refs_after["refs/heads/github_pages"]
        == refs_before_purge["refs/heads/github_pages"]
    )
