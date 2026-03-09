"""MCP Server entry point. Runs in stdio mode."""
import json
import logging
import sys
from pathlib import Path
from typing import Optional

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
import mcp.types as types

from .config import load_config
from .indexer import Indexer
from .retriever import Retriever

# Log to stderr only — never stdout, which is reserved for MCP stdio protocol
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

config = load_config()
indexer = Indexer(config)
retriever = Retriever(config)

app = Server("doc-retrieval-mcp")


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search_documents",
            description="Semantic search across one or all knowledge bases. Returns relevant document chunks.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Natural language search query"},
                    "knowledge_base": {"type": "string", "description": "Knowledge base name; omit to search all"},
                    "top_k": {"type": "integer", "description": "Number of results (1-20)", "minimum": 1, "maximum": 20},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="list_knowledge_bases",
            description="List all available knowledge bases with basic statistics.",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="get_document_outline",
            description="Get the chapter/section outline of a specific document.",
            inputSchema={
                "type": "object",
                "properties": {
                    "knowledge_base": {"type": "string", "description": "Knowledge base name"},
                    "filename": {"type": "string", "description": "Filename with extension"},
                },
                "required": ["knowledge_base", "filename"],
            },
        ),
        Tool(
            name="index_documents",
            description="Index or incrementally update documents in a knowledge base from a local directory.",
            inputSchema={
                "type": "object",
                "properties": {
                    "knowledge_base": {"type": "string", "description": "Knowledge base name (created if absent)"},
                    "source_dir": {"type": "string", "description": "Absolute path to the document directory"},
                    "force_rebuild": {"type": "boolean", "description": "Force full rebuild (default false)"},
                },
                "required": ["knowledge_base", "source_dir"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        if name == "search_documents":
            result = retriever.search(
                query=arguments["query"],
                knowledge_base=arguments.get("knowledge_base"),
                top_k=arguments.get("top_k"),
            )

        elif name == "list_knowledge_bases":
            result = retriever.list_knowledge_bases()

        elif name == "get_document_outline":
            result = retriever.get_document_outline(
                knowledge_base=arguments["knowledge_base"],
                filename=arguments["filename"],
            )

        elif name == "index_documents":
            source_dir = Path(arguments["source_dir"])
            index_result = indexer.index(
                kb_name=arguments["knowledge_base"],
                source_dir=source_dir,
                force_rebuild=bool(arguments.get("force_rebuild", False)),
            )
            result = {
                "status": index_result.status,
                "added": index_result.added,
                "updated": index_result.updated,
                "skipped": index_result.skipped,
                "failed": index_result.failed,
                "failed_files": index_result.failed_files,
            }

        else:
            result = {"error": f"Unknown tool: {name}"}

    except ValueError as e:
        result = {"error": str(e)}
    except RuntimeError as e:
        result = {"error": str(e)}
    except Exception as e:
        logger.exception("Unexpected error in tool '%s'", name)
        result = {"error": f"Internal error: {e}"}

    return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def run():
    """Entry point for the ``doc-retrieval-mcp`` console script."""
    import asyncio
    asyncio.run(main())


if __name__ == "__main__":
    run()
