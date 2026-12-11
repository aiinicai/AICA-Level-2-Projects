import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from apps.api.deps import get_client_for_user
from apps.api.routers.gst import IngestRequest, ingest_matter
from apps.api.routers.jobs import get_job
from apps.api.routers.tds import ReconStart, start_reconcile


@pytest.mark.asyncio
async def test_client_lookup_hides_cross_organization_record():
    user = SimpleNamespace(org_id=uuid.uuid4())
    foreign_client = SimpleNamespace(org_id=uuid.uuid4())
    db = SimpleNamespace(get=AsyncMock(return_value=foreign_client))

    with pytest.raises(HTTPException) as error:
        await get_client_for_user(db, user, uuid.uuid4())

    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_job_lookup_hides_cross_organization_record():
    user = SimpleNamespace(org_id=uuid.uuid4())
    foreign_job = SimpleNamespace(org_id=uuid.uuid4())
    db = SimpleNamespace(get=AsyncMock(return_value=foreign_job))

    with pytest.raises(HTTPException) as error:
        await get_job(uuid.uuid4(), user, db)

    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_gst_ingestion_rejects_documents_outside_matter_scope():
    org_id = uuid.uuid4()
    matter = SimpleNamespace(org_id=org_id, client_id=uuid.uuid4())
    user = SimpleNamespace(org_id=org_id, id=uuid.uuid4())
    db = SimpleNamespace(
        get=AsyncMock(return_value=matter),
        scalars=AsyncMock(return_value=[]),
    )

    with pytest.raises(HTTPException) as error:
        await ingest_matter(uuid.uuid4(), IngestRequest(document_ids=[uuid.uuid4()]), user, db)

    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_tds_reconciliation_rejects_documents_outside_client_scope():
    org_id = uuid.uuid4()
    client_id = uuid.uuid4()
    client = SimpleNamespace(org_id=org_id)
    user = SimpleNamespace(org_id=org_id, id=uuid.uuid4())
    payload = ReconStart(
        assessment_year="2025-26",
        document_ids={"ledger": uuid.uuid4(), "26as": uuid.uuid4()},
    )
    db = SimpleNamespace(
        get=AsyncMock(return_value=client),
        scalars=AsyncMock(return_value=[]),
    )

    with pytest.raises(HTTPException) as error:
        await start_reconcile(client_id, payload, user, db)

    assert error.value.status_code == 404
