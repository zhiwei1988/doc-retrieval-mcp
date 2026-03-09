from pathlib import Path

from pptx import Presentation
from pptx.util import Pt

from .base import BaseParser, DocumentChunk


class PPTXParser(BaseParser):
    def __init__(self, chunk_size: int = 400, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def parse(self, file_path: Path) -> list[DocumentChunk]:
        prs = Presentation(str(file_path))
        source_file = file_path.name
        chunks: list[DocumentChunk] = []

        for slide_idx, slide in enumerate(prs.slides, start=1):
            parts: list[str] = []

            # Extract title if present
            title = ""
            if slide.shapes.title and slide.shapes.title.text.strip():
                title = slide.shapes.title.text.strip()
                parts.append(title)

            # Extract all text frames (excluding title shape to avoid duplication)
            for shape in slide.shapes:
                if shape == slide.shapes.title:
                    continue
                if shape.has_text_frame:
                    shape_text = "\n".join(
                        para.text for para in shape.text_frame.paragraphs if para.text.strip()
                    )
                    if shape_text.strip():
                        parts.append(shape_text.strip())

            # Extract notes
            if slide.has_notes_slide:
                notes_text = slide.notes_slide.notes_text_frame.text.strip()
                if notes_text:
                    parts.append(f"[Notes] {notes_text}")

            content = "\n\n".join(parts).strip()
            if not content:
                continue

            chapter = title
            page_or_index = str(slide_idx)

            if len(content.split()) <= self.chunk_size:
                chunks.append(DocumentChunk(
                    content=content,
                    chapter=chapter,
                    page_or_index=page_or_index,
                    source_file=source_file,
                ))
            else:
                sub_chunks = self._split_by_tokens(
                    content, self.chunk_size, self.chunk_overlap, chapter, source_file, slide_idx
                )
                chunks.extend(sub_chunks)

        return chunks
