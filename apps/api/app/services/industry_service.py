"""Hierarchical industry directory and platform-admin management service."""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.security import generate_workspace_slug
from app.models.business_profile import BusinessProfile
from app.models.industry import Industry
from app.schemas.industry_brand import IndustryResponse, IndustryTreeNode
from app.services.audit_service import record_audit_event


def list_industries(
    db: Session,
    *,
    search: str | None = None,
    include_archived: bool = False,
    parent_id: uuid.UUID | None = None,
) -> list[IndustryResponse]:
    stmt = select(Industry)
    if not include_archived:
        stmt = stmt.where(Industry.status == "active")
    if parent_id is not None:
        stmt = stmt.where(Industry.parent_id == parent_id)
    if search:
        pattern = f"%{search.strip().lower()}%"
        stmt = stmt.where(func.lower(Industry.name).like(pattern))
    stmt = stmt.order_by(
        Industry.hierarchy_level.asc(), Industry.sort_order.asc(), Industry.name.asc()
    )
    rows = db.execute(stmt).scalars().all()
    return [IndustryResponse.model_validate(r) for r in rows]


def get_industry_tree(db: Session, *, include_archived: bool = False) -> list[IndustryTreeNode]:
    flat = list_industries(db, include_archived=include_archived)
    nodes: dict[uuid.UUID, IndustryTreeNode] = {
        item.id: IndustryTreeNode(**item.model_dump(), children=[]) for item in flat
    }
    roots: list[IndustryTreeNode] = []
    for node in nodes.values():
        if node.parent_id and node.parent_id in nodes:
            nodes[node.parent_id].children.append(node)
        else:
            roots.append(node)
    return roots


def get_industry(
    db: Session, *, industry_id: uuid.UUID, allow_archived: bool = False
) -> IndustryResponse:
    stmt = select(Industry).where(Industry.id == industry_id)
    if not allow_archived:
        stmt = stmt.where(Industry.status == "active")
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        raise NotFoundException("Industry not found.")
    return IndustryResponse.model_validate(row)


def _compute_level_and_check_cycle(
    db: Session, *, node_id: uuid.UUID | None, parent_id: uuid.UUID | None
) -> int:
    if parent_id is None:
        return 1
    if node_id is not None and parent_id == node_id:
        raise BadRequestException("An industry cannot be its own parent.")

    visited: set[uuid.UUID] = {node_id} if node_id else set()
    depth = 1
    current_id: uuid.UUID | None = parent_id
    while current_id is not None:
        if current_id in visited:
            raise BadRequestException("Circular industry hierarchy detected.")
        visited.add(current_id)
        parent = db.execute(select(Industry).where(Industry.id == current_id)).scalar_one_or_none()
        if parent is None:
            raise BadRequestException("Referenced parent industry does not exist.")
        depth += 1
        if depth > 3:
            raise BadRequestException(
                "Industry hierarchy cannot exceed 3 levels (Industry -> Sub-industry -> Niche)."
            )
        current_id = parent.parent_id
    return depth


def create_industry(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    name: str,
    description: str,
    parent_id: uuid.UUID | None,
    sort_order: int,
) -> IndustryResponse:
    level = _compute_level_and_check_cycle(db, node_id=None, parent_id=parent_id)
    slug = generate_workspace_slug(name)
    existing = db.execute(select(Industry).where(Industry.slug == slug)).scalar_one_or_none()
    if existing is not None:
        slug = f"{slug}-{secrets.token_hex(2)}"

    now = datetime.now(UTC)
    node = Industry(
        parent_id=parent_id,
        name=name.strip(),
        slug=slug,
        description=description.strip(),
        hierarchy_level=level,
        status="active",
        sort_order=sort_order,
        created_at=now,
        updated_at=now,
    )
    db.add(node)
    db.flush()
    record_audit_event(
        db,
        action="admin.industry_created",
        resource_type="industry",
        actor_user_id=actor_user_id,
        resource_id=node.id,
        metadata={"slug": slug, "hierarchy_level": level},
    )
    db.commit()
    return IndustryResponse.model_validate(node)


def update_industry(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    industry_id: uuid.UUID,
    name: str | None = None,
    description: str | None = None,
    parent_id: uuid.UUID | None = None,
    parent_provided: bool = False,
    sort_order: int | None = None,
    status: str | None = None,
) -> IndustryResponse:
    node = db.execute(select(Industry).where(Industry.id == industry_id)).scalar_one_or_none()
    if node is None:
        raise NotFoundException("Industry not found.")

    if parent_provided:
        new_level = _compute_level_and_check_cycle(db, node_id=node.id, parent_id=parent_id)
        node.parent_id = parent_id
        node.hierarchy_level = new_level

    if name is not None:
        node.name = name.strip()
    if description is not None:
        node.description = description.strip()
    if sort_order is not None:
        node.sort_order = sort_order
    if status is not None:
        node.status = status
    node.updated_at = datetime.now(UTC)

    record_audit_event(
        db,
        action="admin.industry_updated",
        resource_type="industry",
        actor_user_id=actor_user_id,
        resource_id=node.id,
        metadata={"status": node.status},
    )
    db.commit()
    return IndustryResponse.model_validate(node)


def archive_industry(
    db: Session, *, actor_user_id: uuid.UUID, industry_id: uuid.UUID
) -> IndustryResponse:
    node = db.execute(select(Industry).where(Industry.id == industry_id)).scalar_one_or_none()
    if node is None:
        raise NotFoundException("Industry not found.")

    child_active = db.execute(
        select(func.count(Industry.id)).where(
            Industry.parent_id == industry_id,
            Industry.status == "active",
        )
    ).scalar_one()
    if child_active > 0:
        raise ConflictException("Archive child industries before archiving this parent industry.")

    # Note: on PostgreSQL under RLS, business_profiles is tenant-scoped; check best-effort
    referenced = db.execute(
        select(func.count(BusinessProfile.id)).where(
            BusinessProfile.primary_industry_id == industry_id
        )
    ).scalar_one()
    if referenced > 0:
        raise ConflictException(
            "Cannot archive an industry referenced by active business profiles."
        )

    node.status = "archived"
    node.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="admin.industry_archived",
        resource_type="industry",
        actor_user_id=actor_user_id,
        resource_id=node.id,
    )
    db.commit()
    return IndustryResponse.model_validate(node)
