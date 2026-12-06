CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE SCHEMA IF NOT EXISTS knowledge;

CREATE TABLE IF NOT EXISTS knowledge.index_state (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    generation uuid NOT NULL DEFAULT gen_random_uuid(),
    revision bigint NOT NULL DEFAULT 0,
    model text NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge.card (
    id text PRIMARY KEY,
    birth bigint GENERATED ALWAYS AS IDENTITY UNIQUE
);
CREATE TABLE IF NOT EXISTS knowledge.card_alias (
    old_id text PRIMARY KEY REFERENCES knowledge.card(id),
    current_id text NOT NULL REFERENCES knowledge.card(id),
    CHECK (old_id <> current_id)
);
CREATE TABLE IF NOT EXISTS knowledge.source_record (
    id text PRIMARY KEY,
    card_id text NOT NULL REFERENCES knowledge.card(id),
    platform text NOT NULL CHECK (platform IN ('hackernews', 'github', 'npm')),
    name text NOT NULL,
    name_key text NOT NULL,
    statement text NOT NULL,
    origin text,
    independent_id text NOT NULL,
    fingerprint text NOT NULL,
    url text NOT NULL,
    published_at timestamptz,
    updated_at timestamptz,
    fetched_at timestamptz NOT NULL,
    tags text[] NOT NULL,
    article jsonb NOT NULL
);
ALTER TABLE knowledge.source_record ADD COLUMN IF NOT EXISTS updated_at timestamptz;
CREATE INDEX IF NOT EXISTS kb_records_cards ON knowledge.source_record (card_id);
CREATE INDEX IF NOT EXISTS kb_records_names ON knowledge.source_record (name_key);
CREATE INDEX IF NOT EXISTS kb_records_statements ON knowledge.source_record (statement);
CREATE INDEX IF NOT EXISTS kb_records_origins ON knowledge.source_record (origin);
CREATE INDEX IF NOT EXISTS kb_records_independence ON knowledge.source_record (independent_id);
CREATE INDEX IF NOT EXISTS kb_records_filters ON knowledge.source_record (platform, published_at);
CREATE INDEX IF NOT EXISTS kb_records_tags ON knowledge.source_record USING gin (tags);

CREATE TABLE IF NOT EXISTS knowledge.product_link (
    record_id text REFERENCES knowledge.source_record(id) ON DELETE CASCADE,
    url text NOT NULL,
    PRIMARY KEY (record_id, url)
);
CREATE INDEX IF NOT EXISTS kb_links_urls ON knowledge.product_link (url);

CREATE TABLE IF NOT EXISTS knowledge.chunk (
    id text PRIMARY KEY,
    record_id text NOT NULL REFERENCES knowledge.source_record(id) ON DELETE CASCADE,
    quote text NOT NULL,
    title text NOT NULL,
    embedding public.vector(384) NOT NULL,
    document tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', title), 'A') ||
        setweight(to_tsvector('english', quote), 'B')
    ) STORED
);
CREATE INDEX IF NOT EXISTS kb_chunks_records ON knowledge.chunk (record_id);
CREATE INDEX IF NOT EXISTS kb_chunks_fts ON knowledge.chunk USING gin (document);

CREATE TABLE IF NOT EXISTS knowledge.ingestion_run (
    id text PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    input_digest text NOT NULL,
    outcome jsonb
);
CREATE TABLE IF NOT EXISTS knowledge.source_health (
    platform text PRIMARY KEY,
    status text NOT NULL,
    collected_at timestamptz,
    observed_at timestamptz NOT NULL,
    last_success timestamptz,
    reason text
);

-- Discussion observations are evidence about an existing product family, never new products.
CREATE TABLE IF NOT EXISTS knowledge.discussion_evidence (
    id text PRIMARY KEY,
    record_id text NOT NULL UNIQUE,
    card_id text NOT NULL REFERENCES knowledge.card(id),
    platform text NOT NULL CHECK (platform IN ('hackernews', 'github')),
    name text NOT NULL,
    quote text NOT NULL,
    url text NOT NULL,
    topic text NOT NULL,
    independent_id text NOT NULL,
    reviewed_origin text,
    statement text NOT NULL,
    fingerprint text NOT NULL,
    published_at timestamptz NOT NULL,
    updated_at timestamptz,
    fetched_at timestamptz NOT NULL,
    embedding public.vector(384) NOT NULL,
    document tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', name), 'A') ||
        setweight(to_tsvector('english', quote), 'B')
    ) STORED
);
ALTER TABLE knowledge.discussion_evidence ADD COLUMN IF NOT EXISTS reviewed_origin text;
CREATE INDEX IF NOT EXISTS kb_discussion_cards ON knowledge.discussion_evidence (card_id);
CREATE INDEX IF NOT EXISTS kb_discussion_reviewed_origins ON knowledge.discussion_evidence (reviewed_origin);
CREATE INDEX IF NOT EXISTS kb_discussion_statements ON knowledge.discussion_evidence (statement);
CREATE INDEX IF NOT EXISTS kb_discussion_fts ON knowledge.discussion_evidence USING gin (document);

CREATE OR REPLACE VIEW knowledge.search_record AS
    SELECT id, card_id, platform, url, independent_id, name, tags, published_at, fetched_at
    FROM knowledge.source_record
    UNION ALL
    SELECT record_id AS id, card_id, platform, url, independent_id, name, ARRAY[topic] AS tags,
           published_at, fetched_at
    FROM knowledge.discussion_evidence;
CREATE OR REPLACE VIEW knowledge.search_chunk AS
    SELECT id, record_id, quote, title, embedding, document FROM knowledge.chunk
    UNION ALL
    SELECT id, record_id, quote, name AS title, embedding, document FROM knowledge.discussion_evidence;
