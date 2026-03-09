from pathlib import Path

from docx import Document

from .base import BaseParser, DocumentChunk


class DOCXParser(BaseParser):
    def __init__(self, chunk_size: int = 400, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def parse(self, file_path: Path) -> list[DocumentChunk]:
        doc = Document(str(file_path))
        source_file = file_path.name
        chunks: list[DocumentChunk] = []

        # heading stack: list of (level, title)
        heading_stack: list[tuple[int, str]] = []
        current_body_lines: list[str] = []
        current_chapter = ""
        index = 0

        def flush_body():
            nonlocal index
            text = "\n".join(current_body_lines).strip()
            if text:
                new_chunks = self._make_chunks(text, current_chapter, source_file, index)
                chunks.extend(new_chunks)
                index += len(new_chunks)
            current_body_lines.clear()

        for para in doc.paragraphs:
            style_name = para.style.name if para.style else ""
            text = para.text.strip()

            if style_name.startswith("Heading"):
                flush_body()
                # Extract heading level from style name, e.g. "Heading 1" -> 1
                parts = style_name.split()
                try:
                    level = int(parts[-1])
                except (ValueError, IndexError):
                    level = 1

                # Trim heading stack to current level
                heading_stack = [(l, t) for l, t in heading_stack if l < level]
                heading_stack.append((level, text))
                current_chapter = " > ".join(t for _, t in heading_stack)
            else:
                if text:
                    current_body_lines.append(text)

        flush_body()
        return chunks

    def _make_chunks(
        self, text: str, chapter: str, source_file: str, index_offset: int
    ) -> list[DocumentChunk]:
        if len(text.split()) <= self.chunk_size:
            return [DocumentChunk(content=text, chapter=chapter, page_or_index=str(index_offset), source_file=source_file)]
        return self._split_by_tokens(text, self.chunk_size, self.chunk_overlap, chapter, source_file, index_offset)
