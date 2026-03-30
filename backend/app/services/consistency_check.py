from __future__ import annotations

import json
from collections import defaultdict
from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.consistency import ConsistencyCheckResponse, ConsistencyItem
from app.schemas.evidence import MergedEvidence
from app.services.llm_service import LLMServiceProtocol
from app.services.prompt_loader import PromptLoader


class ConsistencyCheckService:
    def __init__(
        self,
        llm_service: LLMServiceProtocol,
        prompt_loader: PromptLoader,
        session: AsyncSession,
    ):
        self.llm_service = llm_service
        self.prompt_loader = prompt_loader
        self.session = session

    async def check_consistency(
        self, patient_id: UUID, merged_evidence: List[MergedEvidence]
    ) -> List[ConsistencyItem]:
        if len(merged_evidence) < 2:
            return []

        evidence_timeline = self._build_evidence_timeline(merged_evidence)

        system_prompt, user_prompt = self.prompt_loader.render(
            "consistency_check",
            patient_id=str(patient_id),
            evidence_timeline=json.dumps(evidence_timeline, ensure_ascii=False),
            historical_conclusions_json=json.dumps(
                evidence_timeline.get("historical", []), ensure_ascii=False
            ),
            current_conclusions_json=json.dumps(
                evidence_timeline.get("current", []), ensure_ascii=False
            ),
            supporting_evidence_json=json.dumps(
                evidence_timeline.get("all_evidence", []), ensure_ascii=False
            ),
            progression_rules_json=json.dumps([], ensure_ascii=False),
        )

        result = await self.llm_service.complete(
            prompt=user_prompt,
            system_prompt=system_prompt,
            response_model=ConsistencyCheckResponse,
        )

        return result.consistency_items

    def _build_evidence_timeline(
        self, merged_evidence: List[MergedEvidence]
    ) -> dict:
        by_category: dict[str, list[dict]] = defaultdict(list)
        all_evidence: list[dict] = []

        for item in merged_evidence:
            entry = {
                "fact_text": item.fact_text,
                "category": item.category,
                "confidence": item.confidence,
                "source_visits": [
                    {
                        "visit_id": str(v.visit_id),
                        "visit_date": str(v.visit_date),
                        "source_text": v.source_text,
                    }
                    for v in item.source_visits
                ],
            }
            by_category[item.category].append(entry)
            all_evidence.append(entry)

        historical = all_evidence[:-1] if len(all_evidence) > 1 else []
        current = [all_evidence[-1]] if all_evidence else []

        return {
            "by_category": dict(by_category),
            "all_evidence": all_evidence,
            "historical": historical,
            "current": current,
        }
