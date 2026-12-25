from pydantic import ValidationError
import pytest
from uuid import uuid4
from app.schemas import AdminIdentityEnrollmentIn, DriverIn, RegisterStartIn, RegisterVerifyIn, LoginIn

def test_registration_normalizes_indian_ten_digit_phone():
    data = RegisterStartIn(name="Test Driver", email="driver@example.com", phone="9876543210", password="secure-pass-123")
    assert data.phone == "+919876543210"

def test_registration_preserves_international_phone():
    data = RegisterStartIn(name="Test Driver", email="driver@example.com", phone="+1 202 555 0123", password="secure-pass-123")
    assert data.phone == "+12025550123"

def test_registration_rejects_short_phone():
    with pytest.raises(ValidationError):
        RegisterStartIn(name="Test Driver", email="driver@example.com", phone="12345", password="secure-pass-123")

@pytest.mark.parametrize("account_type", ["organization_admin", "driver"])
def test_company_roles_require_an_approved_company_selection(account_type):
    with pytest.raises(ValidationError):
        RegisterStartIn(name="Test Driver", email="driver@example.com", phone="9876543210",
                        password="secure-pass-123", account_type=account_type)
    data = RegisterStartIn(name="Test Driver", email="driver@example.com", phone="9876543210",
                           password="secure-pass-123", account_type=account_type, organization_id="company-id",
                           aadhaar_number="123456789012" if account_type == "organization_admin" else None,
                           pan_number="ABCDE1234F" if account_type == "organization_admin" else None,
                           license_number="DL123456789" if account_type == "driver" else None,
                           identity_use_confirmed=True)
    assert data.organization_id == "company-id"

def test_otp_requires_six_digits():
    with pytest.raises(ValidationError):
        RegisterVerifyIn(challenge_id="challenge", otp="123")

def test_driver_registration_can_select_a_company_admin():
    admin_id = uuid4()
    registration = RegisterStartIn(
        name="Test Driver",
        email="driver@example.com",
        phone="9876543210",
        password="secure-pass-123",
        account_type="driver",
        organization_id="company-id",
        admin_user_id=admin_id,
        license_number="DL123456789",
        identity_use_confirmed=True,
    )
    assert registration.admin_user_id == admin_id

def test_admin_selection_is_rejected_for_non_driver_registration():
    with pytest.raises(ValidationError):
        RegisterStartIn(
            name="Client User",
            email="client@example.com",
            phone="9876543210",
            password="secure-pass-123",
            account_type="client",
            admin_user_id=uuid4(),
        )

def test_login_identifier_accepts_name_phone_or_email_as_text():
    assert LoginIn(identifier="9876543210", password="secret").identifier == "9876543210"
    assert LoginIn(identifier="driver@example.com", password="secret").identifier == "driver@example.com"

def test_fleet_driver_requires_a_license_for_ban_reuse_prevention():
    with pytest.raises(ValidationError):
        DriverIn(name="Test Driver", email="driver@example.com")
    driver = DriverIn(name="Test Driver", email="driver@example.com", license_number=" DL123456 ")
    assert driver.license_number == "DL123456"

def test_admin_identity_enrollment_requires_consent_and_normalizes_pan():
    with pytest.raises(ValidationError):
        AdminIdentityEnrollmentIn(
            aadhaar_number="123456789012", pan_number="abcde1234f", identity_use_confirmed=False
        )
    data = AdminIdentityEnrollmentIn(
        aadhaar_number="123456789012", pan_number="abcde1234f", identity_use_confirmed=True
    )
    assert data.pan_number == "ABCDE1234F"
