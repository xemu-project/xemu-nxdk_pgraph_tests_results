#!/usr/bin/env python3
"""Removes result images from the main branch once they have been published to github_pages.

Only images that the publishing run actually imported are removed: an image is deleted from the working tree only if
it is identical (same blob) at the imported commit and at HEAD. Images added or changed by commits that landed on main
after the import are left in place so that the run that imports them can still publish them.
"""

from __future__ import annotations

import argparse
import subprocess
import sys

IMAGE_SUFFIX = ".png"


def list_image_blobs(repo_dir: str, ref: str, results_dir: str) -> dict[str, str]:
    """Returns a map of image path to blob id for every image under results_dir at the given ref."""
    output = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", ref, "--", results_dir],
        cwd=repo_dir,
    ).decode("utf-8")

    blobs: dict[str, str] = {}
    for entry in output.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        _mode, obj_type, obj_id = meta.split()
        if obj_type == "blob" and path.lower().endswith(IMAGE_SUFFIX):
            blobs[path] = obj_id
    return blobs


def find_imported_images(
    repo_dir: str, imported_ref: str, results_dir: str
) -> list[str]:
    """Returns the images at HEAD that are unchanged since imported_ref."""
    imported = list_image_blobs(repo_dir, imported_ref, results_dir)
    current = list_image_blobs(repo_dir, "HEAD", results_dir)
    return sorted(path for path, blob in current.items() if imported.get(path) == blob)


def remove_imported_images(
    repo_dir: str, imported_ref: str, results_dir: str
) -> list[str]:
    """Removes images that were imported at imported_ref from the index and working tree."""
    paths = find_imported_images(repo_dir, imported_ref, results_dir)
    if paths:
        subprocess.run(
            ["git", "rm", "--quiet", "--pathspec-from-file=-", "--pathspec-file-nul"],
            cwd=repo_dir,
            input="\0".join(paths).encode("utf-8"),
            check=True,
        )
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--imported-ref",
        required=True,
        help="The commit of main whose results were imported and published",
    )
    parser.add_argument(
        "--results-dir",
        default="results",
        help="Results directory within the repository",
    )
    parser.add_argument(
        "--repo-dir", default=".", help="Path to the main branch checkout"
    )
    args = parser.parse_args()

    removed = remove_imported_images(args.repo_dir, args.imported_ref, args.results_dir)
    print(f"Removed {len(removed)} imported image(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
