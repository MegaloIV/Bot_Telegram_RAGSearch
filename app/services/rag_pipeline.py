"""Pipeline RAG: retrieval híbrido en Supabase + generación con Groq.

Flujo:
1. La pregunta se vectoriza LOCALMENTE con el mismo modelo E5 usado al indexar
   (con el prefijo 'query: ' que exige el modelo).
2. Retrieval híbrido: búsqueda semántica (RPC pgvector) + búsqueda lexical de
   referencias exactas tipo "artículo N" (los embeddings distinguen mal los
   números, así que esas referencias se refuerzan con búsqueda literal).
3. Si no se recupera ningún chunk, NO se llama a Groq: se responde honestamente
   que no hay información relevante.
4. Si hay chunks, se arma el contexto citando documento y página, y se genera
   la respuesta final con Groq.
"""
import asyncio
import re

from app.config import settings
from app.services import llm_client, vector_store
from app.services.embeddings import get_embedding_service
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Referencias exactas tipo "artículo 4" / "articulo N° 4" en la pregunta
_REF_ARTICULO = re.compile(r"art[íi]culos?\s*(?:n[°º]?\s*)?(\d+)", re.IGNORECASE)


async def _lexical_chunks(question: str, doc_ids: list[str] | None) -> list[dict]:
    """Recupera chunks que contienen literalmente los artículos citados en la pregunta."""
    numbers = _REF_ARTICULO.findall(question)
    if not numbers:
        return []

    # 'tículo N' matchea 'Artículo N' y 'artículo N' vía ILIKE (insensible a mayúsculas)
    candidates = await vector_store.keyword_search_chunks(
        doc_ids, [f"tículo {n}" for n in numbers]
    )
    # Filtrado fino: 'artículo 4' no debe matchear 'artículo 40' → (?!\d)
    selected: list[dict] = []
    for number in numbers:
        exact = re.compile(rf"art[íi]culos?\s*(?:n[°º]?\s*)?{number}(?!\d)", re.IGNORECASE)
        hits = [c for c in candidates if exact.search(c["content"])]
        selected.extend(hits[:3])
    return selected


def _build_context(chunks: list[dict]) -> str:
    """Concatena los chunks recuperados citando doc_name y page_number de cada uno."""
    blocks = []
    for chunk in chunks:
        blocks.append(
            f"[Documento: {chunk['doc_name']} — Página {chunk['page_number']}]\n{chunk['content']}"
        )
    return "\n\n---\n\n".join(blocks)


def _collect_sources(chunks: list[dict]) -> list[dict]:
    """Fuentes estructuradas para el frontend: documento → páginas ordenadas."""
    by_doc: dict[str, set[int]] = {}
    for chunk in chunks:
        by_doc.setdefault(chunk["doc_name"], set()).add(chunk["page_number"])
    return [
        {"doc_name": doc, "pages": sorted(pages)} for doc, pages in by_doc.items()
    ]


async def answer_question(
    question: str,
    doc_ids: list[str] | None,
) -> tuple[str | None, list[dict]]:
    """Devuelve (respuesta, fuentes). respuesta=None si no se encontró contexto."""
    embedder = get_embedding_service()
    # encode es CPU/GPU-bound → hilo aparte para no bloquear el servidor
    query_embedding = await asyncio.to_thread(embedder.embed_query, question)

    # Retrieval híbrido: semántico + lexical (referencias exactas)
    semantic = await vector_store.match_chunks(query_embedding, doc_ids)
    lexical = await _lexical_chunks(question, doc_ids)

    # Los hits lexicales van primero (son referencias exactas pedidas por el
    # usuario); se eliminan duplicados conservando el orden.
    seen: set[str] = set()
    chunks: list[dict] = []
    for chunk in lexical + semantic:
        if chunk["id"] not in seen:
            seen.add(chunk["id"])
            chunks.append(chunk)

    if not chunks:
        logger.info("Sin chunks sobre el umbral; no se llama a Groq")
        return None, []

    context = _build_context(chunks)
    answer = await llm_client.generate_answer(context, question)
    return answer, _collect_sources(chunks)
