"""Panel de administración, montado bajo la ruta secreta del .env:

    http://HOST:PORT/<ADMIN_SECRET_PATH>/

Solo quien conoce esa URL puede subir/eliminar documentos. Los usuarios
normales usan únicamente la raíz (/) y /api/*.
"""
import asyncio
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.db import crud
from app.services import ingestion
from app.utils.logger import get_logger

router = APIRouter(tags=["admin"])
logger = get_logger(__name__)

SUPPORTED_EXTENSIONS = {".pdf": "pdf", ".docx": "docx"}
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class NoteRequest(BaseModel):
    title: str = Field(default="", max_length=200)
    text: str = Field(min_length=20, max_length=200_000)


@router.get("/")
async def admin_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "admin.html")


@router.get("/api/documents")
async def list_all_documents() -> list[dict]:
    """Todos los documentos, incluidos los en 'processing' y 'error'."""
    return await crud.list_documents()


@router.post("/api/upload")
async def upload_file(file: UploadFile) -> dict:
    filename = file.filename or "documento"
    extension = os.path.splitext(filename)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400, detail="Formato no soportado: solo .pdf y .docx."
        )

    content = await file.read()
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"El archivo supera el límite de {settings.MAX_FILE_SIZE_MB} MB.",
        )

    temp_path = os.path.join(tempfile.gettempdir(), f"ragweb_{uuid.uuid4().hex}{extension}")
    with open(temp_path, "wb") as handle:
        handle.write(content)

    doc = await crud.create_document(filename, SUPPORTED_EXTENSIONS[extension])
    # Indexado en background: la respuesta vuelve de inmediato con status 'processing'
    asyncio.create_task(ingestion.process_file(doc, temp_path, SUPPORTED_EXTENSIONS[extension]))
    return doc


@router.post("/api/note")
async def upload_note(request: NoteRequest) -> dict:
    title = request.title.strip() or f"Nota {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    doc = await crud.create_document(title, "texto")
    asyncio.create_task(ingestion.process_text_note(doc, request.text.strip()))
    return doc


@router.delete("/api/documents/{doc_id}")
async def delete_document(doc_id: str) -> dict:
    # El ON DELETE CASCADE borra automáticamente los chunks del documento
    deleted = await crud.delete_document(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")
    return {"deleted": True}
