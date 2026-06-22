"""
RAG Retrieval — Query the ChromaDB vector store for relevant chunks.
"""

import os
import logging
from pathlib import Path

logger = logging.getLogger("rag.retrieve")

_collection = None
_model = None


def _init():
    """Lazy initialization of ChromaDB client and embedding model."""
    global _collection, _model

    if _collection is not None:
        return

    try:
        from dotenv import load_dotenv
        env_path = Path(__file__).parent.parent / ".env"
        if env_path.exists():
            load_dotenv(env_path)
    except ImportError:
        pass

    vector_store_path = os.getenv("VECTOR_STORE_PATH", "./rag/chroma_db")

    if not os.path.exists(vector_store_path):
        raise RuntimeError(
            f"Vector store not found at {vector_store_path}. "
            "Run 'python -m rag.ingest' first."
        )

    import chromadb
    from sentence_transformers import SentenceTransformer

    logger.info(f"Loading vector store from: {vector_store_path}")
    client = chromadb.PersistentClient(path=vector_store_path)
    _collection = client.get_collection("pravartak_knowledge")

    logger.info("Loading embedding model...")
    _model = SentenceTransformer("all-MiniLM-L6-v2")

    logger.info(f"Retrieval ready. Collection has {_collection.count()} chunks.")


def retrieve_chunks(query: str, top_k: int = 10) -> list[dict]:
    """
    Retrieve top-k relevant chunks for a query.
    Returns list of dicts with: text, metadata, distance.
    """
    _init()

    query_embedding = _model.encode([query]).tolist()

    results = _collection.query(
        query_embeddings=query_embedding,
        n_results=min(top_k, _collection.count()),
        include=["documents", "metadatas", "distances"],
    )

    chunks = []
    if results and results["documents"]:
        for i, doc in enumerate(results["documents"][0]):
            chunks.append({
                "text": doc,
                "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                "distance": results["distances"][0][i] if results["distances"] else 0,
            })

    logger.info(f"Retrieved {len(chunks)} chunks for query: {query[:80]}...")
    return chunks
