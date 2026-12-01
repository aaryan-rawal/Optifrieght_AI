"""Opt-in PostgreSQL-backed delivery proof API tests.

Run with OPTIFREIGHT_RUN_DB_TESTS=1 after applying migrations. All database
changes are wrapped in a transaction and rolled back after each test.
"""
import os
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.delivery_proofs import current_user
from app.api.shipments import accept
from app.config import settings
from app.db import get_db, get_engine
from app.main import app
from app.models import DeliveryProof, FleetDriver, ManualCargo, MatchRun, Organization, Shipment, User
from app.schemas import AcceptIn


pytestmark = pytest.mark.skipif(
    os.getenv("OPTIFREIGHT_RUN_DB_TESTS") != "1",
    reason="Set OPTIFREIGHT_RUN_DB_TESTS=1 to run PostgreSQL integration tests.",
)


@pytest_asyncio.fixture
async def postgres_app_context(tmp_path, monkeypatch):
    engine = get_engine()
    async with engine.connect() as connection:
        outer_transaction = await connection.begin()
        db = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        original_overrides = dict(app.dependency_overrides)
        monkeypatch.setattr(settings, "DOCUMENT_STORAGE_DIR", str(tmp_path))

        async def override_db():
            yield db

        app.dependency_overrides[get_db] = override_db
        try:
            owner = User(
                email=f"proof-owner-{uuid4()}@example.test",
                name="Proof Owner",
                password_hash="integration-test-only",
                role="organization_owner",
            )
            driver_user = User(
                email=f"proof-driver-{uuid4()}@example.test",
                name="Proof Driver",
                password_hash="integration-test-only",
                role="driver",
            )
            staff = User(
                email=f"proof-staff-{uuid4()}@example.test",
                name="Proof Staff",
                password_hash="integration-test-only",
                role="organization_staff",
            )
            other_owner = User(
                email=f"proof-other-owner-{uuid4()}@example.test",
                name="Other Owner",
                password_hash="integration-test-only",
                role="organization_owner",
            )
            other_staff = User(
                email=f"proof-other-staff-{uuid4()}@example.test",
                name="Other Staff",
                password_hash="integration-test-only",
                role="organization_staff",
            )
            db.add_all([owner, driver_user, staff, other_owner, other_staff])
            await db.flush()
            org = Organization(name="Proof Test Org", owner_user_id=owner.id, status="active")
            other_org = Organization(name="Other Proof Test Org", owner_user_id=other_owner.id, status="active")
            db.add_all([org, other_org])
            await db.flush()
            owner.organization_id = org.id
            driver_user.organization_id = org.id
            staff.organization_id = org.id
            other_owner.organization_id = other_org.id
            other_staff.organization_id = other_org.id
            driver = FleetDriver(
                organization_id=str(org.id),
                name=driver_user.name,
                email=driver_user.email,
            )
            db.add(driver)
            await db.flush()
            shipment = Shipment(
                user_id=owner.id,
                run_id="integration-proof-run",
                candidate_id="integration-proof-cargo",
                route_id="integration-proof-route",
                route_version=1,
                route_name="Integration proof route",
                origin={"name": "Origin", "lat": 1, "lng": 1},
                destination={"name": "Destination", "lat": 2, "lng": 2},
                route_polyline=[{"lat": 1, "lng": 1}, {"lat": 2, "lng": 2}],
                candidate={"id": "integration-proof-cargo"},
                status="in_transit",
                status_history=[{"status": "in_transit", "at": "2026-01-01T00:00:00+00:00"}],
                assigned_driver_id=driver.id,
            )
            db.add(shipment)
            await db.flush()

            async def set_user(user):
                async def override_user():
                    return user
                app.dependency_overrides[current_user] = override_user

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                yield {
                    "client": client,
                    "set_user": set_user,
                    "owner": owner,
                    "driver_user": driver_user,
                    "staff": staff,
                    "other_staff": other_staff,
                    "shipment": shipment,
                    "db": db,
                }
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(original_overrides)
            await db.close()
            await outer_transaction.rollback()
            await engine.dispose()


@pytest.mark.asyncio
async def test_postgres_upload_review_download_and_tenant_isolation(postgres_app_context):
    context = postgres_app_context
    client = context["client"]
    await context["set_user"](context["driver_user"])
    invalid_upload = await client.post(
        "/api/delivery-proofs",
        data={"shipment_id": context["shipment"].id},
        files={"file": ("delivery.pdf", b"not a PDF", "application/pdf")},
    )
    assert invalid_upload.status_code == 415
    upload = await client.post(
        "/api/delivery-proofs",
        data={"shipment_id": context["shipment"].id, "note": "Delivered safely"},
        files={"file": ("delivery.pdf", b"%PDF-1.7\nproof", "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    proof = upload.json()
    assert proof["status"] == "pending"

    await context["set_user"](context["other_staff"])
    hidden_list = await client.get("/api/delivery-proofs")
    hidden_file = await client.get(f"/api/delivery-proofs/{proof['id']}/file")
    cross_tenant_review = await client.post(
        f"/api/delivery-proofs/{proof['id']}/review",
        json={"decision": "verify"},
    )
    assert hidden_list.status_code == 200 and hidden_list.json() == []
    assert hidden_file.status_code == 404
    assert cross_tenant_review.status_code == 404

    await context["set_user"](context["staff"])
    proof_list = await client.get("/api/delivery-proofs")
    download = await client.get(f"/api/delivery-proofs/{proof['id']}/file")
    assert proof_list.status_code == 200 and proof["id"] in {item["id"] for item in proof_list.json()}
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF-")
    assert download.headers["cache-control"] == "private, no-store"

    reviewed = await client.post(
        f"/api/delivery-proofs/{proof['id']}/review",
        json={"decision": "verify"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "verified"
    await context["db"].refresh(context["shipment"])
    assert context["shipment"].status == "delivered"

    audit = await context["db"].scalar(
        select(DeliveryProof).where(DeliveryProof.id == proof["id"])
    )
    assert audit is not None
    stored_file = (Path(settings.DOCUMENT_STORAGE_DIR) / audit.file_storage_key).resolve()
    assert stored_file.is_file()


@pytest.mark.asyncio
async def test_postgres_rejected_delivery_proof_can_be_resubmitted(postgres_app_context):
    context = postgres_app_context
    client = context["client"]
    await context["set_user"](context["driver_user"])
    first = await client.post(
        "/api/delivery-proofs",
        data={"shipment_id": context["shipment"].id},
        files={"file": ("first.pdf", b"%PDF-1.7\nfirst", "application/pdf")},
    )
    assert first.status_code == 201, first.text

    await context["set_user"](context["staff"])
    rejected = await client.post(
        f"/api/delivery-proofs/{first.json()['id']}/review",
        json={"decision": "reject", "note": "The evidence is unreadable."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"

    await context["set_user"](context["driver_user"])
    second = await client.post(
        "/api/delivery-proofs",
        data={"shipment_id": context["shipment"].id},
        files={"file": ("second.pdf", b"%PDF-1.7\nsecond", "application/pdf")},
    )
    assert second.status_code == 201, second.text
    assert second.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_postgres_concurrent_accept_reserves_cargo_once():
    engine = get_engine()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id = str(uuid4())
    first_user_id = str(uuid4())
    second_user_id = str(uuid4())
    cargo_id = str(uuid4())
    run_ids = [str(uuid4()), str(uuid4())]
    now = datetime.now(timezone.utc)
    route = {
        "id": "concurrency-test-route",
        "version": 1,
        "name": "Concurrency test route",
        "distance_km": 280,
        "origin": {"name": "Origin", "lat": 1, "lng": 1},
        "destination": {"name": "Destination", "lat": 2, "lng": 2},
        "polyline": [{"lat": 1, "lng": 1}, {"lat": 2, "lng": 2}],
    }
    candidate = {
        "id": cargo_id,
        "title": "Concurrency test cargo",
        "category": "steel_coils_sections",
        "eligible": "pass",
        "source_type": "manual",
        "pickup_window_start": now.isoformat(),
    }
    async with session_factory() as db:
        db.add_all([
            User(id=owner_id, email=f"proof-cargo-owner-{uuid4()}@example.test", name="Cargo Owner",
                 password_hash="integration-test-only", role="client"),
            User(id=first_user_id, email=f"proof-match-one-{uuid4()}@example.test", name="Matcher One",
                 password_hash="integration-test-only", role="organization_owner"),
            User(id=second_user_id, email=f"proof-match-two-{uuid4()}@example.test", name="Matcher Two",
                 password_hash="integration-test-only", role="organization_owner"),
        ])
        await db.flush()
        db.add(
            ManualCargo(
                id=cargo_id,
                owner_id=owner_id,
                title="Concurrency test cargo",
                category="steel_coils_sections",
                weight_kg=100,
                pickup={"name": "Pickup", "lat": 1, "lng": 1},
                drop={"name": "Drop", "lat": 2, "lng": 2},
                expires_at=now + timedelta(days=365),
                assignment_status="open",
            )
        )
        for user_id, run_id in zip([first_user_id, second_user_id], run_ids):
            db.add(MatchRun(
                id=run_id,
                user_id=user_id,
                route_id=route["id"],
                route_version=1,
                off_route_enabled=False,
                response={"route": route, "candidates": [candidate]},
            ))
        await db.commit()

    async def accept_for(user_id: str, run_id: str):
        async with session_factory() as db:
            user = SimpleNamespace(id=user_id, role="organization_owner")
            payload = AcceptIn(
                run_id=run_id,
                candidate_id=cargo_id,
                route_id=route["id"],
                route_version=1,
            )
            await accept(payload, user, db)
            return "accepted"

    try:
        results = await asyncio.gather(
            accept_for(first_user_id, run_ids[0]),
            accept_for(second_user_id, run_ids[1]),
            return_exceptions=True,
        )
        accepted = [item for item in results if item == "accepted"]
        rejected = [item for item in results if isinstance(item, Exception)]
        assert len(accepted) == 1
        assert len(rejected) == 1
        assert isinstance(rejected[0], HTTPException) and rejected[0].status_code == 409
        async with session_factory() as db:
            listing = await db.scalar(select(ManualCargo).where(ManualCargo.id == cargo_id))
            shipment_count = await db.scalar(select(func.count(Shipment.id)).where(
                Shipment.candidate_id == cargo_id,
            ))
            assert listing.assignment_status == "assigned"
            assert shipment_count == 1
    finally:
        async with session_factory() as db:
            await db.execute(delete(Shipment).where(Shipment.run_id.in_(run_ids)))
            await db.execute(delete(MatchRun).where(MatchRun.id.in_(run_ids)))
            await db.execute(delete(ManualCargo).where(ManualCargo.id == cargo_id))
            await db.execute(delete(User).where(User.id.in_([owner_id, first_user_id, second_user_id])))
            await db.commit()
        await engine.dispose()
