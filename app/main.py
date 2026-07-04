"""Punto de entrada del servidor web. Ejecutar desde la raíz del proyecto:

    python app/main.py     (o doble clic en run.bat)

- Interfaz de usuarios (chat):  http://HOST:PORT/
- Panel de administración:      http://HOST:PORT/<ADMIN_SECRET_PATH>/

El modelo de embeddings se carga UNA sola vez al arrancar (lifespan).
"""
import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Permite `python app/main.py` sin instalar el paquete: agrega la raíz al path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402

from app.config import settings  # noqa: E402
from app.routers import admin, chat  # noqa: E402
from app.services.embeddings import get_embedding_service  # noqa: E402
from app.utils.logger import get_logger, setup_logging  # noqa: E402

logger = get_logger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Cargar el modelo local de embeddings ANTES de aceptar requests.
    # En hilo aparte porque la carga (y la transferencia a GPU) es bloqueante.
    logger.info("Inicializando servicio de embeddings…")
    await asyncio.to_thread(get_embedding_service)
    logger.info("Interfaz de usuarios: http://%s:%d/", settings.HOST, settings.PORT)
    logger.info(
        "Panel de admin (URL secreta): http://%s:%d/%s/",
        settings.HOST, settings.PORT, settings.ADMIN_SECRET_PATH,
    )
    yield


# docs_url/openapi_url deshabilitados: la documentación automática de FastAPI
# listaría las rutas y filtraría la URL secreta del panel de admin.
app = FastAPI(
    title="RAG Search",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.include_router(chat.router)
app.include_router(admin.router, prefix=f"/{settings.ADMIN_SECRET_PATH}")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


if __name__ == "__main__":
    setup_logging()
    uvicorn.run(app, host=settings.HOST, port=settings.PORT, log_config=None)
