import time
from typing import Optional
from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile, status
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from src.config import config
from src.core import qa
from src.core.documents import UnreadableDocumentError, UnsupportedDocumentError
from src.core.ingestion import ingest_file
from src.core.qdrant_store import vector_store
from src.eval.metrics import evaluator
from src.security.dlp import redactor
from src.api.models import (
    Citation,
    DocumentUploadResponse,
    DocumentIngestRequest,
    DocumentIngestResponse,
    DocumentQueryRequest,
    DocumentQueryResponse,
    DocumentMatch,
)

router = APIRouter()

# Prometheus Telemetry Metrics
RAG_REQUEST_COUNT = Counter(
    "rag_requests_total",
    "Total RAG requests processed",
    ["endpoint", "status"]
)
RAG_LATENCY = Histogram(
    "rag_request_duration_seconds",
    "Latency of RAG operations in seconds",
    ["operation"]
)
SECURITY_EVENTS = Counter(
    "rag_security_events_total",
    "Security guardrail events triggered",
    ["type", "rule"]
)

@router.get("/healthz")
def healthz():
    return {
        "status": "UP",
        "service": "hybrid-rag-engine",
        "qdrant_connected": vector_store.connected,
        "qdrant_host": config.qdrant_host,
        "qdrant_port": config.qdrant_port,
        "collection": config.collection_name,
        "indexed_documents": vector_store.count(),
        "guardrails_active": True,
        "dlp_redactor_active": True,
    }

@router.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

@router.post("/api/v1/documents/ingest", response_model=DocumentIngestResponse, status_code=status.HTTP_201_CREATED)
def ingest_document(req: DocumentIngestRequest, x_trace_id: Optional[str] = Header(None)):
    try:
        # 1. Apply Sensitive Data Loss Prevention (PII Sanitization)
        sanitized_content, redaction_counts = redactor.sanitize(req.content)
        sanitized_title, _ = redactor.sanitize(req.title)

        if redaction_counts:
            SECURITY_EVENTS.labels(type="pii_redaction", rule="INGEST_DLP").inc()

        # 2. Ingest sanitized document into Vector Store
        with RAG_LATENCY.labels(operation="ingest").time():
            doc_id = vector_store.ingest(
                title=sanitized_title,
                content=sanitized_content,
                category=req.category,
                metadata={**(req.metadata or {}), "redactions": redaction_counts},
            )

        RAG_REQUEST_COUNT.labels(endpoint="/api/v1/documents/ingest", status="201").inc()
        msg = f"Document '{sanitized_title}' indexed successfully."
        if redaction_counts:
            msg += f" (DLP sanitized: {redaction_counts})"

        return DocumentIngestResponse(
            id=doc_id,
            status="SUCCESS",
            message=msg,
            collection=config.collection_name,
        )
    except Exception as e:
        RAG_REQUEST_COUNT.labels(endpoint="/api/v1/documents/ingest", status="500").inc()
        raise HTTPException(status_code=500, detail=f"Failed to ingest document: {str(e)}")

@router.post("/api/v1/documents/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
def upload_document(file: UploadFile = File(...), category: str = Form("general")):
    """Indexes a PDF, DOCX, Markdown or text file"""
    endpoint = "/api/v1/documents/upload"

    def fail(code: int, detail: str) -> HTTPException:
        RAG_REQUEST_COUNT.labels(endpoint=endpoint, status=str(code)).inc()
        return HTTPException(status_code=code, detail=detail)

    data = file.file.read(config.max_upload_bytes + 1)
    if len(data) > config.max_upload_bytes:
        raise fail(413, f"File is larger than {config.max_upload_bytes} bytes")
    try:
        with RAG_LATENCY.labels(operation="upload").time():
            result = ingest_file(file.filename or "", data, category)
    except UnsupportedDocumentError as e:
        raise fail(415, str(e))
    except UnreadableDocumentError as e:
        raise fail(422, str(e))

    if result.redactions:
        SECURITY_EVENTS.labels(type="pii_redaction", rule="INGEST_DLP").inc()
    RAG_REQUEST_COUNT.labels(endpoint=endpoint, status="201").inc()
    return DocumentUploadResponse(**vars(result))

@router.post("/api/v1/documents/query", response_model=DocumentQueryResponse)
def query_documents(req: DocumentQueryRequest, x_trace_id: Optional[str] = Header(None)):
    start_time = time.time()

    try:
        # Guardrail, PII redaction, retrieval and answer
        with RAG_LATENCY.labels(operation="query").time():
            result = qa.ask(
                req.query,
                top_k=req.top_k,
                category=req.category_filter,
                dense_weight=req.dense_weight,
                sparse_weight=req.sparse_weight,
            )

        matches = [
            DocumentMatch(
                id=m["id"],
                score=m["score"],
                dense_score=m.get("dense_score"),
                sparse_score=m.get("sparse_score"),
                rrf_score=m.get("rrf_score", m["score"]),
                title=m["title"],
                snippet=m["snippet"],
                category=m.get("category", "general"),
                page=m.get("metadata", {}).get("page"),
            )
            for m in result.matches
        ]
        cited = [matches[i] for i in result.answer.citations]

        # Ragas evaluation
        eval_metrics = evaluator.evaluate(
            query=result.query,
            retrieved_snippets=[m.snippet for m in matches],
            synthesized_answer=result.answer.text,
        )

        latency_ms = round((time.time() - start_time) * 1000, 2)
        RAG_REQUEST_COUNT.labels(endpoint="/api/v1/documents/query", status="200").inc()

        return DocumentQueryResponse(
            query=result.query,
            matches=matches,
            synthesized_answer=result.answer.text,
            answered=result.answer.answered,
            answer_mode=result.answer.mode,
            citations=[Citation(title=m.title, page=m.page, match_id=m.id) for m in cited],
            retrieval_strategy="Hybrid (Dense HNSW + Sparse BM25 with RRF Fusion)",
            latency_ms=latency_ms,
            collection=config.collection_name,
            metrics=eval_metrics,
            trace_id=x_trace_id,
        )
    except qa.PromptInjectionError as e:
        SECURITY_EVENTS.labels(type="prompt_injection", rule=e.rule or "UNKNOWN").inc()
        RAG_REQUEST_COUNT.labels(endpoint="/api/v1/documents/query", status="400").inc()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "Security Guardrail Violation",
                "code": "PROMPT_INJECTION_DETECTED",
                "message": str(e),
                "threat_score": e.threat_score,
                "rule": e.rule,
                "trace_id": x_trace_id,
            }
        )
    except Exception as e:
        RAG_REQUEST_COUNT.labels(endpoint="/api/v1/documents/query", status="500").inc()
        raise HTTPException(status_code=500, detail=f"Hybrid search failed: {str(e)}")
