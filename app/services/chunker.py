"""Chunking de páginas extraídas.

Estrategia (sección 3 de la especificación):
- Cada página es la unidad base de chunking y conserva SIEMPRE su page_number
  original en la metadata, aunque se subdivida.
- Si una página supera MAX_PAGE_TOKENS_BEFORE_SPLIT (~800 tokens), se divide en
  sub-chunks de CHUNK_SIZE_TOKENS (~500) con solape de CHUNK_OVERLAP_TOKENS (~75).
- Los tokens se estiman por palabras (≈ 0.75 palabras por token en español),
  suficiente para dimensionar chunks sin cargar un tokenizador adicional.
"""
from app.config import settings

WORDS_PER_TOKEN = 0.75


def estimate_tokens(text: str) -> int:
    return int(len(text.split()) / WORDS_PER_TOKEN)


def _split_words(text: str, chunk_tokens: int, overlap_tokens: int) -> list[str]:
    """Divide texto en trozos de ~chunk_tokens con solape de ~overlap_tokens."""
    words = text.split()
    chunk_words = max(1, int(chunk_tokens * WORDS_PER_TOKEN))
    overlap_words = max(0, int(overlap_tokens * WORDS_PER_TOKEN))
    step = max(1, chunk_words - overlap_words)

    chunks: list[str] = []
    start = 0
    while start < len(words):
        piece = words[start : start + chunk_words]
        chunks.append(" ".join(piece))
        if start + chunk_words >= len(words):
            break
        start += step
    return chunks


def chunk_pages(pages: list[dict]) -> list[dict]:
    """Convierte páginas [{page_number, text}] en chunks
    [{page_number, chunk_index, content}] listos para vectorizar."""
    chunks: list[dict] = []
    for page in pages:
        text = page["text"].strip()
        if not text:
            continue

        if estimate_tokens(text) <= settings.MAX_PAGE_TOKENS_BEFORE_SPLIT:
            pieces = [text]
        else:
            pieces = _split_words(text, settings.CHUNK_SIZE_TOKENS, settings.CHUNK_OVERLAP_TOKENS)

        for index, piece in enumerate(pieces):
            chunks.append(
                {
                    "page_number": page["page_number"],
                    "chunk_index": index,
                    "content": piece,
                }
            )
    return chunks
