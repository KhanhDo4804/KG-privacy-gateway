-- Các bảng của Gateway. Chạy setup_gateway.sql để tạo bảng và cấp quyền.
CREATE SCHEMA IF NOT EXISTS gateway;
REVOKE ALL ON SCHEMA gateway FROM PUBLIC;

-- Tài khoản đăng nhập Gateway.
CREATE TABLE IF NOT EXISTS gateway.accounts (
    email text PRIMARY KEY,
    name text NOT NULL,
    dept text NOT NULL,
    role text CHECK (role IN ('admin', 'user')),
    password_salt bytea,
    password_hash bytea,
    CHECK ((password_salt IS NULL) = (password_hash IS NULL))
);

-- Bổ sung trạng thái và phiên đăng nhập cho cả cơ sở dữ liệu đã thiết lập.
ALTER TABLE gateway.accounts
    ADD COLUMN IF NOT EXISTS active boolean NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS session_version integer NOT NULL DEFAULT 1;

-- Lịch sử kiểm định của từng tài khoản.
CREATE TABLE IF NOT EXISTS gateway.runs (
    run_id text PRIMARY KEY CHECK (run_id ~ '^[0-9a-f]{32}$'),
    account text NOT NULL REFERENCES gateway.accounts (email),
    created_at timestamptz NOT NULL,
    record jsonb NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    archive_key text
);

-- Yêu cầu và quyết định ngoại lệ của mỗi lần kiểm định.
CREATE TABLE IF NOT EXISTS gateway.exceptions (
    run_id text PRIMARY KEY REFERENCES gateway.runs (run_id),
    decision jsonb NOT NULL
);

-- Nhật ký thao tác trên Gateway.
CREATE TABLE IF NOT EXISTS gateway.audit_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    action text NOT NULL,
    entry jsonb NOT NULL,
    legacy_key text UNIQUE,
    archive_key text
);

