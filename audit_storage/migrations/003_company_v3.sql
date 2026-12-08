CREATE TABLE IF NOT EXISTS app.v3_project (
    project_id text PRIMARY KEY,
    revision integer NOT NULL CHECK (revision >= 0),
    state jsonb NOT NULL CHECK (jsonb_typeof(state) = 'object')
);

CREATE TABLE IF NOT EXISTS app.v3_project_log (
    project_id text NOT NULL REFERENCES app.v3_project,
    revision integer NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actor text NOT NULL,
    action text NOT NULL,
    PRIMARY KEY (project_id, revision)
);

CREATE TABLE IF NOT EXISTS app.v3_grid_cache (
    seed bigint NOT NULL,
    x text NOT NULL,
    exposure text NOT NULL,
    input_sha256 text NOT NULL CHECK (input_sha256 ~ '^[0-9a-f]{64}$'),
    metrics jsonb NOT NULL CHECK (jsonb_typeof(metrics) = 'array'),
    PRIMARY KEY (seed, x, exposure, input_sha256)
);

REVOKE ALL ON app.v3_project, app.v3_project_log, app.v3_grid_cache FROM PUBLIC;
