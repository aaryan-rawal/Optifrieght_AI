from datetime import datetime, timedelta, timezone
from app.api.cargo import expiry_hours


def test_non_refrigerated_food_has_12_hour_validity():
    assert expiry_hours("non_refrigerated") == 12


def test_refrigerated_food_has_24_hour_validity():
    assert expiry_hours("refrigerated") == 24


def test_non_food_cargo_has_24_hour_validity():
    assert expiry_hours("not_food") == 24


def test_expiry_boundary_is_exact():
    created = datetime(2026, 11, 21, 10, 0, tzinfo=timezone.utc)
    assert created + timedelta(hours=expiry_hours("non_refrigerated")) == datetime(2026, 11, 21, 22, 0, tzinfo=timezone.utc)
    assert created + timedelta(hours=expiry_hours("not_food")) == datetime(2026, 11, 22, 10, 0, tzinfo=timezone.utc)
