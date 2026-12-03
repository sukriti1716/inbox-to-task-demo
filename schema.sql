CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    chunk_id TEXT PRIMARY KEY,
    source_file TEXT NOT NULL,
    heading TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    embedding VECTOR(1536) NOT NULL,
    search_text TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', heading || ' ' || content)
    ) STORED
);

CREATE INDEX IF NOT EXISTS knowledge_chunks_search_idx
    ON knowledge_chunks USING GIN (search_text);

CREATE TABLE IF NOT EXISTS publications (
    run_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    repository TEXT NOT NULL,
    remote_number BIGINT,
    remote_url TEXT,
    PRIMARY KEY (run_id, operation)
);