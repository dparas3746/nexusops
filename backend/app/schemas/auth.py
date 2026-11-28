from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field

RoleType = Literal[
    "administrator",
    "data_analyst",
    "data_scientist",
    "business_manager",
    "executive_viewer",
]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    organization_name: str = Field(min_length=2, max_length=160)
    industry: str = Field(default="Enterprise Analytics", max_length=120)
    currency: str = Field(default="INR", max_length=12)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    industry: Optional[str] = Field(default=None, max_length=120)
    currency: Optional[str] = Field(default=None, max_length=12)


class OnboardingRequest(BaseModel):
    organization_name: Optional[str] = Field(default=None, max_length=160)
    industry: Optional[str] = Field(default=None, max_length=120)
    currency: Optional[str] = Field(default=None, max_length=12)
    workspace_name: Optional[str] = Field(default=None, max_length=160)


class UserProfileResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    organization_id: str
    organization_name: str
    industry: str
    currency: str
    onboarded: bool
    permissions: list[str]
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=500)


class MemberInviteRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: RoleType


class MemberRoleUpdateRequest(BaseModel):
    role: RoleType

