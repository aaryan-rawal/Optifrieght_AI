from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.authentication.dependencies import organization_owner
from app.db import get_db
from app.models import FleetDriver, User
from app.services.integrations import identity

router = APIRouter(prefix="/fleet/drivers", tags=["driver verification"])


class DriverIdentityPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    manual_review: bool = False
    subject_consent_confirmed: bool = False
    date_of_birth: str | None = Field(default=None, max_length=20)
    driving_license_number: str | None = Field(default=None, min_length=5, max_length=40)
    pan_number: str | None = Field(default=None, min_length=10, max_length=10)
    aadhaar_number: str | None = Field(default=None, min_length=12, max_length=12)

    @model_validator(mode="after")
    def validate_submission_mode(self):
        identity_values = (
            self.date_of_birth,
            self.driving_license_number,
            self.pan_number,
            self.aadhaar_number,
        )
        if self.manual_review:
            if any(value is not None for value in identity_values):
                raise ValueError("Manual review requests must not include personal identity data.")
            return self
        if not self.subject_consent_confirmed:
            raise ValueError("The driver's explicit consent must be confirmed before provider verification.")
        if any(not (value or "").strip() for value in identity_values):
            raise ValueError("All identity fields are required for provider verification.")
        return self


@router.post("/{driver_id}/verify")
async def verify_fleet_driver(driver_id: str, payload: DriverIdentityPayload,
    user: User = Depends(organization_owner), db: AsyncSession = Depends(get_db)):
    driver = await db.scalar(select(FleetDriver).where(FleetDriver.id == driver_id,
        FleetDriver.organization_id == (user.organization_id or user.id)))
    if not driver:
        raise HTTPException(404, "Driver not found.")

    if payload.manual_review:
        result = {
            "status": "manual_review_required",
            "verified": False,
            "message": "No identity data was collected or sent. Complete the check through an approved manual process.",
        }
        driver.verification_status = result["status"]
        driver.verification_result = result
        await db.commit()
        return {"driver_id": driver.id, "verification_status": driver.verification_status,
                "provider_result": result}

    if not identity.configured():
        raise HTTPException(
            503,
            "No authorized identity provider is configured. Submit a manual review request without personal identity data.",
        )
    if driver.date_of_birth and driver.date_of_birth != payload.date_of_birth:
        raise HTTPException(422, "Date of birth does not match the company fleet profile.")
    provider_payload = {
        "full_name": driver.name,
        "date_of_birth": payload.date_of_birth,
        "driving_license_number": payload.driving_license_number,
        "pan_number": payload.pan_number,
        "aadhaar_number": payload.aadhaar_number,
    }
    result = await identity.verify_identity(provider_payload)
    driver.license_number = "*" * max(0, len(payload.driving_license_number) - 4) + payload.driving_license_number[-4:]
    driver.aadhaar_last4 = payload.aadhaar_number[-4:]
    driver.pan_masked = payload.pan_number[:2] + "******" + payload.pan_number[-2:]
    driver.verification_status = result.get("status", "review_required")
    # Store provider result/reference only. Raw Aadhaar, PAN and licence input are not persisted.
    driver.verification_result = result
    await db.commit()
    return {"driver_id": driver.id, "verification_status": driver.verification_status,
            "aadhaar_last4": driver.aadhaar_last4, "pan_masked": driver.pan_masked,
            "provider_result": result}
