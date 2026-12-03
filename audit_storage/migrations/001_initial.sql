-- Schema for the local Mạch demo. No PII or evaluation answer key lives in app.
CREATE SCHEMA IF NOT EXISTS app;
CREATE SCHEMA IF NOT EXISTS vault;
REVOKE ALL ON SCHEMA app, vault FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

CREATE TABLE IF NOT EXISTS app.schema_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS app.releases (
    dataset text NOT NULL,
    release_id text NOT NULL,
    manifest_sha256 text NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (dataset, release_id)
);

CREATE TABLE IF NOT EXISTS app.corpora (
    graph_key text PRIMARY KEY,
    dataset text NOT NULL,
    release_id text NOT NULL,
    corpus text NOT NULL,
    graph_hash text NOT NULL CHECK (graph_hash ~ '^[0-9a-f]{64}$'),
    node_count integer NOT NULL CHECK (node_count >= 0),
    edge_count integer NOT NULL CHECK (edge_count >= 0),
    metadata jsonb NOT NULL CHECK (jsonb_typeof(metadata) = 'object'),
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (dataset, release_id) REFERENCES app.releases(dataset, release_id),
    UNIQUE (dataset, corpus, graph_key)
);

CREATE TABLE IF NOT EXISTS app.active_corpora (
    dataset text NOT NULL,
    corpus text NOT NULL,
    graph_key text NOT NULL,
    activated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (dataset, corpus),
    FOREIGN KEY (dataset, corpus, graph_key) REFERENCES app.corpora(dataset, corpus, graph_key)
);

CREATE TABLE IF NOT EXISTS app.predictions (
    graph_key text NOT NULL REFERENCES app.corpora(graph_key),
    target text NOT NULL,
    subject_type text NOT NULL,
    methods jsonb NOT NULL CHECK (jsonb_typeof(methods) = 'object'),
    PRIMARY KEY (graph_key, target)
);

CREATE TABLE IF NOT EXISTS vault.pii_entities (
    dataset text NOT NULL,
    release_id text NOT NULL,
    entity_type text NOT NULL CHECK (entity_type IN ('employee', 'contact', 'customer')),
    source_id uuid NOT NULL,
    pii_ciphertext bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (dataset, release_id, entity_type, source_id),
    FOREIGN KEY (dataset, release_id) REFERENCES app.releases(dataset, release_id)
);

CREATE TABLE IF NOT EXISTS vault.release_aliases (
    dataset text NOT NULL,
    release_id text NOT NULL,
    entity_type text NOT NULL,
    source_id uuid NOT NULL,
    identified_key text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (dataset, release_id, entity_type, source_id),
    UNIQUE (dataset, release_id, identified_key),
    FOREIGN KEY (dataset, release_id) REFERENCES app.releases(dataset, release_id)
);

CREATE TABLE IF NOT EXISTS vault.session_aliases (
    session_id uuid NOT NULL,
    alias text NOT NULL,
    dataset text NOT NULL,
    release_id text NOT NULL,
    entity_type text NOT NULL,
    source_id uuid NOT NULL,
    source_field text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (session_id, alias),
    UNIQUE (session_id, dataset, release_id, entity_type, source_id, source_field),
    CHECK (expires_at > created_at),
    FOREIGN KEY (dataset, release_id, entity_type, source_id)
        REFERENCES vault.pii_entities(dataset, release_id, entity_type, source_id)
);
CREATE INDEX IF NOT EXISTS session_aliases_expiry ON vault.session_aliases(expires_at);

CREATE TABLE IF NOT EXISTS app.audit_log (
    event_id uuid PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    action text NOT NULL CHECK (action IN (
        'audit_view', 'explorer_view', 'csv_export', 'datasets_view', 'cases_view',
        'storage_import', 'storage_verify', 'storage_migrate', 'vault_import',
        'vault_read', 'session_alias_create', 'session_alias_resolve'
    )),
    dataset text,
    release_id text,
    corpus text,
    graph_hash text CHECK (graph_hash IS NULL OR graph_hash ~ '^[0-9a-f]{64}$'),
    session_id uuid,
    outcome text NOT NULL CHECK (outcome IN ('success', 'error', 'denied', 'not_found')),
    counts jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(counts) = 'object')
);
CREATE INDEX IF NOT EXISTS audit_log_time ON app.audit_log(occurred_at DESC);
CREATE INDEX IF NOT EXISTS audit_log_dataset ON app.audit_log(dataset, occurred_at DESC);

REVOKE ALL ON ALL TABLES IN SCHEMA app, vault FROM PUBLIC;
INSERT INTO app.schema_migrations(version) VALUES (1) ON CONFLICT (version) DO NOTHING;
