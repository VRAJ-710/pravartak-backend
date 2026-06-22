"""
RAG Ingestion Script — Reads model_training_final.xlsx, chunks, embeds, stores in ChromaDB.

Usage: python -m rag.ingest
Must be run from the backend/ directory.

This script:
1. Reads all sheets from model_training_final.xlsx
2. Cleans and normalizes data
3. Chunks by row with metadata
4. Generates embeddings using sentence-transformers (local)
5. Stores in ChromaDB
6. Is idempotent (re-running clears and rebuilds)
"""

import os
import sys
import shutil
import logging
from pathlib import Path

import openpyxl

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("rag.ingest")


def load_env():
    """Load .env file if present."""
    try:
        from dotenv import load_dotenv
        env_path = Path(__file__).parent.parent / ".env"
        if env_path.exists():
            load_dotenv(env_path)
    except ImportError:
        pass


def get_config():
    """Get configuration from environment."""
    load_env()
    return {
        "knowledge_base_path": os.getenv("KNOWLEDGE_BASE_PATH", "./rag/model_training_final.xlsx"),
        "vector_store_path": os.getenv("VECTOR_STORE_PATH", "./rag/chroma_db"),
    }


def read_excel(filepath: str) -> list[dict]:
    """Read all sheets from Excel file and return list of chunk dicts."""
    logger.info(f"Reading Excel file: {filepath}")

    if not os.path.exists(filepath):
        logger.error(f"File not found: {filepath}")
        sys.exit(1)

    wb = openpyxl.load_workbook(filepath)
    chunks = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        headers = [cell.value for cell in ws[1]] if ws.max_row > 0 else []

        if not headers or all(h is None for h in headers):
            logger.warning(f"Skipping empty sheet: {sheet_name}")
            continue

        logger.info(f"Processing sheet: {sheet_name} ({ws.max_row - 1} data rows, {len(headers)} columns)")

        for row_idx in range(2, ws.max_row + 1):
            row_values = [cell.value for cell in ws[row_idx]]

            # Skip completely empty rows
            if all(v is None or str(v).strip() == "" for v in row_values):
                continue

            # Build a dict of header -> value
            row_dict = {}
            for i, header in enumerate(headers):
                if header and i < len(row_values):
                    val = row_values[i]
                    if val is not None:
                        row_dict[str(header).strip()] = str(val).strip()

            if not row_dict:
                continue

            # Extract key fields for the chunk text
            sub_cat = row_dict.get("Sub-Category", "")
            frustration = row_dict.get("Frustration Theme", "")
            reason = row_dict.get("Articulated Reason", "")
            severity = row_dict.get("Severity Level", "")

            # Create structured text for embedding
            text = f"{sub_cat}: {frustration}. {reason} [Severity: {severity}]"

            if text.strip() and frustration:
                chunks.append({
                    "text": text,
                    "metadata": {
                        "sheet": sheet_name,
                        "row_index": row_idx,
                        "Category": row_dict.get("Category", ""),
                        "Sub-Category": sub_cat,
                        "Frustration Theme": frustration,
                        "Articulated Reason": reason,
                        "Severity Level": severity,
                        "Affected Service Area": row_dict.get("Affected Service Area", ""),
                        "Source Type": row_dict.get("Source Type", ""),
                    },
                })

    logger.info(f"Total chunks extracted: {len(chunks)}")
    return chunks


def create_embeddings_and_store(chunks: list[dict], config: dict):
    """Generate embeddings and store in ChromaDB."""
    import chromadb

    vector_store_path = config["vector_store_path"]

    # Idempotent: clear existing store
    if os.path.exists(vector_store_path):
        logger.info(f"Clearing existing vector store at: {vector_store_path}")
        shutil.rmtree(vector_store_path)

    os.makedirs(vector_store_path, exist_ok=True)

    # Initialize ChromaDB
    logger.info("Initializing ChromaDB...")
    client = chromadb.PersistentClient(path=vector_store_path)

    # Use sentence-transformers for local embeddings
    logger.info("Loading embedding model (all-MiniLM-L6-v2)...")
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer("all-MiniLM-L6-v2")

    # Create or get collection
    collection = client.get_or_create_collection(
        name="pravartak_knowledge",
        metadata={"description": "Pravartak government frustration knowledge base"},
    )

    # Process in batches
    batch_size = 50
    total = len(chunks)

    for i in range(0, total, batch_size):
        batch = chunks[i:i + batch_size]
        texts = [c["text"] for c in batch]
        metadatas = [c["metadata"] for c in batch]
        ids = [f"chunk_{i + j}" for j in range(len(batch))]

        # Generate embeddings
        embeddings = model.encode(texts, show_progress_bar=False).tolist()

        # Add to collection
        collection.add(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        logger.info(f"  Embedded {min(i + batch_size, total)}/{total} chunks")

    logger.info(f"Ingestion complete! {total} chunks stored in ChromaDB at {vector_store_path}")
    logger.info(f"Collection count: {collection.count()}")


def main():
    """Main ingestion entry point."""
    config = get_config()

    logger.info("=" * 60)
    logger.info("Pravartak RAG Ingestion Pipeline")
    logger.info("=" * 60)
    logger.info(f"Knowledge base: {config['knowledge_base_path']}")
    logger.info(f"Vector store: {config['vector_store_path']}")

    # Read and parse Excel
    chunks = read_excel(config["knowledge_base_path"])

    if not chunks:
        logger.error("No data found in the knowledge base. Aborting.")
        sys.exit(1)

    # Create embeddings and store
    create_embeddings_and_store(chunks, config)

    logger.info("=" * 60)
    logger.info(f"Ingested {len(chunks)} records into Chroma")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
