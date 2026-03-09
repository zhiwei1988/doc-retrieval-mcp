"""Command-line interface for doc-retrieval-mcp."""
import argparse
import json
import logging
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)

from .config import load_config
from .indexer import Indexer
from .retriever import Retriever


def cmd_index(args, indexer: Indexer):
    source_dir = Path(args.dir).resolve()
    try:
        result = indexer.index(
            kb_name=args.kb,
            source_dir=source_dir,
            force_rebuild=args.force,
        )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"Status  : {result.status}")
    print(f"Added   : {result.added}")
    print(f"Updated : {result.updated}")
    print(f"Skipped : {result.skipped}")
    print(f"Failed  : {result.failed}")
    if result.failed_files:
        print("Failed files:")
        for ff in result.failed_files:
            print(f"  - {ff['filename']}: {ff['reason']}")


def cmd_list(args, retriever: Retriever):
    result = retriever.list_knowledge_bases()
    kbs = result["knowledge_bases"]
    if not kbs:
        print("No knowledge bases found.")
        return
    for kb in kbs:
        print(f"{kb['name']}: {kb['document_count']} docs, {kb['chunk_count']} chunks | updated: {kb['updated_at']}")


def cmd_search(args, retriever: Retriever):
    try:
        result = retriever.search(
            query=args.query,
            knowledge_base=args.kb if hasattr(args, "kb") else None,
            top_k=args.top_k if hasattr(args, "top_k") else None,
        )
    except (ValueError, RuntimeError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    hits = result["results"]
    if not hits:
        print("No results found.")
        return
    for i, hit in enumerate(hits, start=1):
        print(f"[{i}] score={hit['score']} | {hit['knowledge_base']} / {hit['source_file']} | {hit['chapter']}")
        print(f"    {hit['content'][:200].replace(chr(10), ' ')}")
        print()


def main():
    parser = argparse.ArgumentParser(prog="cli.py", description="doc-retrieval-mcp CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    # index
    p_index = sub.add_parser("index", help="Build or update a knowledge base index")
    p_index.add_argument("--kb", required=True, help="Knowledge base name")
    p_index.add_argument("--dir", required=True, help="Source document directory path")
    p_index.add_argument("--force", action="store_true", help="Force full rebuild")

    # list
    sub.add_parser("list", help="List all knowledge bases")

    # search
    p_search = sub.add_parser("search", help="Search a knowledge base (for debugging)")
    p_search.add_argument("--kb", help="Knowledge base name (omit to search all)")
    p_search.add_argument("--query", required=True, help="Search query")
    p_search.add_argument("--top-k", dest="top_k", type=int, default=None, help="Number of results")

    args = parser.parse_args()

    config = load_config()
    indexer = Indexer(config)
    retriever = Retriever(config)

    if args.command == "index":
        cmd_index(args, indexer)
    elif args.command == "list":
        cmd_list(args, retriever)
    elif args.command == "search":
        cmd_search(args, retriever)


if __name__ == "__main__":
    main()
