from __future__ import annotations

import subprocess
import sys
from pathlib import Path

scripts_dir = str(Path(__file__).parent.parent / ".github" / "scripts")
if scripts_dir not in sys.path:
    sys.path.insert(0, scripts_dir)

from remove_imported_images import find_imported_images, remove_imported_images


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo).decode().strip()


def _write(repo: Path, rel_path: str, content: bytes) -> None:
    path = repo / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    return repo


V1_IMAGE = "results/xemu-1/Linux/vk_Mesa_(LLVM 20,_256 bits)/suite/Test.png"
V1_JSON = "results/xemu-1/Linux/vk_Mesa_(LLVM 20,_256 bits)/results.json"
V2_IMAGE = "results/xemu-2/Linux/gl/suite/Test.png"


def test_removes_only_images_present_at_imported_commit(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write(repo, V1_IMAGE, b"\x89PNG v1")
    _write(repo, V1_JSON, b"{}")
    imported = _commit(repo, "v1 results")

    # Results committed after the import must survive.
    _write(repo, V2_IMAGE, b"\x89PNG v2")
    _commit(repo, "v2 results")

    removed = remove_imported_images(str(repo), imported, "results")

    assert removed == [V1_IMAGE]
    assert not (repo / V1_IMAGE).exists()
    assert (repo / V1_JSON).exists()
    assert (repo / V2_IMAGE).exists()
    staged = _git(repo, "diff", "--cached", "--name-only", "-z").split("\0")
    assert [p for p in staged if p] == [V1_IMAGE]


def test_keeps_images_changed_after_import(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write(repo, V1_IMAGE, b"\x89PNG original")
    imported = _commit(repo, "v1 results")

    _write(repo, V1_IMAGE, b"\x89PNG resubmitted")
    _commit(repo, "v1 results resubmitted")

    assert find_imported_images(str(repo), imported, "results") == []


def test_already_removed_images_are_ignored(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write(repo, V1_IMAGE, b"\x89PNG v1")
    _write(repo, V1_JSON, b"{}")
    imported = _commit(repo, "v1 results")

    # Another run already removed the images.
    _git(repo, "rm", "-q", V1_IMAGE)
    _commit(repo, "Remove processed result images")

    assert remove_imported_images(str(repo), imported, "results") == []
    assert _git(repo, "status", "--porcelain") == ""
