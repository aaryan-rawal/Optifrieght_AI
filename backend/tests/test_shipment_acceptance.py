import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.shipments import accept, advance, assign
from app.schemas import AcceptIn, AssignmentIn


class FakeSession:
    def __init__(self, scalar_values=(), active_shipments=()):
        self.scalar_values = list(scalar_values)
        self.active_shipments = list(active_shipments)
        self.added = []
        self.committed = False

    async def scalar(self, _statement):
        return self.scalar_values.pop(0)

    async def scalars(self, _statement):
        return SimpleNamespace(all=lambda: self.active_shipments)

    def add(self, item):
        self.added.append(item)

    async def commit(self):
        self.committed = True
        for item in self.added:
            if not getattr(item, "id", None):
                item.id = str(uuid4())
            if not getattr(item, "created_at", None):
                item.created_at = datetime.now(timezone.utc)

    async def refresh(self, _item):
        return None


def _route():
    return {
        "id": "test-route",
        "name": "Test route",
        "version": 1,
        "distance_km": 280,
        "origin": {"name": "A", "lat": 1, "lng": 1},
        "destination": {"name": "B", "lat": 2, "lng": 2},
        "polyline": [{"lat": 1, "lng": 1}, {"lat": 2, "lng": 2}],
    }


def _manual_listing(cargo_id):
    return SimpleNamespace(
        id=cargo_id,
        assignment_status="open",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )


def test_accepting_manual_bundle_reserves_every_member_atomically():
    candidate = {
        "id": "bundle:cargo-a+cargo-b",
        "member_ids": ["cargo-a", "cargo-b"],
        "source_type": "manual",
        "eligible": "pass",
        "pickup_window_start": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
    }
    run = SimpleNamespace(
        id="run-1",
        user_id="user-1",
        route_id="test-route",
        route_version=1,
        response={"candidates": [candidate], "route": _route()},
    )
    user_row = SimpleNamespace(id="user-1")
    cargo_a, cargo_b = _manual_listing("cargo-a"), _manual_listing("cargo-b")
    db = FakeSession([run, user_row, cargo_a, cargo_b])
    user = SimpleNamespace(id="user-1", role="organization_owner")
    payload = AcceptIn(run_id="run-1", candidate_id=candidate["id"], route_id="test-route", route_version=1)

    result = asyncio.run(accept(payload, user, db))

    assert result["candidate"]["member_ids"] == ["cargo-a", "cargo-b"]
    assert cargo_a.assignment_status == "assigned"
    assert cargo_b.assignment_status == "assigned"
    assert db.committed is True


def test_accept_rejects_demo_cargo_before_creating_shipment():
    candidate = {"id": "demo-cargo", "source_type": "synthetic", "eligible": "pass"}
    run = SimpleNamespace(
        id="run-1",
        user_id="user-1",
        route_id="test-route",
        route_version=1,
        response={"candidates": [candidate], "route": _route()},
    )
    db = FakeSession([run])
    user = SimpleNamespace(id="user-1", role="organization_owner")
    payload = AcceptIn(run_id="run-1", candidate_id="demo-cargo", route_id="test-route", route_version=1)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(accept(payload, user, db))

    assert exc.value.status_code == 409
    assert db.committed is False


def test_in_transit_shipment_requires_delivery_proof_before_completion():
    shipment = SimpleNamespace(
        id="shipment-1",
        user_id="user-1",
        status="in_transit",
        status_history=[{"status": "in_transit", "at": datetime.now(timezone.utc).isoformat()}],
    )
    db = FakeSession([shipment])
    user = SimpleNamespace(id="user-1", role="organization_owner")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(advance("shipment-1", user, db))

    assert exc.value.status_code == 409
    assert "delivery proof" in exc.value.detail.lower()
    assert db.committed is False


def test_assignment_records_the_authenticated_actor_and_time():
    shipment = SimpleNamespace(
        id="shipment-1",
        user_id="company-owner",
        status="accepted",
        created_at=datetime.now(timezone.utc),
        status_history=[{"status": "accepted", "at": datetime.now(timezone.utc).isoformat()}],
        route_id="route-1",
        route_name="Test route",
        route_version=1,
        origin={"name": "A"},
        destination={"name": "B"},
        route_polyline=[],
        candidate={},
        assigned_driver_id=None,
        fleet_container_id=None,
        assigned_by_user_id=None,
        assigned_at=None,
    )
    driver = SimpleNamespace(id="driver-1", blacklisted=False, banned=False)
    container = SimpleNamespace(id="container-1", driver_id=driver.id)
    db = FakeSession([shipment, driver, container])
    user = SimpleNamespace(id="company-admin", organization_id="org-1", role="organization_admin")

    asyncio.run(assign(
        shipment.id,
        AssignmentIn(driver_id=driver.id, container_id=container.id),
        user,
        db,
    ))

    assert shipment.assigned_by_user_id == user.id
    assert shipment.assigned_at is not None
    assert shipment.assigned_driver_id == driver.id
    assert shipment.fleet_container_id == container.id
    assert db.committed is True
