"""Static asset checks for the /report-card/ page (scripts/report-card/).

These tests do not run a browser. They guard the integration contract with
build_site.py (placeholders and data attributes), the worker's use of the real
cmdproof.scan_text() API, privacy guarantees (no storage, network or unsafe DOM
sinks in the controller) and the absence of certification claims.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RC_DIR = ROOT / "scripts" / "report-card"
CONTENT = RC_DIR / "content.html"
CSS = RC_DIR / "report-card.css"
JS = RC_DIR / "report-card.js"
WORKER = RC_DIR / "worker.js"
README = RC_DIR / "README.md"

ALLOWED_PLACEHOLDERS = {
    "ROOT",
    "VERSION",
    "PYODIDE_VERSION",
    "PYODIDE_BASE",
    "WHEEL_URL",
    "WHEEL_AVAILABLE",
}

EXPECTED_ATTRS = {
    "id": "report-card-app",
    "data-root": "{{ROOT}}",
    "data-wheel-url": "{{WHEEL_URL}}",
    "data-wheel-available": "{{WHEEL_AVAILABLE}}",
    "data-worker-url": "{{ROOT}}/assets/report-card/worker.js",
    "data-pyodide-base": "{{PYODIDE_BASE}}",
    "data-pyodide-version": "{{PYODIDE_VERSION}}",
    "data-wheel-version": "{{VERSION}}",
    "data-action-ref": "MajidAsghariTabrizi/cmdproof@v{{VERSION}}",
}


class _RootParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[dict[str, str | None]] = []
        self.ids: set[str] = set()
        self.inline_handlers: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        mapping = {k.lower(): v for k, v in attrs}
        for key in mapping:
            if key.startswith("on"):
                self.inline_handlers.append(key)
        if mapping.get("id"):
            self.ids.add(str(mapping["id"]))
        if mapping.get("id") == "report-card-app":
            self.found.append(mapping)


def _read(path: Path) -> str:
    assert path.is_file(), f"missing asset: {path}"
    return path.read_text(encoding="utf-8")


def _codes(text: str) -> str:
    """Return lowercased text with markdown code fences neutralised for word checks."""
    return text.lower()


def test_report_card_files_exist() -> None:
    for name in ("content.html", "report-card.css", "report-card.js", "worker.js", "README.md"):
        assert (RC_DIR / name).is_file(), f"missing scripts/report-card/{name}"


def test_content_is_fragment_with_required_root_attributes() -> None:
    html = _read(CONTENT)
    assert not re.search(r"<\s*(!doctype|html|head|body|script|link)\b", html, re.I), (
        "content.html must be an HTML fragment without document-level tags"
    )
    parser = _RootParser()
    parser.feed(html)
    assert len(parser.found) == 1, "expected exactly one #report-card-app root element"
    attrs = parser.found[0]
    for key, value in EXPECTED_ATTRS.items():
        assert attrs.get(key) == value, f"root attribute {key!r} should be {value!r}, got {attrs.get(key)!r}"
    assert not parser.inline_handlers, f"inline event handlers are not allowed: {parser.inline_handlers}"
    # Interactive elements referenced by report-card.js must exist in the fragment.
    for required_id in (
        "rc-tab-paste", "rc-tab-files", "rc-tab-json",
        "rc-panel-paste", "rc-panel-files", "rc-panel-json",
        "rc-paste-text", "rc-paste-filename", "rc-file-input", "rc-folder-input",
        "rc-json-file", "rc-json-text", "rc-run", "rc-example", "rc-clear",
        "rc-progress", "rc-results", "rc-sr-status", "rc-engine-banner",
    ):
        assert required_id in parser.ids, f"missing element id {required_id!r}"


def test_content_placeholders_are_known_and_fully_replaceable() -> None:
    html = _read(CONTENT)
    matches = re.findall(r"\{\{([A-Z_]+)\}\}", html)
    assert matches, "content.html should use the build_site placeholders"
    assert set(matches) <= ALLOWED_PLACEHOLDERS, f"unknown placeholders: {set(matches) - ALLOWED_PLACEHOLDERS}"
    assert set(matches) == ALLOWED_PLACEHOLDERS, "expected every supported placeholder to be exercised"
    # Every literal "{{" must be part of a known placeholder (build_site rejects leftovers).
    assert html.count("{{") == len(matches), "stray '{{' found outside supported placeholders"
    assert html.count("}}") == len(matches), "stray '}}' found outside supported placeholders"
    rendered = html
    for name in ALLOWED_PLACEHOLDERS:
        rendered = rendered.replace("{{" + name + "}}", f"<{name.lower()}>")
    assert "{{" not in rendered
    assert "{{" not in rendered.replace("&#123;&#123;", "")
    # Links to site routes use the relative root placeholder.
    assert 'href="{{ROOT}}/github-actions/"' in html
    assert 'href="{{ROOT}}/adoption/"' in html
    assert 'href="{{ROOT}}/limitations/"' in html


def test_content_privacy_and_limitation_copy() -> None:
    html = _read(CONTENT)
    low = html.lower()
    assert "privacy by design" in low
    assert "not a certification" in low  # "not a certification" wording
    assert "never executes" in low or "never run" in low or "never executed" in low
    assert "no accounts, cookies, local storage" in low
    assert "cdn.jsdelivr.net" in html
    assert "pyodide" in low
    assert "synthetic example" in low


def test_worker_calls_real_scan_text_api() -> None:
    worker = _read(WORKER)
    assert "loadPackage([\"pydantic\", \"packaging\", \"micropip\"])" in worker
    assert "micropip" in worker
    assert "deps=False" in worker
    assert "pyodide.mjs" in worker
    assert 'pyodideModule.loadPyodide({ indexURL: config.pyodideBase })' in worker
    assert "def _cp_scan_batch(items_json):" in worker
    assert "_rc_cmdproof.scan_text(text, filename=filename, policy='warn')" in worker
    assert "scan.model_dump(mode='json')" in worker
    assert "_cp_scan_batch(__cp_items_json)" in worker
    assert "hasattr(_rc_cmdproof, 'scan_text')" in worker
    assert "except Exception as exc" in worker
    assert "'ok': False" in worker
    assert "type: \"scan-result\"" in worker
    assert "except:" not in worker  # narrow except only, no bare except


def test_worker_has_no_logging_or_storage() -> None:
    worker = _read(WORKER)
    for banned in (
        "console.log", "console.debug", "console.info", "console.warn", "console.error",
        "localStorage", "sessionStorage", "document.cookie", "indexedDB",
        "XMLHttpRequest", "fetch(", "eval(", "new Function", "importScripts",
    ):
        assert banned not in worker, f"worker.js must not use {banned!r}"


def test_controller_avoids_unsafe_dom_and_storage() -> None:
    js = _read(JS)
    for banned in (
        "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
        "eval(", "new Function", "setTimeout(\"", "setTimeout('",
        "localStorage", "sessionStorage", "document.cookie", "indexedDB",
        "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket",
        "console.", "gtag", "google-analytics", "URLSearchParams", "history.pushState",
        "location.search", "location.hash", "location.href",
    ):
        assert banned not in js, f"report-card.js must not use {banned!r}"
    assert "textContent" in js
    assert "createElement" in js
    assert "data-action-ref" in js
    assert "data-wheel-available" in js
    assert "cmdproof-report-card" in js
    assert "correctedCommand" in js
    assert "buildWorkflowYaml" in js
    assert "generateReportCardCanvas" in js


def test_controller_validation_and_export_features_present() -> None:
    js = _read(JS)
    # Real API call is performed only in the worker; the controller parses JSON with JSON.parse.
    assert "JSON.parse" in js
    assert "MAX_FILE_BYTES" in js and "150 * 1024" in js
    assert "MAX_FILES" in js and "8" in js
    assert "data-pyodide-base" in js
    assert "new Worker(config.workerUrl, { type: \"module\" })" in js
    assert "cmdproof-report-card.md" in js
    assert "cmdproof-report-card.json" in js
    assert "cmdproof-report-card.png" in js
    assert "cmdproof.yml" in js
    assert "policy: warn" in js
    assert "changed-only: true" in js
    assert "pull-requests: write" in js
    # Privacy: no command/input text written back to the address bar or storage APIs.
    assert "navigator.clipboard" in js
    assert "toBlob" in js
    assert "schema_version" in js


def test_css_is_self_contained_and_respects_reduced_motion() -> None:
    css = _read(CSS)
    low = css.lower()
    assert "@import" not in low
    assert "url(" not in low
    assert "http://" not in low and "https://" not in low
    assert "prefers-reduced-motion" in low
    assert "focus-visible" in low
    assert "min-height: 44px" in low or "min-height:44px" in low
    assert ".rc-page" in css


def test_no_certification_claims_in_assets() -> None:
    for path in (CONTENT, JS, WORKER, CSS, README):
        text = _read(path)
        assert "certified" not in text.lower(), f"{path.name} must not claim anything is certified"
    content_low = _read(CONTENT).lower()
    assert "not a certification" in content_low
    js_low = _read(JS).lower()
    assert "not a certification" in js_low
    readme_low = _read(README).lower()
    assert "not a certification" in readme_low
    assert "never executes" in readme_low or "never executed" in readme_low
    assert "render_app_html" in _read(README)


def test_readme_documents_worker_protocol_and_limits() -> None:
    readme = _read(README)
    for needle in (
        "data-action-ref",
        "assets/playground/cmdproof-",
        "_cp_scan_batch",
        "scan_text",
        "policy: warn",
        "changed-only: true",
        "not a certification",
    ):
        assert needle in readme, f"README.md should document {needle!r}"
