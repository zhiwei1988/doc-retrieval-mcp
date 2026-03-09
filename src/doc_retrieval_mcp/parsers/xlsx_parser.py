from pathlib import Path

import openpyxl

from .base import BaseParser, DocumentChunk


class XLSXParser(BaseParser):
    def __init__(self, chunk_size: int = 400, chunk_overlap: int = 50, batch_rows: int = 20):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.batch_rows = batch_rows

    def parse(self, file_path: Path) -> list[DocumentChunk]:
        wb = openpyxl.load_workbook(str(file_path), read_only=True, data_only=True)
        source_file = file_path.name
        chunks: list[DocumentChunk] = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue

            # First row is treated as header
            header = rows[0]
            header_text = "\t".join(str(c) if c is not None else "" for c in header)
            data_rows = rows[1:]

            batch_idx = 0
            for batch_start in range(0, max(len(data_rows), 1), self.batch_rows):
                batch = data_rows[batch_start: batch_start + self.batch_rows]
                if not batch:
                    break

                lines = [header_text]
                for row in batch:
                    lines.append("\t".join(str(c) if c is not None else "" for c in row))

                content = "\n".join(lines).strip()
                if not content:
                    batch_idx += 1
                    continue

                chapter = sheet_name
                page_or_index = f"{sheet_name}:{batch_idx}"

                if len(content.split()) <= self.chunk_size:
                    chunks.append(DocumentChunk(
                        content=content,
                        chapter=chapter,
                        page_or_index=page_or_index,
                        source_file=source_file,
                    ))
                else:
                    sub_chunks = self._split_by_tokens(
                        content, self.chunk_size, self.chunk_overlap, chapter, source_file, batch_idx
                    )
                    chunks.extend(sub_chunks)

                batch_idx += 1

        wb.close()
        return chunks
