import asyncio
import pytest
from fastapi import HTTPException
from types import SimpleNamespace
from app.authentication.dependencies import company_or_driver, organization_owner


def test_client_cannot_enter_company_or_driver_api():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(company_or_driver(SimpleNamespace(role="client")))
    assert exc.value.status_code == 403


def test_driver_can_enter_driver_api_group():
    user = SimpleNamespace(role="driver")
    assert asyncio.run(company_or_driver(user)) is user


@pytest.mark.parametrize("role", ["organization_owner", "organization_admin", "organization_manager", "organization_staff", "cargo_owner"])
def test_company_roles_can_enter_company_portal_api_group(role):
    user = SimpleNamespace(role=role)
    assert asyncio.run(organization_owner(user)) is user


def test_client_cannot_enter_company_portal_api_group():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(organization_owner(SimpleNamespace(role="client")))
    assert exc.value.status_code == 403
