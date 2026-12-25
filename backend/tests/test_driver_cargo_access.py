import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.matching import run_matching
from app.api.shipments import accept
from app.api.workflows import CargoDecision, review_cargo_request
from app.schemas import AcceptIn


def test_driver_cannot_use_generic_matching():
    user = SimpleNamespace(role="driver")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(run_matching(None, user, None))

    assert exc.value.status_code == 403
    assert "assigned-route" in exc.value.detail


def test_driver_cannot_directly_accept_cargo():
    user = SimpleNamespace(role="driver")
    payload = AcceptIn(
        run_id="run-1",
        candidate_id="cargo-1",
        route_id="route-1",
        route_version=1,
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(accept(payload, user, None))

    assert exc.value.status_code == 403
    assert "Admin must review" in exc.value.detail


def test_company_owner_cannot_review_driver_cargo_requests():
    user = SimpleNamespace(role="organization_owner", organization_id="org-1")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(review_cargo_request(
            "request-1",
            CargoDecision(decision="approve"),
            user,
            None,
        ))

    assert exc.value.status_code == 403
    assert "Company Admins" in exc.value.detail
