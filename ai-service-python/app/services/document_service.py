import logging
import tempfile
import os

import pymupdf
from fastapi import HTTPException

from app.core.database import get_connection
from app.rag.chunker import chunk_text
from app.rag.embeddings import create_embeddings

logger = logging.getLogger(__name__)

MAX_CHUNKS = int(os.getenv("MAX_CHUNKS", "600"))
BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "8"))


def extract_text(data: bytes) -> str:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise HTTPException(422, "This PDF is password protected.")
            return "\n".join(page.get_text() for page in pdf)
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("PDF parsing failed")
        raise HTTPException(422, "This file is not a readable PDF.") from error


def save_document(file, user_id: int):
    filename = os.path.basename(file.filename or "document.pdf")
    text = extract_text(file.file.read())
    chunks = chunk_text(text)

    if not chunks:
        raise HTTPException(422, "No text found. Scanned or image-only PDFs are not supported.")
    if len(chunks) > MAX_CHUNKS:
        raise HTTPException(413, "This PDF is too long to index.")

    # Embed before opening the database connection, so it does not sit idle.
    try:
        embeddings = []
        for start in range(0, len(chunks), BATCH_SIZE):
            embeddings.extend(create_embeddings(chunks[start:start + BATCH_SIZE]))
    except Exception as error:
        logger.exception("Embedding generation failed")
        raise HTTPException(503, "Embedding model failed. Check the AI service logs.") from error

    conn = None
    try:
        conn = get_connection()
        with conn, conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO documents (filename, user_id) VALUES (%s, %s) RETURNING id",
                (filename, user_id),
            )
            document_id = cursor.fetchone()[0]
            cursor.executemany(
                """
                INSERT INTO document_chunks (document_id, chunk_index, chunk_text, embedding)
                VALUES (%s, %s, %s, %s::vector)
                """,
                [
                    (document_id, index, chunk, str(vector.tolist()))
                    for index, (chunk, vector) in enumerate(zip(chunks, embeddings))
                ],
            )
    except Exception as error:
        logger.exception("Storing document failed")
        raise HTTPException(500, "Database storage failed. Check the pgvector schema.") from error
    finally:
        if conn is not None:
            conn.close()

    return {"document_id": document_id, "filename": filename, "chunk_count": len(chunks)}
