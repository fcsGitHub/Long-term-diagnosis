from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from typing import Iterable, List

from app.models.evidence import Evidence
from app.schemas.evidence import MergedEvidence, VisitRef


class EvidenceMergeService:
    def merge_evidence(self, evidences: List[Evidence]) -> List[MergedEvidence]:
        grouped: dict[str, list[Evidence]] = defaultdict(list)
        for evidence in evidences:
            grouped[evidence.category].append(evidence)

        merged: list[MergedEvidence] = []
        for category, items in grouped.items():
            clusters: list[list[Evidence]] = []
            for item in sorted(items, key=self._sort_key):
                target_cluster = self._find_cluster(clusters, item)
                if target_cluster is None:
                    clusters.append([item])
                else:
                    target_cluster.append(item)

            for cluster in clusters:
                merged.append(self._build_merged_item(cluster, category))

        return sorted(merged, key=lambda item: (item.category, item.fact_text))

    def _find_cluster(
        self, clusters: list[list[Evidence]], item: Evidence
    ) -> list[Evidence] | None:
        for cluster in clusters:
            has_cross_visit_match = False
            for existing in cluster:
                if existing.visit_id == item.visit_id:
                    continue
                if self._similarity(existing.fact_text, item.fact_text) > 0.5:
                    has_cross_visit_match = True
                    break
            if has_cross_visit_match:
                return cluster
        return None

    def _build_merged_item(
        self, cluster: list[Evidence], category: str
    ) -> MergedEvidence:
        ordered = sorted(cluster, key=self._sort_key)
        fact_text = ordered[0].fact_text
        confidence = max(item.confidence for item in ordered)
        source_visits = [
            VisitRef(
                visit_id=item.visit_id,
                visit_date=self._visit_date(item),
                source_text=item.source_text,
            )
            for item in ordered
        ]
        evolution_note = self._build_evolution_note(ordered)
        return MergedEvidence(
            fact_text=fact_text,
            category=category,
            confidence=confidence,
            source_visits=source_visits,
            evolution_note=evolution_note,
            ai_generated=True,
        )

    def _similarity(self, a: str, b: str) -> float:
        a_tokens = self._keywords(a)
        b_tokens = self._keywords(b)
        if not a_tokens or not b_tokens:
            return 0.0
        overlap = len(a_tokens & b_tokens)
        return overlap / max(len(a_tokens), len(b_tokens))

    def _keywords(self, text: str) -> set[str]:
        normalized = re.sub(r"[^\w\u4e00-\u9fff]", "", text.lower())
        if not normalized:
            return set()
        tokens = set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", normalized))
        if len(normalized) >= 2:
            tokens.update(normalized[i : i + 2] for i in range(len(normalized) - 1))
        return tokens

    def _build_evolution_note(self, ordered: Iterable[Evidence]) -> str | None:
        items = list(ordered)
        if len(items) < 2:
            return None
        first_fact = items[0].fact_text.strip()
        last_fact = items[-1].fact_text.strip()
        if first_fact == last_fact:
            return None
        return f"证据随时间变化：{first_fact} → {last_fact}"

    def _visit_date(self, item: Evidence) -> date:
        value = getattr(item, "visit_date", None)
        if isinstance(value, date):
            return value
        return date.min

    def _sort_key(self, item: Evidence):
        return (self._visit_date(item), str(item.visit_id), item.fact_text)
