from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import ManualCargo, User
from app.schemas import ManualCargoIn
from app.authentication.dependencies import current_user
from app.source_adapters.csv_import import CSVImportAdapter, MAX_FILE_BYTES
from app.models import DemoSubscription
from app.services.geocoding import geocode_address
from sqlalchemy import func

router = APIRouter(prefix="/cargo", tags=["cargo"])

def expiry_hours(food_storage_type: str) -> int:
    return 12 if food_storage_type == "non_refrigerated" else 24

def serialize(row: ManualCargo) -> dict:
    now = datetime.now(timezone.utc)
    expires_at = row.expires_at or (row.created_at + timedelta(hours=expiry_hours(row.food_storage_type)))
    expired = expires_at <= now or row.assignment_status == "expired"
    return {"id": row.id, "title": row.title, "category": row.category, "weight_kg": row.weight_kg,
            "rate_inr": row.rate_inr, "pickup": row.pickup, "drop": row.drop,
            "pickup_window_start": row.pickup_window_start, "pickup_window_end": row.pickup_window_end,
            "loading_minutes": row.loading_minutes, "unloading_minutes": row.unloading_minutes, "waiting_minutes": row.waiting_minutes,
            "hazardous": row.hazardous, "hazardous_details": row.hazardous_details,
            "food_storage_type": row.food_storage_type, "package_count": row.package_count,
            "cargo_dimensions": row.cargo_dimensions, "volume_m3": row.volume_m3,
            "required_vehicle_type": row.required_vehicle_type, "special_handling": row.special_handling,
            "source_type": row.source_type, "source_record_id": row.source_record_id,
            "source_file_sha256": row.source_file_sha256,
            "created_at": row.created_at.isoformat(), "expires_at": expires_at.isoformat(),
            "validity_hours": expiry_hours(row.food_storage_type),
            "listing_status": "expired" if expired else row.assignment_status}

@router.get("/manual")
async def list_manual(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(403, "Only client accounts can access their cargo listings.")
    rows = (await db.scalars(select(ManualCargo).where(ManualCargo.owner_id == user.id).order_by(ManualCargo.created_at.desc()))).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        expiry = row.expires_at or (row.created_at + timedelta(hours=expiry_hours(row.food_storage_type)))
        if expiry <= now and row.assignment_status == "open":
            row.assignment_status = "expired"
    if rows:
        await db.commit()
    return [serialize(row) for row in rows]

@router.post("/manual", status_code=201)
async def create_manual(payload: ManualCargoIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(403, "Only client accounts can publish cargo listings.")
    locked_user = await db.scalar(select(User).where(User.id == user.id).with_for_update())
    if not locked_user:
        raise HTTPException(401, "Account no longer exists.")

    subscription = await db.scalar(
        select(DemoSubscription)
        .where(
            DemoSubscription.scope_key == f"user:{user.id}",
            DemoSubscription.status == "active",
            DemoSubscription.current_period_end > datetime.now(timezone.utc),
        )
        .with_for_update()
    )
    if not subscription:
        raise HTTPException(403, "An active subscription is required before shipment submission.")

    now = datetime.now(timezone.utc)
    plan_limits = {"basic": 50, "plus": 100, "pro": 200}
    if subscription.plan in plan_limits:
        cycle_start = subscription.current_period_start
        cycle_end = subscription.current_period_end
        usage = await db.scalar(
            select(func.count(ManualCargo.id)).where(
                ManualCargo.owner_id == user.id,
                ManualCargo.created_at >= cycle_start,
                ManualCargo.created_at < cycle_end,
            )
        ) or 0
        allowance = plan_limits[subscription.plan]
        if usage >= allowance:
            raise HTTPException(
                409,
                f"The {subscription.plan.title()} plan monthly shipment allowance of {allowance} has been reached. "
                f"Your allowance resets on {subscription.current_period_end.date().isoformat()}.",
            )

    if payload.pickup_address:
        try:
            pickup = await geocode_address(payload.pickup_address)
        except RuntimeError as exc:
            raise HTTPException(422, str(exc)) from exc
        pickup["original_address"] = payload.pickup_address.strip()
    elif payload.pickup:
        pickup = payload.pickup.model_dump()
    else:
        raise HTTPException(422, "Enter a complete pickup address.")

    if payload.drop_address:
        try:
            drop = await geocode_address(payload.drop_address)
        except RuntimeError as exc:
            raise HTTPException(422, str(exc)) from exc
        drop["original_address"] = payload.drop_address.strip()
    elif payload.drop:
        drop = payload.drop.model_dump()
    else:
        raise HTTPException(422, "Enter a complete delivery address.")

    created_at = now
    expires_at = created_at + timedelta(hours=expiry_hours(payload.food_storage_type))
    row = ManualCargo(owner_id=user.id, title=payload.title.strip(), category=payload.category.strip(),
                      weight_kg=payload.weight_kg, rate_inr=payload.rate_inr,
                      pickup=pickup, drop=drop,
                      pickup_window_start=payload.pickup_window_start, pickup_window_end=payload.pickup_window_end,
                      loading_minutes=payload.loading_minutes, unloading_minutes=payload.unloading_minutes, waiting_minutes=payload.waiting_minutes,
                      hazardous=payload.hazardous, hazardous_details={"description": payload.hazardous_description} if payload.hazardous else None,
                      food_storage_type=payload.food_storage_type, package_count=payload.package_count,
                      cargo_dimensions=payload.cargo_dimensions, volume_m3=payload.volume_m3,
                      required_vehicle_type=payload.required_vehicle_type, special_handling=payload.special_handling,
                      created_at=created_at, expires_at=expires_at, assignment_status="open",
                      source_type="manual")
    db.add(row); await db.commit(); await db.refresh(row)
    return serialize(row)


@router.post("/import/csv", status_code=201)
async def import_manual_csv(
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(403, "Only client accounts can import cargo listings.")
    if Path(file.filename or "").suffix.lower() != ".csv":
        raise HTTPException(415, "Upload a .csv file.")
    try:
        content = await file.read(MAX_FILE_BYTES + 1)
    finally:
        await file.close()
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, f"CSV file exceeds the {MAX_FILE_BYTES}-byte limit.")
    try:
        imported = CSVImportAdapter().load_bytes(content)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    record_ids = [record.source_record_id for record in imported.accepted]
    existing_ids: set[str] = set()
    if record_ids:
        existing_ids = set((await db.scalars(
            select(ManualCargo.source_record_id).where(
                ManualCargo.owner_id == user.id,
                ManualCargo.source_record_id.in_(record_ids),
            )
        )).all())

    rejected = list(imported.rejected)
    rows = []
    now = datetime.now(timezone.utc)
    for record in imported.accepted:
        if record.source_record_id in existing_ids:
            rejected.append({
                "row_number": record.row_number,
                "source_record_id": record.source_record_id,
                "reason": "source_record_id_already_imported",
            })
            continue
        payload = record.payload
        rows.append(ManualCargo(
            owner_id=user.id,
            title=payload.title.strip(),
            category=payload.category.strip(),
            weight_kg=payload.weight_kg,
            rate_inr=payload.rate_inr,
            pickup=payload.pickup.model_dump(),
            drop=payload.drop.model_dump(),
            pickup_window_start=payload.pickup_window_start,
            pickup_window_end=payload.pickup_window_end,
            loading_minutes=payload.loading_minutes,
            unloading_minutes=payload.unloading_minutes,
            waiting_minutes=payload.waiting_minutes,
            compliance_assessment=None,
            hazardous=payload.hazardous,
            hazardous_details={"description": payload.hazardous_description} if payload.hazardous else None,
            food_storage_type=payload.food_storage_type,
            package_count=payload.package_count,
            cargo_dimensions=payload.cargo_dimensions,
            volume_m3=payload.volume_m3,
            required_vehicle_type=payload.required_vehicle_type,
            special_handling=payload.special_handling,
            created_at=now,
            expires_at=now + timedelta(hours=expiry_hours(payload.food_storage_type)),
            assignment_status="open",
            source_type="csv_import",
            source_record_id=record.source_record_id,
            source_file_sha256=imported.source_file_sha256,
        ))
    if rows:
        db.add_all(rows)
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise HTTPException(
                409,
                "A source record was imported concurrently; refresh the listing and retry only unimported rows.",
            ) from exc
    return {
        "source_type": "csv_import",
        "source_file_sha256": imported.source_file_sha256,
        "accepted_count": len(rows),
        "rejected": rejected,
    }


@router.delete("/manual/{cargo_id}", status_code=204)
async def delete_manual(cargo_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(403, "Only client accounts can remove their cargo listings.")
    row = await db.scalar(select(ManualCargo).where(ManualCargo.id == cargo_id, ManualCargo.owner_id == user.id))
    if not row: raise HTTPException(404, "Cargo listing not found.")
    await db.delete(row); await db.commit()
    return Response(status_code=204)
