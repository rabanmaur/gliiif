"""IIIF Manifest parser supporting Presentation API v2 and v3."""

import json
import urllib.request
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Canvas:
    """A IIIF canvas with its associated image service URL."""

    canvas_id: str
    width: int
    height: int
    image_service_url: str
    label: str = ""


class IIIFManifest:
    """Parse a IIIF Presentation API manifest (v2 or v3).

    Extracts canvas dimensions and IIIF Image API service URLs needed
    to fetch cropped regions for glyph extraction.
    """

    def __init__(self, data: dict):
        self._data = data
        self._version = self._detect_version()
        self.canvases: list[Canvas] = self._parse_canvases()

    @classmethod
    def from_url(cls, url: str) -> "IIIFManifest":
        """Fetch and parse a IIIF manifest from a URL."""
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read())
        return cls(data)

    @classmethod
    def from_file(cls, path: str) -> "IIIFManifest":
        """Load and parse a IIIF manifest from a local file."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return cls(data)

    def _detect_version(self) -> int:
        context = self._data.get("@context", "")
        if isinstance(context, list):
            context = " ".join(context)
        if "presentation/3" in context:
            return 3
        return 2

    def _parse_canvases(self) -> list[Canvas]:
        if self._version == 3:
            return self._parse_v3_canvases()
        return self._parse_v2_canvases()

    def _parse_v2_canvases(self) -> list[Canvas]:
        canvases = []
        for sequence in self._data.get("sequences", []):
            for canvas_data in sequence.get("canvases", []):
                canvas = self._extract_v2_canvas(canvas_data)
                if canvas:
                    canvases.append(canvas)
        return canvases

    def _extract_v2_canvas(self, canvas_data: dict) -> Optional[Canvas]:
        canvas_id = canvas_data.get("@id", "")
        width = canvas_data.get("width", 0)
        height = canvas_data.get("height", 0)
        label = self._extract_label_v2(canvas_data.get("label", ""))

        service_url = None
        for image in canvas_data.get("images", []):
            resource = image.get("resource", {})
            service = resource.get("service", {})
            if isinstance(service, list):
                service = service[0] if service else {}
            service_url = service.get("@id", "") or resource.get("@id", "")
            # Strip trailing image path components to get the service base URL
            service_url = _normalize_service_url(service_url)
            if service_url:
                break

        if not service_url:
            return None

        return Canvas(
            canvas_id=canvas_id,
            width=width,
            height=height,
            image_service_url=service_url,
            label=label,
        )

    def _parse_v3_canvases(self) -> list[Canvas]:
        canvases = []
        for canvas_data in self._data.get("items", []):
            canvas = self._extract_v3_canvas(canvas_data)
            if canvas:
                canvases.append(canvas)
        return canvases

    def _extract_v3_canvas(self, canvas_data: dict) -> Optional[Canvas]:
        canvas_id = canvas_data.get("id", "")
        width = canvas_data.get("width", 0)
        height = canvas_data.get("height", 0)
        label = self._extract_label_v3(canvas_data.get("label", {}))

        service_url = None
        for annotation_page in canvas_data.get("items", []):
            for annotation in annotation_page.get("items", []):
                body = annotation.get("body", {})
                if isinstance(body, list):
                    body = body[0] if body else {}
                service = body.get("service", [])
                if isinstance(service, list):
                    service = service[0] if service else {}
                if isinstance(service, dict):
                    service_url = service.get("id", "") or service.get("@id", "")
                if not service_url:
                    service_url = body.get("id", "")
                service_url = _normalize_service_url(service_url)
                if service_url:
                    break
            if service_url:
                break

        if not service_url:
            return None

        return Canvas(
            canvas_id=canvas_id,
            width=width,
            height=height,
            image_service_url=service_url,
            label=label,
        )

    def _extract_label_v2(self, label) -> str:
        if isinstance(label, str):
            return label
        if isinstance(label, list):
            return label[0] if label else ""
        return ""

    def _extract_label_v3(self, label) -> str:
        if isinstance(label, str):
            return label
        if isinstance(label, dict):
            for lang_values in label.values():
                if lang_values:
                    return lang_values[0]
        return ""


def _normalize_service_url(url: str) -> str:
    """Strip any trailing IIIF image path segments to get the service base URL.

    A full IIIF image URL looks like:
        http://example.org/image/1/full/full/0/default.jpg
    The service base URL is:
        http://example.org/image/1
    """
    if not url:
        return url
    # Remove known IIIF image path suffixes
    suffixes = ["/full/full/0/default.jpg", "/full/max/0/default.jpg"]
    for suffix in suffixes:
        if url.endswith(suffix):
            return url[: -len(suffix)]
    # If the URL ends with a known image extension, try to strip back to service
    for ext in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
        if url.lower().endswith(ext):
            # Walk back through path segments to find the service URL
            parts = url.rsplit("/", 4)
            if len(parts) >= 5:
                return parts[0]
    return url
