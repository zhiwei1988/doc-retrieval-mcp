import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import chromadb
from filelock import FileLock
from sentence_transformers import SentenceTransformer

from .config import Config
from .parsers import DocumentChunk, get_parser, SUPPORTED_EXTENSIONS

logger = logging.getLogger(__name__)


@dataclass
class IndexResult:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0
    failed_files: list[dict] = None

    def __post_init__(self):
        if self.failed_files is None:
            self.failed_files = []

    @property
    def status(self) -> str:
        if self.failed == 0:
            return "success"
        total = self.added + self.updated + self.skipped + self.failed
        return "partial_failure" if (self.added + self.updated + self.skipped) > 0 else "failed"


def _sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _load_meta(meta_path: Path) -> dict:
    if meta_path.exists():
        with open(meta_path, encoding="utf-8") as f:
            return json.load(f)
    return {"files": {}, "created_at": datetime.now(timezone.utc).isoformat(), "updated_at": datetime.now(timezone.utc).isoformat()}


def _save_meta(meta_path: Path, meta: dict):
    meta["updated_at"] = datetime.now(timezone.utc).isoformat()
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def _get_device(config: Config) -> str:
    if config.enable_mps:
        try:
            import torch
            if torch.backends.mps.is_available():
                return "mps"
            logger.warning("MPS requested but not available, falling back to CPU")
        except Exception:
            logger.warning("torch not available for MPS check, using CPU")
    return "cpu"


class Indexer:
    def __init__(self, config: Config):
        self.config = config
        self._model: Optional[SentenceTransformer] = None

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            device = _get_device(self.config)
            kwargs = {}
            if self.config.model_cache_dir:
                kwargs["cache_folder"] = str(self.config.model_cache_dir)
            self._model = SentenceTransformer(
                self.config.embedding_model, device=device, **kwargs
            )
        return self._model

    def _embed_with_retry(self, texts: list[str], max_retries: int = 3) -> list[list[float]]:
        model = self._get_model()
        for attempt in range(max_retries):
            try:
                return model.encode(texts, batch_size=self.config.embedding_batch_size, show_progress_bar=False).tolist()
            except Exception as e:
                logger.warning("Embedding attempt %d/%d failed: %s", attempt + 1, max_retries, e)
                if attempt < max_retries - 1:
                    time.sleep(1)
        raise RuntimeError(f"Embedding failed after {max_retries} attempts")

    def _embed_chunks_safe(self, chunks: list[DocumentChunk]) -> tuple[list[DocumentChunk], list[list[float]]]:
        """Embed chunks in batches; skip individual chunks that keep failing."""
        batch_size = self.config.embedding_batch_size
        good_chunks: list[DocumentChunk] = []
        good_embeddings: list[list[float]] = []

        for i in range(0, len(chunks), batch_size):
            batch = chunks[i: i + batch_size]
            texts = [c.content for c in batch]
            try:
                embeddings = self._embed_with_retry(texts)
                good_chunks.extend(batch)
                good_embeddings.extend(embeddings)
            except Exception as e:
                logger.error("Batch embedding failed, trying one-by-one: %s", e)
                for chunk in batch:
                    try:
                        emb = self._embed_with_retry([chunk.content])
                        good_chunks.append(chunk)
                        good_embeddings.append(emb[0])
                    except Exception as ce:
                        logger.error("Skipping chunk from '%s': %s", chunk.source_file, ce)

        return good_chunks, good_embeddings

    def _get_chroma_collection(self, kb_dir: Path):
        chroma_dir = kb_dir / "chroma_db"
        chroma_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(chroma_dir))
        return client.get_or_create_collection(
            name="documents",
            metadata={"hnsw:space": "cosine"},
        )

    def _delete_file_chunks(self, collection, filename: str):
        try:
            results = collection.get(where={"source_file": filename})
            ids = results.get("ids", [])
            if ids:
                collection.delete(ids=ids)
                logger.info("Deleted %d old chunks for '%s'", len(ids), filename)
        except Exception as e:
            logger.warning("Could not delete old chunks for '%s': %s", filename, e)

    def index(self, kb_name: str, source_dir: Path, force_rebuild: bool = False) -> IndexResult:
        kb_dir = self.config.knowledge_base_dir / kb_name
        kb_dir.mkdir(parents=True, exist_ok=True)
        meta_path = kb_dir / "meta.json"
        lock_path = kb_dir / ".lock"

        if not source_dir.exists():
            raise ValueError(f"source_dir does not exist: {source_dir}")

        result = IndexResult()

        with FileLock(str(lock_path)):
            meta = _load_meta(meta_path)
            if force_rebuild:
                meta["files"] = {}

            collection = self._get_chroma_collection(kb_dir)

            # Discover all supported files
            all_files: list[Path] = []
            for ext in SUPPORTED_EXTENSIONS:
                all_files.extend(source_dir.rglob(f"*{ext}"))

            current_filenames = {f.name for f in all_files}

            # Remove deleted files from index
            stored_filenames = set(meta["files"].keys())
            for removed in stored_filenames - current_filenames:
                self._delete_file_chunks(collection, removed)
                del meta["files"][removed]
                logger.info("Removed deleted file from index: %s", removed)

            for file_path in sorted(all_files):
                filename = file_path.name
                try:
                    current_hash = _sha256(file_path)
                except OSError as e:
                    logger.warning("Cannot read '%s': %s", filename, e)
                    result.failed += 1
                    result.failed_files.append({"filename": filename, "reason": str(e)})
                    continue

                stored_hash = meta["files"].get(filename, {}).get("sha256") if isinstance(meta["files"].get(filename), dict) else meta["files"].get(filename)

                if not force_rebuild and stored_hash == current_hash:
                    logger.info("Skipping unchanged file: %s", filename)
                    result.skipped += 1
                    continue

                is_update = filename in meta["files"]

                parser = get_parser(
                    file_path,
                    chunk_size=self.config.chunk_size,
                    chunk_overlap=self.config.chunk_overlap,
                    xlsx_batch_rows=self.config.xlsx_batch_rows,
                )
                if parser is None:
                    logger.warning("No parser for '%s', skipping", filename)
                    result.skipped += 1
                    continue

                try:
                    chunks = parser.parse(file_path)
                except Exception as e:
                    logger.warning("Failed to parse '%s': %s", filename, e)
                    result.failed += 1
                    result.failed_files.append({"filename": filename, "reason": str(e)})
                    continue

                if not chunks:
                    logger.info("No content extracted from '%s'", filename)
                    meta["files"][filename] = {"sha256": current_hash}
                    result.skipped += 1
                    continue

                # Delete old chunks before re-indexing
                if is_update:
                    self._delete_file_chunks(collection, filename)

                good_chunks, embeddings = self._embed_chunks_safe(chunks)

                if not good_chunks:
                    logger.error("All chunks failed embedding for '%s'", filename)
                    result.failed += 1
                    result.failed_files.append({"filename": filename, "reason": "All chunks failed embedding"})
                    continue

                # Build unique IDs
                ids = [
                    f"{filename}::{i}" for i in range(len(good_chunks))
                ]
                metadatas = [
                    {
                        "source_file": c.source_file,
                        "chapter": c.chapter,
                        "page_or_index": c.page_or_index,
                        "knowledge_base": kb_name,
                    }
                    for c in good_chunks
                ]
                documents = [c.content for c in good_chunks]

                collection.add(
                    ids=ids,
                    embeddings=embeddings,
                    documents=documents,
                    metadatas=metadatas,
                )

                meta["files"][filename] = {"sha256": current_hash}
                if is_update:
                    result.updated += 1
                    logger.info("Updated '%s' (%d chunks)", filename, len(good_chunks))
                else:
                    result.added += 1
                    logger.info("Added '%s' (%d chunks)", filename, len(good_chunks))

            # Update chunk/document count stats
            total_count = collection.count()
            meta["chunk_count"] = total_count
            meta["document_count"] = len(meta["files"])
            if "created_at" not in meta:
                meta["created_at"] = datetime.now(timezone.utc).isoformat()

            _save_meta(meta_path, meta)

        return result
