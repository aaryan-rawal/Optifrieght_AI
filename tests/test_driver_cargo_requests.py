import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.workflows import cancel_driver_cargo_request, driver_cargo_requests


class FakeSession:
    def __init__(self, *, item=None, rows=()):
        self.item = item
        self.rows = rows
        self.committed = False

    async def scalar(self, _statement):
        return self.item

    async def execute(self, _statement):
        return SimpleNamespace(all=lambda: self.rows)

    async def commit(self):
        self.committed = True


def test_driver_can_only_cancel_own_pending_request():
    item = SimpleNamespace(
        id="request-1",
        status="pending",
        reviewed_at=None,
        review_note=None,
    )
    db = FakeSession(item=item)
    user = SimpleNamespace(id="driver-1", role="driver", organization_id="org-1")

    result = asyncio.run(cancel_driver_cargo_request("request-1", user, db))

    assert result == {"id": "request-1", "status": "cancelled"}
    assert item.review_note == "Cancelled by driver."
    assert item.reviewed_at.tzinfo == timezone.utc
    assert db.committed is True


def test_driver_cannot_cancel_already_reviewed_request():
    item = SimpleNamespace(id="request-1", status="approved")
    db = FakeSession(item=item)
    user = SimpleNamespace(id="driver-1", role="driver", organization_id="org-1")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(cancel_driver_cargo_request("request-1", user, db))

    assert exc.value.status_code == 409
    assert db.committed is False


def test_driver_request_list_includes_cargo_and_review_status():
    requested_at = datetime.now(timezone.utc)
    request = SimpleNamespace(
        id="request-1",
        status="rejected",
        requested_at=requested_at,
        reviewed_at=requested_at,
        review_note="Vehicle is unavailable.",
    )
    cargo = SimpleNamespace(id="cargo-1", title="Steel", category="steel")
    db = FakeSession(rows=[(request, cargo)])
    user = SimpleNamespace(id="driver-1", role="driver", organization_id="org-1")

    result = asyncio.run(driver_cargo_requests(user, db))

    assert result == [{
        "id": "request-1",
        "cargo_id": "cargo-1",
        "cargo_title": "Steel",
        "category": "steel",
        "status": "rejected",
        "requested_at": requested_at.isoformat(),
        "reviewed_at": requested_at.isoformat(),
        "review_note": "Vehicle is unavailable.",
    }]
