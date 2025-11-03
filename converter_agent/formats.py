from __future__ import annotations

from pathlib import Path


EXT_TO_FROM_FORMAT = {
    ".docx": "docx",
    ".doc": "doc",
    ".pptx": "pptx",
    ".ppt": "ppt",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".jpg": "jpg",
    ".jpeg": "jpeg",
    ".png": "png",
    ".svg": "svg",
    ".webp": "webp",
    ".heic": "heic",
    ".heif": "heif",
    ".ico": "ico",
    ".pdf": "pdf",
}


def is_url(value: str) -> bool:
    lower = value.lower()
    return lower.startswith("http://") or lower.startswith("https://")


def infer_from_format(source: str | Path, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    if isinstance(source, Path):
        suffix = source.suffix.lower()
        if suffix in EXT_TO_FROM_FORMAT:
            return EXT_TO_FROM_FORMAT[suffix]
    else:
        if is_url(source):
            return "web"
        suffix = Path(source).suffix.lower()
        if suffix in EXT_TO_FROM_FORMAT:
            return EXT_TO_FROM_FORMAT[suffix]
    raise ValueError(f"Cannot infer from_format for source: {source}")


SUPPORTED_TO_FORMATS_GENERIC = {
    # documents/images → target formats
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "svg",
    "webp",
    "docx",
}


