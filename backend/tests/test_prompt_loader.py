from __future__ import annotations

from pathlib import Path

from app.services.prompt_loader import PromptLoader


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _prompts_dir() -> Path:
    return _repo_root() / "backend" / "prompts"


def test_all_six_prompt_templates_load() -> None:
    loader = PromptLoader(prompts_dir=str(_prompts_dir()))
    loader.load_all()

    names = {
        "evidence_extraction",
        "conflict_detection",
        "missing_info",
        "question_generation",
        "exam_recommendation",
        "consistency_check",
    }

    assert names <= set(loader._templates.keys())


def test_template_variable_substitution_works() -> None:
    loader = PromptLoader(prompts_dir=str(_prompts_dir()))
    loader.load_all()

    system_prompt, user_prompt = loader.render(
        "evidence_extraction",
        patient_id="P-001",
        visit_date="2026-03-30",
        chief_complaint="手抖 2 年",
        present_illness="近半年加重",
        neurological_exam="齿轮样强直",
        examination_results="头颅MRI未见明显异常",
    )

    assert "神经内科" in system_prompt
    assert "P-001" in user_prompt
    assert "手抖 2 年" in user_prompt
    assert "齿轮样强直" in user_prompt


def test_each_template_has_required_fields() -> None:
    loader = PromptLoader(prompts_dir=str(_prompts_dir()))
    loader.load_all()

    for name in [
        "evidence_extraction",
        "conflict_detection",
        "missing_info",
        "question_generation",
        "exam_recommendation",
        "consistency_check",
    ]:
        template = loader.get_template(name)
        assert "system_prompt" in template
        assert "user_prompt_template" in template
        assert "response_schema" in template
