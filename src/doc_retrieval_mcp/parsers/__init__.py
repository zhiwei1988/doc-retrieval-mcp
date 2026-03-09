from pathlib import Path
from typing import Optional

from .base import BaseParser, DocumentChunk
from .pdf_parser import PDFParser
from .docx_parser import DOCXParser
from .pptx_parser import PPTXParser
from .xlsx_parser import XLSXParser
from .epub_parser import EPUBParser
from .text_parser import TextParser

# Extension -> parser class mapping
_EXTENSION_MAP: dict[str, type[BaseParser]] = {
    ".pdf": PDFParser,
    ".docx": DOCXParser,
    ".pptx": PPTXParser,
    ".xlsx": XLSXParser,
    ".epub": EPUBParser,
    ".txt": TextParser,
    ".md": TextParser,
    ".markdown": TextParser,
}

SUPPORTED_EXTENSIONS = set(_EXTENSION_MAP.keys())


def get_parser(
    file_path: Path,
    chunk_size: int = 400,
    chunk_overlap: int = 50,
    xlsx_batch_rows: int = 20,
) -> Optional[BaseParser]:
    """Return the appropriate parser for file_path, or None if unsupported."""
    ext = file_path.suffix.lower()
    cls = _EXTENSION_MAP.get(ext)
    if cls is None:
        return None

    kwargs: dict = {"chunk_size": chunk_size, "chunk_overlap": chunk_overlap}
    if cls is XLSXParser:
        kwargs["batch_rows"] = xlsx_batch_rows

    return cls(**kwargs)


__all__ = [
    "BaseParser",
    "DocumentChunk",
    "PDFParser",
    "DOCXParser",
    "PPTXParser",
    "XLSXParser",
    "EPUBParser",
    "TextParser",
    "get_parser",
    "SUPPORTED_EXTENSIONS",
]
