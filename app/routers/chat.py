"""API pública: listar documentos disponibles y hacer preguntas (RAG)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import crud
from app.services.rag_pipeline import answer_question
from app.utils.logger import get_logger

router = APIRouter(prefix="/api", tags=["chat"])
logger = get_logger(__name__)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    # None o lista vacía = buscar en todos los documentos
    doc_ids: list[str] | None = None


@router.get("/documents")
async def list_ready_documents() -> list[dict]:
    """Documentos disponibles para consultar (solo los ya indexados)."""
    docs = await crud.list_documents(status="ready")
    return [
        {
            "id": d["id"],
            "filename": d["filename"],
            "doc_type": d["doc_type"],
            "num_pages": d["num_pages"],
            "upload_date": d["upload_date"],
        }
        for d in docs
    ]


@router.post("/ask")
async def ask(request: AskRequest) -> dict:
    try:
        answer, sources = await answer_question(request.question.strip(), request.doc_ids)
    except Exception:
        logger.exception("Error en el pipeline RAG")
        raise HTTPException(status_code=500, detail="Error procesando la pregunta.")

    if answer is None:
        return {"found": False, "answer": None, "sources": []}
    return {"found": True, "answer": answer, "sources": sources}
