from app.role_hierarchy import portal_tier


def test_client_and_company_owner_are_peers():
    assert portal_tier("client") == portal_tier("organization_owner") == 2


def test_five_portals_are_arranged_in_four_tiers():
    assert portal_tier("platform_owner") == 1
    assert portal_tier("organization_admin") == 3
    assert portal_tier("driver") == 4


def test_unknown_role_has_no_portal_tier():
    assert portal_tier("unknown") is None
