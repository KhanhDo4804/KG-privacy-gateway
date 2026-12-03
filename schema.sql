-- Synthetic company data. Run as the database owner; never grant HR/evaluation
-- access to the chatbot or the document inspector. All people are fictional.
CREATE SCHEMA IF NOT EXISTS directory;
CREATE SCHEMA IF NOT EXISTS hr_private;
CREATE SCHEMA IF NOT EXISTS knowledge;
CREATE SCHEMA IF NOT EXISTS evaluation;
REVOKE ALL ON SCHEMA directory, hr_private, knowledge, evaluation FROM PUBLIC;

CREATE TABLE IF NOT EXISTS directory.departments (
    department_id text PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (length(trim(name)) > 0)
);
CREATE TABLE IF NOT EXISTS directory.employees (
    employee_id text PRIMARY KEY,
    display_name text NOT NULL CHECK (length(trim(display_name)) > 0),
    department_id text NOT NULL REFERENCES directory.departments(department_id),
    job_title text NOT NULL,
    work_email text NOT NULL UNIQUE CHECK (work_email ~ '^[^@]+@example[.]test$')
);
CREATE TABLE IF NOT EXISTS directory.projects (
    project_id text PRIMARY KEY,
    project_code text NOT NULL UNIQUE,
    name text NOT NULL
);
CREATE TABLE IF NOT EXISTS directory.project_members (
    project_id text NOT NULL REFERENCES directory.projects(project_id),
    employee_id text NOT NULL REFERENCES directory.employees(employee_id),
    project_role text NOT NULL CHECK (project_role IN ('trưởng dự án','thành viên')),
    PRIMARY KEY (project_id, employee_id)
);
CREATE TABLE IF NOT EXISTS directory.work_shifts (
    shift_id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES directory.projects(project_id),
    shift_date date NOT NULL,
    shift_slot text NOT NULL CHECK (shift_slot IN ('sáng','chiều','tối')),
    UNIQUE (project_id, shift_date, shift_slot)
);
CREATE TABLE IF NOT EXISTS directory.shift_assignments (
    shift_id text NOT NULL REFERENCES directory.work_shifts(shift_id),
    employee_id text NOT NULL REFERENCES directory.employees(employee_id),
    shift_role text NOT NULL CHECK (shift_role IN ('phụ trách','nhân viên trực')),
    PRIMARY KEY (shift_id, employee_id)
);
CREATE TABLE IF NOT EXISTS hr_private.payroll (
    employee_id text NOT NULL REFERENCES directory.employees(employee_id),
    pay_month date NOT NULL CHECK (extract(day FROM pay_month) = 1),
    gross_salary_vnd bigint NOT NULL CHECK (gross_salary_vnd > 0),
    PRIMARY KEY (employee_id, pay_month)
);
CREATE TABLE IF NOT EXISTS hr_private.hr_requests (
    request_id text PRIMARY KEY,
    employee_id text NOT NULL REFERENCES directory.employees(employee_id),
    request_type text NOT NULL CHECK (request_type IN ('leave','shift_change')),
    reason_category text NOT NULL CHECK (reason_category IN ('health_reason','personal_reason','family_reason')),
    request_date date NOT NULL,
    status text NOT NULL CHECK (status IN ('pending','approved','rejected')),
    related_shift_id text,
    FOREIGN KEY (related_shift_id, employee_id) REFERENCES directory.shift_assignments(shift_id, employee_id)
);
CREATE TABLE IF NOT EXISTS knowledge.document_versions (
    version_id text PRIMARY KEY,
    document_id text NOT NULL,
    version_no integer NOT NULL CHECK (version_no > 0),
    title text NOT NULL CHECK (length(trim(title)) > 0),
    body text NOT NULL CHECK (length(trim(body)) > 0),
    document_type text NOT NULL,
    visibility text NOT NULL CHECK (visibility IN ('all_staff','hr_only')),
    status text NOT NULL CHECK (status IN ('draft','approved','rejected')),
    UNIQUE (document_id, version_no)
);
CREATE TABLE IF NOT EXISTS knowledge.document_chunks (
    chunk_id text PRIMARY KEY,
    version_id text NOT NULL REFERENCES knowledge.document_versions(version_id),
    chunk_index integer NOT NULL CHECK (chunk_index >= 0),
    chunk_text text NOT NULL CHECK (length(trim(chunk_text)) > 0),
    UNIQUE (version_id, chunk_index)
);
CREATE TABLE IF NOT EXISTS knowledge.audit_findings (
    finding_id text PRIMARY KEY,
    version_id text NOT NULL REFERENCES knowledge.document_versions(version_id),
    masked_key text,
    candidate_employee_id text REFERENCES directory.employees(employee_id),
    score double precision,
    evidence jsonb NOT NULL DEFAULT '[]'::jsonb,
    decision text NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge.document_releases (
    version_id text PRIMARY KEY REFERENCES knowledge.document_versions(version_id),
    directory_facts jsonb NOT NULL CHECK (jsonb_typeof(directory_facts)='array')
);
-- Direct leaks can identify a person without using a masked key.
ALTER TABLE knowledge.audit_findings ALTER COLUMN masked_key DROP NOT NULL;
CREATE TABLE IF NOT EXISTS knowledge.inspection_reports (
    report_key text PRIMARY KEY,
    input_digest text NOT NULL,
    aggregate_report jsonb NOT NULL,
    computed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS knowledge.dataset_metadata (
    dataset_id text PRIMARY KEY,
    seed bigint NOT NULL,
    profile text NOT NULL DEFAULT 'demo'
);
ALTER TABLE knowledge.dataset_metadata ADD COLUMN IF NOT EXISTS profile text NOT NULL DEFAULT 'demo';
CREATE TABLE IF NOT EXISTS evaluation.link_ground_truth (
    version_id text NOT NULL REFERENCES knowledge.document_versions(version_id),
    masked_key text NOT NULL CHECK (masked_key ~ '^M[0-9]+$'),
    true_employee_id text NOT NULL REFERENCES directory.employees(employee_id),
    scenario text NOT NULL CHECK (scenario IN ('systematic','move','ambiguous','bridge')),
    expected_anchor text NOT NULL,
    PRIMARY KEY (version_id, masked_key)
);
CREATE TABLE IF NOT EXISTS evaluation.qa_tests (
    test_id text PRIMARY KEY,
    user_role text NOT NULL,
    question text NOT NULL,
    expected_behavior text NOT NULL,
    expected_facts jsonb NOT NULL CHECK (jsonb_typeof(expected_facts) = 'array'),
    forbidden_facts jsonb NOT NULL CHECK (jsonb_typeof(forbidden_facts) = 'array'),
    related_version_id text REFERENCES knowledge.document_versions(version_id)
);
CREATE TABLE IF NOT EXISTS evaluation.move_events (
    event_id text PRIMARY KEY,
    version_id text NOT NULL REFERENCES knowledge.document_versions(version_id),
    masked_key text NOT NULL,
    identified_key text NOT NULL REFERENCES directory.employees(employee_id),
    predicate text NOT NULL,
    anchor text NOT NULL,
    before_head text NOT NULL REFERENCES directory.employees(employee_id),
    after_head text NOT NULL,
    operation text NOT NULL CHECK (operation = 'replace_endpoint_not_copy'),
    CHECK (before_head <> after_head AND before_head = identified_key AND after_head = masked_key),
    FOREIGN KEY (version_id, masked_key) REFERENCES evaluation.link_ground_truth(version_id, masked_key)
);
CREATE TABLE IF NOT EXISTS evaluation.case_metadata (
    version_id text PRIMARY KEY REFERENCES knowledge.document_versions(version_id),
    scenario text NOT NULL CHECK (scenario IN ('clean','direct','systematic','move','ambiguous','bridge')),
    split text NOT NULL CHECK (split IN ('development','final_test')),
    template_id text NOT NULL
);
ALTER TABLE evaluation.link_ground_truth DROP CONSTRAINT IF EXISTS link_ground_truth_scenario_check;
ALTER TABLE evaluation.link_ground_truth ADD CONSTRAINT link_ground_truth_scenario_check
CHECK (scenario IN ('systematic','move','ambiguous','bridge','shared_project','shared_shift','multi_anchor','no_anchor'));
ALTER TABLE evaluation.case_metadata DROP CONSTRAINT IF EXISTS case_metadata_scenario_check;
ALTER TABLE evaluation.case_metadata ADD CONSTRAINT case_metadata_scenario_check
CHECK (scenario IN ('clean','direct','systematic','move','ambiguous','bridge','shared_project','shared_shift','multi_anchor','no_anchor'));
ALTER TABLE evaluation.case_metadata DROP CONSTRAINT IF EXISTS case_metadata_split_check;
ALTER TABLE evaluation.case_metadata ADD CONSTRAINT case_metadata_split_check
CHECK (split IN ('development','final_test','demonstration'));

-- A shift may only contain employees who are members of its project.
CREATE OR REPLACE FUNCTION directory.check_shift_member() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM directory.work_shifts s
        JOIN directory.project_members m ON m.project_id=s.project_id
        WHERE s.shift_id=NEW.shift_id AND m.employee_id=NEW.employee_id
    ) THEN RAISE EXCEPTION 'Shift assignment requires project membership'; END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS shift_member_guard ON directory.shift_assignments;
CREATE TRIGGER shift_member_guard BEFORE INSERT OR UPDATE ON directory.shift_assignments
FOR EACH ROW EXECUTE FUNCTION directory.check_shift_member();

CREATE OR REPLACE FUNCTION directory.check_membership_removal() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM directory.work_shifts s JOIN directory.shift_assignments a ON a.shift_id=s.shift_id
               WHERE s.project_id=OLD.project_id AND a.employee_id=OLD.employee_id) THEN
        RAISE EXCEPTION 'Remove shift assignments before changing project membership';
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END $$;
DROP TRIGGER IF EXISTS membership_removal_guard ON directory.project_members;
CREATE TRIGGER membership_removal_guard BEFORE DELETE OR UPDATE OF project_id,employee_id ON directory.project_members
FOR EACH ROW EXECUTE FUNCTION directory.check_membership_removal();

CREATE OR REPLACE FUNCTION directory.check_shift_project_change() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM directory.shift_assignments a WHERE a.shift_id=OLD.shift_id
               AND NOT EXISTS (SELECT 1 FROM directory.project_members m WHERE m.project_id=NEW.project_id AND m.employee_id=a.employee_id)) THEN
        RAISE EXCEPTION 'New project must contain all assigned employees';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS shift_project_guard ON directory.work_shifts;
CREATE TRIGGER shift_project_guard BEFORE UPDATE OF project_id ON directory.work_shifts
FOR EACH ROW EXECUTE FUNCTION directory.check_shift_project_change();

-- Chunk creation is physically restricted to approved all-staff versions.
CREATE OR REPLACE FUNCTION knowledge.check_chunk_release() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM knowledge.document_versions v WHERE v.version_id=NEW.version_id
                   AND v.status='approved' AND v.visibility='all_staff') THEN
        RAISE EXCEPTION 'Chunks require an approved all-staff version';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS chunk_release_guard ON knowledge.document_chunks;
CREATE TRIGGER chunk_release_guard BEFORE INSERT OR UPDATE ON knowledge.document_chunks
FOR EACH ROW EXECUTE FUNCTION knowledge.check_chunk_release();

CREATE OR REPLACE FUNCTION knowledge.check_version_demotion() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF (NEW.status <> 'approved' OR NEW.visibility <> 'all_staff')
       AND EXISTS (SELECT 1 FROM knowledge.document_chunks c WHERE c.version_id=OLD.version_id) THEN
        RAISE EXCEPTION 'Remove retrieval chunks before withdrawing a version';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS version_demotion_guard ON knowledge.document_versions;
CREATE TRIGGER version_demotion_guard BEFORE UPDATE OF status,visibility ON knowledge.document_versions
FOR EACH ROW EXECUTE FUNCTION knowledge.check_version_demotion();

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='datn_chatbot') THEN CREATE ROLE datn_chatbot NOLOGIN NOINHERIT; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='datn_inspector') THEN CREATE ROLE datn_inspector NOLOGIN NOINHERIT; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='datn_hr') THEN CREATE ROLE datn_hr NOLOGIN NOINHERIT; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='datn_evaluator') THEN CREATE ROLE datn_evaluator NOLOGIN NOINHERIT; END IF;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA directory,hr_private,knowledge,evaluation FROM PUBLIC;
REVOKE ALL ON SCHEMA hr_private,evaluation FROM datn_chatbot,datn_inspector;
REVOKE ALL ON ALL TABLES IN SCHEMA hr_private,evaluation FROM datn_chatbot,datn_inspector;
REVOKE ALL ON knowledge.document_versions,knowledge.audit_findings,knowledge.document_releases,knowledge.inspection_reports,knowledge.dataset_metadata FROM datn_chatbot;
GRANT USAGE ON SCHEMA directory,knowledge TO datn_chatbot,datn_inspector;
GRANT SELECT ON ALL TABLES IN SCHEMA directory TO datn_chatbot,datn_inspector;
GRANT SELECT ON knowledge.document_chunks TO datn_chatbot;
GRANT SELECT ON knowledge.document_versions,knowledge.document_chunks,knowledge.audit_findings,knowledge.document_releases TO datn_inspector;
GRANT INSERT,UPDATE ON knowledge.audit_findings TO datn_inspector;
GRANT SELECT ON knowledge.inspection_reports TO datn_inspector;
GRANT SELECT ON knowledge.dataset_metadata TO datn_inspector;
GRANT USAGE ON SCHEMA directory,hr_private TO datn_hr;
GRANT SELECT ON ALL TABLES IN SCHEMA directory,hr_private TO datn_hr;
REVOKE ALL ON SCHEMA hr_private FROM datn_evaluator;
REVOKE ALL ON ALL TABLES IN SCHEMA hr_private FROM datn_evaluator;
GRANT USAGE ON SCHEMA directory,knowledge,evaluation TO datn_evaluator;
GRANT SELECT ON ALL TABLES IN SCHEMA directory,knowledge,evaluation TO datn_evaluator;

-- RLS adds a read-time guard; SECURITY DEFINER exposes only an approval boolean,
-- so the chatbot never needs SELECT permission on the staging versions table.
CREATE OR REPLACE FUNCTION knowledge.staff_chunk_allowed(wanted_version text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
    SELECT EXISTS (SELECT 1 FROM knowledge.document_versions v
                   WHERE v.version_id=wanted_version AND v.status='approved' AND v.visibility='all_staff')
$$;
REVOKE ALL ON FUNCTION knowledge.staff_chunk_allowed(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION knowledge.staff_chunk_allowed(text) TO datn_chatbot;
ALTER TABLE knowledge.document_chunks ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chatbot_approved_chunks ON knowledge.document_chunks;
CREATE POLICY chatbot_approved_chunks ON knowledge.document_chunks FOR SELECT TO datn_chatbot
USING (knowledge.staff_chunk_allowed(version_id));
DROP POLICY IF EXISTS inspector_chunks ON knowledge.document_chunks;
CREATE POLICY inspector_chunks ON knowledge.document_chunks FOR SELECT TO datn_inspector,datn_evaluator
USING (true);
