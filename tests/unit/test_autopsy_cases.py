"""Tests for the Command Autopsy library (data, renderer, issue template)."""

from __future__ import annotations

import html
import importlib.util
import json
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote

import pytest

from cmdproof import validate_command

REPO_ROOT = Path(__file__).resolve().parents[2]
AUTOPSY_DIR = REPO_ROOT / "scripts" / "autopsy"
CASES_PATH = AUTOPSY_DIR / "cases.json"
RENDER_PATH = AUTOPSY_DIR / "render.py"
CSS_PATH = AUTOPSY_DIR / "autopsy.css"
TEMPLATE_PATH = REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / "autopsy_case.yml"
ISSUE_URL = "https://github.com/MajidAsghariTabrizi/cmdproof/issues/new?template=autopsy_case.yml"

ALLOWED_CATEGORIES = {"real_mistake", "cmdproof_false_positive"}
ALLOWED_UPSTREAM_STATUS = {"OPEN", "MERGED", "CLOSED", "UNKNOWN"}
REQUIRED_CASE_FIELDS = {
    "slug",
    "title",
    "category",
    "tool",
    "tool_version",
    "upstream",
    "source_urls",
    "attribution",
    "original_excerpt",
    "original_command",
    "why_it_happened",
    "syntax_explanation",
    "verified_correction",
    "evidence",
    "detection",
    "local_verification",
    "lesson",
    "share_path",
}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ISO_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _load_render():
    spec = importlib.util.spec_from_file_location("cmdproof_autopsy_render_tests", RENDER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def data() -> dict:
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def render():
    return _load_render()


@pytest.fixture(scope="module")
def pages(render) -> list[dict]:
    return render.get_pages()


def _findings_projection(findings: list[dict]) -> list[dict]:
    return [
        {
            "code": f.get("code"),
            "message": f.get("message"),
            "token": f.get("token"),
            "suggestion": f.get("suggestion"),
            "confidence": f.get("confidence"),
        }
        for f in findings
    ]


# ---------------------------------------------------------------------------
# Data schema and integrity
# ---------------------------------------------------------------------------


def test_cases_schema_and_counts(data: dict) -> None:
    assert data["schema_version"] == "1"
    assert ISO_UTC_RE.match(data["generated_at"])
    cases = data["cases"]
    assert isinstance(cases, list)
    assert len(cases) >= 6, "the library should have at least six high-quality cases"
    categories = {c["category"] for c in cases}
    assert categories <= ALLOWED_CATEGORIES
    assert sum(1 for c in cases if c["category"] == "real_mistake") >= 2
    assert sum(1 for c in cases if c["category"] == "cmdproof_false_positive") >= 1

    slugs = [c["slug"] for c in cases]
    assert len(slugs) == len(set(slugs)), "case slugs must be unique"
    for case in cases:
        assert SLUG_RE.match(case["slug"]), case["slug"]
        missing = REQUIRED_CASE_FIELDS - set(case)
        assert not missing, (case["slug"], missing)
        for key in (
            "title",
            "tool",
            "tool_version",
            "attribution",
            "original_excerpt",
            "original_command",
            "why_it_happened",
            "verified_correction",
            "lesson",
        ):
            assert isinstance(case[key], str) and case[key].strip(), (case["slug"], key)
        assert case["share_path"] == f"/autopsy/{case['slug']}/"
        assert isinstance(case["source_urls"], list) and case["source_urls"]
        for url in case["source_urls"]:
            assert url.startswith("https://"), (case["slug"], url)
        assert isinstance(case["evidence"], list) and case["evidence"]
        for ev in case["evidence"]:
            assert ev.get("label")
            if ev.get("url") is not None:
                assert ev["url"].startswith("https://"), (case["slug"], ev["url"])
        # Case-specific guidance: excerpts are short and sanitized.
        assert len(case["original_excerpt"].splitlines()) <= 10, case["slug"]
        assert len(case["original_excerpt"]) <= 600, case["slug"]

        upstream = case["upstream"]
        if case["category"] == "real_mistake":
            assert isinstance(upstream, dict), case["slug"]
            for key in ("repository", "ref", "url", "status", "checked_at", "note"):
                assert upstream.get(key), (case["slug"], key)
            assert upstream["url"].startswith("https://")
            assert upstream["status"] in ALLOWED_UPSTREAM_STATUS
            assert ISO_UTC_RE.match(upstream["checked_at"])
        else:
            assert upstream is None, "false-positive cases are not upstream defects"
            assert "CmdProof" in case["attribution"]


def test_issue_template_exists_and_is_valid_yaml() -> None:
    text = TEMPLATE_PATH.read_text(encoding="utf-8")
    assert 'title: "[autopsy] "' in text
    assert "sanitized" in text.lower()
    assert "private shell history" in text.lower()

    try:
        import yaml  # type: ignore
    except ImportError:
        yaml = None

    if yaml is not None:
        parsed = yaml.safe_load(text)
        assert isinstance(parsed, dict)
        assert parsed["name"] == "Command autopsy case"
        assert parsed["description"]
        assert parsed["title"] == "[autopsy] "
        labels = parsed.get("labels", [])
        assert isinstance(labels, list)
        # Only use labels that exist in the repository (documentation or bug).
        assert set(labels) <= {"documentation", "bug"}
        assert parsed["body"] and isinstance(parsed["body"], list)
        by_id = {b.get("id"): b for b in parsed["body"] if b.get("id")}
        for required_id in ("category", "original", "tool", "expected", "sanitized"):
            assert required_id in by_id, required_id
        for required_id in ("category", "original", "tool", "expected"):
            assert by_id[required_id].get("validations", {}).get("required") is True, required_id
        confirmations = by_id["sanitized"]["attributes"]["options"]
        assert confirmations and all(opt.get("required") is True for opt in confirmations)
        assert any("no private shell history" in opt["label"].lower() for opt in confirmations)
    else:
        # Fallback structural checks when PyYAML is not installed.
        assert "name: Command autopsy case" in text
        for required_id in ("id: category", "id: original", "id: tool", "id: expected", "id: sanitized"):
            assert required_id in text
        assert "type: checkboxes" in text
        assert "required: true" in text


# ---------------------------------------------------------------------------
# Recorded verification matches the actual validator
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case_slug", [c["slug"] for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]])
def test_local_verification_matches_validator(data: dict, case_slug: str) -> None:
    case = next(c for c in data["cases"] if c["slug"] == case_slug)
    local = case["local_verification"]
    command = local["command"]
    assert isinstance(command, str) and command

    result = validate_command(command)
    assert result.status.value == local["status"], (case_slug, result.status.value, local["status"])
    assert [f.code.value for f in result.findings] == [f["code"] for f in local["findings"]], case_slug
    assert _findings_projection(
        [
            {
                "code": f.code.value,
                "message": f.message,
                "token": f.token,
                "suggestion": f.suggestion,
                "confidence": f.confidence.value,
            }
            for f in result.findings
        ]
    ) == _findings_projection(local["findings"]), case_slug

    det3 = case["detection"]["v0_3_0"]
    assert det3["command"] == command
    assert det3["status"] == local["status"]
    assert ISO_UTC_RE.match(det3["checked_at"])
    assert [f["code"] for f in det3["findings"]] == [f["code"] for f in local["findings"]]
    # local_verification documents the actual current run, not a stale copy.
    assert "actual" in local["source"].lower()


@pytest.mark.parametrize("case_slug", [c["slug"] for c in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]])
def test_correction_checks_match_validator(data: dict, case_slug: str) -> None:
    case = next(c for c in data["cases"] if c["slug"] == case_slug)
    for check in case.get("correction_checks", []):
        assert check["command"].strip()
        result = validate_command(check["command"])
        assert result.status.value == check["status"], (case_slug, check, result.status.value, [f.code.value for f in result.findings])
    # The v0.2.0 result is either recorded with a citation or explicitly NOT_RECORDED.
    det2 = case["detection"]["v0_2_0"]
    assert det2["status"]
    if det2["status"] == "NOT_RECORDED":
        assert not det2.get("evidence_path")
        assert det2.get("note")
    else:
        assert det2.get("evidence_path")
        assert det2.get("codes"), case_slug


def test_detection_requires_upstream_checked_at_for_real_mistakes(data: dict) -> None:
    for case in data["cases"]:
        if case["category"] == "real_mistake":
            assert case["upstream"]["status"] in ALLOWED_UPSTREAM_STATUS
            assert case["upstream"]["checked_at"] == "2026-12-31T20:51:55Z"


# ---------------------------------------------------------------------------
# Renderer output
# ---------------------------------------------------------------------------


def test_render_pages_shape(data: dict, pages: list[dict]) -> None:
    assert isinstance(pages, list) and len(pages) == len(data["cases"]) + 1
    slugs = [p["slug"] for p in pages]
    assert slugs[0] == "autopsy"
    assert len(slugs) == len(set(slugs))
    expected = ["autopsy"] + [f"autopsy/{c['slug']}" for c in data["cases"]]
    assert slugs == expected
    for page in pages:
        assert set(page) >= {"slug", "title", "description", "body_html"}
        assert page["title"].strip() and page["description"].strip()
        assert isinstance(page["body_html"], str) and page["body_html"].strip()


def test_render_escapes_content_and_has_no_scripts(data: dict, pages: list[dict], render) -> None:
    by_slug = {p["slug"]: p for p in pages}
    for page in pages:
        body = page["body_html"]
        lowered = body.lower()
        for forbidden in ("html", "head", "body", "link", "script", "iframe", "object", "style"):
            assert not re.search(rf"<{forbidden}[\s>]", lowered), (page["slug"], f"<{forbidden}>")
        assert "onclick=" not in lowered and "onerror=" not in lowered

    for case in data["cases"]:
        body = by_slug[f"autopsy/{case['slug']}"]["body_html"]
        assert html.escape(case["title"]) in body
        assert html.escape(case["original_excerpt"]) in body
        assert html.escape(case["original_command"]) in body
        assert render._rich(case["why_it_happened"]) in body
        assert render._rich(case["lesson"]) in body
        # Raw unescaped excerpt must not leak into the HTML.
        if "<" in case["original_excerpt"]:
            assert case["original_excerpt"] not in body

    index_body = by_slug["autopsy"]["body_html"]
    assert html.escape(data["index"]["lead"]) in index_body
    assert ISSUE_URL in index_body
    assert "Sanitized examples only" in index_body
    assert "CmdProof&#x27;s own false positives" in index_body or "CmdProof's own false positives" in index_body


def test_render_relative_links_resolve(pages: list[dict], data: dict, render) -> None:
    all_slugs = set(render.SITE_SLUGS) | {"autopsy"} | {f"autopsy/{c['slug']}" for c in data["cases"]}
    rendered_slugs = {p["slug"] for p in pages}
    for page in pages:
        slug = page["slug"]
        if slug == "autopsy":
            page_dir = "/autopsy/"
            depth = 1
        else:
            page_dir = f"/{slug}/"
            depth = 2
        body = page["body_html"]
        hrefs = re.findall(r'(?:href|src)="([^"]+)"', body)
        assert hrefs
        for href in hrefs:
            href = html.unescape(href)
            if href.startswith(("http://", "https://", "mailto:", "data:", "#", "//")):
                continue
            assert not href.startswith("/"), f"absolute internal link in {slug}: {href}"
            # Fixed preset links use ?try=<preset-id>; the site link checker
            # strips query strings and the playbook only accepts fixed IDs.
            path = unquote(href.split("#", 1)[0].split("?", 1)[0])
            assert path, (slug, href)
            assert path.endswith("/"), f"internal link should point at a directory: {slug} -> {href}"
            resolved = posixpath.normpath(posixpath.join(page_dir, path)).lstrip("/")
            assert resolved in all_slugs, f"unresolved link in {slug}: {href} -> {resolved}"
            assert resolved in rendered_slugs or resolved in render.SITE_SLUGS, resolved
        # Depth check: index uses ../, case pages use ../../ for site pages.
        for href in hrefs:
            href = html.unescape(href)
            if href.startswith(("http://", "https://", "mailto:", "data:", "#", "//")):
                continue
            if depth == 1 and href.startswith("../../"):
                pytest.fail(f"index page link climbs too far: {href}")
            if depth == 2 and href.startswith("../../../"):
                pytest.fail(f"case page link climbs too far: {href}")


def test_render_preset_links_and_contribution(data: dict, pages: list[dict]) -> None:
    by_slug = {p["slug"]: p for p in pages}
    index_body = by_slug["autopsy"]["body_html"]
    for case in data["cases"]:
        preset = case.get("playground_preset")
        body = by_slug[f"autopsy/{case['slug']}"]["body_html"]
        if preset:
            pid = preset["id"]
            assert SLUG_RE.match(pid)
            assert preset["command"].strip()
            # Both accepted playground preset link styles are fine; our renderer
            # uses the fragment form so the site link checker passes without a
            # build_site.py change.
            assert re.search(rf'(\.\./)+(playground/)(\?try=|#try=){re.escape(pid)}', body), case["slug"]
            assert re.search(rf'playground/(\?try=|#try=){re.escape(pid)}', index_body), case["slug"]
            assert html.escape(pid) in body
        else:
            assert f'href="../../playground/"' in body
            assert "Open the playground and paste this command" in body
    assert "Submit a command that fooled you" in index_body
    assert "CmdProof&#x27;s own false positives" in index_body or "CmdProof's own false positives" in index_body
    for case in data["cases"]:
        if case["category"] == "cmdproof_false_positive":
            assert "CmdProof false positive" in by_slug[f"autopsy/{case['slug']}"]["body_html"]


def test_render_text_only_helpers() -> None:
    render = _load_render()
    assert render._esc("<script>alert('x')</script>") == "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;"
    assert render._esc(None) == ""
    assert (
        render._rich("Use `git show --no-stat` <script>")
        == "Use <code>git show --no-stat</code> &lt;script&gt;"
    )
    assert render._rich("plain prose") == "plain prose"


def test_autopsy_css_exists_and_is_scoped() -> None:
    css = CSS_PATH.read_text(encoding="utf-8")
    assert ".autopsy" in css
    # No global element overrides outside the autopsy scope.
    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for match in re.finditer(r"(^|})\s*([^@{}]+)\{", stripped):
        selectors = [s.strip() for s in match.group(2).split(",") if s.strip()]
        for selector in selectors:
            assert selector.startswith((".autopsy", "a.autopsy")), selector
