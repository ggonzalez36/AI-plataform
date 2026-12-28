"""Document parsing (PDF, DOCX, Markdown, text) and chunking with page numbers."""
import io
import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import List, Optional

SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".md", ".txt")


class UnsupportedDocumentError(ValueError):
    """The file type is not supported."""


class UnreadableDocumentError(ValueError):
    """The file is damaged, encrypted, or has no extractable text."""


@dataclass(frozen=True)
class Page:
    text: str
    number: Optional[int] = None  # only PDFs have real page numbers


@dataclass(frozen=True)
class Chunk:
    text: str
    index: int
    page: Optional[int] = None


def _parse_pdf(data: bytes) -> List[Page]:
    from pypdf import PdfReader

    return [
        Page(text=page.extract_text() or "", number=number)
        for number, page in enumerate(PdfReader(io.BytesIO(data)).pages, start=1)
    ]


def _parse_docx(data: bytes) -> List[Page]:
    from docx import Document

    document = Document(io.BytesIO(data))
    blocks = [p.text for p in document.paragraphs]
    for table in document.tables:
        blocks.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
    return [Page(text="\n\n".join(blocks))]


def parse_document(filename: str, data: bytes) -> List[Page]:
    """Extracts text from a file. Raises UnsupportedDocumentError or UnreadableDocumentError."""
    extension = PurePath(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedDocumentError(
            f"Unsupported file type '{extension}'. Use one of: {', '.join(SUPPORTED_EXTENSIONS)}"
        )
    try:
        if extension == ".pdf":
            pages = _parse_pdf(data)
        elif extension == ".docx":
            pages = _parse_docx(data)
        else:
            pages = [Page(text=data.decode("utf-8"))]
    except Exception as exc:
        raise UnreadableDocumentError(f"Could not read '{filename}'") from exc

    if not any(page.text.strip() for page in pages):
        raise UnreadableDocumentError(f"'{filename}' has no extractable text (scanned files need OCR)")
    return pages


def chunk_pages(pages: List[Page], max_words: int = 120, overlap: int = 25) -> List[Chunk]:
    """Splits text into overlapping word windows.

    A chunk never crosses a page (so its citation is exact) nor a Markdown heading
    (so unrelated sections are not mixed in one vector).
    """
    if not 0 <= overlap < max_words:
        raise ValueError("overlap must be >= 0 and smaller than max_words")

    chunks: List[Chunk] = []
    for page in pages:
        for section in re.split(r"(?m)^(?=#{1,6} )", page.text):
            words = section.split()
            start = 0
            while start < len(words):
                chunks.append(Chunk(" ".join(words[start:start + max_words]), len(chunks), page.number))
                if start + max_words >= len(words):
                    break
                start += max_words - overlap
    return chunks
