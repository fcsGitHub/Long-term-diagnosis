from __future__ import annotations

import json
from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.evidence import MergedEvidence
from app.schemas.exam_recommendation import (
    ExamRationaleResponse,
    ExamRecommendationItem,
)
from app.services.knowledge_base import KnowledgeBaseService, Rule
from app.services.llm_service import LLMServiceProtocol
from app.services.prompt_loader import PromptLoader

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


class ExamRecommendationService:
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

    async def get_recommendations(
        self, patient_id: UUID, merged_evidence: List[MergedEvidence]
    ) -> List[ExamRecommendationItem]:
        if not merged_evidence:
            return []

        rules = self.knowledge_base.get_common_checks()
        performed_keywords = self._extract_performed_keywords(merged_evidence)

        candidate_items: List[ExamRecommendationItem] = []
        for rule in rules:
            if self._is_already_performed(rule, performed_keywords):
                continue

            priority = self._determine_priority(rule)
            related_evidence = self._find_related_evidence(rule, merged_evidence)

            candidate_items.append(
                ExamRecommendationItem(
                    exam_name=rule.description,
                    priority=priority,
                    trigger_rationale="",
                    related_gaps=rule.applies_to,
                    related_evidence=related_evidence,
                )
            )

        if not candidate_items:
            return []

        candidate_items = await self._generate_rationale(
            patient_id, merged_evidence, candidate_items
        )

        candidate_items.sort(key=lambda item: PRIORITY_ORDER.get(item.priority, 99))
        return candidate_items

    def _extract_performed_keywords(
        self, merged_evidence: List[MergedEvidence]
    ) -> set[str]:
        keywords: set[str] = set()
        for ev in merged_evidence:
            keywords.add(ev.category.lower())
            keywords.add(ev.fact_text.lower())
            for visit_ref in ev.source_visits:
                keywords.add(visit_ref.source_text.lower())
        return keywords

    def _is_already_performed(self, rule: Rule, performed_keywords: set[str]) -> bool:
        desc_lower = rule.description.lower()
        for keyword in performed_keywords:
            if len(keyword) >= 3 and keyword in desc_lower:
                return True
            if len(keyword) >= 3 and desc_lower in keyword:
                return True
        return False

    def _determine_priority(self, rule: Rule) -> str:
        # applies_to: ["all"] → universal safety check → high
        if "all" in [a.lower() for a in rule.applies_to]:
            return "high"

        # applies_to > 2 diseases → cross-diagnosis relevance → medium
        if len(rule.applies_to) > 2:
            return "medium"

        return "low"

    def _find_related_evidence(
        self, rule: Rule, merged_evidence: List[MergedEvidence]
    ) -> List[str]:
        related: List[str] = []
        for ev in merged_evidence:
            for disease in rule.applies_to:
                disease_lower = disease.lower()
                if (
                    disease_lower in ev.fact_text.lower()
                    or disease_lower in ev.category.lower()
                ):
                    related.append(ev.fact_text)
                    break
        return related

    async def _generate_rationale(
        self,
        patient_id: UUID,
        merged_evidence: List[MergedEvidence],
        candidates: List[ExamRecommendationItem],
    ) -> List[ExamRecommendationItem]:
        evidence_list = [item.model_dump(mode="json") for item in merged_evidence]

        system_prompt, user_prompt = self.prompt_loader.render(
            "exam_recommendation",
            evidence_json=json.dumps(evidence_list, ensure_ascii=False),
            candidate_diseases_json=json.dumps(
                list({d for c in candidates for d in c.related_gaps}),
                ensure_ascii=False,
            ),
            completed_exams_json=json.dumps([], ensure_ascii=False),
            red_flags_json=json.dumps([], ensure_ascii=False),
        )

        result: ExamRationaleResponse = await self.llm_service.complete(
            prompt=user_prompt,
            system_prompt=system_prompt,
            response_model=ExamRationaleResponse,
        )

        llm_map: dict[str, str] = {}
        for item in result.recommendations:
            llm_map[item.exam_name] = item.trigger_rationale

        updated: List[ExamRecommendationItem] = []
        for candidate in candidates:
            rationale = llm_map.get(candidate.exam_name, "")
            if not rationale:
                rationale = f"基于患者现有证据，建议完善{candidate.exam_name}"
            updated.append(
                candidate.model_copy(update={"trigger_rationale": rationale})
            )
        return updated
