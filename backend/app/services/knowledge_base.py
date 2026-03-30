from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

import yaml


@dataclass
class DiseaseInfo:
    disease_name: str
    aliases: List[str]
    icd_code: str
    key_symptoms: List[dict]
    key_examinations: List[dict]
    typical_progression: dict
    differential_diagnoses: List[dict]
    red_flags: List[str]
    follow_up_focus: List[str]
    category: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Rule:
    id: str
    type: str
    description: str
    applies_to: List[str]

    def to_dict(self) -> dict:
        return asdict(self)


class KnowledgeBaseService:
    def __init__(self, knowledge_dir: str = None):
        if knowledge_dir is None:
            knowledge_dir = Path(__file__).parent.parent.parent.parent / "knowledge"
        self.knowledge_dir = Path(knowledge_dir)
        self._diseases: Dict[str, List[DiseaseInfo]] = {}
        self._conflict_rules: List[Rule] = []
        self._gap_rules: List[Rule] = []
        self._common_checks: List[Rule] = []
        self._loaded = False

    def load(self) -> None:
        for category in ["degenerative", "demyelinating", "motor_neuron"]:
            path = self.knowledge_dir / "diseases" / f"{category}.yaml"
            data = self._read_yaml(path)
            self._diseases[category] = [
                DiseaseInfo(**disease, category=category)
                for disease in data.get("diseases", [])
            ]

        self._conflict_rules = self._load_rules(
            self.knowledge_dir / "rules" / "conflict_rules.yaml"
        )
        self._gap_rules = self._load_rules(
            self.knowledge_dir / "rules" / "gap_rules.yaml"
        )
        self._common_checks = self._load_rules(
            self.knowledge_dir / "rules" / "common_checks.yaml"
        )
        self._loaded = True

    def get_diseases(self, category: str = None) -> List[DiseaseInfo]:
        self._ensure_loaded()
        if category is None:
            return [d for items in self._diseases.values() for d in items]

        if category not in self._diseases:
            return []
        return list(self._diseases[category])

    def get_disease_by_name(self, name: str) -> Optional[DiseaseInfo]:
        self._ensure_loaded()
        target = name.strip().lower()
        for disease in self.get_diseases():
            if disease.disease_name.lower() == target:
                return disease
            if any(alias.lower() == target for alias in disease.aliases):
                return disease
        return None

    def search_diseases_by_symptom(self, symptom_name: str) -> List[DiseaseInfo]:
        self._ensure_loaded()
        target = symptom_name.strip().lower()
        matched: List[DiseaseInfo] = []
        for disease in self.get_diseases():
            if any(
                target in str(symptom.get("name", "")).lower()
                for symptom in disease.key_symptoms
            ):
                matched.append(disease)
        return matched

    def get_conflict_rules(self, disease_name: str = None) -> List[Rule]:
        self._ensure_loaded()
        return self._filter_rules(self._conflict_rules, disease_name)

    def get_gap_rules(self, disease_name: str = None) -> List[Rule]:
        self._ensure_loaded()
        return self._filter_rules(self._gap_rules, disease_name)

    def get_common_checks(self) -> List[Rule]:
        self._ensure_loaded()
        return list(self._common_checks)

    def count_total_facts(self) -> int:
        self._ensure_loaded()
        disease_fact_count = 0
        for disease in self.get_diseases():
            disease_fact_count += len(disease.key_symptoms)
            disease_fact_count += len(disease.key_examinations)
            disease_fact_count += len(disease.typical_progression)
            disease_fact_count += len(disease.differential_diagnoses)
            disease_fact_count += len(disease.red_flags)
            disease_fact_count += len(disease.follow_up_focus)

        return (
            disease_fact_count
            + len(self._conflict_rules)
            + len(self._gap_rules)
            + len(self._common_checks)
        )

    def _read_yaml(self, path: Path) -> dict:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise ValueError(f"Invalid YAML format: {path}")
        return data

    def _load_rules(self, path: Path) -> List[Rule]:
        data = self._read_yaml(path)
        rules = []
        for item in data.get("rules", []):
            applies_to = item.get("applies_to") or ["all"]
            rules.append(
                Rule(
                    id=str(item.get("id", "")),
                    type=str(item.get("type", "")),
                    description=str(item.get("description", "")),
                    applies_to=[str(v) for v in applies_to],
                )
            )
        return rules

    def _filter_rules(self, rules: List[Rule], disease_name: str = None) -> List[Rule]:
        if disease_name is None:
            return list(rules)

        target = disease_name.strip().lower()
        filtered: List[Rule] = []
        for rule in rules:
            applies = [value.lower() for value in rule.applies_to]
            if "all" in applies or target in applies:
                filtered.append(rule)
        return filtered

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()
