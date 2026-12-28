import os
from dataclasses import dataclass

@dataclass
class RAGConfig:
    port: int = int(os.getenv("PORT", "8001"))
    qdrant_host: str = os.getenv("QDRANT_HOST", "qdrant")
    qdrant_port: int = int(os.getenv("QDRANT_PORT", "6333"))
    collection_name: str = os.getenv("COLLECTION_NAME", "enterprise_knowledge")
    dense_vector_dim: int = 384
    rrf_k: int = 60
    top_k_default: int = 3
    # Files in this directory are indexed at startup
    documents_dir: str = os.getenv("DOCUMENTS_DIR", "")
    max_upload_bytes: int = 4 * 1024 * 1024  # below the gateway's 5 MB body limit
    # Any API compatible with OpenAI chat completions; empty key = extractive answers
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "")
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
    # Extractive mode: share of question terms a chunk must contain to count as an answer
    min_term_coverage: float = 0.5
    environment: str = os.getenv("ENVIRONMENT", "development")

config = RAGConfig()
