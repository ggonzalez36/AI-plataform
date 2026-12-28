import io
from pathlib import Path

import pytest
from docx import Document

from src.core.documents import (
    Page, UnreadableDocumentError, UnsupportedDocumentError, chunk_pages, parse_document,
)

SAMPLE_PDF = Path(__file__).parents[1] / "samples" / "insurance" / "home_policy.pdf"


def test_pdf_keeps_page_numbers():
    pages = parse_document("home_policy.pdf", SAMPLE_PDF.read_bytes())
    assert [p.number for p in pages] == [1, 2]
    assert "Jewelry" in pages[0].text and "Flood" in pages[1].text


def test_docx_reads_paragraphs_and_tables():
    document = Document()
    document.add_paragraph("Coverage summary")
    row = document.add_table(rows=1, cols=2).rows[0]
    row.cells[0].text, row.cells[1].text = "Deductible", "500 USD"
    buffer = io.BytesIO()
    document.save(buffer)

    text = parse_document("summary.docx", buffer.getvalue())[0].text
    assert "Coverage summary" in text and "Deductible | 500 USD" in text


def test_rejects_unsupported_damaged_and_empty_files():
    with pytest.raises(UnsupportedDocumentError):
        parse_document("photo.png", b"x")
    with pytest.raises(UnreadableDocumentError):
        parse_document("broken.pdf", b"not a pdf")
    with pytest.raises(UnreadableDocumentError):
        parse_document("empty.txt", b"  \n ")


def test_chunks_overlap_and_lose_no_words():
    words = [f"w{i}" for i in range(250)]
    chunks = [c.text.split() for c in chunk_pages([Page(" ".join(words))], max_words=100, overlap=20)]
    assert all(len(c) <= 100 for c in chunks)
    assert chunks[0][-20:] == chunks[1][:20]
    assert {w for c in chunks for w in c} == set(words)


def test_chunks_do_not_cross_pages_or_headings():
    chunks = chunk_pages([Page("# A\none\n## B\ntwo", 1), Page("three", 2)])
    assert [(c.text, c.page, c.index) for c in chunks] == [("# A one", 1, 0), ("## B two", 1, 1), ("three", 2, 2)]
