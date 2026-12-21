"""A small, versioned Chroma index of reviewed ATS passages only."""
import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parents[1] / "knowledge_base" / "ats_v2"
_lock = Lock()


def passages():
    sources = json.loads((ROOT / "sources.json").read_text())
    chunks = json.loads((ROOT / "chunks.json").read_text())
    seen = set()
    for chunk in chunks:
        source = sources[chunk["publisher"]]
        if chunk["id"] in seen or not 100 <= len(chunk["content"].split()) <= 200:
            raise ValueError(f"Invalid ATS passage: {chunk['id']}")
        seen.add(chunk["id"])
        yield {**source, **chunk}


def vector(concepts, vocabulary):
    # Independent, human-readable dimensions. No model download or API key.
    return [float(term in concepts) for term in vocabulary]


@lru_cache(maxsize=1)
def _index():
    import chromadb
    from chromadb.config import Settings

    rows = list(passages())
    vocabulary = sorted({term for row in rows for term in row["concepts"]})
    version = sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:16]
    client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    db = client.get_or_create_collection(
        name=f"ats-v2-{version}", embedding_function=None,
        configuration={"hnsw": {"space": "ip"}},
    )
    db.upsert(
        ids=[row["id"] for row in rows],
        documents=[row["content"] for row in rows],
        embeddings=[vector(row["concepts"], vocabulary) for row in rows],
        metadatas=[{**{k: v for k, v in row.items() if k != "content"},
                    "concepts": ", ".join(row["concepts"])} for row in rows],
    )
    return db, vocabulary


def get_index():
    with _lock:
        return _index()


def retrieve(concepts, k=4):
    """Cover each requested topic in order, breaking ties by editorial rank."""
    db, vocabulary = get_index()
    topics = list(dict.fromkeys(term for term in concepts if term in vocabulary))
    if not topics or k <= 0:
        return []
    result = db.query(query_embeddings=[vector(topics, vocabulary)], n_results=db.count(),
                      include=["documents", "metadatas", "distances"])
    rows = [{**meta, "content": doc} for meta, doc, distance in zip(
        result["metadatas"][0], result["documents"][0], result["distances"][0]
    ) if distance < 1]
    rows.sort(key=lambda row: (row["rank"], row["id"]))
    selected = []
    for topic in topics:
        if any(topic in row["concepts"].split(", ") for row in selected):
            continue
        match = next((row for row in rows if topic in row["concepts"].split(", ")), None)
        if match:
            selected.append(match)
    return selected[:k]
