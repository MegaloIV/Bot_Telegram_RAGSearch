"""Pipeline de indexado en background: extracción → chunking → embeddings → Supabase.

Se lanza con asyncio.create_task desde los endpoints de admin; el estado del
documento pasa de 'processing' a 'ready' (o 'error') y el panel de admin lo
refleja al refrescar/pollear la lista.
"""
import asyncio
import os

from app.db import crud
from app.services.chunker import chunk_pages
from app.services.embeddings import get_embedding_service
from app.services.file_extractor import (
    ExtractionError,
    extract_docx,
    extract_pdf,
    extract_text_note,
)
from app.services import vector_store
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def process_file(doc: dict, temp_path: str, doc_type: str) -> None:
    """Indexa un archivo PDF/.docx ya descargado en temp_path."""
    try:
        extractor = extract_pdf if doc_type == "pdf" else extract_docx
        # La extracción es bloqueante (I/O + parsing) → hilo aparte
        pages = await asyncio.to_thread(extractor, temp_path)
        await _index_pages(doc, pages)
    except ExtractionError as exc:
        await _fail(doc, str(exc))
    except Exception:
        logger.exception("Error procesando documento %s", doc["id"])
        await _fail(doc, "error inesperado al procesar el archivo")
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass


async def process_text_note(doc: dict, text: str) -> None:
    """Indexa una nota de texto escrita por el admin."""
    try:
        pages = extract_text_note(text)
        await _index_pages(doc, pages)
    except ExtractionError as exc:
        await _fail(doc, str(exc))
    except Exception:
        logger.exception("Error procesando nota %s", doc["id"])
        await _fail(doc, "error inesperado al guardar la nota")


async def _index_pages(doc: dict, pages: list[dict]) -> None:
    chunks = chunk_pages(pages)
    if not chunks:
        await _fail(doc, "no se encontró texto indexable")
        return

    logger.info(
        "Doc %s: %d páginas → %d chunks; generando embeddings…",
        doc["id"], len(pages), len(chunks),
    )
    embedder = get_embedding_service()
    # Batch encoding en hilo aparte: mucho más eficiente que chunk por chunk
    embeddings = await asyncio.to_thread(
        embedder.embed_passages, [c["content"] for c in chunks]
    )
    await vector_store.insert_chunks(
        doc_id=doc["id"],
        doc_name=doc["filename"],
        chunks=chunks,
        embeddings=embeddings,
    )
    num_pages = len({p["page_number"] for p in pages})
    await crud.update_document_status(doc["id"], "ready", num_pages=num_pages)
    logger.info("Doc %s ('%s') listo: %d páginas", doc["id"], doc["filename"], num_pages)


async def _fail(doc: dict, reason: str) -> None:
    logger.warning("Doc %s ('%s') falló: %s", doc["id"], doc["filename"], reason)
    await crud.update_document_status(doc["id"], "error")
