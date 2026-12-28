-- Provision restricted non-superuser runtime role for NichePulse PostgreSQL RLS.
-- Run as the PostgreSQL migration/owner user (nichepulse_user).
-- Replace the password placeholder before running manually on existing databases.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nichepulse_app') THEN
        CREATE ROLE nichepulse_app
            LOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOBYPASSRLS
            PASSWORD 'CHANGE_ME_APP';
    END IF;
END $$;

GRANT CONNECT ON DATABASE nichepulse TO nichepulse_app;
GRANT USAGE ON SCHEMA public TO nichepulse_app;
SELECT * FROM pg_roles;
