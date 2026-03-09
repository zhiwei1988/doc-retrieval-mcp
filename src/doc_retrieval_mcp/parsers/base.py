from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DocumentChunk:
    content: str
    chapter: str          # e.g. "3. Naming > 3.1 Variables", empty string if none
    page_or_index: str    # page number (PDF/PPTX) or paragraph index (others)
    source_file: str      # filename with extension


class BaseParser(ABC):
    @abstractmethod
    def parse(self, file_path: Path) -> list[DocumentChunk]:
        """Parse file and return list of chunks."""
        ...

    def _split_by_tokens(
        self,
        text: str,
        chunk_size: int,
        chunk_overlap: int,
        chapter: str,
        source_file: str,
        index_offset: int = 0,
    ) -> list[DocumentChunk]:
        """Sliding window split when a structural block exceeds chunk_size tokens."""
        words = text.split()
        if not words:
            return []

        chunks = []
        start = 0
        chunk_idx = 0

        while start < len(words):
            end = min(start + chunk_size, len(words))
            chunk_text = " ".join(words[start:end])
            chunks.append(
                DocumentChunk(
                    content=chunk_text,
                    chapter=chapter,
                    page_or_index=str(index_offset + chunk_idx),
                    source_file=source_file,
                )
            )
            if end == len(words):
                break
            start = end - chunk_overlap
            chunk_idx += 1

        return chunks
