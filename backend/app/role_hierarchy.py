"""Product hierarchy for the five OptiFreight portals.

Tier numbers describe portal placement only; they never grant permissions.
Authorization must continue to use explicit role and ownership checks.
"""

ROLE_TIER: dict[str, int] = {
    "platform_owner": 1,
    "platform_admin": 1,
    "admin": 1,
    "organization_owner": 2,
    "client": 2,
    "organization_admin": 3,
    "organization_admin": 3,
    "organization_manager": 3,
    "organization_staff": 3,
    "cargo_owner": 3,
    "driver": 4,
}


def portal_tier(role: str) -> int | None:
    return ROLE_TIER.get(role)
