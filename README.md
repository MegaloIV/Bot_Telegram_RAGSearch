# RAG Search — Interfaz web

Aplicación web local con **RAG** (Retrieval-Augmented Generation) sobre documentos compartidos: un **administrador** sube PDFs, Word (.docx) o notas de texto a través de un panel con URL secreta, y **todos los usuarios** pueden hacer preguntas en lenguaje natural sobre esos documentos desde la interfaz de chat — las respuestas citan el documento y el número de página de donde salió la información.

**Todo corre en local** (Windows + `venv`), sin Docker ni servidores propios. Los únicos servicios externos son Supabase (base de datos en la nube) y la API de Groq (LLM de generación).

## Stack

| Componente | Tecnología |
|---|---|
| Servidor web | `FastAPI` + `uvicorn` (un solo proceso Python local) |
| Frontend | HTML/CSS/JS vanilla (sin Node ni build), servido por el mismo proceso |
| Extracción de texto | `pymupdf` (PDF) + `python-docx` (Word) |
| Embeddings | `sentence-transformers` con `intfloat/multilingual-e5-large` (local, GPU auto-detectada) |
| Base vectorial | Supabase — Postgres + `pgvector` (índice HNSW + función RPC) |
| LLM | Groq (`llama-3.3-70b-versatile`) |
| Configuración | `pydantic-settings` + `.env` |

## Cómo funciona

- **Usuarios** → abren `http://127.0.0.1:8000/` → eligen en qué documentos buscar (o todos) → preguntan en el chat → reciben la respuesta con citas de documento y página. No pueden subir ni borrar nada.
- **Admin** → entra por la ruta secreta `http://127.0.0.1:8000/<ADMIN_SECRET_PATH>/` (definida en el `.env`) → sube PDF/Word o notas de texto, ve el estado de indexado (`processing` → `ready`) y elimina documentos. Los documentos son globales: lo que sube el admin queda disponible para todos.
- El retrieval es **híbrido**: búsqueda semántica (pgvector) + búsqueda literal de referencias exactas tipo "artículo N", que los embeddings distinguen mal.

## Requisitos previos

- **Python 3.11+** instalado en Windows (`py --version`)
- Una cuenta gratuita en [Supabase](https://supabase.com)
- Una API key gratuita de [Groq](https://console.groq.com)

## Instalación paso a paso (Windows)

### 1. Clonar y crear el entorno virtual

```powershell
git clone <url-del-repo>
cd Bot_Telegram_RAGSearch
python -m venv venv
venv\Scripts\activate
```

### 2. Instalar dependencias

**Si tienes GPU NVIDIA** (recomendado — los embeddings van varias veces más rápido), instala primero PyTorch con CUDA:

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cu121
```

> Ajusta `cu121` según tu versión de CUDA (verifícala con `nvidia-smi`). Sin GPU NVIDIA, sáltate este paso: se instalará el torch de CPU y la app funcionará igual por la auto-detección de dispositivo.

Luego, en ambos casos:

```powershell
pip install -r requirements.txt
```

### 3. Configurar la base de datos en Supabase

1. Crea un proyecto en [supabase.com](https://supabase.com).
2. Abre el **SQL Editor** del proyecto.
3. Pega el contenido completo de [`database/schema.sql`](database/schema.sql) y ejecútalo. Crea la extensión `vector`, las tablas `documents` y `document_chunks`, los índices y la función RPC `match_document_chunks`.
   - ⚠️ Si venías de la versión anterior (bot de Telegram), el script **elimina** las tablas viejas porque el esquema cambió; habrá que re-subir los documentos desde el panel admin.
4. En **Project Settings → API**, copia la **URL** del proyecto y la **`sb_secret_...` key** (o la `service_role` legacy). Es una clave server-side: nunca la publiques.

### 4. Configurar el `.env`

El `.env` de la raíz ya trae los valores por defecto. Completa/revisa:

```
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_KEY=<sb_secret_... o service_role>
GROQ_API_KEY=<api key de Groq>
ADMIN_SECRET_PATH=admin-loquequieras   # la URL secreta del panel admin
```

### 5. Ejecutar

Opción A — doble clic en **`run.bat`** (activa el venv, instala dependencias si faltan y arranca el servidor).

Opción B — desde la terminal:

```powershell
venv\Scripts\activate
python app\main.py
```

La **primera ejecución** descarga el modelo de embeddings (~2.2 GB para e5-large) a `~/.cache/huggingface`. En los logs verás el dispositivo elegido y las dos URLs:

```
Modelo de embeddings cargado en: cuda (batch_size=64, dim=1024)
Interfaz de usuarios: http://127.0.0.1:8000/
Panel de admin (URL secreta): http://127.0.0.1:8000/admin-x7k39qv2m4/
```

Deja la ventana abierta mientras uses la app; se detiene con `Ctrl+C`.

> Para que otras personas de tu red local accedan, cambia `HOST=0.0.0.0` en el `.env` y comparte `http://<IP-de-tu-PC>:8000/`.

## Estructura del proyecto

```
app/
├── main.py                  # FastAPI + uvicorn (punto de entrada)
├── config.py                # pydantic-settings, carga .env
├── routers/
│   ├── chat.py              # API pública: GET /api/documents, POST /api/ask
│   └── admin.py             # panel bajo /<ADMIN_SECRET_PATH>/: subir, listar, borrar
├── static/
│   ├── index.html           # chat de usuarios
│   └── admin.html           # panel de administración
├── services/
│   ├── file_extractor.py    # PDF por página, Word por páginas virtuales, notas
│   ├── chunker.py           # chunking ~500 tokens con overlap, conserva página
│   ├── embeddings.py        # singleton E5 local + prefijos passage:/query:
│   ├── vector_store.py      # insert de chunks + RPC + búsqueda lexical
│   ├── rag_pipeline.py      # retrieval híbrido (Supabase) + generación (Groq)
│   ├── ingestion.py         # pipeline de indexado en background
│   └── llm_client.py        # wrapper del SDK de Groq
├── db/                      # cliente Supabase + CRUD de `documents`
└── utils/logger.py
database/schema.sql          # script SQL completo para Supabase
run.bat                      # arranque con doble clic (Windows)
```

## Notas de seguridad y rendimiento

- **Panel admin por URL secreta**: solo quien conoce `ADMIN_SECRET_PATH` puede subir/eliminar. La documentación automática de FastAPI (`/docs`, `/openapi.json`) está deshabilitada para no filtrar esa ruta. Para un despliegue real haría falta autenticación de verdad; para uso local/académico es suficiente.
- **Procesamiento asíncrono**: los documentos se indexan en background; el panel admin muestra el estado y se refresca solo.
- **Costos**: los embeddings son locales (gratis); solo pagas el uso de la API de Groq y el plan de Supabase (el tier gratuito alcanza para empezar).
