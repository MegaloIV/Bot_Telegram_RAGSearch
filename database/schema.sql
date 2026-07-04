-- =========================================================
-- RAG Search (interfaz web) — Esquema de base de datos
-- Ejecutar tal cual en el SQL Editor de Supabase.
--
-- Los documentos son GLOBALES: los sube el admin y todos los
-- usuarios pueden consultarlos (no hay user_id).
--
-- ⚠️ ATENCIÓN: este script ELIMINA las tablas de la versión
-- anterior (bot de Telegram) si existen, porque el esquema
-- cambió (se quitó la columna user_id). Los documentos ya
-- indexados se pierden y deben re-subirse desde el panel admin.
--
-- NOTA: si cambias el modelo de embeddings a e5-base (768 dims)
-- en vez de e5-large (1024 dims), ajusta vector(1024) → vector(768)
-- tanto en la columna `embedding` como en el parámetro
-- `query_embedding` de la función, antes de ejecutar este script.
-- =========================================================

-- =========================================================
-- 0. Limpieza de la versión anterior (esquema con user_id)
-- =========================================================
drop function if exists match_document_chunks(vector, bigint, uuid[], int, float);
drop function if exists match_document_chunks(vector, uuid[], int, float);
drop table if exists document_chunks;
drop table if exists documents;

-- =========================================================
-- 1. Extensión necesaria para vectores
-- =========================================================
create extension if not exists vector;

-- =========================================================
-- 2. Tabla de metadata de documentos
-- =========================================================
create table documents (
    id uuid primary key default gen_random_uuid(),
    filename text not null,
    doc_type text not null,
    upload_date timestamptz default now(),
    num_pages int default 0,
    status text default 'processing'
);

-- =========================================================
-- 3. Tabla de chunks vectorizados
-- doc_name va duplicado para citar sin JOIN.
-- =========================================================
create table document_chunks (
    id uuid primary key default gen_random_uuid(),
    doc_id uuid references documents(id) on delete cascade,
    doc_name text not null,
    page_number int not null,
    chunk_index int not null,
    content text not null,
    embedding vector(1024) not null,
    created_at timestamptz default now()
);

-- Índice HNSW para búsquedas de similitud rápidas (pgvector >= 0.5.0)
create index idx_document_chunks_embedding
    on document_chunks
    using hnsw (embedding vector_cosine_ops);

create index idx_document_chunks_doc_id on document_chunks(doc_id);

-- =========================================================
-- 4. Función de búsqueda semántica (RAG) con filtro por documentos
--    match_doc_ids null o vacío = buscar en todos los documentos
-- =========================================================
create or replace function match_document_chunks (
    query_embedding vector(1024),
    match_doc_ids uuid[],
    match_count int default 8,
    match_threshold float default 0.5
)
returns table (
    id uuid,
    doc_id uuid,
    doc_name text,
    page_number int,
    content text,
    similarity float
)
language sql stable
as $$
    select
        dc.id,
        dc.doc_id,
        dc.doc_name,
        dc.page_number,
        dc.content,
        1 - (dc.embedding <=> query_embedding) as similarity
    from document_chunks dc
    where (match_doc_ids is null or array_length(match_doc_ids, 1) is null or dc.doc_id = any(match_doc_ids))
      and 1 - (dc.embedding <=> query_embedding) > match_threshold
    order by dc.embedding <=> query_embedding
    limit match_count;
$$;

-- =========================================================
-- 5. (Opcional pero recomendado) Row Level Security
-- La app usa la service_role/secret key, que ignora RLS,
-- pero conviene activarlo como capa extra de seguridad.
-- =========================================================
alter table documents enable row level security;
alter table document_chunks enable row level security;
