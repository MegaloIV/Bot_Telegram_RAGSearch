"""Operaciones sobre la tabla `documents` vía supabase-py.

Los documentos son GLOBALES: los sube el admin y todos los usuarios pueden
consultarlos, por lo que no existe aislamiento por usuario.
El cliente de supabase-py es síncrono, así que cada llamada se envuelve en
asyncio.to_thread para no bloquear el event loop de FastAPI.
"""
import asyncio

from app.db.session import get_supabase
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def create_document(filename: str, doc_type: str) -> dict:
    def _run() -> dict:
        response = (
            get_supabase()
            .table("documents")
            .insert({"filename": filename, "doc_type": doc_type, "status": "processing"})
            .execute()
        )
        return response.data[0]

    doc = await asyncio.to_thread(_run)
    logger.info("Documento creado: id=%s file='%s'", doc["id"], filename)
    return doc


async def update_document_status(doc_id: str, status: str, num_pages: int | None = None) -> None:
    def _run() -> None:
        payload: dict = {"status": status}
        if num_pages is not None:
            payload["num_pages"] = num_pages
        get_supabase().table("documents").update(payload).eq("id", doc_id).execute()

    await asyncio.to_thread(_run)
    logger.info("Documento %s → status='%s' num_pages=%s", doc_id, status, num_pages)


async def list_documents(status: str | None = None) -> list[dict]:
    def _run() -> list[dict]:
        query = (
            get_supabase()
            .table("documents")
            .select("*")
            .order("upload_date", desc=True)
        )
        if status:
            query = query.eq("status", status)
        return query.execute().data

    return await asyncio.to_thread(_run)


async def get_document(doc_id: str) -> dict | None:
    def _run() -> dict | None:
        response = (
            get_supabase().table("documents").select("*").eq("id", doc_id).execute()
        )
        return response.data[0] if response.data else None

    return await asyncio.to_thread(_run)


async def delete_document(doc_id: str) -> bool:
    """Borra el documento. El ON DELETE CASCADE de la FK elimina automáticamente
    todos sus chunks en document_chunks."""

    def _run() -> bool:
        response = (
            get_supabase().table("documents").delete().eq("id", doc_id).execute()
        )
        return bool(response.data)

    deleted = await asyncio.to_thread(_run)
    logger.info("Documento %s eliminado (encontrado=%s)", doc_id, deleted)
    return deleted
