import asyncio
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from app.api import delivery_proofs
from app.api.delivery_proofs import ProofReview, review_delivery_proof, submit_delivery_proof
from app.models import DeliveryProof


class FakeSession:
    def __init__(self, *, scalar_values=(), owner=None):
        self.scalar_values = list(scalar_values)
        self.owner = owner
        self.added = []
        self.committed = False

    async def scalar(self, _statement):
        return self.scalar_values.pop(0)

    async def scalars(self, _statement):
        return SimpleNamespace(all=lambda: [])

    async def get(self, _model, _key):
        return self.owner

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        for item in self.added:
            if isinstance(item, DeliveryProof):
                item.id = item.id or str(uuid4())
                item.submitted_at = item.submitted_at or datetime.now(timezone.utc)

    async def commit(self):
        self.committed = True

    async def refresh(self, _item):
        return None

    async def rollback(self):
        self.committed = False


def test_driver_can_submit_proof_only_for_assigned_company_shipment(monkeypatch):
    driver = SimpleNamespace(id="fleet-driver-1", organization_id="org-1", blacklisted=False)
    shipment = SimpleNamespace(id="shipment-1", user_id="owner-1", status="in_transit")
    owner = SimpleNamespace(id="owner-1", organization_id="org-1")
    db = FakeSession(scalar_values=[driver, shipment, None], owner=owner)
    user = SimpleNamespace(id="driver-user-1", email="driver@example.com", role="driver", organization_id="org-1", name="Driver One")

    async def save(_file, _prefix):
        return {"storage_key": "delivery_proof_test.pdf", "original_filename": "proof.pdf"}

    monkeypatch.setattr(delivery_proofs, "_save", save)
    file = UploadFile(file=BytesIO(b"%PDF-1.7"), filename="proof.pdf")
    result = asyncio.run(submit_delivery_proof("shipment-1", "Delivered", file, user, db))

    assert result["status"] == "pending"
    assert result["submitted_by"] == "Driver One"
    assert result["file_name"] == "proof.pdf"
    assert db.committed is True


def test_driver_cannot_submit_proof_for_another_company(monkeypatch):
    driver = SimpleNamespace(id="fleet-driver-1", organization_id="org-1", blacklisted=False)
    shipment = SimpleNamespace(id="shipment-1", user_id="owner-1", status="in_transit")
    owner = SimpleNamespace(id="owner-1", organization_id="org-2")
    db = FakeSession(scalar_values=[driver, shipment], owner=owner)
    user = SimpleNamespace(id="driver-user-1", email="driver@example.com", role="driver", organization_id="org-1", name="Driver One")

    async def unexpected_save(_file, _prefix):
        pytest.fail("A file must not be stored for an unauthorized shipment.")

    monkeypatch.setattr(delivery_proofs, "_save", unexpected_save)
    file = UploadFile(file=BytesIO(b"%PDF-1.7"), filename="proof.pdf")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(submit_delivery_proof("shipment-1", "", file, user, db))

    assert exc.value.status_code == 404
    assert db.committed is False


def test_staff_verification_marks_shipment_delivered_and_audits():
    submitted_at = datetime.now(timezone.utc)
    proof = SimpleNamespace(
        id="proof-1",
        shipment_id="shipment-1",
        submitted_by_user_id="driver-user-1",
        status="pending",
        submitted_at=submitted_at,
        note="Delivered",
        original_filename="proof.pdf",
        reviewed_at=None,
        review_note=None,
        reviewed_by_user_id=None,
    )
    shipment = SimpleNamespace(id="shipment-1", user_id="owner-1", status="in_transit", status_history=[])
    owner = SimpleNamespace(id="owner-1", organization_id="org-1")
    db = FakeSession(scalar_values=[proof, shipment], owner=owner)
    user = SimpleNamespace(id="staff-1", role="organization_staff", organization_id="org-1")

    result = asyncio.run(review_delivery_proof("proof-1", ProofReview(decision="verify"), user, db))

    assert result["status"] == "verified"
    assert shipment.status == "delivered"
    assert shipment.status_history[-1]["status"] == "delivered"
    assert db.committed is True


def test_staff_cannot_review_another_companys_proof():
    proof = SimpleNamespace(id="proof-1", shipment_id="shipment-1", status="pending")
    shipment = SimpleNamespace(id="shipment-1", user_id="owner-1", status="in_transit", status_history=[])
    owner = SimpleNamespace(id="owner-1", organization_id="org-2")
    db = FakeSession(scalar_values=[proof, shipment], owner=owner)
    user = SimpleNamespace(id="staff-1", role="organization_staff", organization_id="org-1")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(review_delivery_proof("proof-1", ProofReview(decision="verify"), user, db))

    assert exc.value.status_code == 404
    assert db.committed is False


def test_staff_rejection_keeps_shipment_in_transit_for_resubmission():
    proof = SimpleNamespace(
        id="proof-1",
        shipment_id="shipment-1",
        submitted_by_user_id="driver-user-1",
        status="pending",
        submitted_at=datetime.now(timezone.utc),
        note="Delivered",
        original_filename="proof.pdf",
        reviewed_at=None,
        review_note=None,
        reviewed_by_user_id=None,
    )
    shipment = SimpleNamespace(id="shipment-1", user_id="owner-1", status="in_transit", status_history=[])
    owner = SimpleNamespace(id="owner-1", organization_id="org-1")
    db = FakeSession(scalar_values=[proof, shipment], owner=owner)
    user = SimpleNamespace(id="staff-1", role="organization_staff", organization_id="org-1", email="staff@example.com")

    result = asyncio.run(review_delivery_proof(
        "proof-1",
        ProofReview(decision="reject", note="Image is unreadable."),
        user,
        db,
    ))

    assert result["status"] == "rejected"
    assert result["review_note"] == "Image is unreadable."
    assert shipment.status == "in_transit"
    assert db.committed is True


def test_rejection_requires_a_review_reason():
    with pytest.raises(ValueError):
        ProofReview(decision="reject")
