from __future__ import annotations

from pathlib import Path

from .config import PROMPTS_DIR


PROMPT_IDS = {
    "creature_extractor": "creature_extractor.v0.1",
    "fusion_alchemist": "fusion_alchemist.v0.1",
    "skeptic_agent": "skeptic_agent.v0.1",
}


def load_prompt(name: str, prompts_dir: Path = PROMPTS_DIR) -> str:
    path = prompts_dir / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt not found: {path}")
    return path.read_text(encoding="utf-8")
