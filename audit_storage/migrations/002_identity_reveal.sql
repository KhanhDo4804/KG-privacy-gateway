-- Add the explicit presentation action without changing stored events or roles.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM app.schema_migrations WHERE version = 2) THEN
        ALTER TABLE app.audit_log DROP CONSTRAINT audit_log_action_check;
        ALTER TABLE app.audit_log ADD CONSTRAINT audit_log_action_check CHECK (action IN (
            'audit_view', 'explorer_view', 'csv_export', 'datasets_view', 'cases_view',
            'storage_import', 'storage_verify', 'storage_migrate', 'vault_import',
            'vault_read', 'session_alias_create', 'session_alias_resolve', 'identity_reveal'
        ));
        INSERT INTO app.schema_migrations(version) VALUES (2);
    END IF;
END $$;
