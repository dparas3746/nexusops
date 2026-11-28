import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user
from app.core.audit import log_audit
from app.core.database import get_db
from app.core.security import (
    ROLE_PERMISSIONS,
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.entities import Organization, User, Workspace
from app.schemas.auth import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    OnboardingRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    UserProfileResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def _to_profile(user: User, org: Organization) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        organization_id=org.id,
        organization_name=org.name,
        industry=org.industry or "Enterprise Analytics",
        currency=org.currency or "INR",
        onboarded=user.onboarded,
        permissions=sorted(ROLE_PERMISSIONS.get(user.role, set())),
        created_at=user.created_at,
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    org = Organization(
        name=payload.organization_name.strip(),
        slug=_slugify(payload.organization_name),
        industry=payload.industry.strip(),
        currency=payload.currency.upper(),
    )
    db.add(org)
    db.flush()

    user = User(
        organization_id=org.id,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role="administrator",
        is_active=True,
        onboarded=False,
    )
    db.add(user)
    db.flush()

    workspace = Workspace(
        organization_id=org.id,
        name="Primary Enterprise Workspace",
        description="Default executive intelligence & modeling workspace",
        is_default=True,
        created_by=user.id,
    )
    db.add(workspace)
    db.commit()
    db.refresh(org)
    db.refresh(user)

    log_audit(
        db,
        organization_id=org.id,
        user_id=user.id,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email, "organization": org.name},
        ip_address=get_client_ip(request),
    )

    token = create_access_token(
        subject=user.id,
        organization_id=org.id,
        role=user.role,
        email=user.email,
    )
    return AuthTokenResponse(access_token=token, user=_to_profile(user, org))


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash or ""):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    log_audit(
        db,
        organization_id=org.id,
        user_id=user.id,
        action="user.login",
        resource_type="user",
        resource_id=user.id,
        ip_address=get_client_ip(request),
    )

    token = create_access_token(
        subject=user.id,
        organization_id=org.id,
        role=user.role,
        email=user.email,
    )
    return AuthTokenResponse(access_token=token, user=_to_profile(user, org))


@router.post("/logout")
def logout(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="user.logout",
        resource_type="user",
        resource_id=user.id,
        ip_address=get_client_ip(request),
    )
    return {"status": "logged_out"}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user:
        log_audit(
            db,
            organization_id=user.organization_id,
            user_id=user.id,
            action="user.password_reset_requested",
            resource_type="user",
            resource_id=user.id,
        )
    return {
        "status": "accepted",
        "message": "If an account exists for that email, password reset instructions have been issued via the configured identity provider.",
    }


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return _to_profile(user, org)


@router.patch("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if user.role == "administrator":
        if payload.industry is not None:
            org.industry = payload.industry.strip()
        if payload.currency is not None:
            org.currency = payload.currency.upper()
    db.commit()
    db.refresh(user)
    db.refresh(org)
    return _to_profile(user, org)


@router.post("/onboarding", response_model=UserProfileResponse)
def complete_onboarding(
    payload: OnboardingRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == user.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    if user.role == "administrator":
        if payload.organization_name:
            org.name = payload.organization_name.strip()
        if payload.industry:
            org.industry = payload.industry.strip()
        if payload.currency:
            org.currency = payload.currency.upper()
        if payload.workspace_name:
            default_ws = (
                db.query(Workspace)
                .filter(Workspace.organization_id == org.id, Workspace.is_default.is_(True))
                .first()
            )
            if default_ws:
                default_ws.name = payload.workspace_name.strip()

    user.onboarded = True
    db.commit()
    db.refresh(user)
    db.refresh(org)

    log_audit(
        db,
        organization_id=org.id,
        user_id=user.id,
        action="user.onboarding_completed",
        resource_type="organization",
        resource_id=org.id,
    )
    return _to_profile(user, org)
