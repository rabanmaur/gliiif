"""ALTO XML parser for extracting character glyph positions."""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional


@dataclass
class Glyph:
    """A single character glyph with its bounding box on the page."""

    char: str
    hpos: int   # horizontal position (x), in pixels
    vpos: int   # vertical position (y), in pixels
    width: int
    height: int
    page_index: int = 0
    word_id: Optional[str] = None

    @property
    def region(self) -> tuple[int, int, int, int]:
        """Return (x, y, w, h) bounding box."""
        return (self.hpos, self.vpos, self.width, self.height)


# ALTO XML namespace variants used by different producers
_ALTO_NAMESPACES = [
    "http://www.loc.gov/standards/alto/ns-v4#",
    "http://www.loc.gov/standards/alto/ns-v3#",
    "http://www.loc.gov/standards/alto/ns-v2#",
    "http://schema.ccs-gmbh.com/ALTO",
    "",  # no namespace
]


class AltoDocument:
    """Parse an ALTO XML document and extract per-character glyph positions.

    ALTO XML (Analyzed Layout and Text Object) stores OCR output including
    bounding boxes for individual characters (Glyph elements) or words
    (String elements with individual character data).
    """

    def __init__(self, tree: ET.ElementTree, page_index: int = 0):
        self._root = tree.getroot()
        self._ns = self._detect_namespace()
        self.page_index = page_index
        self.glyphs: list[Glyph] = self._parse_glyphs()

    @classmethod
    def from_file(cls, path: str, page_index: int = 0) -> "AltoDocument":
        """Load and parse an ALTO XML file."""
        tree = ET.parse(path)
        return cls(tree, page_index)

    @classmethod
    def from_string(cls, xml_string: str, page_index: int = 0) -> "AltoDocument":
        """Parse ALTO XML from a string."""
        root = ET.fromstring(xml_string)
        tree = ET.ElementTree(root)
        return cls(tree, page_index)

    def _detect_namespace(self) -> str:
        tag = self._root.tag
        if tag.startswith("{"):
            return tag[1 : tag.index("}")]
        return ""

    def _ns_tag(self, local: str) -> str:
        if self._ns:
            return f"{{{self._ns}}}{local}"
        return local

    def _parse_glyphs(self) -> list[Glyph]:
        glyphs = []

        # Try to find Glyph elements first (ALTO v3/v4 per-character boxes)
        glyph_elements = self._root.findall(f".//{self._ns_tag('Glyph')}")
        if glyph_elements:
            for elem in glyph_elements:
                glyph = self._parse_glyph_element(elem)
                if glyph:
                    glyphs.append(glyph)
            return glyphs

        # Fall back to String elements with CONTENT attribute for individual chars
        for string_elem in self._root.findall(f".//{self._ns_tag('String')}"):
            word_glyphs = self._parse_string_element(string_elem)
            glyphs.extend(word_glyphs)

        return glyphs

    def _parse_glyph_element(self, elem: ET.Element) -> Optional[Glyph]:
        """Parse an ALTO Glyph element (ALTO v3+)."""
        content = elem.get("CONTENT", "")
        if not content:
            return None
        try:
            hpos = int(float(elem.get("HPOS", 0)))
            vpos = int(float(elem.get("VPOS", 0)))
            width = int(float(elem.get("WIDTH", 0)))
            height = int(float(elem.get("HEIGHT", 0)))
        except (ValueError, TypeError):
            return None
        if width <= 0 or height <= 0:
            return None
        # Take only the first character if CONTENT has multiple chars
        return Glyph(
            char=content[0],
            hpos=hpos,
            vpos=vpos,
            width=width,
            height=height,
            page_index=self.page_index,
        )

    def _parse_string_element(self, string_elem: ET.Element) -> list[Glyph]:
        """Parse an ALTO String element.

        When individual Glyph sub-elements are present, parse those.
        Otherwise the String represents a whole word; we cannot extract
        per-character boxes from it without glyph-level data.
        """
        glyphs = []
        word_id = string_elem.get("ID")

        # Check for child Glyph elements
        child_glyphs = string_elem.findall(self._ns_tag("Glyph"))
        if child_glyphs:
            for elem in child_glyphs:
                glyph = self._parse_glyph_element(elem)
                if glyph:
                    glyph.word_id = word_id
                    glyphs.append(glyph)
            return glyphs

        # No per-character data: treat the whole String as one glyph entry
        # only if it's a single character
        content = string_elem.get("CONTENT", "")
        if len(content) == 1:
            try:
                hpos = int(float(string_elem.get("HPOS", 0)))
                vpos = int(float(string_elem.get("VPOS", 0)))
                width = int(float(string_elem.get("WIDTH", 0)))
                height = int(float(string_elem.get("HEIGHT", 0)))
                if width > 0 and height > 0:
                    glyphs.append(
                        Glyph(
                            char=content,
                            hpos=hpos,
                            vpos=vpos,
                            width=width,
                            height=height,
                            page_index=self.page_index,
                            word_id=word_id,
                        )
                    )
            except (ValueError, TypeError):
                pass

        return glyphs
