"""
Подсистема аутентификации, ролевых моделей и сидинга PyFerro 2.0 (`pyferro2/auth/`).
"""

from pyferro2.auth.models import RevokedToken, Role, RolePermission, User, user_role_table
from pyferro2.auth.passwords import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    hash_password_async,
    verify_password,
    verify_password_async,
)
from pyferro2.auth.seeder import (
    SYSTEM_ROLE_DESCRIPTIONS,
    ensure_admin_user,
    load_guest_session_data,
    seed_system_roles,
)

__all__ = [
    "User",
    "RevokedToken",
    "Role",
    "RolePermission",
    "user_role_table",
    "DUMMY_PASSWORD_HASH",
    "hash_password",
    "verify_password",
    "hash_password_async",
    "verify_password_async",
    "SYSTEM_ROLE_DESCRIPTIONS",
    "seed_system_roles",
    "ensure_admin_user",
    "load_guest_session_data",
]
