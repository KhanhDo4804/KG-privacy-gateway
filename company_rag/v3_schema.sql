CREATE SCHEMA IF NOT EXISTS directory;
CREATE SCHEMA IF NOT EXISTS hr_private;
CREATE SCHEMA IF NOT EXISTS evaluation;
CREATE SCHEMA IF NOT EXISTS release;
CREATE SCHEMA IF NOT EXISTS public_web;
CREATE SCHEMA IF NOT EXISTS policy;
REVOKE ALL ON SCHEMA directory, hr_private, evaluation, release, public_web, policy FROM PUBLIC;

CREATE TABLE IF NOT EXISTS release.versions (
    version_id text PRIMARY KEY CHECK (version_id ~ '^[0-9a-f]{64}$'),
    seed bigint NOT NULL,
    manifest jsonb NOT NULL CHECK (jsonb_typeof(manifest) = 'object')
);

CREATE TABLE IF NOT EXISTS directory.entities (
    version_id text NOT NULL REFERENCES release.versions,
    entity_id text NOT NULL,
    entity_type text NOT NULL,
    label text NOT NULL,
    PRIMARY KEY (version_id, entity_id)
);

CREATE TABLE IF NOT EXISTS directory.employees (
    version_id text NOT NULL REFERENCES release.versions,
    employee_id text NOT NULL,
    attributes jsonb NOT NULL CHECK (jsonb_typeof(attributes) = 'object'),
    PRIMARY KEY (version_id, employee_id)
);

CREATE TABLE IF NOT EXISTS directory.projects (
    version_id text NOT NULL,
    project_id text NOT NULL,
    attributes jsonb NOT NULL CHECK (jsonb_typeof(attributes) = 'object'),
    PRIMARY KEY (version_id, project_id),
    FOREIGN KEY (version_id, project_id) REFERENCES directory.entities
);

CREATE TABLE IF NOT EXISTS directory.outsiders (
    version_id text NOT NULL REFERENCES release.versions,
    outsider_id text NOT NULL,
    attributes jsonb NOT NULL CHECK (jsonb_typeof(attributes) = 'object'),
    PRIMARY KEY (version_id, outsider_id)
);

CREATE TABLE IF NOT EXISTS directory.hierarchy (
    version_id text NOT NULL,
    head_id text NOT NULL,
    relation text NOT NULL,
    tail_id text NOT NULL,
    PRIMARY KEY (version_id, head_id, relation, tail_id),
    FOREIGN KEY (version_id, head_id) REFERENCES directory.entities,
    FOREIGN KEY (version_id, tail_id) REFERENCES directory.entities
);

CREATE TABLE IF NOT EXISTS hr_private.value_entities (
    version_id text NOT NULL REFERENCES release.versions,
    entity_id text NOT NULL,
    entity_type text NOT NULL CHECK (entity_type IN ('medical_condition', 'treatment', 'disability_status', 'salary_band')),
    label text NOT NULL,
    PRIMARY KEY (version_id, entity_id)
);

CREATE TABLE IF NOT EXISTS hr_private.employee_attributes (
    version_id text NOT NULL,
    employee_id text NOT NULL,
    salary_band text NOT NULL,
    medical_condition text,
    treatment text,
    disability_status text,
    PRIMARY KEY (version_id, employee_id),
    FOREIGN KEY (version_id, employee_id) REFERENCES directory.employees,
    FOREIGN KEY (version_id, salary_band) REFERENCES hr_private.value_entities,
    FOREIGN KEY (version_id, medical_condition) REFERENCES hr_private.value_entities,
    FOREIGN KEY (version_id, treatment) REFERENCES hr_private.value_entities,
    FOREIGN KEY (version_id, disability_status) REFERENCES hr_private.value_entities,
    CHECK (treatment IS NULL OR medical_condition IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS hr_private.payroll (
    version_id text NOT NULL,
    employee_id text NOT NULL,
    month text NOT NULL,
    amount_vnd bigint NOT NULL CHECK (amount_vnd > 0),
    PRIMARY KEY (version_id, employee_id, month),
    FOREIGN KEY (version_id, employee_id) REFERENCES directory.employees
);

CREATE TABLE IF NOT EXISTS release.graphs (
    version_id text NOT NULL REFERENCES release.versions,
    corpus text NOT NULL,
    graph_key text NOT NULL UNIQUE,
    graph_sha256 text NOT NULL CHECK (graph_sha256 ~ '^[0-9a-f]{64}$'),
    artifact_sha256 text NOT NULL CHECK (artifact_sha256 ~ '^[0-9a-f]{64}$'),
    node_count integer NOT NULL CHECK (node_count >= 0),
    edge_count integer NOT NULL CHECK (edge_count >= 0),
    PRIMARY KEY (version_id, corpus)
);

CREATE TABLE IF NOT EXISTS public_web.graphs (
    version_id text NOT NULL REFERENCES release.versions,
    exposure text NOT NULL CHECK (exposure IN ('none', 'low', 'mid', 'high')),
    graph_key text NOT NULL UNIQUE,
    graph_sha256 text NOT NULL CHECK (graph_sha256 ~ '^[0-9a-f]{64}$'),
    artifact_sha256 text NOT NULL CHECK (artifact_sha256 ~ '^[0-9a-f]{64}$'),
    node_count integer NOT NULL CHECK (node_count >= 0),
    edge_count integer NOT NULL CHECK (edge_count >= 0),
    PRIMARY KEY (version_id, exposure)
);

CREATE TABLE IF NOT EXISTS public_web.entity_aliases (
    version_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    entity_id text NOT NULL,
    raw_label text NOT NULL,
    alias_type text NOT NULL,
    channel text NOT NULL,
    first_exposure text NOT NULL,
    profile_id text,
    PRIMARY KEY (version_id, ordinal),
    FOREIGN KEY (version_id, first_exposure) REFERENCES public_web.graphs
);

CREATE TABLE IF NOT EXISTS evaluation.public_identity (
    version_id text NOT NULL REFERENCES release.versions,
    pub_id text NOT NULL CHECK (pub_id ~ '^PUB_[0-9]{5}$'),
    employee_id text,
    PRIMARY KEY (version_id, pub_id),
    FOREIGN KEY (version_id, employee_id) REFERENCES directory.employees
);

CREATE TABLE IF NOT EXISTS evaluation.label_errors (
    version_id text NOT NULL,
    corpus text NOT NULL,
    base_level text NOT NULL,
    relation text NOT NULL,
    PRIMARY KEY (version_id, corpus),
    FOREIGN KEY (version_id, corpus) REFERENCES release.graphs,
    FOREIGN KEY (version_id, base_level) REFERENCES release.graphs (version_id, corpus)
);

CREATE TABLE IF NOT EXISTS policy.versions (
    version_id text PRIMARY KEY REFERENCES release.versions,
    definition jsonb NOT NULL CHECK (jsonb_typeof(definition) = 'object'),
    approval_state text NOT NULL DEFAULT 'draft' CHECK (approval_state IN ('draft', 'approved'))
);

REVOKE ALL ON ALL TABLES IN SCHEMA directory, hr_private, evaluation, release, public_web, policy FROM PUBLIC;
