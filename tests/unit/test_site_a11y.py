"""Accessibility regressions found during Mission 08 cold-start axe scans.

Static guards only (no browser): prose links must not rely on colour alone,
scrollable table/code regions must be keyboard-focusable, the playground
correction heading must not skip levels, and the primary button hover colour
must keep 4.5:1 contrast with white text.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_inline_prose_links_are_underlined_in_site_css() -> None:
    site_builder = _read("scripts/build_site.py")
    assert "main p a:not([class]),main li a:not([class]),main dd a:not([class]),main blockquote a:not([class]),main table a:not([class])" in site_builder
    assert "text-decoration:underline" in site_builder


def test_scrollable_report_card_regions_are_keyboard_focusable() -> None:
    js = _read("scripts/report-card/report-card.js")
    assert js.count('wrap.setAttribute("tabindex", "0")') == 2
    assert 'actionPre.setAttribute("tabindex", "0")' in js
    assert 'repoPre.setAttribute("tabindex", "0")' in js
    assert 'wrap.setAttribute("role", "region")' in js
    assert 'actionPre.setAttribute("role", "region")' in js
    assert 'repoPre.setAttribute("role", "region")' in js


def test_playground_correction_heading_is_h2_and_primary_hover_contrast_safe() -> None:
    js = _read("scripts/playground/playground.js")
    assert 'el("h2", "pg-correction-title", "Correction plan")' in js
    assert 'el("h3", "pg-correction-title"' not in js
    css = _read("scripts/playground/playground.css")
    assert ".pg-btn-primary:hover{background:#1a5fd6;border-color:#1a5fd6}" in css
    # White on #1a5fd6 is 5.75:1 (the old #388bfd was 3.34:1 and failed AA).
    assert ".pg-btn-primary{" in css and "background:#1f6feb" in css
