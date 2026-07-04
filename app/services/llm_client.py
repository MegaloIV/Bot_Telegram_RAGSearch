"""Wrapper del SDK de Groq (cliente asíncrono) para la generación de la respuesta final."""
from groq import AsyncGroq

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT_RAG = (
    "Eres un asistente que responde preguntas EXCLUSIVAMENTE con base en el "
    "contexto proporcionado, extraído de los documentos del usuario. "
    "Si la respuesta no está en el contexto, dilo explícitamente: "
    "no inventes información. "
    "Al final de tu respuesta, cita el documento y número de página "
    "de donde obtuviste cada dato relevante."
)

_client: AsyncGroq | None = None


def _get_client() -> AsyncGroq:
    global _client
    if _client is None:
        _client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    return _client


async def generate_answer(context: str, question: str) -> str:
    completion = await _get_client().chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT_RAG},
            {"role": "user", "content": f"CONTEXTO:\n{context}\n\nPREGUNTA:\n{question}"},
        ],
        temperature=0.2,
        max_tokens=1024,
    )
    answer = completion.choices[0].message.content
    logger.info("Groq respondió (%d caracteres, modelo=%s)", len(answer or ""), settings.GROQ_MODEL)
    return answer or "No se pudo generar una respuesta."
