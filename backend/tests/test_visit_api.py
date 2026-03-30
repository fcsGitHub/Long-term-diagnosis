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


async def _create_patient(client: AsyncClient, name: str = "测试患者") -> str:
    resp = await client.post(
        "/api/v1/patients",
        json={"name": name, "gender": "男", "age": 50},
    )
    return resp.json()["id"]


async def _create_visit(
    client: AsyncClient,
    patient_id: str,
    visit_date: str = "2026-03-01",
    chief_complaint: str = "头痛",
    **kwargs,
) -> str:
    payload = {
        "visit_date": visit_date,
        "chief_complaint": chief_complaint,
        **kwargs,
    }
    resp = await client.post(f"/api/v1/patients/{patient_id}/visits", json=payload)
    return resp.json()["id"]


class TestCreateVisit:
    async def test_returns_201(self, client: AsyncClient):
        pid = await _create_patient(client)
        resp = await client.post(
            f"/api/v1/patients/{pid}/visits",
            json={
                "visit_date": "2026-03-20",
                "chief_complaint": "头痛伴眩晕",
                "present_illness": "近3月反复发作",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        uuid.UUID(body["id"])
        assert body["patient_id"] == pid
        assert body["chief_complaint"] == "头痛伴眩晕"

    async def test_404_for_missing_patient(self, client: AsyncClient):
        fake_id = uuid.uuid4()
        resp = await client.post(
            f"/api/v1/patients/{fake_id}/visits",
            json={"visit_date": "2026-03-20", "chief_complaint": "头痛"},
        )
        assert resp.status_code == 404


class TestListVisits:
    async def test_returns_ordered_by_date(self, client: AsyncClient):
        pid = await _create_patient(client)
        await _create_visit(client, pid, "2026-03-15", "第二次")
        await _create_visit(client, pid, "2026-01-10", "第一次")
        await _create_visit(client, pid, "2026-06-20", "第三次")

        resp = await client.get(f"/api/v1/patients/{pid}/visits")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 3
        dates = [v["visit_date"] for v in body["visits"]]
        assert dates == sorted(dates)


class TestGetTimeline:
    async def test_returns_timeline_with_3_visits(self, client: AsyncClient):
        pid = await _create_patient(client, "时间线患者")
        await _create_visit(client, pid, "2026-01-01", "首诊：肌无力")
        await _create_visit(client, pid, "2026-03-01", "复诊：症状加重")
        await _create_visit(client, pid, "2026-06-01", "三诊：稳定")

        resp = await client.get(f"/api/v1/patients/{pid}/timeline")
        assert resp.status_code == 200
        body = resp.json()
        assert body["patient_id"] == pid
        assert body["patient_name"] == "时间线患者"
        assert body["total_visits"] == 3
        assert len(body["visits"]) == 3
        assert body["visits"][0]["visit_date"] == "2026-01-01"
        assert "summary" in body["visits"][0]
        assert "examination_count" in body["visits"][0]


class TestVisitDiff:
    async def test_shows_changed_fields(self, client: AsyncClient):
        pid = await _create_patient(client)
        v1_id = await _create_visit(
            client, pid, "2026-01-01", "头痛",
            present_illness="1月发作", neurological_exam="正常",
        )
        v2_id = await _create_visit(
            client, pid, "2026-03-01", "头痛加重",
            present_illness="3月频繁发作", neurological_exam="正常",
        )

        resp = await client.get(f"/api/v1/patients/{pid}/visits/{v2_id}/diff")
        assert resp.status_code == 200
        body = resp.json()
        assert body["visit_id"] == v2_id
        assert body["previous_visit_id"] == v1_id

        changed_names = {f["field_name"] for f in body["changed_fields"]}
        assert "chief_complaint" in changed_names
        assert "present_illness" in changed_names
        assert "neurological_exam" not in changed_names

    async def test_first_visit_has_no_previous(self, client: AsyncClient):
        pid = await _create_patient(client)
        v1_id = await _create_visit(client, pid, "2026-01-01", "首诊")

        resp = await client.get(f"/api/v1/patients/{pid}/visits/{v1_id}/diff")
        assert resp.status_code == 200
        body = resp.json()
        assert body["previous_visit_id"] is None
        assert len(body["changed_fields"]) == 0

    async def test_404_for_missing_visit(self, client: AsyncClient):
        pid = await _create_patient(client)
        fake_vid = uuid.uuid4()
        resp = await client.get(f"/api/v1/patients/{pid}/visits/{fake_vid}/diff")
        assert resp.status_code == 404


class TestAddExamination:
    async def test_returns_201(self, client: AsyncClient):
        pid = await _create_patient(client)
        vid = await _create_visit(client, pid)

        resp = await client.post(
            f"/api/v1/patients/{pid}/visits/{vid}/examinations",
            json={
                "exam_type": "MRI",
                "result_text": "未见明显异常",
                "result_date": "2026-03-20",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        uuid.UUID(body["id"])
        assert body["visit_id"] == vid
        assert body["exam_type"] == "MRI"

    async def test_404_for_missing_visit(self, client: AsyncClient):
        pid = await _create_patient(client)
        fake_vid = uuid.uuid4()
        resp = await client.post(
            f"/api/v1/patients/{pid}/visits/{fake_vid}/examinations",
            json={
                "exam_type": "CT",
                "result_text": "正常",
                "result_date": "2026-03-20",
            },
        )
        assert resp.status_code == 404
