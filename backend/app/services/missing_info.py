from __future__ import annotations

import json
from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.evidence import MergedEvidence
from app.schemas.missing_info import GapItem, MissingInfoResponse
from app.services.knowledge_base import KnowledgeBaseService, Rule
from app.services.llm_service import LLMServiceProtocol
from app.services.prompt_loader import PromptLoader


class MissingInfoService:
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

    async def identify_gaps(
        self, patient_id: UUID, merged_evidence: List[MergedEvidence]
    ) -> List[GapItem]:
        if not merged_evidence:
            return []

        rules = self._get_gap_rules()
        evidence_list = [item.model_dump(mode="json") for item in merged_evidence]
        gap_rules = [
            rule.to_dict() if isinstance(rule, Rule) else rule for rule in rules
        ]

        system_prompt, user_prompt = self.prompt_loader.render(
            "missing_info",
            patient_id=str(patient_id),
            evidence_list=json.dumps(evidence_list, ensure_ascii=False),
            gap_rules=json.dumps(gap_rules, ensure_ascii=False),
            candidate_diseases_json="[]",
            evidence_json=json.dumps(evidence_list, ensure_ascii=False),
            gap_rules_json=json.dumps(gap_rules, ensure_ascii=False),
        )

        result = await self.llm_service.complete(
            prompt=user_prompt,
            system_prompt=system_prompt,
            response_model=MissingInfoResponse,
        )

        return result.gaps

    def _get_gap_rules(self) -> list[Rule] | list[dict]:
        if hasattr(self.knowledge_base, "get_rules"):
            return self.knowledge_base.get_rules("gap")
        return self.knowledge_base.get_gap_rules()
