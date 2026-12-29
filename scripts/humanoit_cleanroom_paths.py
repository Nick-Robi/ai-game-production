from __future__ import annotations

import os
from pathlib import Path, PureWindowsPath
import time


def _within(path: Path, root: Path) -> bool:
    if path.is_relative_to(root):
        return True
    return root.exists() and any(p.exists() and p.samefile(root) for p in (path, *path.parents))


def _check_path(root: Path, rel: str) -> Path:
    path = root
    for part in rel.split("/"):
        path /= part
        if (not part or "\\" in part or ":" in part or part.endswith((".", " ")) or PureWindowsPath(part).is_reserved()
                or path.is_symlink() or path.is_junction()):
            raise ValueError(f"Unsafe clean-room path: {rel}")
    return path

def _files(directory: Path, managed=False):
    for path in directory.iterdir():
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Linked clean-room entry: {path}")
        if path.is_dir():
            if managed and not any(path.iterdir()):
                raise ValueError(f"Unexpected empty directory: {path}")
            yield from _files(path, managed)
        elif path.is_file() and (not managed or path.stat().st_nlink == 1):
            yield path
        else:
            raise ValueError(f"Invalid clean-room entry: {path}")


def _move_tree(source: Path, target: Path, identity: os.stat_result) -> None:
    for attempt in range(5):
        if os.path.lexists(target):
            raise FileExistsError(target)
        if not os.path.samestat(source.lstat(), identity):
            raise OSError(f"Directory changed during extraction: {source}")
        try:
            source.rename(target)
            return
        except OSError as exc:
            if (getattr(exc, "winerror", None) not in {5, 32, 33} or attempt == 4
                    or os.path.lexists(target) or not os.path.lexists(source)):
                raise
            time.sleep(0.025 * 2 ** attempt)
