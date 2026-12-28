"""Transaction-local PostgreSQL tenant context helpers for Row-Level Security."""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


def _is_postgresql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def set_tenant_context(
    db: Session,
    *,
    organization_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
) -> None:
    """Bind transaction-local tenant context using PostgreSQL set_config(..., is_local=true).

    Because is_local=true is transaction-scoped, PostgreSQL automatically clears the setting
    on COMMIT or ROLLBACK, preventing cross-request leakage in pooled connections.
    """
    if not _is_postgresql(db):
        return
    if organization_id is not None:
        db.execute(
            text("SELECT set_config('app.current_organization_id', :org_id, true)"),
            {"org_id": str(organization_id)},
        )
    if user_id is not None:
        db.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": str(user_id)},
        )


def clear_tenant_context(db: Session) -> None:
    """Explicitly clear transaction-local tenant context."""
    if not _is_postgresql(db):
        return
    db.execute(text("SELECT set_config('app.current_organization_id', '', true)"))
    db.execute(text("SELECT set_config('app.current_user_id', '', true)"))
