from __future__ import annotations

from pathlib import Path
from typing import Iterable, Iterator, Set

from .formats import EXT_TO_FROM_FORMAT


def iter_input_paths(inputs: Iterable[str | Path]) -> Iterator[Path]:
    for item in inputs:
        path = Path(item)
        if path.exists():
            yield path


def gather_files(
    inputs: Iterable[str | Path], *, recursive: bool, exts: Set[str] | None = None
) -> Iterator[Path]:
    if exts is None:
        exts = set(EXT_TO_FROM_FORMAT.keys())
    for path in iter_input_paths(inputs):
        if path.is_file():
            if path.suffix.lower() in exts:
                yield path
        elif path.is_dir():
            pattern = "**/*" if recursive else "*"
            for p in path.glob(pattern):
                if p.is_file() and p.suffix.lower() in exts:
                    yield p


def ensure_out_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


