import uuid
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.main import create_app
from app.core.dependencies import get_async_session

pytestmark = pytest.mark.asyncio


@pytest.fixture
def app(async_engine):
    application = create_app()

    session_factory = async_sessionmaker(
        async_engine, class_=AsyncSession, expire_on_commit=False
    )

    async def _override_session():
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_async_session] = _override_session
    return application


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestCreatePatient:
    async def test_returns_201_with_uuid(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/patients",
            json={"name": "张三", "gender": "男", "age": 45},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert "id" in body
        uuid.UUID(body["id"])
        assert body["name"] == "张三"
        assert body["gender"] == "男"
        assert body["age"] == 45
        assert "created_at" in body


class TestListPatients:
    async def test_returns_list_with_total(self, client: AsyncClient):
        await client.post("/api/v1/patients", json={"name": "A", "gender": "男", "age": 30})
        await client.post("/api/v1/patients", json={"name": "B", "gender": "女", "age": 25})

        resp = await client.get("/api/v1/patients")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] >= 2
        names = {p["name"] for p in body["patients"]}
        assert "A" in names
        assert "B" in names


class TestGetPatient:
    async def test_returns_single_patient(self, client: AsyncClient):
        create_resp = await client.post(
            "/api/v1/patients",
            json={"name": "李四", "gender": "女", "age": 60},
        )
        pid = create_resp.json()["id"]

        resp = await client.get(f"/api/v1/patients/{pid}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "李四"

    async def test_returns_404_for_missing(self, client: AsyncClient):
        fake_id = uuid.uuid4()
        resp = await client.get(f"/api/v1/patients/{fake_id}")
        assert resp.status_code == 404
