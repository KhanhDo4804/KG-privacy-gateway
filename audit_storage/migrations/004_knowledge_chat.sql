CREATE SCHEMA IF NOT EXISTS knowledge;

CREATE TABLE IF NOT EXISTS knowledge.snapshots (
    dataset text NOT NULL CHECK (dataset = 'company_minh_hoa_chat'),
    release_id text PRIMARY KEY,
    seed bigint NOT NULL,
    document jsonb NOT NULL CHECK (jsonb_typeof(document) = 'object'),
    UNIQUE (seed, release_id),
    FOREIGN KEY (dataset, release_id) REFERENCES app.releases (dataset, release_id)
);

CREATE TABLE IF NOT EXISTS knowledge.active_snapshots (
    seed bigint PRIMARY KEY,
    release_id text NOT NULL,
    FOREIGN KEY (seed, release_id) REFERENCES knowledge.snapshots (seed, release_id)
);

REVOKE ALL ON SCHEMA knowledge FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA knowledge FROM PUBLIC;
