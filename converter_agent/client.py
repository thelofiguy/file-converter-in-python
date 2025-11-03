from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import convertapi

from .config import Settings


class ConvertApiError(Exception):
    pass


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


class ConvertApiClient:
    """Thin, typed wrapper over convertapi Python SDK with retries and helpers."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # These attributes are supported by convertapi v1.x; for v2 we will adapt at runtime
        try:
            convertapi.api_credentials = settings.convert_api_secret
        except Exception:
            pass
        # Fallback for older/newer SDKs that use different attribute names
        try:
            if getattr(convertapi, "api_secret", None) is not None:
                convertapi.api_secret = settings.convert_api_secret
        except Exception:
            pass
        try:
            if settings.convert_api_base_url:
                convertapi.base_uri = settings.convert_api_base_url
        except Exception:
            pass
        try:
            convertapi.timeout = settings.convert_api_timeout_seconds
        except Exception:
            pass

    @retry(
        reraise=True,
        wait=wait_exponential(multiplier=1, min=1, max=10),
        stop=stop_after_attempt(3),
        retry=retry_if_exception_type(Exception),
    )
    def convert(self, to_format: str, params: Dict, *, from_format: str) -> convertapi.result.Result:
        try:
            return convertapi.convert(to_format, params, from_format=from_format)
        except Exception as exc:
            raise ConvertApiError(str(exc))

    def convert_file_to_dir(
        self,
        *,
        to_format: str,
        source: str | Path,
        from_format: str,
        out_dir: Path,
    ) -> List[Path]:
        _ensure_dir(out_dir)
        result = self.convert(to_format, {"File": str(source)}, from_format=from_format)
        paths = [Path(p) for p in result.save_files(str(out_dir))]
        return paths

    def convert_source_to_dir(
        self,
        *,
        to_format: str,
        source: str | Path,
        from_format: str,
        out_dir: Path,
    ) -> List[Path]:
        """Convert either a local file (File param) or URL (Url param)."""
        _ensure_dir(out_dir)
        params = {"File": str(source)}
        if isinstance(source, str) and (source.startswith("http://") or source.startswith("https://")):
            params = {"Url": source}
        result = self.convert(to_format, params, from_format=from_format)
        return [Path(p) for p in result.save_files(str(out_dir))]

    # PDF helpers
    def pdf_merge(self, files: Iterable[str | Path], out_dir: Path) -> List[Path]:
        _ensure_dir(out_dir)
        params = {"Files": [str(p) for p in files]}
        result = self.convert("merge", params, from_format="pdf")
        return [Path(p) for p in result.save_files(str(out_dir))]

    def pdf_compress(self, source: str | Path, out_dir: Path) -> List[Path]:
        _ensure_dir(out_dir)
        result = self.convert("compress", {"File": str(source)}, from_format="pdf")
        return [Path(p) for p in result.save_files(str(out_dir))]

    def pdf_split_custom(self, source: str | Path, custom_range: str, out_dir: Path) -> List[Path]:
        _ensure_dir(out_dir)
        params = {"File": str(source), "SplitByCustomRange": custom_range}
        result = self.convert("split", params, from_format="pdf")
        return [Path(p) for p in result.save_files(str(out_dir))]

    def pdf_watermark_overlay(
        self, *, source_pdf: str | Path, overlay_pdf: str | Path, out_dir: Path
    ) -> List[Path]:
        _ensure_dir(out_dir)
        params = {"File": str(source_pdf), "OverlayFile": str(overlay_pdf)}
        result = self.convert("watermark-overlay", params, from_format="pdf")
        return [Path(p) for p in result.save_files(str(out_dir))]

    # Images helpers
    def images_join(self, files: Iterable[str | Path], out_dir: Path) -> List[Path]:
        _ensure_dir(out_dir)
        params = {"Files": [str(p) for p in files]}
        result = self.convert("join", params, from_format="images")
        return [Path(p) for p in result.save_files(str(out_dir))]


