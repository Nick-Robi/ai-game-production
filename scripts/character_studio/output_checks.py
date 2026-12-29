from pathlib import Path
from typing import Any, Callable


def output_stamp(path: Path) -> tuple[int, int, int] | None:
    if not path.is_file():
        return None
    stat = path.stat()
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


def require_updated(path: Path, before: tuple[int, int, int] | None) -> None:
    stamp = output_stamp(path)
    if stamp is None or stamp == before or stamp[-1] <= 0:
        raise RuntimeError(f"Missing, empty or stale Blender output: {path}")


def write_checked(operator: Callable[..., Any], path: Path, **options: Any) -> None:
    before = output_stamp(path)
    result = operator(filepath=str(path), **options)
    if not result or "FINISHED" not in result:
        raise RuntimeError(f"Blender operation failed for {path}: {result}")
    require_updated(path, before)
