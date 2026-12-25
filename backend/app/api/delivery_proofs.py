"""Private driver delivery evidence and organization-scoped review."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.documents import _discard_saved_file, _save, _storage
from app.authentication.dependencies import current_user
from app.config import settings
from app.db import get_db
from app.models import (
    DeliveryProof,
    FleetDriver,
    InPortalNotification,
    PlatformAuditLog,
    Shipment,
    User,
)

router = APIRouter(prefix="/delivery-proofs", tags=["delivery proofs"])
COMPANY_ROLES = {
    "organization_owner",
    "organization_admin",
    "organization_manager",
    "organization_staff",
    "cargo_owner",
}


class ProofReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["verify", "reject"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_reason(self):
        if self.decision == "reject" and not (self.note or "").strip():
            raise ValueError("A review reason is required when rejecting delivery proof.")
        return self


def proof_json(proof: DeliveryProof, submitted_by: str | None = None) -> dict:
    return {
        "id": proof.id,
        "shipment_id": proof.shipment_id,
        "note": proof.note,
        "file_name": proof.original_filename,
        "submitted_by": submitted_by,
        "submitted_at": proof.submitted_at.isoformat(),
        "status": proof.status,
        "review_note": proof.review_note,
        "reviewed_at": proof.reviewed_at.isoformat() if proof.reviewed_at else None,
    }


def _company_org_id(user: User) -> str:
    if user.role not in COMPANY_ROLES:
        raise HTTPException(403, "Company delivery verification access required.")
    return user.organization_id or user.id


def _is_platform_reviewer(user: User) -> bool:
    email = getattr(user, "email", "")
    return user.role in {"platform_admin", "platform_owner"} or email.lower() in settings.platform_owner_email_list


async def _driver_profile(user: User, db: AsyncSession) -> FleetDriver:
    if user.role != "driver" or not user.organization_id:
        raise HTTPException(403, "An active company driver account is required.")
    driver = await db.scalar(select(FleetDriver).where(
        FleetDriver.email == user.email.lower(),
        FleetDriver.organization_id == user.organization_id,
    ))
    if not driver:
        raise HTTPException(404, "No company fleet driver profile is linked to this account.")
    if driver.blacklisted:
        raise HTTPException(403, "This driver profile is blocked from submitting delivery proof.")
    return driver


async def _company_shipment(shipment_id: str, user: User, db: AsyncSession, *, lock: bool = False) -> Shipment:
    if _is_platform_reviewer(user):
        stmt = select(Shipment).where(Shipment.id == shipment_id)
        if lock:
            stmt = stmt.with_for_update()
        shipment = await db.scalar(stmt)
        if not shipment:
            raise HTTPException(404, "Shipment not found.")
        return shipment
    organization_id = _company_org_id(user)
    stmt = select(Shipment).join(User, Shipment.user_id == User.id).where(
        Shipment.id == shipment_id,
        User.organization_id == organization_id,
    )
    if not user.organization_id:
        stmt = select(Shipment).where(Shipment.id == shipment_id, Shipment.user_id == user.id)
    if lock:
        stmt = stmt.with_for_update()
    shipment = await db.scalar(stmt)
    if not shipment:
        raise HTTPException(404, "Shipment not found in your organization.")
    return shipment


@router.get("")
async def list_delivery_proofs(
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role == "driver":
        rows = (await db.execute(
            select(DeliveryProof, User.name)
            .join(User, DeliveryProof.submitted_by_user_id == User.id)
            .where(DeliveryProof.submitted_by_user_id == user.id)
            .order_by(DeliveryProof.submitted_at.desc())
            .limit(200)
        )).all()
    elif _is_platform_reviewer(user):
        rows = (await db.execute(
            select(DeliveryProof, User.name)
            .join(User, DeliveryProof.submitted_by_user_id == User.id)
            .order_by(DeliveryProof.submitted_at.desc())
            .limit(200)
        )).all()
    else:
        organization_id = _company_org_id(user)
        stmt = (
            select(DeliveryProof, User.name)
            .join(Shipment, DeliveryProof.shipment_id == Shipment.id)
            .join(User, DeliveryProof.submitted_by_user_id == User.id)
            .where(Shipment.user_id.in_(
                select(User.id).where(User.organization_id == organization_id)
            ))
            .order_by(DeliveryProof.submitted_at.desc())
            .limit(200)
        )
        if not user.organization_id:
            stmt = (
                select(DeliveryProof, User.name)
                .join(Shipment, DeliveryProof.shipment_id == Shipment.id)
                .join(User, DeliveryProof.submitted_by_user_id == User.id)
                .where(Shipment.user_id == user.id)
                .order_by(DeliveryProof.submitted_at.desc())
                .limit(200)
            )
        rows = (await db.execute(stmt)).all()
    return [proof_json(proof, submitted_by=name) for proof, name in rows]


@router.post("", status_code=201)
async def submit_delivery_proof(
    shipment_id: str = Form(..., min_length=1, max_length=80),
    note: str = Form(default="", max_length=2000),
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    driver = await _driver_profile(user, db)
    shipment = await db.scalar(select(Shipment).where(
        Shipment.id == shipment_id,
        Shipment.assigned_driver_id == driver.id,
    ).with_for_update())
    if not shipment:
        raise HTTPException(404, "Assigned shipment not found.")
    owner = await db.get(User, shipment.user_id)
    if not owner or (owner.organization_id or owner.id) != driver.organization_id:
        raise HTTPException(404, "Assigned shipment not found.")
    if shipment.status != "in_transit":
        raise HTTPException(409, "Delivery proof can be submitted only for an in-transit shipment.")
    pending = await db.scalar(select(DeliveryProof.id).where(
        DeliveryProof.shipment_id == shipment.id,
        DeliveryProof.status == "pending",
    ).limit(1))
    if pending:
        raise HTTPException(409, "A delivery proof is already waiting for review.")

    metadata = await _save(file, "delivery_proof")
    proof = DeliveryProof(
        shipment_id=shipment.id,
        submitted_by_user_id=user.id,
        driver_id=driver.id,
        file_storage_key=metadata["storage_key"],
        original_filename=metadata["original_filename"],
        note=note.strip() or None,
        status="pending",
    )
    db.add(proof)
    try:
        await db.flush()
        organization_id = owner.organization_id or owner.id
        reviewers = (await db.scalars(select(User).where(
            User.organization_id == owner.organization_id,
            User.role.in_(COMPANY_ROLES),
        ))).all() if owner.organization_id else ([owner] if owner.role in COMPANY_ROLES else [])
        for reviewer in reviewers:
            db.add(InPortalNotification(
                recipient_user_id=reviewer.id,
                organization_id=organization_id,
                kind="delivery_proof_submitted",
                title="Delivery proof awaiting review",
                message=f"{user.name} submitted delivery proof for shipment {shipment.id}.",
                payload={"proof_id": proof.id, "shipment_id": shipment.id},
            ))
        db.add(PlatformAuditLog(
            actor_user_id=user.id,
            organization_id=organization_id,
            action="delivery_proof_submitted",
            entity_type="delivery_proof",
            entity_id=proof.id,
            details={"shipment_id": shipment.id},
        ))
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        _discard_saved_file(metadata["storage_key"])
        raise HTTPException(500, "Delivery proof could not be saved.") from exc
    return proof_json(proof, submitted_by=user.name)


@router.post("/{proof_id}/review")
async def review_delivery_proof(
    proof_id: str,
    payload: ProofReview,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    proof = await db.scalar(select(DeliveryProof).where(
        DeliveryProof.id == proof_id,
    ).with_for_update())
    if not proof:
        raise HTTPException(404, "Delivery proof not found.")
    shipment = await _company_shipment(proof.shipment_id, user, db, lock=True)
    owner = await db.get(User, shipment.user_id)
    if not owner:
        raise HTTPException(404, "Shipment owner not found.")
    if not _is_platform_reviewer(user) and (owner.organization_id or owner.id) != _company_org_id(user):
        raise HTTPException(404, "Delivery proof not found in your organization.")
    if proof.status != "pending":
        raise HTTPException(409, "This delivery proof has already been reviewed.")
    if shipment.status == "cancelled":
        raise HTTPException(409, "A cancelled shipment cannot be marked delivered.")

    now = datetime.now(timezone.utc)
    organization_id = owner.organization_id or owner.id
    proof.status = "verified" if payload.decision == "verify" else "rejected"
    proof.reviewed_by_user_id = user.id
    proof.reviewed_at = now
    proof.review_note = payload.note.strip() if payload.note else None
    if payload.decision == "verify" and shipment.status != "delivered":
        shipment.status = "delivered"
        shipment.status_history = [
            *(shipment.status_history or []),
            {"status": "delivered", "at": now.isoformat()},
        ]
    db.add(InPortalNotification(
        recipient_user_id=proof.submitted_by_user_id,
        organization_id=organization_id,
        kind="delivery_proof_review",
        title="Delivery proof reviewed",
        message=f"Your delivery proof was {proof.status}.",
        payload={"proof_id": proof.id, "shipment_id": shipment.id, "status": proof.status},
    ))
    db.add(PlatformAuditLog(
        actor_user_id=user.id,
        organization_id=organization_id,
        action=f"delivery_proof_{proof.status}",
        entity_type="delivery_proof",
        entity_id=proof.id,
        details={"shipment_id": shipment.id, "note": proof.review_note},
    ))
    await db.commit()
    return proof_json(proof)


@router.get("/{proof_id}/file")
async def download_delivery_proof(
    proof_id: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    proof = await db.get(DeliveryProof, proof_id)
    if not proof:
        raise HTTPException(404, "Delivery proof not found.")
    if user.role == "driver":
        if proof.submitted_by_user_id != user.id:
            raise HTTPException(404, "Delivery proof not found.")
    else:
        await _company_shipment(proof.shipment_id, user, db)

    storage_root = _storage()
    target = (storage_root / proof.file_storage_key).resolve()
    if target.parent != storage_root or not target.is_file():
        raise HTTPException(404, "Delivery proof file not found.")
    media_type = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }.get(target.suffix.lower(), "application/octet-stream")
    return FileResponse(
        target,
        media_type=media_type,
        filename=Path(proof.original_filename).name,
        headers={"Cache-Control": "private, no-store"},
    )
