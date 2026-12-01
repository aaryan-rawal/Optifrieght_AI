"""Request/response schemas shared by the HTTP API."""
from typing import Literal
import re
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from app.domain.india_vehicle_limits import assess_india_gvw
from app.services.otp_verification import normalize_phone_number

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Place(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)

class RegisterIn(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str = Field(min_length=10, max_length=24)
    password: str = Field(min_length=8, max_length=128)
    account_type: Literal["client", "organization_owner", "organization_admin", "driver"] = "client"
    organization_id: str | None = None
    organization_name: str | None = Field(default=None, max_length=200)
    headquarters_address: str | None = Field(default=None, min_length=5, max_length=1000)
    admin_user_id: UUID | None = None
    aadhaar_number: str | None = Field(default=None, min_length=12, max_length=12)
    pan_number: str | None = Field(default=None, min_length=10, max_length=10)
    license_number: str | None = Field(default=None, min_length=3, max_length=40)
    identity_use_confirmed: bool = False
    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

    @model_validator(mode="after")
    def require_org_name(self):
        if self.account_type == "organization_owner" and not (self.organization_name or "").strip():
            raise ValueError("Organization name is required for owner accounts.")
        if self.account_type in {"organization_admin", "driver"} and not self.organization_id:
            raise ValueError("Select a company before registering this account type.")
        if self.account_type != "driver" and self.admin_user_id is not None:
            raise ValueError("A Company Admin selection is accepted only for Driver registration.")
        if self.account_type == "organization_admin":
            if not self.aadhaar_number or not self.pan_number:
                raise ValueError("Company Admin registration requires Aadhaar and PAN for ban-reuse prevention.")
            if not self.identity_use_confirmed:
                raise ValueError("Confirm that identity values will be used only for ban-reuse prevention.")
        elif self.aadhaar_number or self.pan_number:
            raise ValueError("Aadhaar and PAN are accepted only for company-admin registration.")
        if self.account_type == "driver":
            if not self.license_number:
                raise ValueError("Driver registration requires a driving licence for ban-reuse prevention.")
            if not self.identity_use_confirmed:
                raise ValueError("Confirm that identity values will be used only for ban-reuse prevention.")
        elif self.license_number:
            raise ValueError("Driving licence is accepted only for driver registration.")
        return self

    @field_validator("aadhaar_number")
    @classmethod
    def validate_aadhaar(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"\d{12}", value):
            raise ValueError("Aadhaar must contain exactly 12 digits.")
        return value

    @field_validator("pan_number")
    @classmethod
    def validate_pan(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Za-z]{5}\d{4}[A-Za-z]", value):
            raise ValueError("PAN must use the format ABCDE1234F.")
        return value.upper() if value is not None else None

    @field_validator("license_number")
    @classmethod
    def normalize_license(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("Driving licence number must contain at least 3 characters.")
        return normalized

class RegisterStartIn(RegisterIn):
    pass

class RegisterVerifyIn(StrictModel):
    challenge_id: UUID
    otp: str = Field(pattern=r"^\d{6}$")

class PhoneChangeStartIn(StrictModel):
    phone: str = Field(min_length=10, max_length=24)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        return normalize_phone_number(value)

class AdminIdentityEnrollmentIn(StrictModel):
    aadhaar_number: str = Field(min_length=12, max_length=12)
    pan_number: str = Field(min_length=10, max_length=10)
    identity_use_confirmed: bool

    @field_validator("aadhaar_number")
    @classmethod
    def validate_aadhaar(cls, value: str) -> str:
        if not re.fullmatch(r"\d{12}", value):
            raise ValueError("Aadhaar must contain exactly 12 digits.")
        return value

    @field_validator("pan_number")
    @classmethod
    def validate_pan(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z]{5}\d{4}[A-Za-z]", value):
            raise ValueError("PAN must use the format ABCDE1234F.")
        return value.upper()

    @model_validator(mode="after")
    def require_use_confirmation(self):
        if not self.identity_use_confirmed:
            raise ValueError("Confirm that identity values will be used only for ban-reuse prevention.")
        return self

class PhoneChangeVerifyIn(RegisterVerifyIn):
    pass

class LoginIn(StrictModel):
    identifier: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=128)

class MfaCodeIn(StrictModel):
    code: str = Field(min_length=6, max_length=32)

class MfaDisableIn(MfaCodeIn):
    password: str = Field(min_length=1, max_length=128)

class MfaLoginIn(StrictModel):
    challenge_id: UUID
    code: str = Field(min_length=6, max_length=32)

class ManualCargoIn(StrictModel):
    title: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    weight_kg: float = Field(gt=0)
    rate_inr: float | None = Field(default=None, ge=0)
    pickup: Place | None = None
    drop: Place | None = None
    pickup_address: str | None = Field(default=None, min_length=10, max_length=1000)
    drop_address: str | None = Field(default=None, min_length=10, max_length=1000)
    pickup_window_start: str | None = None
    pickup_window_end: str | None = None
    loading_minutes: float | None = Field(default=None, ge=0)
    unloading_minutes: float | None = Field(default=None, ge=0)
    waiting_minutes: float | None = Field(default=None, ge=0)
    hazardous: bool = False
    hazardous_description: str | None = Field(default=None, max_length=1000)
    food_storage_type: Literal["not_food", "non_refrigerated", "refrigerated"] = "not_food"
    package_count: int | None = Field(default=None, ge=1, le=1000000)
    cargo_dimensions: dict | None = None
    volume_m3: float | None = Field(default=None, gt=0)
    required_vehicle_type: str | None = Field(default=None, max_length=80)
    special_handling: str | None = Field(default=None, max_length=2000)

class AxleGroupIn(StrictModel):
    kind: Literal["single_1_tyre", "single_2_tyres", "single_4_tyres", "tandem_rigid", "tandem_puller", "tridem_rigid", "modular_axle_row"]
    count: int = Field(default=1, ge=1, le=20)

class TruckIn(StrictModel):
    vehicle_class: str
    body_type: Literal["open_body", "closed_body", "flatbed_trailer", "container_carrier", "tanker", "reefer", "tipper"]
    max_payload_kg: float = Field(gt=0)
    available_payload_kg: float = Field(ge=0)
    available_volume_m3: float | None = Field(default=None, gt=0)
    baseline_active_minutes: float | None = Field(default=None, gt=0)
    location: Place
    available_from: str
    handling_equipment: list[str] = []
    vehicle_name: str | None = Field(default=None, max_length=120)
    min_payload_kg: float | None = Field(default=None, ge=0)
    legal_max_gvw_kg: float | None = Field(default=None, gt=0)
    vehicle_gvw_kg: float | None = Field(default=None, gt=0)
    length_m: float | None = Field(default=None, gt=0)
    width_m: float | None = Field(default=None, gt=0)
    height_m: float | None = Field(default=None, gt=0)
    axle_count: int | None = Field(default=None, ge=2, le=20)
    vehicle_form: Literal["rigid", "semi_articulated"] | None = None
    axle_groups: list[AxleGroupIn] = []
    type_approved_gvw_kg: float | None = Field(default=None, gt=0)
    tyre_capacity_gvw_kg: float | None = Field(default=None, gt=0)
    pneumatic_suspension: bool = False
    legal_load_assessment: dict | None = None
    permitted_states: list[str] = []
    restricted_cities: list[str] = []
    city_access_windows: list[dict] = []
    @model_validator(mode="after")
    def validate_vehicle_limits(self):
        if self.min_payload_kg is not None and self.min_payload_kg > self.max_payload_kg:
            raise ValueError("Minimum payload cannot exceed maximum payload.")
        if self.vehicle_form:
            assessment = assess_india_gvw(vehicle_form=self.vehicle_form,
                axle_groups=[x.model_dump() for x in self.axle_groups],
                type_approved_gvw_kg=self.type_approved_gvw_kg,
                tyre_capacity_gvw_kg=self.tyre_capacity_gvw_kg,
                pneumatic_suspension=self.pneumatic_suspension)
            self.legal_load_assessment = {"status": assessment.status, "maximum_gvw_kg": assessment.maximum_gvw_kg,
                "axle_capacity_kg": assessment.axle_capacity_kg, "reasons": list(assessment.reasons),
                "source": "MoRTH S.O. 3467(E) 16-07-2018 as amended by S.O. 3881(E) 06-08-2018"}
            self.legal_max_gvw_kg = assessment.maximum_gvw_kg
        if self.vehicle_gvw_kg is not None and self.legal_max_gvw_kg is not None and self.vehicle_gvw_kg > self.legal_max_gvw_kg:
            raise ValueError("Vehicle GVW exceeds the configured legal reference cap.")
        return self
    @model_validator(mode="after")
    def payload_within_vehicle_limit(self):
        if self.available_payload_kg > self.max_payload_kg:
            raise ValueError("Available payload cannot exceed maximum payload.")
        return self

class CostOverrides(StrictModel):
    diesel_inr_per_l: float | None = Field(default=None, gt=0)
    mileage_km_per_l: float | None = Field(default=None, gt=0)
    toll_inr_per_km: float | None = Field(default=None, ge=0)
    driver_inr_per_hour: float | None = Field(default=None, ge=0)
    handling_fee_inr: float | None = Field(default=None, ge=0)

class MatchIn(StrictModel):
    route_id: str
    route_version: int = Field(ge=1)
    truck: TruckIn
    off_route_enabled: bool = False
    cost_overrides: CostOverrides | None = None

class DriverFindCargoIn(StrictModel):
    route_plan_shipment_id: UUID
    truck_container_id: UUID
    location: Place
    location_source: Literal["device", "manual"] = "device"
    off_route_enabled: bool = False

class AcceptIn(StrictModel):
    run_id: str
    candidate_id: str
    route_id: str
    route_version: int
    snapshot: dict | None = None
    origin: Place | None = None
    destination: Place | None = None
    route_polyline: list[dict] | None = None
    route_name: str | None = None

class DriverIn(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    license_number: str = Field(min_length=3, max_length=40)
    date_of_birth: str | None = None
    address: str | None = Field(default=None, max_length=1000)

    @field_validator("license_number")
    @classmethod
    def normalize_license(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("Driving licence number must contain at least 3 characters.")
        return normalized

class ContainerIn(StrictModel):
    registration_number: str = Field(min_length=3, max_length=40)
    truck: TruckIn
    driver_id: str | None = None

class AssignmentIn(StrictModel):
    driver_id: str | None = None
    container_id: str | None = None
    @model_validator(mode="after")
    def both_or_none(self):
        if bool(self.driver_id) != bool(self.container_id):
            raise ValueError("Choose both a driver and a container, or clear both assignments.")
        return self
