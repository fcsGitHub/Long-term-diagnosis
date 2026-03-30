from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.knowledge_base import DiseaseInfo, KnowledgeBaseService


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _knowledge_dir() -> Path:
    return _repo_root() / "knowledge"


def _service() -> KnowledgeBaseService:
    service = KnowledgeBaseService(str(_knowledge_dir()))
    service.load()
    return service


def test_knowledge_base_loads_successfully() -> None:
    service = _service()
    assert service._loaded is True


def test_all_three_categories_present() -> None:
    service = _service()
    assert {"degenerative", "demyelinating", "motor_neuron"} <= set(
        service._diseases.keys()
    )


def test_total_fact_count_is_not_more_than_200() -> None:
    service = _service()
    assert service.count_total_facts() <= 200


def test_get_diseases_returns_at_least_11_records() -> None:
    service = _service()
    diseases = service.get_diseases()
    assert len(diseases) >= 11


def test_get_disease_by_name_returns_parkinsons() -> None:
    service = _service()
    disease = service.get_disease_by_name("帕金森病")
    assert disease is not None
    assert isinstance(disease, DiseaseInfo)
    assert disease.icd_code == "G20"
    assert disease.category == "degenerative"


def test_get_disease_by_alias_finds_als() -> None:
    service = _service()
    disease = service.get_disease_by_name("ALS")
    assert disease is not None
    assert disease.disease_name in {"肌萎缩侧索硬化", "肌萎缩侧索硬化/ALS"}
    assert disease.icd_code == "G12.21"


def test_get_conflict_rules_returns_minimum_15() -> None:
    service = _service()
    assert len(service.get_conflict_rules()) >= 15


def test_get_gap_rules_returns_minimum_15() -> None:
    service = _service()
    assert len(service.get_gap_rules()) >= 15


def test_each_disease_has_required_core_fields() -> None:
    service = _service()
    for disease in service.get_diseases():
        assert disease.key_symptoms
        assert disease.key_examinations
        assert disease.typical_progression


def test_query_by_symptom_is_effective() -> None:
    service = _service()
    matched = service.search_diseases_by_symptom("静止性震颤")
    assert any(item.disease_name == "帕金森病" for item in matched)


def test_get_diseases_api_returns_all_diseases() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.get("/api/v1/knowledge/diseases")
    assert response.status_code == 200
    payload = response.json()

    assert isinstance(payload, list)
    assert len(payload) >= 11


def test_get_diseases_by_category_api_returns_filtered_diseases() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.get("/api/v1/knowledge/diseases/degenerative")
    assert response.status_code == 200
    payload = response.json()

    assert isinstance(payload, list)
    assert len(payload) == 5
    assert all(item["category"] == "degenerative" for item in payload)
