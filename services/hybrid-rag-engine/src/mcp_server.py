"""MCP server (stdio): lets an AI assistant search and question the indexed documents.

Run with: python -m src.mcp_server
"""
from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer

from src.config import config
from src.core import qa
from src.core.ingestion import ingest_directory
from src.core.qdrant_store import vector_store

server = MCPServer("document-qa")


def _source(match: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "title": match["title"],
        "page": match.get("metadata", {}).get("page"),
        "text": match["snippet"],
        "score": match["score"],
    }


@server.tool()
def search_documents(query: str, top_k: int = 3, category: Optional[str] = None) -> List[Dict[str, Any]]:
    """Find the document passages most related to a query. Returns title, page, text and score."""
    _, matches = qa.search(query, top_k=max(1, min(top_k, 20)), category=category)
    return [_source(match) for match in matches]


@server.tool()
def ask_documents(question: str, top_k: int = 3, category: Optional[str] = None) -> Dict[str, Any]:
    """Answer a question from the indexed documents, with its sources.

    "answered" is false when the documents do not contain the answer.
    """
    result = qa.ask(question, top_k=max(1, min(top_k, 20)), category=category)
    return {
        "answered": result.answer.answered,
        "answer": result.answer.text,
        "sources": [_source(result.matches[i]) for i in result.answer.citations],
    }


@server.tool()
def list_documents() -> List[str]:
    """List the titles of the documents indexed by this server."""
    return vector_store.titles()


def main() -> None:
    if config.documents_dir:
        ingest_directory(config.documents_dir)
    server.run()


if __name__ == "__main__":
    main()
