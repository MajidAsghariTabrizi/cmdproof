from __future__ import annotations

import json

from cmdproof import CorrectionPlan, build_correction
from cmdproof.corrections import replace_token
from cmdproof.models import Status


def test_build_correction_fixes_high_confidence_typo_and_revalidates() -> None:
    plan = build_correction("pytest --verbsoe")
    assert isinstance(plan, CorrectionPlan)
    assert plan.original_status == Status.INVALID
    assert plan.changed is True
    assert plan.corrected_command == "pytest --verbose"
    assert plan.corrected_status == Status.VALID
    assert plan.requires_review is False
    assert plan.remaining_findings == 0
    assert plan.original_command_executed is False
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.token == "--verbsoe"
    assert step.replacement == "--verbose"
    assert step.confidence.value == "high"
    assert step.validation_status == Status.VALID
    assert step.remaining_issue_count == 0
    assert step.evidence_reference == "specs/pytest/spec.json"
    assert "pytest 9.0.2" in step.reason
    assert plan.spec is not None and plan.spec.name == "pytest"


def test_build_correction_fixes_subcommand_typo() -> None:
    plan = build_correction('git comit -m "fix"')
    assert plan.changed is True
    assert plan.corrected_command == 'git commit -m "fix"'
    assert plan.corrected_status == Status.VALID
    assert plan.steps[0].token == "comit"
    assert plan.steps[0].replacement == "commit"


def test_build_correction_does_not_auto_apply_medium_confidence() -> None:
    plan = build_correction("pytest --verbo")
    assert plan.original_status == Status.INVALID
    assert plan.changed is False
    assert plan.corrected_command is None
    assert plan.corrected_status is None
    assert plan.requires_review is True
    assert plan.steps == []
    assert len(plan.options) == 1
    option = plan.options[0]
    assert option.applied is False
    assert option.requires_review is True
    assert option.replacement == "--verbose"
    assert option.confidence is not None and option.confidence.value == "medium"
    assert option.preview_command == "pytest --verbose"


def test_build_correction_valid_command_is_unchanged() -> None:
    plan = build_correction("pytest --verbose")
    assert plan.original_status == Status.VALID
    assert plan.changed is False
    assert plan.requires_review is False
    assert plan.steps == []
    assert plan.options == []
    assert plan.remaining_findings == 0


def test_build_correction_unknown_command_stays_unverified() -> None:
    plan = build_correction("mytool --fast")
    assert plan.original_status == Status.UNVERIFIED
    assert plan.changed is False
    assert plan.corrected_command is None
    assert plan.requires_review is False


def test_build_correction_reports_unfixable_findings_for_review() -> None:
    plan = build_correction("docker image --platform=linux/amd64 --force alpine")
    assert plan.original_status == Status.INVALID
    assert plan.changed is False
    assert plan.remaining_findings == 2
    assert plan.requires_review is True
    assert plan.options == []


def test_build_correction_is_json_serializable() -> None:
    plan = build_correction("kubectl get pods --namespce prod")
    data = json.loads(json.dumps(plan.model_dump(mode="json")))
    assert data["correction_schema"] == "cmdproof-correction-v1"
    assert data["corrected_command"] == "kubectl get pods --namespace prod"
    assert data["original_command_executed"] is False


def test_replace_token_boundary_preference() -> None:
    # The token is a suffix of another token first; the boundary-delimited
    # occurrence must win.
    assert replace_token("run --x-extra --x value", "--x", "--yes") == "run --x-extra --yes value"
    # A single unbounded occurrence is still replaced.
    assert replace_token("run --x=1", "--x", "--yes") == "run --yes=1"
    # Ambiguous occurrences without a unique boundary match are left alone.
    assert replace_token("--x --x", "--x", "--yes") is None
    # A boundary-delimited occurrence beats an embedded one.
    assert replace_token("cmd --x --x-extra", "--x", "--yes") == "cmd --yes --x-extra"
    assert replace_token("cmd", "--x", "--yes") is None
    assert replace_token("cmd --x", "--x", "--x") is None
