"""SQLAlchemy persistence models for the operational OptiFreight application."""
from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "app_users"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(24), unique=True, nullable=True, index=True)
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(40), default="client")
    approval_status: Mapped[str] = mapped_column(String(24), default="approved", nullable=False)
    tier: Mapped[str] = mapped_column(String(30), default="basic")
    organization_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    organization_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    profile: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    assigned_admin_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    profile_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    blacklisted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    blacklist_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    banned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ban_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    identity_fingerprints: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list, nullable=False)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mfa_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_pending_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_enrollment_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mfa_recovery_hashes: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    mfa_last_counter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mfa_disable_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mfa_disable_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class DemoSubscription(Base):
    __tablename__ = "demo_subscriptions"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    scope_key: Mapped[str] = mapped_column(String(140), unique=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"))
    organization_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    plan: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="demo")
    billing_cycle: Mapped[str] = mapped_column(String(20))
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    current_price_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    pending_price_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    pending_price_effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)


class SubscriptionPlanPrice(Base):
    __tablename__ = "subscription_plan_prices"
    account_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    plan: Mapped[str] = mapped_column(String(16), primary_key=True)
    monthly_price_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    updated_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class SubscriptionPriceChange(Base):
    __tablename__ = "subscription_price_changes"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    account_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    plan: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    previous_price_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    new_price_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    changed_by_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False, index=True)


class SubscriptionPriceChangeNotification(Base):
    __tablename__ = "subscription_price_change_notifications"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    event_id: Mapped[str] = mapped_column(
        ForeignKey("subscription_price_changes.id", ondelete="CASCADE"), nullable=False
    )
    recipient_user_id: Mapped[str] = mapped_column(
        ForeignKey("app_users.id", ondelete="CASCADE"), nullable=False
    )
    subscription_id: Mapped[str] = mapped_column(
        ForeignKey("demo_subscriptions.id", ondelete="CASCADE"), nullable=False
    )
    notification_id: Mapped[str] = mapped_column(
        ForeignKey("in_portal_notifications.id", ondelete="CASCADE"), nullable=False
    )
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    __table_args__ = (
        UniqueConstraint("event_id", "recipient_user_id", name="uq_price_change_notification_recipient"),
    )


class SubscriptionPlanHistory(Base):
    __tablename__ = "subscription_plan_history"
    subscription_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    previous_plan: Mapped[str] = mapped_column(String(30), nullable=False)
    previous_billing_cycle: Mapped[str] = mapped_column(String(20), nullable=False)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)


class MfaLoginChallenge(Base):
    __tablename__ = "mfa_login_challenges"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    __table_args__ = (Index("ix_mfa_login_challenges_user_created", "user_id", "created_at"),)


class ManualCargo(Base):
    __tablename__ = "manual_cargo"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80))
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    rate_inr: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup: Mapped[dict] = mapped_column(JSONB)
    drop: Mapped[dict] = mapped_column(JSONB)
    pickup_window_start: Mapped[str | None] = mapped_column(String(40), nullable=True)
    pickup_window_end: Mapped[str | None] = mapped_column(String(40), nullable=True)
    loading_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    unloading_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    waiting_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    compliance_assessment: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    hazardous: Mapped[bool] = mapped_column(Boolean, default=False)
    hazardous_details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    source_type: Mapped[str] = mapped_column(String(30), default="manual")
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    assigned_driver_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    assignment_status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    food_storage_type: Mapped[str] = mapped_column(String(32), default="not_food", nullable=False)
    package_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cargo_dimensions: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    volume_m3: Mapped[float | None] = mapped_column(Float, nullable=True)
    required_vehicle_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    special_handling: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    __table_args__ = (
        UniqueConstraint("owner_id", "source_record_id", name="uq_manual_cargo_owner_source_record"),
    )

class MatchRun(Base):
    __tablename__ = "match_runs"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    route_id: Mapped[str] = mapped_column(String(80))
    route_version: Mapped[int] = mapped_column(Integer)
    off_route_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    response: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class Shipment(Base):
    __tablename__ = "shipments"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[str] = mapped_column(String(80))
    candidate_id: Mapped[str] = mapped_column(String(100))
    route_id: Mapped[str] = mapped_column(String(80))
    route_version: Mapped[int] = mapped_column(Integer)
    route_name: Mapped[str] = mapped_column(String(160))
    origin: Mapped[dict] = mapped_column(JSONB)
    destination: Mapped[dict] = mapped_column(JSONB)
    route_polyline: Mapped[list] = mapped_column(JSONB)
    candidate: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(40), default="accepted")
    status_history: Mapped[list] = mapped_column(JSONB, default=list)
    assigned_driver_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fleet_container_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    assigned_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class FleetDriver(Base):
    __tablename__ = "fleet_drivers"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(320))
    license_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    aadhaar_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    pan_masked: Mapped[str | None] = mapped_column(String(16), nullable=True)
    date_of_birth: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="not_submitted")
    blacklisted: Mapped[bool] = mapped_column(Boolean, default=False)
    blacklist_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    banned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ban_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    verification_result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    __table_args__ = (UniqueConstraint("organization_id", "email", name="uq_driver_org_email"),)

class FleetContainer(Base):
    __tablename__ = "fleet_containers"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(String(100), index=True)
    registration_number: Mapped[str] = mapped_column(String(40))
    truck: Mapped[dict] = mapped_column(JSONB)
    documents: Mapped[dict] = mapped_column(JSONB, default=dict)
    driver_id: Mapped[str | None] = mapped_column(ForeignKey("fleet_drivers.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    __table_args__ = (UniqueConstraint("organization_id", "registration_number", name="uq_container_org_registration"),)


class DriverRestEvent(Base):
    __tablename__ = "driver_rest_events"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    driver_id: Mapped[str] = mapped_column(ForeignKey("fleet_drivers.id", ondelete="CASCADE"), index=True)
    shipment_id: Mapped[str | None] = mapped_column(ForeignKey("shipments.id", ondelete="SET NULL"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rest_type: Mapped[str] = mapped_column(String(30), default="rest")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class DeliveryProof(Base):
    __tablename__ = "delivery_proofs"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), index=True)
    submitted_by_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("fleet_drivers.id", ondelete="CASCADE"), index=True)
    file_storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class RegistrationOTP(Base):
    __tablename__ = "registration_otps"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    phone: Mapped[str] = mapped_column(String(24), index=True)
    otp_hash: Mapped[str] = mapped_column(String(128))
    registration_payload: Mapped[dict] = mapped_column(JSONB)
    purpose: Mapped[str] = mapped_column(String(30), default="registration", nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), nullable=True, index=True)
    organization_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True, index=True)
    verifier_version: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    sms_batch_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    __table_args__ = (
        Index("ix_registration_otps_purpose_phone_created", "purpose", "phone", "created_at"),
        Index("ix_registration_otps_user_purpose_created", "user_id", "purpose", "created_at"),
    )


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="pending_owner_approval", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(24), default="approved", nullable=False)
    profile: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    blacklist_previous_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    banned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ban_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class InPortalNotification(Base):
    __tablename__ = "in_portal_notifications"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    recipient_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)

class CompanyOwnerRequest(Base):
    __tablename__ = "company_owner_requests"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    submitted_by_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    details: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)

class DriverCargoRequest(Base):
    __tablename__ = "driver_cargo_requests"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    organization_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False, index=True)
    driver_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), nullable=False, index=True)
    cargo_id: Mapped[str] = mapped_column(ForeignKey("manual_cargo.id", ondelete="CASCADE"), nullable=False, index=True)
    match_run_id: Mapped[str | None] = mapped_column(ForeignKey("match_runs.id", ondelete="SET NULL"), nullable=True)
    route_plan_shipment_id: Mapped[str | None] = mapped_column(
        ForeignKey("shipments.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (UniqueConstraint("driver_user_id", "cargo_id", name="uq_driver_cargo_request"),)

class PlatformAuditLog(Base):
    __tablename__ = "platform_audit_logs"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True, index=True)
    organization_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)


class BlacklistEvent(Base):
    __tablename__ = "blacklist_events"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    target_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    organization_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)


class DriverReport(Base):
    __tablename__ = "driver_reports"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="RESTRICT"), index=True)
    client_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="RESTRICT"), index=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("fleet_drivers.id", ondelete="RESTRICT"), index=True)
    organization_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    resolver_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
    __table_args__ = (
        UniqueConstraint("client_user_id", "shipment_id", name="uq_driver_report_client_shipment"),
    )


class DriverStrike(Base):
    __tablename__ = "driver_strikes"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    driver_id: Mapped[str] = mapped_column(ForeignKey("fleet_drivers.id", ondelete="RESTRICT"), index=True)
    organization_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False, index=True)
    report_id: Mapped[str | None] = mapped_column(ForeignKey("driver_reports.id", ondelete="RESTRICT"), unique=True, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
    challenge_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class StrikeChallenge(Base):
    __tablename__ = "strike_challenges"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    strike_id: Mapped[str] = mapped_column(ForeignKey("driver_strikes.id", ondelete="RESTRICT"), index=True)
    driver_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="RESTRICT"), index=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_decision: Mapped[str | None] = mapped_column(String(24), nullable=True)
    owner_reviewed_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
    owner_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    owner_review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
    __table_args__ = (
        Index(
            "uq_strike_challenges_one_pending",
            "strike_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )


class ClientReportChallenge(Base):
    __tablename__ = "client_report_challenges"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    report_id: Mapped[str] = mapped_column(ForeignKey("driver_reports.id", ondelete="RESTRICT"), unique=True)
    client_user_id: Mapped[str] = mapped_column(ForeignKey("app_users.id", ondelete="RESTRICT"), index=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)


class PermanentBan(Base):
    __tablename__ = "permanent_bans"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    target_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    organization_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True)
    identity_fingerprints: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    sms_status: Mapped[str] = mapped_column(String(24), default="not_applicable", nullable=False)
    sms_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
    __table_args__ = (
        UniqueConstraint("target_type", "target_id", name="uq_permanent_ban_target"),
    )


class BanIdentity(Base):
    __tablename__ = "ban_identities"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    identity_type: Mapped[str] = mapped_column(String(24), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
