"""User, Role, and Permission models with full RBAC for CounselBridge.

Implements a Role-Based Access Control system where:
- Users belong to one Organization (tenant)
- Users can have multiple Roles
- Roles have multiple Permissions
- Permissions are granular action-based access controls
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Table, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import BaseModel, TenantMixin

if TYPE_CHECKING:
    from src.models.client import Organization


# ---------------------------------------------------------------------------
# Association Tables
# ---------------------------------------------------------------------------

# Many-to-many: User <-> Role
user_roles = Table(
    "user_roles",
    BaseModel.metadata,
    Column("user_id", PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", PG_UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("assigned_at", DateTime(timezone=True), server_default=func.now()),
    Column("assigned_by_id", PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
)

# Many-to-many: Role <-> Permission
role_permissions = Table(
    "role_permissions",
    BaseModel.metadata,
    Column("role_id", PG_UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", PG_UUID(as_uuid=True), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
    Column("granted_at", DateTime(timezone=True), server_default=func.now()),
)


# ---------------------------------------------------------------------------
# Permission
# ---------------------------------------------------------------------------


class Permission(BaseModel):
    """A granular permission representing a specific action on a resource.

    Permissions follow the pattern: {resource}.{action}
    Examples: documents.read, matters.delete, users.admin
    """

    __tablename__ = "permissions"

    codename: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
        doc="Machine-readable permission code (e.g., 'documents.read')",
    )
    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        doc="Human-readable permission name",
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Detailed description of what this permission allows",
    )
    resource: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        doc="Resource category (e.g., 'documents', 'users', 'matters')",
    )
    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="Action type (e.g., 'read', 'create', 'update', 'delete', 'admin')",
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="System permissions cannot be deleted or modified",
    )

    # Relationships
    roles: Mapped[List["Role"]] = relationship(
        "Role",
        secondary=role_permissions,
        back_populates="permissions",
    )

    def __repr__(self) -> str:
        return f"<Permission(codename='{self.codename}')>"


# ---------------------------------------------------------------------------
# Role
# ---------------------------------------------------------------------------


class Role(BaseModel):
    """A role that groups permissions for assignment to users.

    Built-in roles: admin, attorney, paralegal, client_viewer, system
    Custom roles can be created per organization.
    """

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
        doc="Role name (e.g., 'Attorney', 'Paralegal')",
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    org_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="NULL for system-wide roles; set for organization-specific roles",
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="System roles cannot be deleted",
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="Automatically assigned to new users in the organization",
    )

    # Relationships
    permissions: Mapped[List[Permission]] = relationship(
        Permission,
        secondary=role_permissions,
        back_populates="roles",
        lazy="selectin",
    )
    users: Mapped[List["User"]] = relationship(
        "User",
        secondary=user_roles,
        back_populates="roles",
    )

    def __repr__(self) -> str:
        return f"<Role(name='{self.name}', org_id={self.org_id})>"


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------


class User(BaseModel):
    """A user account in the CounselBridge system.

    Users are scoped to an organization (tenant) and can have
    multiple roles that determine their permissions.
    """

    __tablename__ = "users"

    # Identity
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
        doc="User's email address (used for login)",
    )
    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        doc="BCrypt hashed password",
    )
    first_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    last_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    display_name: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
        doc="Preferred display name; auto-generated from first+last if not set",
    )

    # Organization
    org_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Status
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    is_suspended: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="Suspended users cannot log in",
    )
    is_superuser: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        doc="Superusers bypass all permission checks",
    )

    # Profile
    title: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        doc="Job title (e.g., 'Senior Associate')",
    )
    department: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    phone: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
    )
    bio: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    avatar_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
    )

    # Security
    last_login_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    failed_login_count: Mapped[int] = mapped_column(
        default=0,
        nullable=False,
    )
    locked_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        doc="Account is locked until this time",
    )
    mfa_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    mfa_secret: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )

    # Relationships
    org: Mapped["Organization"] = relationship(
        "Organization",
        back_populates="users",
        lazy="joined",
    )
    roles: Mapped[List[Role]] = relationship(
        Role,
        secondary=user_roles,
        back_populates="users",
        lazy="selectin",
    )

    # Audit
    created_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    @property
    def full_name(self) -> str:
        """Return the user's full name."""
        return f"{self.first_name} {self.last_name}"

    @property
    def effective_permissions(self) -> set[str]:
        """Return the set of all permission codenames from all roles."""
        perms = set()
        for role in self.roles:
            for perm in role.permissions:
                perms.add(perm.codename)
        return perms

    def has_permission(self, codename: str) -> bool:
        """Check if user has a specific permission.

        Superusers always have all permissions.
        """
        if self.is_superuser:
            return True
        return codename in self.effective_permissions

    def has_any_permission(self, codenames: list[str]) -> bool:
        """Check if user has any of the given permissions."""
        if self.is_superuser:
            return True
        return any(c in self.effective_permissions for c in codenames)

    def has_all_permissions(self, codenames: list[str]) -> bool:
        """Check if user has all of the given permissions."""
        if self.is_superuser:
            return True
        return all(c in self.effective_permissions for c in codenames)

    def __repr__(self) -> str:
        return f"<User(email='{self.email}', org_id={self.org_id})>"
