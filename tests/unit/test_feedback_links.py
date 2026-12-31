"""Mission 08 regression checks: working first-action anchors and feedback links.

The Report Card hero CTA once pointed at a missing fragment (#run-check), so the
primary button did nothing. These static checks guard that every in-page link on
the Report Card page resolves and that the post-result feedback link stays
voluntary, public-submission-warned and free of prefilled input.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT_CARD = ROOT / "scripts" / "report-card"
PLAYGROUND = ROOT / "scripts" / "playground"
CHALLENGE = ROOT / "scripts" / "challenge"
FEEDBACK_ISSUE = "https://github.com/MajidAsghariTabrizi/cmdproof/issues/22"
QUESTION = "What did you check, and what happened?"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing asset: {path}"
    return path.read_text(encoding="utf-8")


def test_report_card_in_page_links_resolve() -> None:
    html = _read(REPORT_CARD / "content.html")
    ids = set(re.findall(r'id="([^"]+)"', html))
    fragments = re.findall(r'href="#([^"]+)"', html)
    assert fragments, "expected at least one in-page anchor in report-card content"
    missing = sorted({frag for frag in fragments if frag not in ids})
    assert not missing, f"in-page anchors point to missing ids: {missing}"


def test_playground_feedback_link_is_hidden_until_result_and_unprefilled() -> None:
    html = _read(PLAYGROUND / "content.html")
    assert FEEDBACK_ISSUE in html
    tag = re.search(r'<p id="pg-feedback"[^>]*>', html)
    assert tag and "hidden" in tag.group(0), "playground feedback link must start hidden"
    block = re.search(r'<p id="pg-feedback"[^>]*>(.*?)</p>', html, re.S)
    assert block, "missing #pg-feedback block"
    inner = block.group(1)
    assert QUESTION in inner
    low = inner.lower()
    assert "public" in low and "prefilled" in low and "secrets" in low
    # No prefilled title/body query parameters, and nothing from the input is read into the URL.
    refs = re.findall(r'href="(https://github\.com/MajidAsghariTabrizi/cmdproof/issues/22[^"]*)"', html)
    assert refs == [FEEDBACK_ISSUE], f"feedback link must be the plain issue URL, got {refs}"

    js = _read(PLAYGROUND / "playground.js")
    assert 'document.getElementById("pg-feedback")' in js
    assert "feedbackEl.hidden = false" in js
    assert "feedbackEl.hidden = true" in js
    assert "URLSearchParams" in js  # presets only; own commands never enter the URL


def test_report_card_feedback_is_voluntary_public_and_unprefilled() -> None:
    js = _read(REPORT_CARD / "report-card.js")
    assert f'var FEEDBACK_URL = "{FEEDBACK_ISSUE}";' in js
    assert QUESTION in js
    assert "GitHub issues are public" in js
    assert "attached or prefilled" in js
    assert "article.appendChild(buildFeedbackSection());" in js
    assert 'link.setAttribute("target", "_blank")' in js
    assert "linkEl(FEEDBACK_URL," in js
    assert FEEDBACK_ISSUE + "?" not in js


def test_challenge_feedback_offered_in_standard_and_agent_results() -> None:
    js = _read(CHALLENGE / "challenge.js")
    assert f'var FEEDBACK_URL = "{FEEDBACK_ISSUE}";' in js
    assert QUESTION in js
    assert "GitHub issues are public" in js
    assert "attached or prefilled" in js
    assert "function buildFeedbackCard()" in js
    assert js.count("wrap.appendChild(buildFeedbackCard());") == 2, (
        "feedback card should appear in both standard and Bring Your Own Agent results"
    )
    assert FEEDBACK_ISSUE + "?" not in js
