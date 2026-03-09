import re
from pathlib import Path

import ebooklib
from ebooklib import epub
from html.parser import HTMLParser

from .base import BaseParser, DocumentChunk


class _HTMLStripper(HTMLParser):
    """Extract plain text from HTML, preserving newlines at block boundaries."""

    def __init__(self):
        super().__init__()
        self._parts: list[str] = []
        self._block_tags = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "br", "tr"}

    def handle_starttag(self, tag, attrs):
        if tag.lower() in self._block_tags:
            self._parts.append("\n")

    def handle_data(self, data):
        self._parts.append(data)

    def get_text(self) -> str:
        text = "".join(self._parts)
        # Collapse multiple blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()


def _html_to_text(html_bytes: bytes) -> str:
    stripper = _HTMLStripper()
    try:
        stripper.feed(html_bytes.decode("utf-8", errors="replace"))
    except Exception:
        return ""
    return stripper.get_text()


class EPUBParser(BaseParser):
    def __init__(self, chunk_size: int = 400, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def parse(self, file_path: Path) -> list[DocumentChunk]:
        book = epub.read_epub(str(file_path))
        source_file = file_path.name
        chunks: list[DocumentChunk] = []

        for item_idx, item in enumerate(book.get_items_of_type(ebooklib.ITEM_DOCUMENT)):
            content_bytes = item.get_content()
            text = _html_to_text(content_bytes)
            if not text:
                continue

            # Use item file name as chapter hint
            chapter = item.get_name()

            if len(text.split()) <= self.chunk_size:
                chunks.append(DocumentChunk(
                    content=text,
                    chapter=chapter,
                    page_or_index=str(item_idx),
                    source_file=source_file,
                ))
            else:
                sub_chunks = self._split_by_tokens(
                    text, self.chunk_size, self.chunk_overlap, chapter, source_file, item_idx
                )
                chunks.extend(sub_chunks)

        return chunks
