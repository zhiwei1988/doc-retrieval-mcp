import re
from pathlib import Path

import pymupdf4llm

from .base import BaseParser, DocumentChunk


class PDFParser(BaseParser):
    def __init__(self, chunk_size: int = 400, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def parse(self, file_path: Path) -> list[DocumentChunk]:
        md_text = pymupdf4llm.to_markdown(str(file_path))
        return self._split_markdown(md_text, file_path.name)

    def _split_markdown(self, md_text: str, source_file: str) -> list[DocumentChunk]:
        # Split on ## or ### headings; keep the heading with its content
        heading_pattern = re.compile(r"^(#{2,3})\s+(.+)$", re.MULTILINE)
        chunks: list[DocumentChunk] = []

        # Track heading hierarchy: level -> title
        h2_title = ""
        h3_title = ""

        sections = heading_pattern.split(md_text)
        # sections alternates: [pre_text, hashes, heading, body, hashes, heading, body, ...]
        # Handle preamble before first heading
        if sections:
            preamble = sections[0].strip()
            if preamble:
                chunks.extend(
                    self._make_chunks(preamble, "", source_file, len(chunks))
                )

        i = 1
        while i < len(sections) - 2:
            hashes = sections[i]
            heading = sections[i + 1].strip()
            body = sections[i + 2].strip()
            i += 3

            level = len(hashes)
            if level == 2:
                h2_title = heading
                h3_title = ""
                chapter = h2_title
            else:  # level >= 3
                h3_title = heading
                chapter = f"{h2_title} > {h3_title}" if h2_title else h3_title

            full_text = f"{hashes} {heading}\n\n{body}".strip() if body else f"{hashes} {heading}"
            chunks.extend(self._make_chunks(full_text, chapter, source_file, len(chunks)))

        return chunks

    def _make_chunks(
        self, text: str, chapter: str, source_file: str, index_offset: int
    ) -> list[DocumentChunk]:
        token_count = len(text.split())
        if token_count <= self.chunk_size:
            return [DocumentChunk(content=text, chapter=chapter, page_or_index=str(index_offset), source_file=source_file)]
        return self._split_by_tokens(text, self.chunk_size, self.chunk_overlap, chapter, source_file, index_offset)
