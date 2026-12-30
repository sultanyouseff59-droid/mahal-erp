from datetime import datetime

from sqlalchemy import (Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer,
                        String, Table, false, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import PK, ActiveMixin, Base, IdMixin, TimestampMixin

role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_id", PK, ForeignKey("roles.id"), primary_key=True),
    Column("permission_id", PK, ForeignKey("permissions.id"), primary_key=True),
)


class Permission(IdMixin, Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(100), unique=True)
    module: Mapped[str] = mapped_column(String(50), index=True)
    action: Mapped[str] = mapped_column(String(50))


class Role(IdMixin, TimestampMixin, Base):
    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(300))
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions, lazy="selectin")

    @property
    def permission_codes(self) -> list[str]:
        return sorted(p.code for p in self.permissions)


class User(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("username = lower(username)", name="username_lowercase"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )
    username: Mapped[str] = mapped_column(String(50), unique=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ui_mode: Mapped[str | None] = mapped_column(String(6))  # dark | light; NULL keeps the default dark skin
    # Bumped on password change/reset/deactivation: invalidates all previously issued JWTs.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role_assignments: Mapped[list["UserRole"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin")


class UserRole(IdMixin, Base):
    """A role granted to a user, optionally limited to ONE brand or ONE branch.
    Both NULL = whole company. Three partial unique indexes stop duplicates even though
    SQL treats NULLs as distinct."""
    __tablename__ = "user_roles"
    __table_args__ = (
        CheckConstraint("brand_id IS NULL OR branch_id IS NULL", name="single_scope"),
        Index("uq_user_roles_company_wide", "user_id", "role_id", unique=True,
              postgresql_where=text("brand_id IS NULL AND branch_id IS NULL"),
              sqlite_where=text("brand_id IS NULL AND branch_id IS NULL")),
        Index("uq_user_roles_brand", "user_id", "role_id", "brand_id", unique=True,
              postgresql_where=text("brand_id IS NOT NULL"),
              sqlite_where=text("brand_id IS NOT NULL")),
        Index("uq_user_roles_branch", "user_id", "role_id", "branch_id", unique=True,
              postgresql_where=text("branch_id IS NOT NULL"),
              sqlite_where=text("branch_id IS NOT NULL")),
    )
    user_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"), index=True)
    role_id: Mapped[int] = mapped_column(PK, ForeignKey("roles.id"), index=True)
    brand_id: Mapped[int | None] = mapped_column(PK, ForeignKey("brands.id"))
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"))
    user: Mapped[User] = relationship(back_populates="role_assignments")
    role: Mapped[Role] = relationship(lazy="selectin")

    @property
    def role_code(self) -> str:
        return self.role.code
