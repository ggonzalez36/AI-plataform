"""Ingestion pipeline: parse -> redact PII -> chunk -> index."""
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

from src.core.documents import SUPPORTED_EXTENSIONS, Page, chunk_pages, parse_document
from src.core.qdrant_store import vector_store
from src.security.dlp import redactor

logger = logging.getLogger("hybrid-rag.ingestion")


@dataclass
class IngestResult:
    document_id: str
    title: str
    chunks: int
    pages: int
    redactions: Dict[str, int] = field(default_factory=dict)


def ingest_file(filename: str, data: bytes, category: str = "general") -> IngestResult:
    """Indexes a file. The same file name and content always produce the same ids."""
    redactions: Dict[str, int] = {}
    clean_pages = []
    pages = parse_document(filename, data)
    for page in pages:
        text, counts = redactor.sanitize(page.text)
        clean_pages.append(Page(text=text, number=page.number))
        for kind, count in counts.items():
            redactions[kind] = redactions.get(kind, 0) + count

    title, _ = redactor.sanitize(filename)
    content_key = "\n".join(page.text for page in clean_pages)
    document_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{title}\n{content_key}"))
    chunks = chunk_pages(clean_pages)
    for chunk in chunks:
        vector_store.ingest(
            title=title,
            content=chunk.text,
            category=category,
            metadata={"document_id": document_id, "page": chunk.page, "chunk": chunk.index},
            doc_id=f"{document_id}:{chunk.index}",
        )
    return IngestResult(document_id, title, len(chunks), len(pages), redactions)


def ingest_directory(directory: str, category: str = "general") -> int:
    """Indexes every supported file in a directory; returns how many were indexed."""
    indexed = 0
    for path in sorted(Path(directory).iterdir()):
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            ingest_file(path.name, path.read_bytes(), category)
            indexed += 1
        except ValueError as exc:
            logger.warning("Skipped %s: %s", path.name, exc)
    return indexed
