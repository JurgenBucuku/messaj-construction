import pytest

from app.core.rbac import ROLE_PERMISSIONS, Permission, Role, has_permission


def test_every_role_has_a_permission_set() -> None:
    assert set(ROLE_PERMISSIONS) == set(Role)


def test_admin_has_everything() -> None:
    assert ROLE_PERMISSIONS[Role.ADMIN] == frozenset(Permission)


@pytest.mark.parametrize(
    ("role", "permission", "allowed"),
    [
        (Role.SALES_AGENT, Permission.RESERVATIONS_CREATE, True),
        (Role.SALES_AGENT, Permission.RESERVATIONS_RELEASE, False),  # needs a manager
        (Role.SALES_AGENT, Permission.PAYMENTS_RECORD, False),
        (Role.FINANCE, Permission.PAYMENTS_RECORD, True),
        (Role.FINANCE, Permission.RESERVATIONS_CREATE, False),
        (Role.ARCHITECT, Permission.DESIGN_REVIEW, True),
        (Role.ARCHITECT, Permission.CUSTOMERS_READ, False),
        (Role.VIEWER, Permission.UNITS_READ, True),
        (Role.VIEWER, Permission.UNITS_WRITE, False),
        (Role.ARCHITECT, Permission.INVENTORY_IMPORT, True),
        (Role.ARCHITECT, Permission.UNITS_WRITE, False),
        (Role.SALES_AGENT, Permission.INVENTORY_IMPORT, False),
        (Role.SALES_MANAGER, Permission.AUDIT_READ, False),
    ],
)
def test_matrix(role: Role, permission: Permission, allowed: bool) -> None:
    assert has_permission(role, permission) is allowed


def test_only_admin_reads_audit_and_manages_users() -> None:
    for role in Role:
        expected = role is Role.ADMIN
        assert has_permission(role, Permission.AUDIT_READ) is expected
        assert has_permission(role, Permission.USERS_MANAGE) is expected
