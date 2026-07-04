"""Acceso a la tabla `document_chunks` en Supabase (pgvector).

- insert_chunks: inserta chunks + embeddings en lotes.
- match_chunks: búsqueda semántica vía la función RPC `match_document_chunks`,
  que combina similitud coseno + filtro por doc_ids en una sola query.
- keyword_search_chunks: búsqueda lexical que complementa a la semántica.

Los documentos son globales (no hay filtro por usuario).
"""
import asyncio

from app.config import settings
from app.db.session import get_supabase
from app.utils.logger import get_logger

logger = get_logger(__name__)

_INSERT_BATCH = 100


async def insert_chunks(
    doc_id: str,
    doc_name: str,
    chunks: list[dict],
    embeddings: list[list[float]],
) -> int:
    """Inserta los chunks vectorizados. doc_name va duplicado en cada fila para
    poder citar sin JOIN (decisión de diseño del esquema)."""
    rows = [
        {
            "doc_id": doc_id,
            "doc_name": doc_name,
            "page_number": chunk["page_number"],
            "chunk_index": chunk["chunk_index"],
            "content": chunk["content"],
            "embedding": embedding,
        }
        for chunk, embedding in zip(chunks, embeddings)
    ]

    def _run() -> None:
        client = get_supabase()
        for start in range(0, len(rows), _INSERT_BATCH):
            client.table("document_chunks").insert(rows[start : start + _INSERT_BATCH]).execute()

    await asyncio.to_thread(_run)
    logger.info("Insertados %d chunks para doc=%s ('%s')", len(rows), doc_id, doc_name)
    return len(rows)


async def keyword_search_chunks(
    doc_ids: list[str] | None,
    patterns: list[str],
    per_pattern: int = 3,
) -> list[dict]:
    """Búsqueda lexical (ILIKE) que complementa al retrieval semántico.

    Los embeddings distinguen mal los números ("artículo 4" ≈ "artículo 40"),
    así que las referencias exactas detectadas en la pregunta se buscan también
    de forma literal. `patterns` son substrings tipo 'tículo 4' y el llamador
    hace el filtrado fino con regex."""

    def _run() -> list[dict]:
        client = get_supabase()
        results: list[dict] = []
        for pattern in patterns:
            query = (
                client.table("document_chunks")
                .select("id, doc_id, doc_name, page_number, content")
                .ilike("content", f"%{pattern}%")
                .limit(per_pattern * 5)
            )
            if doc_ids:
                query = query.in_("doc_id", doc_ids)
            results.extend(query.execute().data)
        return results

    results = await asyncio.to_thread(_run)
    logger.info("Búsqueda lexical patrones=%s → %d chunks", patterns, len(results))
    return results


async def match_chunks(
    query_embedding: list[float],
    doc_ids: list[str] | None,
) -> list[dict]:
    """Invoca la RPC match_document_chunks. doc_ids=None → buscar en todos los
    documentos."""

    def _run() -> list[dict]:
        response = get_supabase().rpc(
            "match_document_chunks",
            {
                "query_embedding": query_embedding,
                "match_doc_ids": doc_ids or None,
                "match_count": settings.TOP_K_RESULTS,
                "match_threshold": settings.SCORE_THRESHOLD,
            },
        ).execute()
        return response.data or []

    results = await asyncio.to_thread(_run)
    logger.info(
        "Búsqueda semántica docs=%s → %d chunks recuperados",
        "todos" if not doc_ids else len(doc_ids),
        len(results),
    )
    return results
