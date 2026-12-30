"""Local log locations are derived from the host root and the canonical Source."""

from hashlib import sha256
from pathlib import Path

from blind_fate import InvalidError, Source

from .codec import Codec
from .contracts import StorageError


def _directory(root: Path, name: str) -> Path:
    path = root / name
    if path.is_symlink() or path.resolve() != path:
        raise OSError("unsafe log directory")
    path.mkdir(exist_ok=True)
    return path


def _file(root: Path, directory: str, name: str) -> Path:
    logs = _directory(root.resolve(strict=True), "logs")
    path = _directory(logs, directory) / name
    if path.is_symlink() or path.resolve() != path:
        raise OSError("unsafe log file")
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise OSError("unsafe log file")
    return path


def development_path(root: Path) -> Path:
    return _file(root, "development", "blind-fate.log")


def progress_path(root: Path, source: Source) -> Path:
    # Use the full source identity. The saved configuration still checks revision and value limits.
    name = sha256(Codec(()).encode(source)).hexdigest()
    try:
        return _file(root, "progress", name + ".sqlite3")
    except (OSError, RuntimeError) as error:
        raise StorageError("journal_open") from error


def check_path(root: Path, path: Path) -> None:
    directory = root.resolve() / "logs" / "development"
    if path.resolve().is_relative_to(directory.resolve()):
        raise InvalidError("invalid_configuration")
