import uuid

from qdrant_client import QdrantClient

from src.core.qdrant_store import SEED_DOCUMENTS, QdrantStore, to_point_id


def test_point_ids_are_stable_uuids():
    assert to_point_id("doc-001") == to_point_id("doc-001")
    assert uuid.UUID(to_point_id("doc-001"))
    original = str(uuid.uuid4())
    assert to_point_id(original) == original


def test_search_through_the_qdrant_client():
    """Uses Qdrant's local mode, so ids, vectors and queries go through the real client."""
    store = QdrantStore()
    store.client, store.connected = QdrantClient(":memory:"), True
    store._ensure_collection()
    assert store.connected
    assert store.client.count(store.collection_name).count == len(SEED_DOCUMENTS)

    store.ingest("Towing", "Towing is covered up to 100 USD.", "auto", {"page": 4}, doc_id="towing:0")
    store._memory_store.clear()  # results must come from Qdrant
    match = store.hybrid_search("towing limit", category_filter="auto")[0]
    assert store.connected
    assert (match["id"], match["metadata"]["page"]) == ("towing:0", 4)
