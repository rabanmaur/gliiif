"""Command-line interface for gliiif."""

import argparse
import sys
from pathlib import Path

from .alto import AltoDocument
from .extract import extract_glyphs
from .manifest import IIIFManifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gliiif",
        description=(
            "Extract character glyph images from a IIIF manifest "
            "using ALTO XML OCR bounding boxes."
        ),
    )
    parser.add_argument(
        "manifest",
        help="Path or URL to a IIIF Presentation API manifest (JSON).",
    )
    parser.add_argument(
        "alto",
        nargs="+",
        help=(
            "ALTO XML file(s) providing character bounding boxes. "
            "Supply one file per canvas, in canvas order."
        ),
    )
    parser.add_argument(
        "-o",
        "--output",
        default="glyphs",
        help="Output directory for extracted glyph images (default: ./glyphs).",
    )
    parser.add_argument(
        "--format",
        choices=["png", "jpg"],
        default="png",
        help="Image format for IIIF image requests (default: png).",
    )
    parser.add_argument(
        "--min-size",
        type=int,
        default=4,
        metavar="PX",
        help="Skip glyphs smaller than this many pixels in width or height (default: 4).",
    )

    args = parser.parse_args(argv)

    # Load manifest
    manifest_path = args.manifest
    try:
        if manifest_path.startswith("http://") or manifest_path.startswith("https://"):
            manifest = IIIFManifest.from_url(manifest_path)
        else:
            manifest = IIIFManifest.from_file(manifest_path)
    except Exception as exc:
        print(f"Error loading manifest: {exc}", file=sys.stderr)
        return 1

    if not manifest.canvases:
        print("No canvases found in manifest.", file=sys.stderr)
        return 1

    # Load ALTO documents
    alto_docs: list[AltoDocument] = []
    for page_idx, alto_path in enumerate(args.alto):
        try:
            alto_docs.append(AltoDocument.from_file(alto_path, page_index=page_idx))
        except Exception as exc:
            print(f"Error loading ALTO file '{alto_path}': {exc}", file=sys.stderr)
            return 1

    total_glyphs = sum(len(d.glyphs) for d in alto_docs)
    print(
        f"Loaded {len(manifest.canvases)} canvas(es) and "
        f"{total_glyphs} glyph position(s) across {len(alto_docs)} ALTO file(s)."
    )

    # Extract glyphs
    saved = extract_glyphs(
        manifest=manifest,
        alto_docs=alto_docs,
        output_dir=args.output,
        image_format=args.format,
        min_size=args.min_size,
    )

    print(f"Saved {len(saved)} glyph image(s) to '{args.output}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
