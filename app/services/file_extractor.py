"""Extracción de texto por página para PDF, Word (.docx) y notas de texto.

Cada extractor devuelve una lista de páginas: [{"page_number": int, "text": str}].
- PDF: cada página real del PDF es una unidad base (fitz / PyMuPDF).
- Word: no existe concepto nativo de página, así que se agrupan párrafos en
  "páginas virtuales" de ~600 palabras, respetando los saltos de página reales
  (w:br type="page") cuando existen en el XML.
- Nota de texto: si es corta es una sola página; si es larga se trocea en
  páginas virtuales (el chunker luego respeta el tamaño de chunk configurado).
"""
import fitz  # PyMuPDF
from docx import Document
from docx.oxml.ns import qn

from app.utils.logger import get_logger

logger = get_logger(__name__)

VIRTUAL_PAGE_WORDS = 600  # ~500-700 palabras por página virtual en .docx
NOTE_PAGE_CHARS = 2000    # una nota más larga que esto se pagina virtualmente


class ExtractionError(Exception):
    """Error controlado de extracción (archivo corrupto, sin texto, etc.)."""


def _strip_repeated_lines(pages: list[dict]) -> list[dict]:
    """Elimina encabezados/pies de página que se repiten en la mayoría de las
    páginas (ej. 'UPAO | REGLAMENTO DE...'). Ese texto repetido hace que los
    embeddings de todas las páginas se parezcan entre sí y degrada el retrieval."""
    if len(pages) < 4:
        return pages

    line_counts: dict[str, int] = {}
    for page in pages:
        # set(): contar una vez por página, aunque la línea se repita dentro
        for line in {ln.strip() for ln in page["text"].splitlines() if ln.strip()}:
            line_counts[line] = line_counts.get(line, 0) + 1

    threshold = max(3, int(len(pages) * 0.6))
    boilerplate = {line for line, count in line_counts.items() if count >= threshold}
    if not boilerplate:
        return pages

    logger.info("PDF: eliminando %d línea(s) repetida(s) de encabezado/pie", len(boilerplate))
    cleaned: list[dict] = []
    for page in pages:
        lines = [ln for ln in page["text"].splitlines() if ln.strip() not in boilerplate]
        text = "\n".join(lines).strip()
        if text:
            cleaned.append({"page_number": page["page_number"], "text": text})
    return cleaned or pages


def extract_pdf(path: str) -> list[dict]:
    """Extrae texto página por página. Las páginas sin texto (escaneadas/imagen)
    se omiten del indexado pero se registra el hecho en el log.
    (Hook futuro: OCR con pytesseract para páginas escaneadas.)
    """
    try:
        doc = fitz.open(path)
    except Exception as exc:
        raise ExtractionError(f"No se pudo abrir el PDF: {exc}") from exc

    pages: list[dict] = []
    empty_pages = 0
    with doc:
        for i, page in enumerate(doc.pages(), start=1):
            text = page.get_text().strip()
            if text:
                pages.append({"page_number": i, "text": text})
            else:
                empty_pages += 1
                logger.info("PDF '%s': página %d sin texto extraíble (¿escaneada?)", path, i)

    pages = _strip_repeated_lines(pages)

    if not pages:
        raise ExtractionError(
            "El PDF no contiene texto extraíble (posiblemente es un documento escaneado)."
        )
    if empty_pages:
        logger.warning("PDF '%s': %d página(s) sin texto extraíble fueron omitidas", path, empty_pages)
    return pages


def _paragraph_has_page_break(paragraph) -> bool:
    """Detecta un salto de página real (w:br type='page') dentro del párrafo."""
    for run in paragraph.runs:
        for br in run._element.findall(qn("w:br")):
            if br.get(qn("w:type")) == "page":
                return True
    return False


def extract_docx(path: str) -> list[dict]:
    """Agrupa párrafos en páginas virtuales de ~VIRTUAL_PAGE_WORDS palabras,
    cerrando página antes si el autor insertó un salto de página real."""
    try:
        doc = Document(path)
    except Exception as exc:
        raise ExtractionError(f"No se pudo abrir el documento Word: {exc}") from exc

    pages: list[dict] = []
    current: list[str] = []
    current_words = 0
    page_number = 1

    def flush() -> None:
        nonlocal current, current_words, page_number
        text = "\n".join(current).strip()
        if text:
            pages.append({"page_number": page_number, "text": text})
            page_number += 1
        current = []
        current_words = 0

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            current.append(text)
            current_words += len(text.split())
        # Cerrar la página virtual por salto real del autor o por tamaño
        if _paragraph_has_page_break(paragraph) or current_words >= VIRTUAL_PAGE_WORDS:
            flush()
    flush()

    if not pages:
        raise ExtractionError("El documento Word no contiene texto.")
    return pages


def extract_text_note(text: str) -> list[dict]:
    """Convierte una nota de texto del chat en páginas virtuales."""
    text = text.strip()
    if not text:
        raise ExtractionError("La nota está vacía.")

    if len(text) <= NOTE_PAGE_CHARS:
        return [{"page_number": 1, "text": text}]

    # Nota larga: paginar por palabras en bloques de ~NOTE_PAGE_CHARS caracteres
    words = text.split()
    pages: list[dict] = []
    current: list[str] = []
    current_len = 0
    for word in words:
        current.append(word)
        current_len += len(word) + 1
        if current_len >= NOTE_PAGE_CHARS:
            pages.append({"page_number": len(pages) + 1, "text": " ".join(current)})
            current = []
            current_len = 0
    if current:
        pages.append({"page_number": len(pages) + 1, "text": " ".join(current)})
    return pages
