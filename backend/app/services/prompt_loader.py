from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import yaml
from jinja2 import Template


class PromptLoader:
    def __init__(self, prompts_dir: str | None = None):
        if prompts_dir is None:
            prompts_dir = str(Path(__file__).resolve().parents[2] / "prompts")
        self.prompts_dir = Path(prompts_dir)
        self._templates: Dict[str, dict] = {}

    def load_all(self) -> None:
        if not self.prompts_dir.exists():
            raise FileNotFoundError(
                f"Prompts directory does not exist: {self.prompts_dir}"
            )

        self._templates = {}
        paths = sorted(self.prompts_dir.glob("*.yaml")) + sorted(
            self.prompts_dir.glob("*.yml")
        )
        for path in paths:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if data is None:
                continue
            if not isinstance(data, dict):
                raise ValueError(f"Invalid prompt template format: {path}")
            name = str(data.get("name") or path.stem)
            self._templates[name] = data

    def render(self, template_name: str, **kwargs) -> Tuple[str, str]:
        template = self.get_template(template_name)
        system_prompt = Template(str(template["system_prompt"])).render(**kwargs)
        user_prompt = Template(str(template["user_prompt_template"])).render(**kwargs)
        return system_prompt, user_prompt

    def get_template(self, name: str) -> dict:
        if not self._templates:
            self.load_all()
        if name not in self._templates:
            raise KeyError(f"Prompt template not found: {name}")
        return self._templates[name]
