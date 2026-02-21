"""Glyph extraction: fetch cropped character images from a IIIF Image API service."""

import os
import re
import urllib.request
from pathlib import Path

from .alto import AltoDocument, Glyph
from .manifest import Canvas, IIIFManifest


def extract_glyphs(
    manifest: IIIFManifest,
    alto_docs: list[AltoDocument],
    output_dir: str | os.PathLike,
    image_format: str = "png",
    min_size: int = 4,
) -> list[Path]:
    """Extract glyph images from a IIIF manifest using ALTO XML bounding boxes.

    For each glyph in the ALTO documents, the corresponding canvas's IIIF Image
    API service is called to fetch a cropped image of the character region. The
    images are saved to ``output_dir`` organised by character.

    Args:
        manifest: Parsed IIIF manifest providing canvas image service URLs.
        alto_docs: Parsed ALTO documents, one per canvas (matched by index).
        output_dir: Directory where glyph images will be saved.
        image_format: Image format for IIIF requests (``png`` or ``jpg``).
        min_size: Minimum width or height in pixels; smaller glyphs are skipped.

    Returns:
        List of paths to all saved glyph image files.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    saved: list[Path] = []
    counters: dict[str, int] = {}

    for alto in alto_docs:
        page_idx = alto.page_index
        if page_idx >= len(manifest.canvases):
            continue
        canvas = manifest.canvases[page_idx]

        for glyph in alto.glyphs:
            if glyph.width < min_size or glyph.height < min_size:
                continue

            url = _build_iiif_url(canvas, glyph, image_format)
            char_label = _safe_char_label(glyph.char)

            char_dir = out / char_label
            char_dir.mkdir(exist_ok=True)

            n = counters.get(char_label, 0)
            counters[char_label] = n + 1
            filename = char_dir / f"{char_label}_{page_idx:04d}_{n:06d}.{image_format}"

            try:
                _fetch_url(url, filename)
                saved.append(filename)
            except Exception as exc:
                print(f"Warning: could not fetch glyph '{glyph.char}' from {url}: {exc}")

    return saved


def _build_iiif_url(canvas: Canvas, glyph: Glyph, fmt: str) -> str:
    """Build a IIIF Image API v2/v3 URL for a cropped region.

    Region format: ``x,y,w,h`` (pixel coordinates on the full image).
    """
    x, y, w, h = glyph.hpos, glyph.vpos, glyph.width, glyph.height
    region = f"{x},{y},{w},{h}"
    base = canvas.image_service_url.rstrip("/")
    # Request the region at its natural size, no rotation, default quality
    return f"{base}/{region}/max/0/default.{fmt}"


def _safe_char_label(char: str) -> str:
    """Convert a character to a filesystem-safe directory/file label."""
    if char == " ":
        return "space"
    # Use Unicode code point for non-alphanumeric characters
    if re.match(r"[A-Za-z0-9]", char):
        return char
    return f"U{ord(char):04X}"


def _fetch_url(url: str, dest: Path) -> None:
    """Download ``url`` and save to ``dest``."""
    with urllib.request.urlopen(url) as response:
        data = response.read()
    dest.write_bytes(data)
