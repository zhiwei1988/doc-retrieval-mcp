import re
from pathlib import Path

from .base import BaseParser, DocumentChunk


class TextParser(BaseParser):
    """Handles both plain TXT and Markdown files."""

    def __init__(self, chunk_size: int = 400, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def parse(self, file_path: Path) -> list[DocumentChunk]:
        text = file_path.read_text(encoding="utf-8")
        suffix = file_path.suffix.lower()
        if suffix in (".md", ".markdown"):
            return self._parse_markdown(text, file_path.name)
        return self._parse_txt(text, file_path.name)

    # --- Markdown ---

    def _parse_markdown(self, text: str, source_file: str) -> list[DocumentChunk]:
        heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
        chunks: list[DocumentChunk] = []

        # heading_stack: list of (level, title)
        heading_stack: list[tuple[int, str]] = []

        sections = heading_pattern.split(text)
        # sections: [preamble, hashes, title, body, hashes, title, body, ...]

        if sections:
            preamble = sections[0].strip()
            if preamble:
                chunks.extend(self._make_chunks(preamble, "", source_file, len(chunks)))

        i = 1
        while i < len(sections) - 2:
            hashes = sections[i]
            heading = sections[i + 1].strip()
            body = sections[i + 2].strip()
            i += 3

            level = len(hashes)
            heading_stack = [(l, t) for l, t in heading_stack if l < level]
            heading_stack.append((level, heading))
            chapter = " > ".join(t for _, t in heading_stack)

            full_text = f"{hashes} {heading}\n\n{body}".strip() if body else f"{hashes} {heading}"
            chunks.extend(self._make_chunks(full_text, chapter, source_file, len(chunks)))

        return chunks

    # --- Plain text ---

    def _parse_txt(self, text: str, source_file: str) -> list[DocumentChunk]:
        # Split on one or more blank lines
        paragraphs = re.split(r"\n\s*\n", text)
        chunks: list[DocumentChunk] = []
        index = 0

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            new_chunks = self._make_chunks(para, "", source_file, index)
            chunks.extend(new_chunks)
            index += len(new_chunks)

        return chunks

    # --- Shared ---

    def _make_chunks(
        self, text: str, chapter: str, source_file: str, index_offset: int
    ) -> list[DocumentChunk]:
        if len(text.split()) <= self.chunk_size:
            return [DocumentChunk(content=text, chapter=chapter, page_or_index=str(index_offset), source_file=source_file)]
        return self._split_by_tokens(text, self.chunk_size, self.chunk_overlap, chapter, source_file, index_offset)
