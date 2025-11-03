from __future__ import annotations

import concurrent.futures as futures
from pathlib import Path
from typing import Iterable, List, Optional

import typer
from rich.console import Console
from rich.progress import Progress, BarColumn, TimeElapsedColumn, TimeRemainingColumn

from .client import ConvertApiClient, ConvertApiError
from .config import get_settings
from .formats import infer_from_format, is_url
from .fs import gather_files, ensure_out_dir


console = Console()
app = typer.Typer(help="Converter Agent CLI")

convert_app = typer.Typer(help="Generic conversions")
pdf_app = typer.Typer(help="PDF operations")
image_app = typer.Typer(help="Image operations")

app.add_typer(convert_app, name="convert")
app.add_typer(pdf_app, name="pdf")
app.add_typer(image_app, name="image")


def _client() -> ConvertApiClient:
    return ConvertApiClient(get_settings())


def _resolve_sources(sources: List[str | Path], recursive: bool) -> List[str | Path]:
    resolved: List[str | Path] = []
    file_like: List[Path] = list(gather_files(sources, recursive=recursive))
    resolved.extend(file_like)
    # include raw URLs
    for src in sources:
        if isinstance(src, str) and is_url(src):
            resolved.append(src)
    # include files explicitly passed that might not match extensions map
    for src in sources:
        p = Path(src)
        if p.exists() and p.is_file() and p not in file_like:
            resolved.append(p)
    if not resolved:
        raise typer.BadParameter("No input files or URLs found.")
    return resolved


@convert_app.command("to")
def convert_to(
    to: str = typer.Argument(..., help="Target format, e.g. pdf, png, jpg, svg, webp, docx"),
    sources: List[str] = typer.Argument(..., help="Files, directories, or URLs"),
    from_format: Optional[str] = typer.Option(None, "--from-format", "-f", help="Override inferred source format"),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o", help="Output directory"),
    recursive: bool = typer.Option(False, "--recursive", "-r", help="Recurse into directories"),
    concurrency: int = typer.Option(None, "--concurrency", "-c", help="Max concurrent conversions, defaults to env"),
):
    """Convert files/URLs to a target format."""
    settings = get_settings()
    if concurrency is None:
        concurrency = settings.default_concurrency
    ensure_out_dir(out_dir)

    client = _client()
    resolved = _resolve_sources(sources, recursive)

    tasks: List[tuple[str | Path, str]] = []
    for src in resolved:
        try:
            ff = infer_from_format(src, explicit=from_format)
            tasks.append((src, ff))
        except Exception as exc:
            console.print(f"[yellow]Skipping {src}: {exc}")

    if not tasks:
        raise typer.BadParameter("No convertible sources detected.")

    progress = Progress(
        "{task.description}", BarColumn(), "[progress.percentage]{task.percentage:>3.0f}%",
        TimeElapsedColumn(), TimeRemainingColumn(), transient=False
    )
    results: List[Path] = []
    errors: List[str] = []

    with progress:
        task_id = progress.add_task("Converting", total=len(tasks))
        with futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            fut_to_src = {
                pool.submit(_convert_single, client, to, src, ff, out_dir): (src, ff)
                for (src, ff) in tasks
            }
            for fut in futures.as_completed(fut_to_src):
                src, ff = fut_to_src[fut]
                try:
                    out_paths = fut.result()
                    results.extend(out_paths)
                except Exception as exc:
                    errors.append(f"{src} ({ff}) -> {exc}")
                finally:
                    progress.advance(task_id)

    if errors:
        console.print("[red]Some conversions failed:")
        for e in errors:
            console.print(f"  - {e}")
        raise typer.Exit(code=1)
    console.print(f"[green]Done. {len(results)} file(s) saved to {out_dir}")


def _convert_single(
    client: ConvertApiClient, to: str, src: str | Path, ff: str, out_dir: Path
) -> List[Path]:
    return client.convert_source_to_dir(to_format=to, source=src, from_format=ff, out_dir=out_dir)


@pdf_app.command("merge")
def pdf_merge(
    inputs: List[str] = typer.Argument(..., help="PDF files or directories"),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o"),
    recursive: bool = typer.Option(False, "--recursive", "-r"),
):
    client = _client()
    ensure_out_dir(out_dir)
    pdfs = [p for p in gather_files(inputs, recursive=recursive) if p.suffix.lower() == ".pdf"]
    if not pdfs:
        raise typer.BadParameter("No PDF files found to merge.")
    out = client.pdf_merge(pdfs, out_dir)
    console.print(f"[green]Merged PDF saved: {out[0] if out else out_dir}")


@pdf_app.command("compress")
def pdf_compress(
    inputs: List[str] = typer.Argument(...),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o"),
    recursive: bool = typer.Option(False, "--recursive", "-r"),
    concurrency: int = typer.Option(None, "--concurrency", "-c"),
):
    settings = get_settings()
    if concurrency is None:
        concurrency = settings.default_concurrency
    client = _client()
    ensure_out_dir(out_dir)
    pdfs = [p for p in gather_files(inputs, recursive=recursive) if p.suffix.lower() == ".pdf"]
    if not pdfs:
        raise typer.BadParameter("No PDF files found.")

    progress = Progress(
        "{task.description}", BarColumn(), "[progress.percentage]{task.percentage:>3.0f}%",
        TimeElapsedColumn(), TimeRemainingColumn(), transient=False
    )
    with progress:
        task_id = progress.add_task("Compressing PDFs", total=len(pdfs))
        with futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = {pool.submit(client.pdf_compress, p, out_dir): p for p in pdfs}
            errors: List[str] = []
            for fut in futures.as_completed(futs):
                try:
                    fut.result()
                except Exception as exc:
                    errors.append(f"{futs[fut]} -> {exc}")
                finally:
                    progress.advance(task_id)
    if errors:
        console.print("[red]Some compress operations failed:")
        for e in errors:
            console.print(f"  - {e}")
        raise typer.Exit(code=1)
    console.print(f"[green]Done. Output dir: {out_dir}")


@pdf_app.command("split")
def pdf_split(
    file: Path = typer.Argument(..., exists=True, dir_okay=False),
    custom_range: str = typer.Option(..., "--custom-range", help="e.g. '1,3,4-5,6-9'"),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o"),
):
    client = _client()
    ensure_out_dir(out_dir)
    out = client.pdf_split_custom(file, custom_range, out_dir)
    console.print(f"[green]Split PDFs saved to {out_dir} ({len(out)} files)")


@pdf_app.command("watermark-overlay")
def pdf_watermark_overlay(
    file: Path = typer.Argument(..., exists=True, dir_okay=False),
    overlay: Path = typer.Option(..., "--overlay", help="Overlay PDF file", exists=True),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o"),
):
    client = _client()
    ensure_out_dir(out_dir)
    out = client.pdf_watermark_overlay(source_pdf=file, overlay_pdf=overlay, out_dir=out_dir)
    console.print(f"[green]Overlayed PDF saved: {out[0] if out else out_dir}")


@image_app.command("join")
def image_join(
    files: List[Path] = typer.Argument(..., exists=True, dir_okay=False),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o"),
):
    client = _client()
    ensure_out_dir(out_dir)
    out = client.images_join(files, out_dir)
    console.print(f"[green]Joined image saved: {out[0] if out else out_dir}")


@image_app.command("compress")
def image_compress(
    inputs: List[str] = typer.Argument(...),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o"),
    recursive: bool = typer.Option(False, "--recursive", "-r"),
    concurrency: int = typer.Option(None, "--concurrency", "-c"),
):
    settings = get_settings()
    if concurrency is None:
        concurrency = settings.default_concurrency
    client = _client()
    ensure_out_dir(out_dir)
    images = [p for p in gather_files(inputs, recursive=recursive) if p.suffix.lower() in {".jpg", ".jpeg"}]
    if not images:
        raise typer.BadParameter("No JPEG images found. Only JPEG is supported for compress.")
    progress = Progress(
        "{task.description}", BarColumn(), "[progress.percentage]{task.percentage:>3.0f}%",
        TimeElapsedColumn(), TimeRemainingColumn(), transient=False
    )
    with progress:
        task_id = progress.add_task("Compressing images", total=len(images))
        with futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = {
                pool.submit(_convert_single, client, "compress", p, "jpg" if p.suffix.lower()==".jpg" else "jpeg", out_dir): p
                for p in images
            }
            errors: List[str] = []
            for fut in futures.as_completed(futs):
                try:
                    fut.result()
                except Exception as exc:
                    errors.append(f"{futs[fut]} -> {exc}")
                finally:
                    progress.advance(task_id)
    if errors:
        console.print("[red]Some image compress operations failed:")
        for e in errors:
            console.print(f"  - {e}")
        raise typer.Exit(code=1)
    console.print(f"[green]Done. Output dir: {out_dir}")


@image_app.command("convert")
def image_convert(
    inputs: List[str] = typer.Argument(...),
    to: str = typer.Option(..., "--to", help="Target format, e.g. png, jpg, webp, svg, pdf"),
    out_dir: Path = typer.Option(Path("out"), "--out-dir", "-o"),
    recursive: bool = typer.Option(False, "--recursive", "-r"),
    concurrency: int = typer.Option(None, "--concurrency", "-c"),
):
    settings = get_settings()
    if concurrency is None:
        concurrency = settings.default_concurrency
    client = _client()
    ensure_out_dir(out_dir)
    images = [p for p in gather_files(inputs, recursive=recursive) if p.suffix.lower() in {".jpg",".jpeg",".png",".svg",".webp",".heic",".heif",".ico"}]
    if not images:
        raise typer.BadParameter("No image files found.")

    progress = Progress(
        "{task.description}", BarColumn(), "[progress.percentage]{task.percentage:>3.0f}%",
        TimeElapsedColumn(), TimeRemainingColumn(), transient=False
    )
    with progress:
        task_id = progress.add_task("Converting images", total=len(images))
        with futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = {
                pool.submit(_convert_single, client, to, p, infer_from_format(p), out_dir): p
                for p in images
            }
            errors: List[str] = []
            for fut in futures.as_completed(futs):
                try:
                    fut.result()
                except Exception as exc:
                    errors.append(f"{futs[fut]} -> {exc}")
                finally:
                    progress.advance(task_id)
    if errors:
        console.print("[red]Some image conversions failed:")
        for e in errors:
            console.print(f"  - {e}")
        raise typer.Exit(code=1)
    console.print(f"[green]Done. Output dir: {out_dir}")


def run():
    app()


