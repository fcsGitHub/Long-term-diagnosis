from __future__ import annotations

import json
from typing import List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conflict import Conflict
from app.models.evidence import Evidence
from app.schemas.conflict import ConflictDetectionResponse
from app.schemas.evidence import MergedEvidence
from app.services.knowledge_base import KnowledgeBaseService, Rule
from app.services.llm_service import LLMServiceProtocol
from app.services.prompt_loader import PromptLoader


class ConflictDetectionService:
    def __init__(
        self,
        llm_service: LLMServiceProtocol,
        prompt_loader: PromptLoader,
        knowledge_base: KnowledgeBaseService,
        session: AsyncSession,
    ):
        self.llm_service = llm_service
        self.prompt_loader = prompt_loader
        self.knowledge_base = knowledge_base
        self.session = session

    async def detect_conflicts(
        self, patient_id: UUID, merged_evidence: List[MergedEvidence]
    ) -> List[Conflict]:
        if not merged_evidence:
            return []

        rules = self._get_conflict_rules()
        evidence_list = [item.model_dump(mode="json") for item in merged_evidence]
        conflict_rules = [rule.to_dict() if isinstance(rule, Rule) else rule for rule in rules]

        system_prompt, user_prompt = self.prompt_loader.render(
            "conflict_detection",
            patient_id=str(patient_id),
            evidence_list=json.dumps(evidence_list, ensure_ascii=False),
            conflict_rules=json.dumps(conflict_rules, ensure_ascii=False),
            current_evidence_json=json.dumps(evidence_list, ensure_ascii=False),
            historical_evidence_json=json.dumps(evidence_list, ensure_ascii=False),
            conflict_rules_json=json.dumps(conflict_rules, ensure_ascii=False),
        )

        result = await self.llm_service.complete(
            prompt=user_prompt,
            system_prompt=system_prompt,
            response_model=ConflictDetectionResponse,
        )

        evidence_map, fallback_id = await self._get_evidence_lookup(patient_id)
        if fallback_id is None:
            return []

        saved_conflicts: list[Conflict] = []
        for item in result.conflicts:
            evidence_a_id = evidence_map.get(item.evidence_a, fallback_id)
            evidence_b_id = evidence_map.get(item.evidence_b, fallback_id)
            explanation_payload = {
                "evidence_a": item.evidence_a,
                "evidence_b": item.evidence_b,
                "severity": item.severity,
                "explanation": item.explanation,
                "source_visits": item.source_visits,
            }
            conflict = Conflict(
                patient_id=patient_id,
                evidence_a_id=evidence_a_id,
                evidence_b_id=evidence_b_id,
                conflict_type=item.conflict_type,
                explanation=json.dumps(explanation_payload, ensure_ascii=False),
            )
            self.session.add(conflict)
            await self.session.flush()
            await self.session.refresh(conflict)
            setattr(conflict, "severity", item.severity)
            setattr(conflict, "evidence_a", item.evidence_a)
            setattr(conflict, "evidence_b", item.evidence_b)
            setattr(conflict, "source_visits", item.source_visits)
            saved_conflicts.append(conflict)
        return saved_conflicts

    def _get_conflict_rules(self) -> list[Rule] | list[dict]:
        if hasattr(self.knowledge_base, "get_rules"):
            return self.knowledge_base.get_rules("conflict")
        return self.knowledge_base.get_conflict_rules()

    async def _get_evidence_lookup(
        self, patient_id: UUID
    ) -> tuple[dict[str, UUID], UUID | None]:
        result = await self.session.execute(
            select(Evidence).where(Evidence.patient_id == patient_id)
        )
        evidences = list(result.scalars().all())
        if not evidences:
            return {}, None

        lookup: dict[str, UUID] = {}
        for evidence in evidences:
            lookup.setdefault(evidence.fact_text, evidence.id)
        return lookup, evidences[0].id
