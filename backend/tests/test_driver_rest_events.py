import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.fleet import my_rest_events


class FakeSession:
    def __init__(self, driver, events):
        self.driver = driver
        self.events = events

    async def scalar(self, _statement):
        return self.driver

    async def scalars(self, _statement):
        return SimpleNamespace(all=lambda: self.events)


def test_driver_rest_history_includes_duration_and_shipment():
    ended = datetime.now(timezone.utc)
    event = SimpleNamespace(
        id="event-1",
        shipment_id="shipment-1",
        started_at=ended - timedelta(minutes=90),
        ended_at=ended,
        rest_type="rest",
        notes="Break",
    )
    db = FakeSession(SimpleNamespace(id="driver-1"), [event])
    user = SimpleNamespace(id="user-1", email="driver@example.com", role="driver")

    result = asyncio.run(my_rest_events(50, user, db))

    assert result == [{
        "id": "event-1",
        "shipment_id": "shipment-1",
        "started_at": event.started_at.isoformat(),
        "ended_at": ended.isoformat(),
        "duration_minutes": 90.0,
        "rest_type": "rest",
        "notes": "Break",
    }]


def test_non_driver_cannot_view_rest_history():
    user = SimpleNamespace(id="user-1", email="client@example.com", role="client")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(my_rest_events(50, user, FakeSession(None, [])))

    assert exc.value.status_code == 403
