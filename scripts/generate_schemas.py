#!/usr/bin/env python3
"""Generate JSON Schema files from the public Pydantic models."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cmdproof.corrections import CorrectionPlan  # noqa: E402
from cmdproof.models import CommandSpec, ScanResult, ValidationResult  # noqa: E402
from cmdproof.preflight.models import PreflightResult  # noqa: E402

SCHEMAS = ROOT / "schemas"


def dump(model, name: str) -> None:
    SCHEMAS.mkdir(parents=True, exist_ok=True)
    schema = model.model_json_schema()
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://github.com/MajidAsghariTabrizi/cmdproof/schemas/{name}",
        **schema,
    }
    (SCHEMAS / name).write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", SCHEMAS / name)


if __name__ == "__main__":
    dump(ValidationResult, "validation-result.schema.json")
    dump(CommandSpec, "command-spec.schema.json")
    dump(ScanResult, "scan-result.schema.json")
    dump(CorrectionPlan, "correction-plan.schema.json")
    dump(PreflightResult, "execution-preflight.schema.json")
