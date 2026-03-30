from __future__ import annotations

# ruff: noqa: I001

from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evidence import Evidence
from app.models.visit import Visit
from app.repositories.evidence_repository import EvidenceRepository
from app.schemas.evidence import EvidenceExtractionResponse
from app.services.llm_service import LLMServiceProtocol
from app.services.prompt_loader import PromptLoader


CONFIDENCE_MAP = {"high": 0.9, "medium": 0.6, "low": 0.3}


class EvidenceExtractionService:
    def __init__(
        self,
        llm_service: LLMServiceProtocol,
        prompt_loader: PromptLoader,
        evidence_repo: EvidenceRepository,
        session: AsyncSession,
    ):
        self.llm_service = llm_service
        self.prompt_loader = prompt_loader
        self.evidence_repo = evidence_repo
        self.session = session

    async def extract_from_visit(
        self, patient_id: UUID, visit: Visit
    ) -> List[Evidence]:
        system_prompt, user_prompt = self.prompt_loader.render(
            "evidence_extraction",
            patient_id=str(patient_id),
            visit_date=str(visit.visit_date),
            chief_complaint=visit.chief_complaint or "",
            present_illness=visit.present_illness or "",
            neurological_exam=visit.neurological_exam or "",
            examination_results="",
        )

        result = await self.llm_service.complete(
            prompt=user_prompt,
            system_prompt=system_prompt,
            response_model=EvidenceExtractionResponse,
        )

        evidences: List[Evidence] = []
        for item in result.evidence_items:
            evidence = Evidence(
                patient_id=patient_id,
                visit_id=visit.id,
                fact_text=item.fact,
                category=item.category,
                confidence=CONFIDENCE_MAP[item.confidence],
                source_text=item.source_text,
            )
            evidences.append(await self.evidence_repo.create(evidence))
        return evidences

    async def extract_all_visits(
        self, patient_id: UUID, visits: List[Visit]
    ) -> List[Evidence]:
        all_evidence: List[Evidence] = []
        for visit in visits:
            evidence = await self.extract_from_visit(patient_id, visit)
            all_evidence.extend(evidence)
        return all_evidence
