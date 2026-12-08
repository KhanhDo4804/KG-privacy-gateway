CREATE TABLE IF NOT EXISTS app.v31_grid_cache (
    seed bigint NOT NULL,
    level text NOT NULL CHECK (level IN ('L0', 'L1', 'L2', 'L3', 'L2_plus_hometown', 'L2_plus_born_in')),
    exposure text NOT NULL,
    input_sha256 text NOT NULL CHECK (input_sha256 ~ '^[0-9a-f]{64}$'),
    metrics jsonb NOT NULL CHECK (jsonb_typeof(metrics) = 'array'),
    PRIMARY KEY (seed, level, exposure, input_sha256)
);

REVOKE ALL ON app.v31_grid_cache FROM PUBLIC;
