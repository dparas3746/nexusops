from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.audit import log_audit
from app.core.database import get_db
from app.core.security import hash_password
from app.models.entities import (
    AuditLog,
    BusinessReport,
    Dataset,
    ModelExperiment,
    OptimizationRun,
    User,
    Workspace,
)
from app.schemas.auth import (
    MemberInviteRequest,
    MemberRoleUpdateRequest,
    WorkspaceCreateRequest,
)

router = APIRouter(tags=["Workspaces & Governance"])


@router.get("/workspaces")
def list_workspaces(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Workspace)
        .filter(Workspace.organization_id == user.organization_id)
        .order_by(Workspace.is_default.desc(), Workspace.created_at.asc())
        .all()
    )
    return {
        "items": [
            {
                "id": w.id,
                "organization_id": w.organization_id,
                "name": w.name,
                "description": w.description,
                "is_default": w.is_default,
                "created_at": w.created_at,
            }
            for w in items
        ]
    }


@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreateRequest,
    request: Request,
    user: User = Depends(require_permission("workspace:manage")),
    db: Session = Depends(get_db),
):
    ws = Workspace(
        organization_id=user.organization_id,
        name=payload.name.strip(),
        description=payload.description,
        is_default=False,
        created_by=user.id,
    )
    db.add(ws)
    db.commit()
    db.refresh(ws)

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="workspace.created",
        resource_type="workspace",
        resource_id=ws.id,
        details={"name": ws.name},
        ip_address=get_client_ip(request),
    )
    return {
        "id": ws.id,
        "organization_id": ws.organization_id,
        "name": ws.name,
        "description": ws.description,
        "is_default": ws.is_default,
        "created_at": ws.created_at,
    }


@router.get("/workspaces/{workspace_id}/members")
def list_members(
    workspace_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.organization_id == user.organization_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")

    members = (
        db.query(User)
        .filter(User.organization_id == user.organization_id)
        .order_by(User.created_at.asc())
        .all()
    )
    return {
        "items": [
            {
                "id": m.id,
                "email": m.email,
                "full_name": m.full_name,
                "role": m.role,
                "is_active": m.is_active,
                "created_at": m.created_at,
            }
            for m in members
        ]
    }


@router.post("/workspaces/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
def invite_member(
    workspace_id: str,
    payload: MemberInviteRequest,
    request: Request,
    user: User = Depends(require_permission("workspace:manage")),
    db: Session = Depends(get_db),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.organization_id == user.organization_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")

    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=409, detail="Email is already registered")

    member = User(
        organization_id=user.organization_id,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        is_active=True,
        onboarded=True,
    )
    db.add(member)
    db.commit()
    db.refresh(member)

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="workspace.member_added",
        resource_type="user",
        resource_id=member.id,
        details={"email": member.email, "role": member.role},
        ip_address=get_client_ip(request),
    )
    return {
        "id": member.id,
        "email": member.email,
        "full_name": member.full_name,
        "role": member.role,
        "is_active": member.is_active,
        "created_at": member.created_at,
    }


@router.patch("/workspaces/{workspace_id}/members/{member_id}/role")
def update_member_role(
    workspace_id: str,
    member_id: str,
    payload: MemberRoleUpdateRequest,
    request: Request,
    user: User = Depends(require_permission("workspace:manage")),
    db: Session = Depends(get_db),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.organization_id == user.organization_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")

    member = (
        db.query(User)
        .filter(User.id == member_id, User.organization_id == user.organization_id)
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Member not found in your organization")

    old_role = member.role
    member.role = payload.role
    db.commit()

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="workspace.member_role_updated",
        resource_type="user",
        resource_id=member.id,
        details={"old_role": old_role, "new_role": payload.role},
        ip_address=get_client_ip(request),
    )
    return {"id": member.id, "role": member.role}


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    total = db.query(AuditLog).filter(AuditLog.organization_id == user.organization_id).count()
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == user.organization_id)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "items": [
            {
                "id": l.id,
                "user_id": l.user_id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "details": l.details_json,
                "ip_address": l.ip_address,
                "created_at": l.created_at,
            }
            for l in logs
        ],
    }


@router.get("/search")
def global_search(
    q: str = Query(min_length=1, max_length=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    term = f"%{q.strip().lower()}%"
    datasets = (
        db.query(Dataset)
        .filter(Dataset.organization_id == user.organization_id, Dataset.name.ilike(term))
        .limit(5)
        .all()
    )
    experiments = (
        db.query(ModelExperiment)
        .filter(
            ModelExperiment.organization_id == user.organization_id,
            ModelExperiment.name.ilike(term),
        )
        .limit(5)
        .all()
    )
    reports = (
        db.query(BusinessReport)
        .filter(
            BusinessReport.organization_id == user.organization_id,
            BusinessReport.title.ilike(term),
        )
        .limit(5)
        .all()
    )
    opt_runs = (
        db.query(OptimizationRun)
        .filter(
            OptimizationRun.organization_id == user.organization_id,
            OptimizationRun.optimization_type.ilike(term),
        )
        .limit(5)
        .all()
    )

    results = []
    for d in datasets:
        results.append({"type": "dataset", "id": d.id, "title": d.name, "href": "/data"})
    for e in experiments:
        href = "/dl-lab" if e.paradigm == "dl" else "/ml-lab"
        results.append({"type": f"{e.paradigm}_experiment", "id": e.id, "title": e.name, "href": href})
    for r in reports:
        results.append({"type": "report", "id": r.id, "title": r.title, "href": "/reports"})
    for o in opt_runs:
        results.append({"type": "optimization", "id": o.id, "title": o.optimization_type, "href": "/optimization"})
    return {"items": results}

