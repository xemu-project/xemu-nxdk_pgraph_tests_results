#!/usr/bin/env python3
"""Permanently removes the results for selected xemu versions from the repository's history.

Results for a version live in several places:

* ``results/<version>`` on ``main`` (images are removed after processing but remain in history)
* ``results/<version>``, ``compare-results/<version>``, ``.github/site/results/<version>`` and
  ``.github/site/compare/<version>`` on ``github_pages``
* the ``archive/<version>`` branch

This script clones the repository, deletes the matching archive branches, rewrites every remaining branch and
tag with git-filter-repo to drop any path with a ``<version>`` component, verifies that nothing else changed,
and (with ``--push``) atomically force-pushes the result using leases so that a concurrent push aborts the purge
instead of being lost.
"""

from __future__ import annotations

import argparse
import fnmatch
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from xemu_versions import parse_xemu_version, version_sort_key

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

logger = logging.getLogger(__name__)

ARCHIVE_PREFIX = "refs/heads/archive/"
# Branches whose `results/` directory is used to discover versions.
RESULTS_BRANCHES = ("main", "github_pages")
# Restrict version names to characters that are safe to embed in regexes, globs and refnames.
SAFE_VERSION_RE = re.compile(r"^xemu-[A-Za-z0-9._-]+$")

SELECTION_OLD_PRERELEASES = "old-prereleases"
SELECTION_SUPERSEDED_PRERELEASES = "superseded-prereleases"
SELECTION_ALL_PRERELEASES = "all-prereleases"
SELECTION_NONE = "none"
SELECTIONS = (
    SELECTION_OLD_PRERELEASES,
    SELECTION_SUPERSEDED_PRERELEASES,
    SELECTION_ALL_PRERELEASES,
    SELECTION_NONE,
)


class PurgeError(Exception):
    pass


def git(*args: str, cwd: str | Path) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def split_patterns(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item for item in re.split(r"[\s,]+", raw) if item]


def select_versions(
    known_versions: Iterable[str], selection: str, patterns: Sequence[str] = ()
) -> list[str]:
    """Returns the sorted list of versions to purge.

    Args:
        known_versions: Every version present anywhere in the repository.
        selection: One of SELECTIONS, choosing a set of pre-releases to purge.
        patterns: Additional version names or fnmatch-style globs to purge. Each must match at least one version.
    """
    if selection not in SELECTIONS:
        msg = f"Unknown selection {selection!r}"
        raise PurgeError(msg)

    known = sorted(set(known_versions), key=version_sort_key)
    parsed = [v for v in (parse_xemu_version(name) for name in known) if v]
    prereleases = [v for v in parsed if v.is_prerelease]
    releases = [v for v in parsed if not v.is_prerelease]

    selected: set[str] = set()
    if selection == SELECTION_ALL_PRERELEASES:
        selected.update(v.name for v in prereleases)
    elif selection == SELECTION_OLD_PRERELEASES and prereleases:
        newest = max(prereleases, key=lambda v: v.sort_key)
        selected.update(v.name for v in prereleases if v != newest)
    elif selection == SELECTION_SUPERSEDED_PRERELEASES and releases:
        newest_release = max(releases, key=lambda v: v.sort_key)
        selected.update(
            v.name for v in prereleases if v.base_version < newest_release.base_version
        )

    for pattern in patterns:
        matches = [name for name in known if fnmatch.fnmatchcase(name, pattern)]
        if not matches:
            msg = f"Pattern {pattern!r} does not match any known version"
            raise PurgeError(msg)
        selected.update(matches)

    for name in selected:
        if not SAFE_VERSION_RE.match(name):
            msg = f"Refusing to purge version with unexpected characters: {name!r}"
            raise PurgeError(msg)

    return sorted(selected, key=version_sort_key)


def build_path_regex(versions: Sequence[str]) -> str:
    """Builds a regex matching any path that has one of `versions` as a complete component."""
    alternatives = "|".join(re.escape(v) for v in versions)
    return f"(^|/)({alternatives})(/|$)"


def list_refs(repo: Path) -> dict[str, str]:
    output = git(
        "for-each-ref",
        "--format=%(objectname) %(refname)",
        "refs/heads",
        "refs/tags",
        cwd=repo,
    )
    refs = {}
    for line in output.splitlines():
        sha, ref = line.split(" ", 1)
        refs[ref] = sha
    return refs


def list_result_dirs(repo: Path, rev: str) -> set[str]:
    try:
        output = git("ls-tree", "-d", "--name-only", f"{rev}:results", cwd=repo)
    except subprocess.CalledProcessError:
        return set()
    return {line for line in output.splitlines() if line}


def discover_versions(repo: Path) -> set[str]:
    refs = list_refs(repo)
    versions: set[str] = set()
    for branch in RESULTS_BRANCHES:
        if f"refs/heads/{branch}" in refs:
            versions.update(
                d for d in list_result_dirs(repo, branch) if d.startswith("xemu-")
            )
    versions.update(
        ref.removeprefix(ARCHIVE_PREFIX)
        for ref in refs
        if ref.startswith(ARCHIVE_PREFIX)
    )
    return versions


def pack_size_kib(repo: Path) -> int:
    for line in git("count-objects", "-v", cwd=repo).splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "size-pack":
            return int(value.strip())
    return 0


def find_filter_repo() -> list[str]:
    tool = shutil.which("git-filter-repo")
    if not tool:
        candidate = Path(sys.executable).parent / "git-filter-repo"
        if candidate.is_file():
            tool = str(candidate)
    if not tool:
        msg = "git-filter-repo is not installed (pip install git-filter-repo)"
        raise PurgeError(msg)
    return [sys.executable, tool]


class PurgeResult(NamedTuple):
    versions: list[str]
    updated_refs: dict[str, tuple[str, str]]
    deleted_refs: dict[str, str]
    size_before_kib: int
    size_after_kib: int


def rewrite_history(repo: Path, versions: Sequence[str]) -> PurgeResult:
    """Removes `versions` from every ref in the (bare) clone at `repo`."""
    refs_before = list_refs(repo)
    size_before = pack_size_kib(repo)
    dirs_before = {
        branch: list_result_dirs(repo, branch) for branch in RESULTS_BRANCHES
    }

    for version in versions:
        ref = f"{ARCHIVE_PREFIX}{version}"
        if ref in refs_before:
            git("update-ref", "-d", ref, refs_before[ref], cwd=repo)

    subprocess.check_call(
        [
            *find_filter_repo(),
            "--force",
            "--quiet",
            "--invert-paths",
            "--path-regex",
            build_path_regex(versions),
        ],
        cwd=repo,
    )

    refs_after = list_refs(repo)
    updated = {
        ref: (old, refs_after[ref])
        for ref, old in refs_before.items()
        if ref in refs_after and refs_after[ref] != old
    }
    deleted = {ref: old for ref, old in refs_before.items() if ref not in refs_after}

    purged = set(versions)
    for branch in RESULTS_BRANCHES:
        if not dirs_before[branch]:
            continue
        if f"refs/heads/{branch}" not in refs_after:
            msg = f"Rewrite unexpectedly removed branch {branch}"
            raise PurgeError(msg)
        expected = dirs_before[branch] - purged
        actual = list_result_dirs(repo, branch)
        if actual != expected:
            msg = (
                f"Rewrite of {branch} changed unexpected results directories: "
                f"missing={sorted(expected - actual)} extra={sorted(actual - expected)}"
            )
            raise PurgeError(msg)

    unexpected_deletions = [
        ref for ref in deleted if ref.removeprefix(ARCHIVE_PREFIX) not in purged
    ]
    if unexpected_deletions:
        msg = f"Rewrite unexpectedly removed refs: {unexpected_deletions}"
        raise PurgeError(msg)

    git("reflog", "expire", "--expire=now", "--all", cwd=repo)
    git("gc", "--prune=now", "--quiet", cwd=repo)

    return PurgeResult(
        versions=list(versions),
        updated_refs=updated,
        deleted_refs=deleted,
        size_before_kib=size_before,
        size_after_kib=pack_size_kib(repo),
    )


def push_changes(repo: Path, remote_url: str, result: PurgeResult) -> None:
    """Atomically pushes rewritten and deleted refs, failing if any remote ref moved since the clone."""
    args = ["push", "--atomic", "--no-verify", remote_url]
    refspecs = []
    for ref, (old, new) in sorted(result.updated_refs.items()):
        args.append(f"--force-with-lease={ref}:{old}")
        refspecs.append(f"{new}:{ref}")
    for ref, old in sorted(result.deleted_refs.items()):
        args.append(f"--force-with-lease={ref}:{old}")
        refspecs.append(f":{ref}")
    if not refspecs:
        logger.info("Nothing to push.")
        return
    subprocess.check_call(["git", *args, *refspecs], cwd=repo)


def format_summary(result: PurgeResult, *, pushed: bool) -> str:
    def mib(kib: int) -> str:
        return f"{kib / 1024:.1f} MiB"

    lines = [
        "## Purge results" + ("" if pushed else " (dry run)"),
        "",
        f"Pack size: {mib(result.size_before_kib)} -> {mib(result.size_after_kib)}",
        "",
        f"### Versions purged ({len(result.versions)})",
        *[f"- `{v}`" for v in result.versions],
        "",
        f"### Refs rewritten ({len(result.updated_refs)})",
        *[f"- `{ref}`" for ref in sorted(result.updated_refs)],
        "",
        f"### Refs deleted ({len(result.deleted_refs)})",
        *[f"- `{ref}`" for ref in sorted(result.deleted_refs)],
        "",
    ]
    if not pushed:
        lines.append("Nothing was pushed. Re-run with dry run disabled to apply.")
    return "\n".join(lines) + "\n"


def _write_github_output(name: str, value: str) -> None:
    output_file = os.environ.get("GITHUB_OUTPUT")
    if output_file:
        with open(output_file, "a") as outfile:
            outfile.write(f"{name}={value}\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Permanently removes the results for selected xemu versions from git history."
    )
    parser.add_argument(
        "--repo-url", required=True, help="URL of the repository to purge"
    )
    parser.add_argument(
        "--work-dir",
        required=True,
        help="Directory for the temporary bare clone (must not exist)",
    )
    parser.add_argument(
        "--selection",
        choices=SELECTIONS,
        default=SELECTION_OLD_PRERELEASES,
        help=(
            f"{SELECTION_OLD_PRERELEASES}: every pre-release except the newest. "
            f"{SELECTION_SUPERSEDED_PRERELEASES}: pre-releases based on a version older than the newest release. "
            f"{SELECTION_ALL_PRERELEASES}: every pre-release. "
            f"{SELECTION_NONE}: only versions given via --versions."
        ),
    )
    parser.add_argument(
        "--versions",
        default="",
        help="Additional version names or glob patterns to purge, separated by spaces or commas",
    )
    parser.add_argument(
        "--push",
        action="store_true",
        help="Push the rewritten history (otherwise a dry run)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO)

    work_dir = Path(args.work_dir)
    if work_dir.exists():
        logger.error("Work dir %s already exists", work_dir)
        return 1

    try:
        subprocess.check_call(
            ["git", "clone", "--bare", "--quiet", args.repo_url, str(work_dir)]
        )
        known = discover_versions(work_dir)
        versions = select_versions(known, args.selection, split_patterns(args.versions))
        if not versions:
            logger.info("No versions selected for purging.")
            _write_github_output("pushed", "false")
            return 0

        logger.info(
            "Purging %d version(s):\n  %s", len(versions), "\n  ".join(versions)
        )
        result = rewrite_history(work_dir, versions)
        if args.push:
            push_changes(work_dir, args.repo_url, result)
    except (PurgeError, subprocess.CalledProcessError) as err:
        logger.error("%s", err)
        return 1

    summary = format_summary(result, pushed=args.push)
    print(summary)
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a") as outfile:
            outfile.write(summary)
    _write_github_output("pushed", "true" if args.push else "false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
