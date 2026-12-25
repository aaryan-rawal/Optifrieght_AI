import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from starlette.requests import Request

from app.api.workflows import (
    ClientReview,
    CompanyBrandingRequestInput,
    CompanyDetailChangeRequestInput,
    CompanyRequestDecision,
    CompanyReview,
    client_shipment_detail,
    client_shipments,
    decide_company_request_field,
    platform_company_detail,
    platform_client_shipment_detail,
    platform_client_shipments,
    platform_dashboard,
    review_client,
    review_company,
)
from app.authentication.dependencies import current_user
from app.config import settings


class FakeSession:
    def __init__(self, *, scalar_values=(), result_rows=(), execute_results=None, scalar_rows=(), client=None, owner=None):
        self.scalar_values = list(scalar_values)
        self.execute_results = list(execute_results) if execute_results is not None else [result_rows]
        self.scalar_rows = list(scalar_rows)
        self.client = client
        self.owner = owner
        self.added = []
        self.committed = False

    async def scalar(self, _statement):
        return self.scalar_values.pop(0) if self.scalar_values else None

    async def execute(self, _statement):
        values = self.execute_results.pop(0) if self.execute_results else []
        return SimpleNamespace(all=lambda: values)

    async def scalars(self, _statement):
        values = self.scalar_rows.pop(0) if self.scalar_rows else []
        return SimpleNamespace(all=lambda: values)

    async def get(self, _model, _key):
        return self.owner

    def add(self, item):
        self.added.append(item)

    async def commit(self):
        self.committed = True


def _owner():
    return SimpleNamespace(id="owner-id", role="platform_owner", email="owner@example.test")


def test_platform_dashboard_uses_database_counts_and_four_plan_matrix(monkeypatch):
    owner = _owner()
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    now = datetime.now(timezone.utc)
    company = SimpleNamespace(
        id="company-id",
        name="North Freight",
        created_at=now,
    )
    client = SimpleNamespace(
        id="client-id",
        name="Client One",
        created_at=now,
    )
    db = FakeSession(
        scalar_values=[5, 7],
        execute_results=[
            [
                ("basic", "org-1", "organization_owner"),
                ("ultra", None, "client"),
                ("legacy", None, "client"),
                ("professional", "org-2", "organization_owner"),
                ("enterprise", None, "client"),
                ("plus", None, "cargo_owner"),
            ],
            [(
                SimpleNamespace(
                    id="branding-request-id",
                    organization_id="company-id",
                    kind="branding",
                    details={"description": "Refresh the company logo and theme."},
                    created_at=now,
                ),
                "North Freight",
            )],
        ],
        scalar_rows=[[company], [client], []],
    )

    result = asyncio.run(platform_dashboard(owner, db))

    assert result["counts"] == {"companies": 5, "clients": 7, "active_subscriptions": 6}
    assert result["subscriptions"]["matrix"] == {
        "basic": {"company": 1, "client": 0},
        "plus": {"company": 2, "client": 0},
        "pro": {"company": 0, "client": 1},
        "ultra": {"company": 0, "client": 1},
    }
    assert set(result["notifications"]) == {
        "company_registration",
        "client_registration",
        "company_branding",
        "company_detail_change",
    }
    assert result["notifications"]["company_registration"]["items"][0]["href"] == "/owner/companies/company-id"
    assert result["notifications"]["client_registration"]["items"][0]["href"] == "/owner/clients/client-id"
    assert result["notifications"]["company_branding"]["count"] == 1
    assert result["notifications"]["company_branding"]["items"][0]["href"] == (
        "/owner/companies/company-id?request=branding-request-id&section=branding"
    )
    assert result["notifications"]["company_detail_change"]["count"] == 0


def test_client_shipment_routes_require_client_role():
    non_client = SimpleNamespace(id="owner-id", role="organization_owner")
    with pytest.raises(HTTPException) as error:
        asyncio.run(client_shipments(user=non_client, db=FakeSession()))
    assert error.value.status_code == 403


def test_client_cannot_read_shipment_without_owned_cargo():
    shipment = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000001",
        candidate={"member_ids": ["00000000-0000-0000-0000-000000000002"]},
    )
    client = SimpleNamespace(id="00000000-0000-0000-0000-000000000003", role="client")
    db = FakeSession(scalar_rows=[[]], owner=shipment)

    with pytest.raises(HTTPException) as error:
        asyncio.run(client_shipment_detail(shipment.id, user=client, db=db))
    assert error.value.status_code == 404


def test_non_owner_cannot_read_owner_dashboard():
    admin = SimpleNamespace(id="admin-id", role="platform_admin", email="owner@example.test")
    with pytest.raises(HTTPException) as error:
        asyncio.run(platform_dashboard(admin, FakeSession()))
    assert error.value.status_code == 403


def test_client_decision_persists_and_cannot_be_repeated(monkeypatch):
    owner = _owner()
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    client = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000001",
        role="client",
        approval_status="pending",
        name="New Client",
    )
    db = FakeSession(scalar_values=[client])

    result = asyncio.run(review_client(
        client.id,
        ClientReview(decision="deny"),
        owner,
        db,
    ))

    assert result == {"id": client.id, "approval_status": "denied"}
    assert client.approval_status == "denied"
    assert db.committed
    assert any(getattr(row, "kind", None) == "client_status" for row in db.added)

    db = FakeSession(scalar_values=[client])
    with pytest.raises(HTTPException) as error:
        asyncio.run(review_client(client.id, ClientReview(decision="approve"), owner, db))
    assert error.value.status_code == 409
    assert not db.committed


def test_company_registration_decision_is_terminal(monkeypatch):
    owner = _owner()
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    organization = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000002",
        status="pending_owner_approval",
        approval_status="pending",
        banned=False,
        name="New Company",
        owner_user_id="company-owner",
        profile={},
        blacklist_previous_status=None,
        created_at=datetime.now(timezone.utc),
    )
    company_owner = SimpleNamespace(id="company-owner")
    db = FakeSession(scalar_values=[organization], owner=company_owner)

    result = asyncio.run(review_company(
        organization.id,
        CompanyReview(decision="approve"),
        owner,
        db,
    ))

    assert result["status"] == "pending_profile_review"
    assert organization.approval_status == "approved"
    assert db.committed

    db = FakeSession(scalar_values=[organization], owner=company_owner)
    with pytest.raises(HTTPException) as error:
        asyncio.run(review_company(
            organization.id,
            CompanyReview(decision="reject"),
            owner,
            db,
        ))
    assert error.value.status_code == 409
    assert not db.committed


def test_company_request_fields_are_restricted_and_jpeg_validated():
    with pytest.raises(ValidationError):
        CompanyBrandingRequestInput(description="Please change our layout and colors.")
    with pytest.raises(ValidationError):
        CompanyDetailChangeRequestInput(description="Change our registered company data.")
    with pytest.raises(ValidationError):
        CompanyBrandingRequestInput(
            website_logo_data_url="data:image/jpeg;base64,PHN2ZyBvbmxvYWQ9",
        )

    import base64

    valid_jpeg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xffjpg-data").decode()
    request = CompanyBrandingRequestInput(website_logo_data_url=valid_jpeg)
    assert request.website_logo_data_url == valid_jpeg


def test_company_request_accept_updates_only_field_and_is_terminal(monkeypatch):
    owner = _owner()
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    request = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000003",
        organization_id="00000000-0000-0000-0000-000000000004",
        kind="branding",
        status="pending",
        details={
            "description": "Requested website name.",
            "fields": {
                "website_name": {
                    "old_value": None,
                    "proposed_value": "North Freight Portal",
                    "status": "pending",
                },
            },
        },
        reviewed_by_user_id=None,
        reviewed_at=None,
    )
    organization = SimpleNamespace(
        id=request.organization_id,
        owner_user_id="company-owner",
        name="North Freight",
        profile={"contact_email": "contact@north.example"},
        banned=False,
    )
    db = FakeSession(scalar_values=[request, organization])

    result = asyncio.run(decide_company_request_field(
        request.id,
        CompanyRequestDecision(field="website_name", decision="accept"),
        owner,
        db,
    ))

    assert result == {
        "id": request.id,
        "field": "website_name",
        "status": "approved",
        "request_status": "approved",
    }
    assert organization.profile == {
        "contact_email": "contact@north.example",
        "website_name": "North Freight Portal",
    }
    assert request.details["fields"]["website_name"]["decision_by_user_id"] == owner.id
    assert request.reviewed_by_user_id == owner.id
    assert db.committed
    assert any(getattr(row, "kind", None) == "company_request_decision" for row in db.added)

    request.details["fields"]["website_name"]["status"] = "approved"
    db = FakeSession(scalar_values=[request, organization])
    with pytest.raises(HTTPException) as error:
        asyncio.run(decide_company_request_field(
            request.id,
            CompanyRequestDecision(field="website_name", decision="deny"),
            owner,
            db,
        ))
    assert error.value.status_code == 409
    assert not db.committed


def test_denied_company_request_does_not_change_profile_and_stale_request_is_rejected(monkeypatch):
    owner = _owner()
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    request = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000005",
        organization_id="00000000-0000-0000-0000-000000000006",
        kind="detail_change",
        status="pending",
        details={"fields": {
            "registered_email": {
                "old_value": "old@north.example",
                "proposed_value": "new@north.example",
                "status": "pending",
            },
        }},
        reviewed_by_user_id=None,
        reviewed_at=None,
    )
    organization = SimpleNamespace(
        id=request.organization_id,
        owner_user_id="company-owner",
        name="North Freight",
        profile={"contact_email": "old@north.example"},
        banned=False,
    )
    db = FakeSession(scalar_values=[request, organization])

    asyncio.run(decide_company_request_field(
        request.id,
        CompanyRequestDecision(field="registered_email", decision="deny"),
        owner,
        db,
    ))
    assert organization.profile["contact_email"] == "old@north.example"
    assert request.status == "rejected"

    request.details["fields"]["registered_email"]["status"] = "pending"
    request.status = "pending"
    organization.profile["contact_email"] = "newer@north.example"
    db = FakeSession(scalar_values=[request, organization])
    with pytest.raises(HTTPException) as error:
        asyncio.run(decide_company_request_field(
            request.id,
            CompanyRequestDecision(field="registered_email", decision="accept"),
            owner,
            db,
        ))
    assert error.value.status_code == 409
    assert not db.committed


def test_owner_company_profile_endpoint_rejects_non_owner_before_database_access():
    with pytest.raises(HTTPException) as error:
        asyncio.run(platform_company_detail(
            "00000000-0000-0000-0000-000000000004",
            SimpleNamespace(role="platform_admin", email="owner@example.test"),
            FakeSession(),
        ))
    assert error.value.status_code == 403


def test_client_shipment_list_only_uses_that_clients_persisted_cargo(monkeypatch):
    owner = _owner()
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    client = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000007",
        role="client",
    )
    cargo = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000008",
        owner_id=client.id,
        title="Client A cargo",
        category="Retail",
        pickup={"name": "Port A"},
        drop={"name": "Depot A"},
        created_at=datetime.now(timezone.utc),
    )
    shipment = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000009",
        candidate_id="bundle-id",
        candidate={"member_ids": [cargo.id, "other-client-cargo"], "title": "Mixed customer cargo"},
        status="in_transit",
        route_name="Port A to Depot A",
        created_at=datetime.now(timezone.utc),
    )
    db = FakeSession(scalar_values=[client], scalar_rows=[[cargo], [shipment]])

    result = asyncio.run(platform_client_shipments(
        client.id,
        "current",
        "",
        owner,
        db,
    ))

    assert len(result) == 1
    assert result[0]["cargo_title"] == "Client A cargo"
    assert result[0]["cargo_title"] != shipment.candidate["title"]


def test_client_shipment_detail_hides_a_shipment_without_owned_cargo(monkeypatch):
    owner = _owner()
    monkeypatch.setattr(settings, "PLATFORM_OWNER_EMAIL", owner.email)
    client = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000010",
        role="client",
    )
    shipment = SimpleNamespace(
        id="00000000-0000-0000-0000-000000000011",
        candidate_id="bundle-id",
        candidate={"member_ids": ["another-client-cargo"]},
    )

    class ShipmentSession(FakeSession):
        async def get(self, _model, _key):
            return shipment

    db = ShipmentSession(scalar_values=[client], scalar_rows=[[]])
    with pytest.raises(HTTPException) as error:
        asyncio.run(platform_client_shipment_detail(
            client.id,
            shipment.id,
            owner,
            db,
        ))
    assert error.value.status_code == 404


def _request(path):
    return Request({
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "server": ("test", 80),
        "client": ("test", 123),
    })


class AuthSession:
    def __init__(self, user, organization, subscription_id):
        self.user = user
        self.organization = organization
        self.subscription_id = subscription_id

    async def scalar(self, _statement):
        if self.user is not None:
            user, self.user = self.user, None
            return user
        return self.subscription_id

    async def get(self, _model, _key):
        return self.organization


def test_company_operations_require_approved_complete_profile_and_active_subscription(monkeypatch):
    owner = SimpleNamespace(
        id="company-owner",
        role="organization_owner",
        email="company@example.test",
        organization_id="company-id",
        banned=False,
        blacklisted=False,
    )
    organization = SimpleNamespace(
        id="company-id",
        name="Company",
        status="active",
        approval_status="approved",
        banned=False,
        profile={
            "profile_submitted": True,
            "legal_name": "Company",
            "registered_address": "100 Example Road",
            "contact_email": "company@example.test",
            "contact_phone": "+919876543210",
            "logo_data_url": "data:image/jpeg;base64,/9j/valid",
            "headquarters_address": "100 Example Road",
            "branch_office_same_as_headquarters": True,
        },
    )
    monkeypatch.setattr("app.authentication.dependencies.decode_access_token", lambda _token: owner.id)

    with pytest.raises(HTTPException) as error:
        asyncio.run(current_user(
            _request("/api/shipments"),
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"),
            AuthSession(owner, organization, None),
        ))
    assert error.value.status_code == 403
    assert "active subscription" in error.value.detail

    result = asyncio.run(current_user(
        _request("/api/shipments"),
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"),
        AuthSession(owner, organization, "subscription-id"),
    ))
    assert result is owner
