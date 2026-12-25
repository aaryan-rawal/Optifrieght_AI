"""Remove only uniquely named data created by opt-in live browser tests."""
import asyncio
import json
import re
import sys
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_engine
from app.models import (
    DeliveryProof,
    DriverCargoRequest,
    DriverRestEvent,
    FleetContainer,
    FleetDriver,
    InPortalNotification,
    ManualCargo,
    MatchRun,
    MfaLoginChallenge,
    Organization,
    PlatformAuditLog,
    RegistrationOTP,
    Shipment,
    User,
)


async def cleanup(data: dict[str, Any]) -> int:
    kind = str(data["kind"])
    prefix = str(data["prefix"])
    emails = [str(value) for value in data["emails"]]
    phones = [str(value) for value in data["phones"]]
    company_name = str(data.get("companyName", ""))
    company_email = str(data.get("companyEmail", ""))
    if kind == "roles":
        expected_prefix = "live-role-e2e-"
        expected_emails = [
            f"{prefix}-company@example.com",
            f"{prefix}-admin@example.com",
            f"{prefix}-driver@example.com",
        ]
        if company_name != f"Live Role E2E {prefix.removeprefix(expected_prefix)}" or company_email != expected_emails[0]:
            raise ValueError("Refusing cleanup because the live-test company identifiers are invalid.")
        expected_phone_count = 3
    elif kind == "client":
        expected_prefix = "mfa-http-e2e-"
        expected_emails = [f"{prefix}@example.com"]
        expected_phone_count = 1
        if company_name or company_email:
            raise ValueError("Refusing cleanup because the client test has unexpected company identifiers.")
    else:
        raise ValueError("Refusing cleanup because the live-test type is invalid.")
    if not prefix.startswith(expected_prefix) or emails != expected_emails:
        raise ValueError("Refusing cleanup because the account identifiers are outside the live-test namespace.")
    if len(phones) != expected_phone_count or any(re.fullmatch(r"\+91\d{10}", phone) is None for phone in phones):
        raise ValueError("Refusing cleanup because the phone identifiers are outside the live-test namespace.")

    engine = get_engine()
    async with AsyncSession(engine, expire_on_commit=False) as db:
        users = (await db.scalars(select(User).where(User.email.in_(emails)))).all()
        user_ids = [user.id for user in users]
        company_owner = next((user for user in users if user.email == company_email), None)
        organization = None
        if company_owner:
            organization = await db.scalar(select(Organization).where(
                Organization.owner_user_id == company_owner.id,
                Organization.name == company_name,
            ))
        organization_id = organization.id if organization else None
        driver_ids = select(FleetDriver.id).where(FleetDriver.email.in_(emails))
        if organization_id:
            driver_ids = driver_ids.where(FleetDriver.organization_id == organization_id)
        shipment_ids = select(Shipment.id).where(Shipment.user_id.in_(user_ids))
        cargo_ids = select(ManualCargo.id).where(ManualCargo.owner_id.in_(user_ids))
        if user_ids:
            await db.execute(delete(DriverCargoRequest).where(
                DriverCargoRequest.driver_user_id.in_(user_ids)
                | DriverCargoRequest.cargo_id.in_(cargo_ids)
            ))
            await db.execute(delete(DeliveryProof).where(
                DeliveryProof.submitted_by_user_id.in_(user_ids)
                | DeliveryProof.driver_id.in_(driver_ids)
                | DeliveryProof.shipment_id.in_(shipment_ids)
            ))
            await db.execute(delete(DriverRestEvent).where(
                DriverRestEvent.driver_id.in_(driver_ids)
                | DriverRestEvent.shipment_id.in_(shipment_ids)
            ))
            await db.execute(delete(Shipment).where(Shipment.user_id.in_(user_ids)))
            await db.execute(delete(ManualCargo).where(ManualCargo.owner_id.in_(user_ids)))
            await db.execute(delete(MatchRun).where(MatchRun.user_id.in_(user_ids)))
            await db.execute(delete(InPortalNotification).where(
                InPortalNotification.recipient_user_id.in_(user_ids)
            ))
        if organization_id:
            await db.execute(delete(FleetContainer).where(FleetContainer.organization_id == organization_id))
            await db.execute(delete(InPortalNotification).where(InPortalNotification.organization_id == organization_id))
            await db.execute(delete(PlatformAuditLog).where(PlatformAuditLog.organization_id == organization_id))
            await db.execute(delete(Organization).where(Organization.id == organization_id))
        await db.execute(delete(FleetDriver).where(FleetDriver.email.in_(emails)))
        if user_ids:
            await db.execute(delete(MfaLoginChallenge).where(MfaLoginChallenge.user_id.in_(user_ids)))
            await db.execute(delete(User).where(User.id.in_(user_ids)))
        await db.execute(delete(RegistrationOTP).where(RegistrationOTP.phone.in_(phones)))
        await db.commit()
        removed = len(users)
    await engine.dispose()
    return removed


def main() -> None:
    payload = json.loads(sys.stdin.read())
    removed = asyncio.run(cleanup(payload))
    print(f"Removed {removed} live browser test account(s) and associated test records.")


if __name__ == "__main__":
    main()
