import pytest
from httpx import ASGITransport, AsyncClient

from main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client


async def login(client, email="client@acme.test", password="client12345"):
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def client_headers(client):
    return await login(client)


@pytest.fixture
async def attorney_headers(client):
    return await login(client, "attorney@counselbridge.test", "attorney12345")


@pytest.fixture
async def rival_headers(client):
    return await login(client, "client@rival.test", "client12345")
