from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from .models import JobSearchConfig


@dataclass(frozen=True)
class ConfigLoadResult:
    config: JobSearchConfig
    source: str
    warning: str | None = None


def parse_and_validate(text: str) -> JobSearchConfig:
    payload = yaml.safe_load(text)
    if not isinstance(payload, dict):
        raise ValueError("Configuration YAML must contain a mapping")
    try:
        return JobSearchConfig.model_validate(payload)
    except ValidationError as exc:
        raise ValueError(f"Invalid job search configuration: {exc}") from exc


def load_file(path: Path) -> ConfigLoadResult:
    """A search profile from a YAML/JSON file: for development, demos and tests. Production reads Career OS."""
    return ConfigLoadResult(parse_and_validate(Path(path).read_text(encoding="utf-8")), "file")
