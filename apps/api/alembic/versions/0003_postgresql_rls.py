"""Enable PostgreSQL Row-Level Security, bootstrap functions, and runtime role grants.

Revision ID: 0003_postgresql_rls
Revises: 0002_identity_and_security
Create Date: 2026-12-28 05:05:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_postgresql_rls"
down_revision: str | Sequence[str] | None = "0002_identity_and_security"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # 1. Helper functions returning transaction-local tenant & actor UUIDs (fail-closed NULL)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_org_id() RETURNS uuid
        LANGUAGE sql STABLE
        AS $$
            SELECT NULLIF(current_setting('app.current_organization_id', true), '')::uuid;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_user_id() RETURNS uuid
        LANGUAGE sql STABLE
        AS $$
            SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid;
        $$;
        """
    )

    # 2. Strictly-scoped SECURITY DEFINER bootstrap functions (fixed search_path)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION list_user_organizations(p_user_id uuid)
        RETURNS TABLE (
            organization_id uuid,
            name varchar,
            slug varchar,
            owner_user_id uuid,
            status varchar,
            timezone varchar,
            country_code varchar,
            default_currency varchar,
            created_at timestamptz,
            updated_at timestamptz,
            member_id uuid,
            role varchar,
            member_status varchar,
            joined_at timestamptz
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                o.id AS organization_id,
                o.name,
                o.slug,
                o.owner_user_id,
                o.status,
                o.timezone,
                o.country_code,
                o.default_currency,
                o.created_at,
                o.updated_at,
                m.id AS member_id,
                m.role,
                m.status AS member_status,
                m.joined_at
            FROM organization_members m
            JOIN organizations o ON o.id = m.organization_id
            WHERE m.user_id = p_user_id
              AND p_user_id = app_current_user_id()
              AND m.status = 'active'
              AND o.status = 'active'
            ORDER BY o.created_at ASC;
        $$;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION verify_user_membership(p_user_id uuid, p_org_id uuid)
        RETURNS TABLE (
            member_id uuid,
            role varchar,
            member_status varchar,
            org_status varchar
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                m.id AS member_id,
                m.role,
                m.status AS member_status,
                o.status AS org_status
            FROM organization_members m
            JOIN organizations o ON o.id = m.organization_id
            WHERE m.user_id = p_user_id
              AND m.organization_id = p_org_id
              AND p_user_id = app_current_user_id()
            LIMIT 1;
        $$;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION count_user_owned_organizations(p_user_id uuid)
        RETURNS bigint
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT COUNT(*)
            FROM organizations o
            WHERE o.owner_user_id = p_user_id
              AND p_user_id = app_current_user_id()
              AND o.status = 'active';
        $$;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION lookup_invitation_by_token_hash(p_token_hash text)
        RETURNS TABLE (
            id uuid,
            organization_id uuid,
            organization_name varchar,
            email varchar,
            normalized_email varchar,
            role varchar,
            status varchar,
            expires_at timestamptz
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                i.id,
                i.organization_id,
                o.name AS organization_name,
                i.email,
                i.normalized_email,
                i.role,
                i.status,
                i.expires_at
            FROM organization_invitations i
            JOIN organizations o ON o.id = i.organization_id
            WHERE i.token_hash = p_token_hash
            LIMIT 1;
        $$;
        """
    )

    # 3. Enable & FORCE Row-Level Security on tenant-owned tables
    for table in ("organizations", "organization_members", "organization_invitations", "audit_logs"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")

    # Strict tenant isolation policies (fail-closed when app.current_organization_id is unset)
    op.execute(
        """
        CREATE POLICY rls_organizations_tenant_isolation ON organizations
        USING (id = app_current_org_id())
        WITH CHECK (id = app_current_org_id());
        """
    )
    op.execute(
        """
        CREATE POLICY rls_org_members_tenant_isolation ON organization_members
        USING (organization_id = app_current_org_id())
        WITH CHECK (organization_id = app_current_org_id());
        """
    )
    op.execute(
        """
        CREATE POLICY rls_org_invitations_tenant_isolation ON organization_invitations
        USING (organization_id = app_current_org_id())
        WITH CHECK (organization_id = app_current_org_id());
        """
    )
    op.execute(
        """
        CREATE POLICY rls_audit_logs_select ON audit_logs
        FOR SELECT
        USING (organization_id IS NOT NULL AND organization_id = app_current_org_id());
        """
    )
    op.execute(
        """
        CREATE POLICY rls_audit_logs_insert ON audit_logs
        FOR INSERT
        WITH CHECK (organization_id IS NULL OR organization_id = app_current_org_id());
        """
    )

    # 4. Least-privilege grants to restricted runtime role (nichepulse_app) if present
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nichepulse_app') THEN
                GRANT USAGE ON SCHEMA public TO nichepulse_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    users,
                    organizations,
                    organization_members,
                    auth_sessions,
                    email_verification_tokens,
                    password_reset_tokens,
                    organization_invitations
                TO nichepulse_app;
                GRANT SELECT, INSERT ON audit_logs TO nichepulse_app;
                GRANT EXECUTE ON FUNCTION
                    app_current_org_id(),
                    app_current_user_id(),
                    list_user_organizations(uuid),
                    verify_user_membership(uuid, uuid),
                    count_user_owned_organizations(uuid),
                    lookup_invitation_by_token_hash(text)
                TO nichepulse_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP POLICY IF EXISTS rls_audit_logs_insert ON audit_logs;")
    op.execute("DROP POLICY IF EXISTS rls_audit_logs_select ON audit_logs;")
    op.execute("DROP POLICY IF EXISTS rls_org_invitations_tenant_isolation ON organization_invitations;")
    op.execute("DROP POLICY IF EXISTS rls_org_members_tenant_isolation ON organization_members;")
    op.execute("DROP POLICY IF EXISTS rls_organizations_tenant_isolation ON organizations;")

    for table in ("audit_logs", "organization_invitations", "organization_members", "organizations"):
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP FUNCTION IF EXISTS lookup_invitation_by_token_hash(text);")
    op.execute("DROP FUNCTION IF EXISTS count_user_owned_organizations(uuid);")
    op.execute("DROP FUNCTION IF EXISTS verify_user_membership(uuid, uuid);")
    op.execute("DROP FUNCTION IF EXISTS list_user_organizations(uuid);")
    op.execute("DROP FUNCTION IF EXISTS app_current_user_id();")
    op.execute("DROP FUNCTION IF EXISTS app_current_org_id();")
