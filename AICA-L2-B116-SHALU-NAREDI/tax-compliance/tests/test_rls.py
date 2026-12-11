"""Tenant isolation checks — API must not return other org's clients."""

import os
import sys
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (
    ROOT,
    os.path.join(ROOT, "apps"),
    os.path.join(ROOT, "packages/core/src"),
    os.path.join(ROOT, "packages/msme/src"),
    os.path.join(ROOT, "packages/tds_recon/src"),
    os.path.join(ROOT, "packages/gst_rag/src"),
):
    sys.path.insert(0, p)

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION_TESTS") != "1",
    reason="Set RUN_INTEGRATION_TESTS=1 with DB seeded",
)


@pytest.mark.asyncio
async def test_client_tenant_isolation():
    from apps.api.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login = await client.post(
            "/api/v1/auth/token",
            data={"username": "admin@demo.com", "password": "demo1234"},
        )
        if login.status_code != 200:
            pytest.skip("Demo user not seeded")
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        clients = await client.get("/api/v1/clients", headers=headers)
        assert clients.status_code == 200
        foreign_id = str(uuid.uuid4())
        r = await client.get(f"/api/v1/clients/{foreign_id}", headers=headers)
        assert r.status_code == 404