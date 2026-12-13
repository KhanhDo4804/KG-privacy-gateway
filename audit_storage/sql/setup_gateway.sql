-- Chạy bằng psql với tài khoản quản trị PostgreSQL.
-- Để tạo database riêng, kết nối postgres và truyền -v gateway_database=gateway.
\set ON_ERROR_STOP on

\if :{?gateway_database}
SELECT format('CREATE DATABASE %I', :'gateway_database')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'gateway_database')
\gexec
\connect :gateway_database
\endif

\if :{?gateway_role}
\else
\set gateway_role mach_gateway
\endif

-- Tạo bảng và cấp quyền trong cùng một giao dịch.
BEGIN;
SELECT pg_advisory_xact_lock(hashtext('gateway.migration'));
\ir gateway_schema.sql

SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'gateway_role') AS gateway_role_exists \gset
\if :gateway_role_exists
    SELECT rolcanlogin
           AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
           AND COALESCE(shobj_description(oid, 'pg_authid') = 'Gateway runtime', false)
           AS gateway_role_is_dedicated
    FROM pg_roles
    WHERE rolname = :'gateway_role'
    \gset
    \if :gateway_role_is_dedicated
    \else
        DO $$ BEGIN RAISE EXCEPTION 'The requested PostgreSQL role is not a dedicated Gateway role'; END; $$;
    \endif
\else
    -- Chỉ cần mật khẩu khi tạo tài khoản PostgreSQL mới.
    \set gateway_password ''
    \getenv gateway_password GATEWAY_ROLE_PASSWORD
    SELECT :'gateway_password' = '' AS gateway_password_missing \gset
    \if :gateway_password_missing
        DO $$ BEGIN RAISE EXCEPTION 'Set GATEWAY_ROLE_PASSWORD before creating the Gateway role'; END; $$;
    \endif

    CREATE ROLE :"gateway_role" LOGIN PASSWORD :'gateway_password'
        NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    COMMENT ON ROLE :"gateway_role" IS 'Gateway runtime';
\endif
\unset gateway_password

GRANT USAGE ON SCHEMA gateway TO :"gateway_role";
GRANT SELECT ON gateway.accounts TO :"gateway_role";
GRANT INSERT (email, name, dept, role, password_salt, password_hash) ON gateway.accounts TO :"gateway_role";
GRANT UPDATE (name, dept, active, session_version, password_salt, password_hash) ON gateway.accounts TO :"gateway_role";
GRANT SELECT, INSERT ON gateway.runs, gateway.audit_events TO :"gateway_role";
GRANT UPDATE (record, revision) ON gateway.runs TO :"gateway_role";
GRANT SELECT, INSERT, UPDATE (decision) ON gateway.exceptions TO :"gateway_role";
GRANT USAGE ON ALL SEQUENCES IN SCHEMA gateway TO :"gateway_role";
COMMIT;
