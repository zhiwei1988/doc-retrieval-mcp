import logging
from pathlib import Path
from typing import Optional

import chromadb
from sentence_transformers import SentenceTransformer

from .config import Config

logger = logging.getLogger(__name__)


def _get_device(config: Config) -> str:
    if config.enable_mps:
        try:
            import torch
            if torch.backends.mps.is_available():
                return "mps"
            logger.warning("MPS requested but not available, falling back to CPU")
        except Exception:
            pass
    return "cpu"


class Retriever:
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

    def _embed_query(self, query: str) -> list[float]:
        return self._get_model().encode(query, show_progress_bar=False).tolist()

    def _list_kb_names(self) -> list[str]:
        kb_root = self.config.knowledge_base_dir
        if not kb_root.exists():
            return []
        return [
            d.name
            for d in sorted(kb_root.iterdir())
            if d.is_dir() and (d / "chroma_db").exists()
        ]

    def _query_kb(self, kb_name: str, query_embedding: list[float], top_k: int) -> list[dict]:
        kb_dir = self.config.knowledge_base_dir / kb_name
        chroma_dir = kb_dir / "chroma_db"
        if not chroma_dir.exists():
            return []

        try:
            client = chromadb.PersistentClient(path=str(chroma_dir))
            collection = client.get_collection("documents")
        except Exception as e:
            logger.error("Cannot open Chroma for kb '%s': %s", kb_name, e)
            raise RuntimeError(f"Chroma read error for '{kb_name}': {e}. Try re-indexing.") from e

        try:
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(top_k, collection.count()),
                include=["documents", "metadatas", "distances"],
            )
        except Exception as e:
            logger.error("Query failed for kb '%s': %s", kb_name, e)
            raise RuntimeError(f"Chroma query error for '{kb_name}': {e}") from e

        hits = []
        ids_list = results.get("ids", [[]])[0]
        docs_list = results.get("documents", [[]])[0]
        metas_list = results.get("metadatas", [[]])[0]
        distances_list = results.get("distances", [[]])[0]

        for doc, meta, dist in zip(docs_list, metas_list, distances_list):
            # Chroma cosine distance: score = 1 - distance
            score = round(1.0 - dist, 4)
            hits.append({
                "content": doc,
                "source_file": meta.get("source_file", ""),
                "knowledge_base": kb_name,
                "chapter": meta.get("chapter", ""),
                "score": score,
            })

        return hits

    def search(
        self,
        query: str,
        knowledge_base: Optional[str] = None,
        top_k: Optional[int] = None,
    ) -> dict:
        if not query or not query.strip():
            raise ValueError("Query text must not be empty")

        if top_k is None:
            top_k = self.config.default_top_k
        top_k = max(1, min(top_k, 20))

        if knowledge_base:
            available = self._list_kb_names()
            if knowledge_base not in available:
                raise ValueError(
                    f"Knowledge base '{knowledge_base}' not found. Available: {available}"
                )
            kb_names = [knowledge_base]
        else:
            kb_names = self._list_kb_names()

        if not kb_names:
            return {"results": []}

        query_embedding = self._embed_query(query)

        all_hits: list[dict] = []
        for kb_name in kb_names:
            try:
                hits = self._query_kb(kb_name, query_embedding, top_k)
                all_hits.extend(hits)
            except RuntimeError as e:
                raise

        # Merge and sort by score descending, take top_k
        all_hits.sort(key=lambda h: h["score"], reverse=True)
        return {"results": all_hits[:top_k]}

    def list_knowledge_bases(self) -> dict:
        import json
        kb_root = self.config.knowledge_base_dir
        result = []

        for kb_name in self._list_kb_names():
            kb_dir = kb_root / kb_name
            meta_path = kb_dir / "meta.json"
            meta = {}
            if meta_path.exists():
                try:
                    with open(meta_path, encoding="utf-8") as f:
                        meta = json.load(f)
                except Exception:
                    pass

            result.append({
                "name": kb_name,
                "document_count": meta.get("document_count", len(meta.get("files", {}))),
                "chunk_count": meta.get("chunk_count", 0),
                "created_at": meta.get("created_at", ""),
                "updated_at": meta.get("updated_at", ""),
            })

        return {"knowledge_bases": result}

    def get_document_outline(self, knowledge_base: str, filename: str) -> dict:
        """Return distinct chapters stored for a given file as an outline."""
        available = self._list_kb_names()
        if knowledge_base not in available:
            raise ValueError(
                f"Knowledge base '{knowledge_base}' not found. Available: {available}"
            )

        kb_dir = self.config.knowledge_base_dir / knowledge_base
        chroma_dir = kb_dir / "chroma_db"

        try:
            client = chromadb.PersistentClient(path=str(chroma_dir))
            collection = client.get_collection("documents")
        except Exception as e:
            raise RuntimeError(f"Chroma read error: {e}") from e

        try:
            results = collection.get(
                where={"source_file": filename},
                include=["metadatas"],
            )
        except Exception as e:
            raise RuntimeError(f"Chroma query error: {e}") from e

        metadatas = results.get("metadatas", [])
        if not metadatas:
            return {"filename": filename, "outline": []}

        # Deduplicate chapters while preserving order
        seen: set[str] = set()
        outline = []
        for meta in metadatas:
            chapter = meta.get("chapter", "")
            page_or_index = meta.get("page_or_index", "")
            if not chapter or chapter in seen:
                continue
            seen.add(chapter)
            # Determine level from " > " separators
            level = len(chapter.split(" > "))
            outline.append({
                "title": chapter.split(" > ")[-1],
                "level": level,
                "page_or_index": page_or_index,
            })

        return {"filename": filename, "outline": outline}
