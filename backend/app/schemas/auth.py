from datetime import datetime
from typing import Annotated, ClassVar

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.schemas.common import ORM, Name, NewPassword, PatchModel


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PasswordChange(BaseModel):
    current_password: str
    new_password: NewPassword


class UsernameChange(BaseModel):
    current_password: str
    new_username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=50,
                                                   pattern=r"^[A-Za-z0-9_.-]+$")]


class PasswordReset(BaseModel):
    new_password: NewPassword


class UserRoleOut(ORM):
    id: int
    role_id: int
    role_code: str
    brand_id: int | None
    branch_id: int | None


class UserOut(ORM):
    id: int
    username: str
    email: str
    full_name: str
    is_active: bool
    is_superuser: bool
    last_login_at: datetime | None
    role_assignments: list[UserRoleOut]


class MeOut(UserOut):
    permissions: list[str]


class UserCreate(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=50,
                                               pattern=r"^[A-Za-z0-9_.-]+$")]
    email: EmailStr
    full_name: Name
    password: NewPassword
    is_superuser: bool = False
    # Optional: the role (or roles) to give the new account in the same call. A user with no role
    # can sign in and see nothing, so the screen that creates a seller must not leave one behind.
    role_ids: list[int] = []


class UserUpdate(PatchModel):
    email: EmailStr | None = None
    full_name: Name | None = None
    is_active: bool | None = None
    is_superuser: bool | None = None


class RoleAssign(BaseModel):
    role_id: int
    brand_id: int | None = None   # limit to one brand, OR
    branch_id: int | None = None  # limit to one branch, OR neither (whole company)


class PermissionOut(ORM):
    code: str
    module: str
    action: str


class RoleCreate(BaseModel):
    code: Annotated[str, StringConstraints(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    description: str | None = Field(None, max_length=300)
    permission_codes: list[str] = []


class RoleUpdate(PatchModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"description"})
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None
    description: str | None = Field(None, max_length=300)
    permission_codes: list[str] | None = None


class RoleOut(ORM):
    id: int
    code: str
    name: str
    description: str | None
    is_system: bool
    permission_codes: list[str]


class AuditLogOut(ORM):
    id: int
    created_at: datetime
    user_id: int | None
    username: str | None
    action: str
    entity: str
    entity_id: str | None
    before: dict | None
    after: dict | None
    ip_address: str | None
