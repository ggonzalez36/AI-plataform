import json

import httpx
import pytest

from src.config import config
from src.core.answering import NO_ANSWER, generate_answer

MATCHES = [
    {"title": "auto.md", "category": "insurance", "snippet": "The collision deductible is 500 USD."},
    {"title": "home.pdf", "category": "insurance", "snippet": "Flood damage is excluded."},
]


@pytest.fixture
def llm(monkeypatch):
    """Configures a fake LLM; returns a function that builds a client with a fixed reply."""
    monkeypatch.setattr(config, "llm_api_key", "test-key")
    monkeypatch.setattr(config, "llm_model", "test-model")

    def build(content, status=200, seen=None):
        def handler(request):
            if seen is not None:
                seen.append(json.loads(request.content))
            body = content if isinstance(content, str) else json.dumps(content)
            return httpx.Response(status, json={"choices": [{"message": {"content": body}}]})
        return httpx.Client(transport=httpx.MockTransport(handler))
    return build


def test_extractive_answer_cites_the_best_match():
    answer = generate_answer("What does flood damage exclude?", MATCHES)
    assert (answer.mode, answer.answered, answer.citations) == ("extractive", True, [1])


def test_extractive_mode_admits_it_does_not_know():
    answer = generate_answer("Who is the chief executive?", MATCHES)
    assert not answer.answered and answer.text == NO_ANSWER and answer.citations == []


def test_llm_answer_with_citations(llm):
    seen = []
    client = llm({"answerable": True, "answer": "It is 500 USD.", "citations": [1]}, seen=seen)
    answer = generate_answer("Collision deductible?", MATCHES, client)
    assert (answer.text, answer.mode, answer.citations) == ("It is 500 USD.", "llm", [0])
    assert "[1] auto.md" in seen[0]["messages"][1]["content"]


@pytest.mark.parametrize("reply", [
    {"answerable": False, "answer": "", "citations": []},
    {"answerable": True, "answer": "Made up", "citations": []},
    {"answerable": True, "answer": "Made up", "citations": [9, 0, "1", True]},
    {"answerable": "false", "answer": "Made up", "citations": [1]},
])
def test_ungrounded_llm_answers_are_not_shown(llm, reply):
    answer = generate_answer("Collision deductible?", MATCHES, llm(reply))
    assert not answer.answered and answer.text == NO_ANSWER


@pytest.mark.parametrize("content,status", [
    ("not json", 200), ("[]", 200), ({}, 500),
    ({"answerable": True, "answer": "x", "citations": None}, 200),
])
def test_llm_failure_falls_back_to_extractive(llm, content, status):
    answer = generate_answer("Collision deductible?", MATCHES, llm(content, status))
    assert answer.mode == "extractive" and answer.answered
