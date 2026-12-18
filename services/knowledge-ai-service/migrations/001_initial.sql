-- PostgreSQL 18 с установленным pgvector. Применять к пустой базе knowledge_ai.
BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title text NOT NULL,
    section text
);

CREATE TABLE document_revisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL REFERENCES documents (id),
    revision_no integer NOT NULL CHECK (revision_no > 0),
    object_key text NOT NULL UNIQUE,
    index_status text NOT NULL DEFAULT 'pending'
        CHECK (index_status IN ('pending', 'indexed', 'failed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, revision_no)
);

CREATE TABLE document_chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    revision_id uuid NOT NULL REFERENCES document_revisions (id),
    position integer NOT NULL CHECK (position > 0),
    content text NOT NULL,
    embedding vector,
    UNIQUE (revision_id, position)
);

CREATE TABLE generation_requests (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    requested_by uuid NOT NULL,
    topic text CHECK (topic IS NULL OR btrim(topic) <> ''),
    input_text text CHECK (input_text IS NULL OR btrim(input_text) <> ''),
    parameters jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(parameters) = 'object'),
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (topic IS NOT NULL OR input_text IS NOT NULL)
);

CREATE TABLE question_drafts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id uuid NOT NULL REFERENCES generation_requests (id),
    content jsonb NOT NULL CHECK (jsonb_typeof(content) = 'object'),
    review_status text NOT NULL DEFAULT 'pending'
        CHECK (review_status IN ('pending', 'approved', 'rejected')),
    reviewed_by uuid,
    reviewed_at timestamptz,
    CHECK (
        (review_status = 'pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
        OR (review_status IN ('approved', 'rejected') AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
    )
);

CREATE TABLE draft_sources (
    draft_id uuid NOT NULL REFERENCES question_drafts (id) ON DELETE CASCADE,
    chunk_id uuid NOT NULL REFERENCES document_chunks (id),
    PRIMARY KEY (draft_id, chunk_id)
);

COMMENT ON COLUMN document_revisions.object_key IS 'Уникальный ключ файла редакции в бакете MinIO сервиса.';
COMMENT ON COLUMN document_chunks.embedding IS 'Эмбеддинг фрагмента. NULL до расчёта. Размерность и версия модели задаются настройками индексации.';
COMMENT ON COLUMN generation_requests.requested_by IS 'UUID пользователя из сервиса оргструктуры.';
COMMENT ON COLUMN question_drafts.reviewed_by IS 'UUID пользователя из сервиса оргструктуры.';

COMMIT;
