from __future__ import annotations

import json
from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_result import AnalysisResult
from app.models.question import Question
from app.repositories.question_repository import QuestionRepository
from app.schemas.conflict import ConflictItem
from app.schemas.missing_info import GapItem
from app.schemas.question import QuestionGenerationResponse
from app.services.llm_service import LLMServiceProtocol
from app.services.prompt_loader import PromptLoader


class QuestionGenerationService:
    def __init__(
        self,
        llm_service: LLMServiceProtocol,
        prompt_loader: PromptLoader,
        question_repo: QuestionRepository,
        session: AsyncSession,
    ):
        self.llm_service = llm_service
        self.prompt_loader = prompt_loader
        self.question_repo = question_repo
        self.session = session

    async def generate_questions(
        self,
        patient_id: UUID,
        gaps: List[GapItem],
        conflicts: List[ConflictItem],
    ) -> List[Question]:
        if not gaps and not conflicts:
            return []

        gaps_payload = [gap.model_dump(mode="json") for gap in gaps]
        conflicts_payload = [conflict.model_dump(mode="json") for conflict in conflicts]

        system_prompt, user_prompt = self.prompt_loader.render(
            "question_generation",
            patient_id=str(patient_id),
            gaps_json=json.dumps(gaps_payload, ensure_ascii=False),
            conflicts_json=json.dumps(conflicts_payload, ensure_ascii=False),
            evidence_json="[]",
            missing_items_json=json.dumps(gaps_payload, ensure_ascii=False),
            candidate_diseases_json="[]",
        )

        result = await self.llm_service.complete(
            prompt=user_prompt,
            system_prompt=system_prompt,
            response_model=QuestionGenerationResponse,
        )

        ordered_items = sorted(result.questions, key=lambda item: item.priority)[:15]
        if not ordered_items:
            return []

        analysis_result = AnalysisResult(
            patient_id=patient_id,
            analysis_type="question_generation",
            result_json={
                "gaps_count": len(gaps_payload),
                "conflicts_count": len(conflicts_payload),
                "question_count": len(ordered_items),
            },
        )
        self.session.add(analysis_result)
        await self.session.flush()

        saved_questions: list[Question] = []
        for item in ordered_items:
            question = Question(
                patient_id=patient_id,
                analysis_id=analysis_result.id,
                text=item.text,
                priority=item.priority,
                rationale=item.rationale,
                source_type=item.source_type,
                status="pending",
            )
            saved_questions.append(await self.question_repo.create(question))

        return saved_questions
