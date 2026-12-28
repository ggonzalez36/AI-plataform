"""Question-answering use case, shared by the REST API and the MCP server."""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.core.answering import Answer, generate_answer
from src.core.qdrant_store import vector_store
from src.security.dlp import redactor
from src.security.guardrails import guardrails


class PromptInjectionError(ValueError):
    def __init__(self, rule: Optional[str], threat_score: float):
        super().__init__(f"Query blocked by AI Security Guardrails ({rule})")
        self.rule = rule
        self.threat_score = threat_score


@dataclass
class QAResult:
    query: str
    matches: List[Dict[str, Any]]
    answer: Answer


def search(
    query: str,
    top_k: int = 3,
    category: Optional[str] = None,
    dense_weight: float = 0.5,
    sparse_weight: float = 0.5,
) -> "tuple[str, List[Dict[str, Any]]]":
    """Checks and redacts the query, then retrieves. Returns the redacted query and matches."""
    blocked, score, rule = guardrails.inspect(query)
    if blocked:
        raise PromptInjectionError(rule, score)
    clean_query, _ = redactor.sanitize(query)
    return clean_query, vector_store.hybrid_search(
        query=clean_query,
        top_k=top_k,
        category_filter=category,
        dense_weight=dense_weight,
        sparse_weight=sparse_weight,
    )


def ask(query: str, **search_options: Any) -> QAResult:
    clean_query, matches = search(query, **search_options)
    answer = generate_answer(clean_query, matches)
    answer.text, _ = redactor.sanitize(answer.text)
    return QAResult(clean_query, matches, answer)
