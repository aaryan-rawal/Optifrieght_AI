import asyncio
import os
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import UploadFile

from app.api import documents
from app.api.documents import upload_vehicle_document


class FailingCommitSession:
    def __init__(self, row):
        self.row = row
        self.commit = AsyncMock(side_effect=SQLAlchemyError("database unavailable"))
        self.rollback = AsyncMock()

    async def scalar(self, _statement):
        return self.row


def test_document_upload_uses_private_file_permissions_and_removes_file_on_db_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(documents.settings, "DOCUMENT_STORAGE_DIR", str(tmp_path))
    vehicle = SimpleNamespace(id="vehicle-1", documents={})
    db = FailingCommitSession(vehicle)
    owner = SimpleNamespace(id="owner-1", organization_id="org-1")
    upload = UploadFile(file=BytesIO(b"%PDF-1.7\nprivate test document"), filename="registration.pdf")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(upload_vehicle_document("vehicle-1", "rc", upload, owner, db))

    assert exc.value.status_code == 500
    assert db.rollback.await_count == 1
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(os.name == "nt", reason="POSIX file mode bits are not enforced on Windows.")
def test_private_upload_file_is_not_world_readable(tmp_path, monkeypatch):
    monkeypatch.setattr(documents.settings, "DOCUMENT_STORAGE_DIR", str(tmp_path))
    upload = UploadFile(file=BytesIO(b"%PDF-1.7\nprivate test document"), filename="registration.pdf")

    metadata = asyncio.run(documents._save(upload, "vehicle_rc"))
    stored = tmp_path / metadata["storage_key"]

    assert stored.stat().st_mode & 0o077 == 0
