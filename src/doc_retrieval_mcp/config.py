import yaml
from pathlib import Path
from dataclasses import dataclass
from typing import Optional


@dataclass
class Config:
    knowledge_base_dir: Path
    embedding_model: str
    model_cache_dir: Optional[Path]
    enable_mps: bool
    embedding_batch_size: int
    chunk_size: int
    chunk_overlap: int
    xlsx_batch_rows: int
    default_top_k: int


def load_config(config_path: Optional[Path] = None) -> Config:
    if config_path is None:
        # When installed as a package, config.yaml lives at the project root.
        # Try CWD first, then fall back to project root relative to this file.
        cwd_config = Path.cwd() / "config.yaml"
        if cwd_config.exists():
            config_path = cwd_config
        else:
            # src/doc_retrieval_mcp/config.py -> ../../config.yaml = project root
            config_path = Path(__file__).resolve().parent.parent.parent / "config.yaml"

    with open(config_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    project_root = config_path.parent

    kb_dir = raw.get("knowledge_base_dir", "./data/knowledge_bases")
    knowledge_base_dir = (project_root / kb_dir).resolve()

    model_cache_dir_raw = raw.get("model_cache_dir")
    model_cache_dir = Path(model_cache_dir_raw).resolve() if model_cache_dir_raw else None

    return Config(
        knowledge_base_dir=knowledge_base_dir,
        embedding_model=raw.get("embedding_model", "BAAI/bge-m3"),
        model_cache_dir=model_cache_dir,
        enable_mps=bool(raw.get("enable_mps", False)),
        embedding_batch_size=int(raw.get("embedding_batch_size", 32)),
        chunk_size=int(raw.get("chunk_size", 400)),
        chunk_overlap=int(raw.get("chunk_overlap", 50)),
        xlsx_batch_rows=int(raw.get("xlsx_batch_rows", 20)),
        default_top_k=int(raw.get("default_top_k", 5)),
    )
