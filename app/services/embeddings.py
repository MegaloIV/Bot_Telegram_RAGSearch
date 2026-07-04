"""Servicio de embeddings 100% local con sentence-transformers.

Puntos clave:
- Singleton: el modelo se carga UNA sola vez al iniciar el servidor, no por request.
- Auto-detección de GPU (torch.cuda.is_available()) con caída a CPU sin fallar.
- Prefijos obligatorios del modelo E5: "passage: " para chunks indexados y
  "query: " para la pregunta del usuario. Omitirlos degrada mucho la búsqueda.
- batch_size mayor en GPU (64) para aprovechar la paralelización; en CPU, 16.
"""
import torch
from sentence_transformers import SentenceTransformer

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class EmbeddingService:
    def __init__(self) -> None:
        if settings.EMBEDDING_DEVICE == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            device = settings.EMBEDDING_DEVICE

        logger.info("Cargando modelo de embeddings '%s'…", settings.EMBEDDING_MODEL)
        self.model = SentenceTransformer(settings.EMBEDDING_MODEL, device=device)
        self.device = device
        self.batch_size = 64 if device == "cuda" else 16
        logger.info(
            "Modelo de embeddings cargado en: %s (batch_size=%d, dim=%d)",
            device,
            self.batch_size,
            settings.EMBEDDING_DIMENSION,
        )

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        """Embeddings de chunks de documentos (prefijo E5 'passage: ')."""
        prefixed = [f"passage: {t}" for t in texts]
        vectors = self.model.encode(
            prefixed,
            batch_size=self.batch_size,
            normalize_embeddings=True,  # E5 se usa con distancia coseno normalizada
            show_progress_bar=False,
        )
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        """Embedding de la pregunta del usuario (prefijo E5 'query: ')."""
        vector = self.model.encode(
            f"query: {text}",
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vector.tolist()


_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    """Devuelve la instancia única del servicio (la crea en la primera llamada)."""
    global _service
    if _service is None:
        _service = EmbeddingService()
    return _service
