#!/usr/bin/env python3
"""Build the CmdProof documentation website as static HTML.

Sources are the repository Markdown files (plus site-src/*.md pages) rendered
with the `markdown` package. Output goes to site/ (gitignored) and is deployed
by .github/workflows/docs.yml to GitHub Pages.

Features: canonical URLs, descriptions, Open Graph/Twitter metadata, sitemap,
robots.txt, client-side search index, copy buttons, accessible responsive
layout, and a broken-internal-link check that fails the build.

Usage: python scripts/build_site.py [--out site]
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import importlib.util
import json
import posixpath
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
SITE_BASE = "https://majidasgharitabrizi.github.io/cmdproof/"
REPO_URL = "https://github.com/MajidAsghariTabrizi/cmdproof"
GITHUB_BLOB = f"{REPO_URL}/blob/main/"
GITHUB_TREE = f"{REPO_URL}/tree/main/"

# Public reliability dashboard (/reliability/): generated from versioned JSON data.
RELIABILITY_SLUG = "reliability"
RELIABILITY_DIR = ROOT / "research" / "reliability"

# Interactive playground (/playground/): real CmdProof Python engine via Pyodide.
PLAYGROUND_SLUG = "playground"
PLAYGROUND_SRC_DIR = ROOT / "scripts" / "playground"
PLAYGROUND_STATIC_FILES = ("playground.css", "playground.js", "worker.js")
PLAYGROUND_PYODIDE_VERSION = "314.0.8"
PLAYGROUND_PYODIDE_BASE = f"https://cdn.jsdelivr.net/pyodide/v{PLAYGROUND_PYODIDE_VERSION}/full/"
PLAYGROUND_TOC = (
    '<details class="toc"><summary>On this page</summary><ul>'
    '<li><a href="#try-it">Try it</a></li>'
    '<li><a href="#install">Take CmdProof with you</a></li>'
    '<li><a href="#how-it-works">How it works, privacy and limits</a></li>'
    "</ul></details>"
)

# Mission 07 app pages: challenge (3 routes), report card, autopsy, knowledge.
CHALLENGE_SRC_DIR = ROOT / "scripts" / "challenge"
CHALLENGE_PAGES = {
    "challenge": (
        "scripts/challenge/index.html",
        "Challenge",
        "How well do you really know the terminal? 10 commands, 60 seconds, no terminal — plus a daily challenge and a Bring Your Own Agent comparison",
    ),
    "challenge/daily": (
        "scripts/challenge/daily.html",
        "Daily challenge",
        "CmdProof daily terminal knowledge challenge — deterministic from the UTC date, no account needed",
    ),
    "challenge/agent": (
        "scripts/challenge/agent.html",
        "Bring your own agent",
        "Compare your terminal command knowledge with any AI agent through a machine-readable challenge prompt and structured answer import",
    ),
}
REPORT_CARD_SRC_DIR = ROOT / "scripts" / "report-card"
AUTOPSY_SRC_DIR = ROOT / "scripts" / "autopsy"
KNOWLEDGE_SRC_DIR = ROOT / "scripts" / "knowledge"
AGENT_EXECUTION_SRC_DIR = ROOT / "scripts" / "agent-execution"
AGENT_EXECUTION_SLUG = "agent-execution"
APP_ASSET_DIRS = {
    "challenge": CHALLENGE_SRC_DIR,
    "report-card": REPORT_CARD_SRC_DIR,
    "autopsy": AUTOPSY_SRC_DIR,
    "knowledge": KNOWLEDGE_SRC_DIR,
    "agent-execution": AGENT_EXECUTION_SRC_DIR,
}
APP_ASSET_SUFFIXES = {".css", ".js", ".json", ".svg", ".png", ".ico", ".txt", ".webmanifest"}

NAV: list[tuple[str, list[tuple[str, str, str]]]] = [
    (
        "Getting started",
        [
            ("index", "Home", "CmdProof — a type checker for terminal commands"),
            ("quickstart", "Quick start", "Install CmdProof and validate your first command"),
            ("playground", "Playground", "Try CmdProof in your browser — no install, commands stay local"),
            ("challenge", "Challenge", "How well do you really know the terminal? 10 commands, 60 seconds, no terminal"),
            ("challenge/daily", "Daily challenge", "A deterministic daily terminal knowledge challenge — no account, no backend"),
            ("challenge/agent", "Bring your own agent", "Compare your terminal knowledge with any AI agent using a machine-readable challenge prompt"),
            ("report-card", "Report card", "How reliable are the commands in your README? Private browser-side validation"),
            ("autopsy", "Command autopsy", "Real command mistakes, verified corrections and CmdProof's own false positives"),
            ("knowledge", "Knowledge base", "How verified command knowledge is derived from the specs and verified examples"),
            ("examples", "Examples", "Real CmdProof CLI, scan, MCP and GitHub Actions examples"),
            ("faq", "FAQ", "Frequently asked questions about CmdProof"),
        ],
    ),
    (
        "Product",
        [
            ("github-actions", "GitHub Actions", "Validate CLI commands in pull requests with annotations, summaries and opt-in comments"),
            ("adoption", "Safe adoption", "Evaluate report-only first, then opt into blocking with an explicit policy"),
            ("mcp", "MCP server", "Serve CmdProof validation tools over the Model Context Protocol"),
            ("agent-execution", "Agent execution preflight", "Why valid commands still hang agents: static execution profiles for lifecycle, TTY, output and cleanup"),
            ("integrations", "AI agent integrations", "Integrations for Claude Code, Codex, OpenCode, Cline, OpenAI Agents SDK, LangChain, CrewAI, Google ADK and more"),
            ("integrations/claude-code", "Claude Code", "Claude Code native PreToolUse hook, MCP and skill"),
            ("integrations/codex", "OpenAI Codex", "OpenAI Codex hook, MCP and AGENTS.md instructions"),
            ("integrations/opencode", "OpenCode", "OpenCode MCP server configuration and AGENTS.md instructions"),
            ("integrations/cline", "Cline", "Cline MCP server configuration and .clinerules"),
            ("integrations/openai-agents", "OpenAI Agents SDK", "CmdProof FunctionTool for the OpenAI Agents SDK"),
            ("integrations/langchain", "LangChain / LangGraph", "CmdProof StructuredTool for LangChain and LangGraph"),
            ("integrations/crewai", "CrewAI", "CmdProof tool and MCP client for CrewAI"),
            ("integrations/google-adk", "Google ADK", "CmdProof function tool and McpToolset for Google ADK"),
            ("integrations/github-actions-detail", "GitHub Actions (reporting)", "Pull request annotations, job summaries and opt-in comments in depth"),
            ("integrations/cursor", "Cursor", "Cursor MCP configuration and project rules"),
            ("integrations/gemini-cli", "Gemini CLI", "Gemini CLI MCP configuration and GEMINI.md"),
            ("integrations/vscode", "VS Code / Copilot", "VS Code MCP configuration and Copilot instructions"),
        ],
    ),
    (
        "Command guides",
        [
            ("validate-docker-commands", "Validate Docker commands", "Check Docker and Docker Compose commands statically without running them"),
            ("validate-kubectl-commands", "Validate kubectl commands", "Catch misspelled kubectl flags and subcommands before they reach the cluster"),
            ("validate-git-commands", "Validate Git commands", "Catch misspelled git subcommands and options without executing them"),
            ("validate-pytest-commands", "Validate pytest commands", "Check pytest invocations before starting your test suite"),
        ],
    ),
    (
        "Reference",
        [
            ("cli-reference", "CLI reference", "Every CmdProof command, option and exit code"),
            ("python-api", "Python API", "validate_command, build_correction, scan_text and the stable public Python API"),
            ("configuration", "Configuration", "Policies, severity thresholds, exclusions, changed-line filtering and GitHub reporting"),
            ("supported-commands", "Supported commands", "The nine built-in version-aware CLI specifications"),
            ("comparison", "Comparison", "How CmdProof relates to ShellCheck, tldr, explainshell and other tools"),
            ("benchmarks", "Benchmarks", "Benchmark methodology and results on the curated 247-case corpus"),
            ("reliability", "Reliability dashboard", "Version-to-version reliability metrics from curated benchmarks, historical regression and independent holdout evaluation"),
            ("research", "Research", "How often do AI coding agents generate invalid CLI commands?"),
            ("research/real-world", "Real-world CLI docs study", "State of CLI Command Reliability in Open Source: 30 pinned repositories scanned with CmdProof 0.2.0"),
            ("research/intelligence", "Terminal Intelligence Index", "An independent evaluation harness and methodology for CLI syntax knowledge and version awareness"),
            ("research/intelligence/methodology", "Intelligence methodology", "Datasets, leakage controls, metrics and participant protocol for the Terminal Intelligence Index"),
            ("research/contracts", "Machine-readable CLI contracts", "What exists, what is missing, and a small export and compatibility-diff proof of concept"),
            ("limitations", "Limitations", "What CmdProof does not do"),
            ("architecture", "Architecture", "How the parser, specs, validator and outputs fit together"),
            ("security", "Security", "Security policy and threat model summary"),
        ],
    ),
    (
        "Articles",
        [
            ("articles", "All articles", "Every CmdProof technical article in one place"),
            ("articles/01-why-agents-hallucinate-cli-commands", "Why agents hallucinate CLI commands", "The command-contract failure mode and how static validation catches it before execution"),
            ("articles/02-validate-commands-in-docs-and-ci", "Validate commands in docs and CI", "A GitHub Actions walkthrough for validating CLI commands in documentation and scripts"),
            ("articles/03-what-247-curated-cases-tell-us", "What 247 validation cases tell us", "Benchmark methodology, synthetic mutation study and honest limits"),
            ("articles/04-static-command-validation-with-mcp", "Static command validation with MCP", "Serving CmdProof validation tools to AI coding agents over MCP"),
            ("articles/05-two-broken-docker-cli-examples", "Two broken Docker CLI examples", "What CmdProof caught in Docker's documentation — and which finding needed human review"),
        ],
    ),
    (
        "Community",
        [
            ("contributing", "Contributing", "How to contribute tests, specs, fixes and integration improvements"),
            ("adding-a-spec", "Adding a CLI specification", "Step-by-step contributor path for adding an evidence-backed CLI spec"),
            ("changelog", "Changelog", "Release history"),
            ("roadmap", "Roadmap", "Planned work and out-of-scope areas"),
            ("support", "Support", "Where to get help and report issues"),
        ],
    ),
]

# slug -> (source repo-relative path, explicit title, explicit description)
PAGE_SOURCES: dict[str, tuple[str, str | None, str | None]] = {
    "index": ("site-src/index.md", None, None),
    "quickstart": ("QUICKSTART.md", "Quick start", "Install CmdProof and validate your first command"),
    "playground": ("scripts/playground/content.html", "Playground", "Try CmdProof in your browser — no install, commands stay local"),
    "challenge": CHALLENGE_PAGES["challenge"],
    "challenge/daily": CHALLENGE_PAGES["challenge/daily"],
    "challenge/agent": CHALLENGE_PAGES["challenge/agent"],
    "report-card": ("scripts/report-card/content.html", "Report card", "How reliable are the commands in your README? Private, browser-side validation with real CmdProof results and downloadable reports"),
    "autopsy": ("scripts/autopsy/cases.json", "Command autopsy", "Curated real command mistakes, independently verified corrections, upstream status and CmdProof's own false positives"),
    "knowledge": ("scripts/knowledge/render.py", "Knowledge base", "How verified command knowledge is derived from the specs, what is curated and verified, and what remains a limitation"),
    "examples": ("site-src/examples.md", "Examples", "Real CmdProof CLI, scan, MCP and GitHub Actions examples"),
    "faq": ("docs/FAQ.md", "FAQ", "Frequently asked questions about CmdProof"),
    "github-actions": ("docs/GITHUB_ACTIONS.md", "GitHub Actions", "Validate CLI commands in pull requests with annotations, summaries and opt-in PR comments"),
    "adoption": ("docs/ADOPTION.md", "Safe adoption", "Evaluate report-only first, then opt into blocking with an explicit policy"),
    "mcp": ("docs/MCP.md", "MCP server", "Serve CmdProof validation tools over the Model Context Protocol (stdio)"),
    "agent-execution": ("site-src/agent-execution.md", "Agent execution preflight", "Your command is valid. Your agent can still get stuck. Static execution profiles for AI coding harnesses"),
    "integrations": ("docs/integrations/README.md", "AI agent integrations", "Integrations for AI coding agents and frameworks, labelled by mechanism"),
    "integrations/claude-code": ("docs/integrations/claude-code.md", "Claude Code integration", "Claude Code native PreToolUse hook, MCP compatibility and reusable skill"),
    "integrations/codex": ("docs/integrations/codex.md", "OpenAI Codex integration", "OpenAI Codex hook, MCP and AGENTS.md instructions"),
    "integrations/opencode": ("docs/integrations/opencode.md", "OpenCode integration", "OpenCode MCP server configuration and AGENTS.md instructions"),
    "integrations/cline": ("docs/integrations/cline.md", "Cline integration", "Cline MCP server configuration and .clinerules instructions"),
    "integrations/openai-agents": ("docs/integrations/openai-agents.md", "OpenAI Agents SDK integration", "CmdProof FunctionTool for the OpenAI Agents SDK"),
    "integrations/langchain": ("docs/integrations/langchain.md", "LangChain / LangGraph integration", "CmdProof StructuredTool for LangChain and LangGraph"),
    "integrations/crewai": ("docs/integrations/crewai.md", "CrewAI integration", "CmdProof tool and MCP client for CrewAI"),
    "integrations/google-adk": ("docs/integrations/google-adk.md", "Google ADK integration", "CmdProof function tool and McpToolset for Google ADK"),
    "integrations/github-actions-detail": ("docs/integrations/github-actions.md", "GitHub Actions integration", "Pull request annotations, job summaries and opt-in comments in depth"),
    "integrations/cursor": ("docs/integrations/cursor.md", "Cursor integration", "Cursor MCP configuration and project rules"),
    "integrations/gemini-cli": ("docs/integrations/gemini-cli.md", "Gemini CLI integration", "Gemini CLI MCP configuration and GEMINI.md instructions"),
    "integrations/vscode": ("docs/integrations/vscode.md", "VS Code / Copilot integration", "VS Code MCP configuration and Copilot instructions"),
    "validate-docker-commands": ("docs/guides/validate-docker-commands.md", "Validate Docker commands without running them", "Check Docker and Docker Compose commands statically without running them"),
    "validate-kubectl-commands": ("docs/guides/validate-kubectl-commands.md", "Validate kubectl commands before they reach the cluster", "Catch misspelled kubectl flags and subcommands before they reach the cluster"),
    "validate-git-commands": ("docs/guides/validate-git-commands.md", "Validate git commands without running them", "Catch misspelled git subcommands and options without executing them"),
    "validate-pytest-commands": ("docs/guides/validate-pytest-commands.md", "Validate pytest commands without running your test suite", "Check pytest invocations before starting your test suite"),
    "cli-reference": ("site-src/cli-reference.md", "CLI reference", "Every CmdProof command, option and exit code"),
    "python-api": ("docs/PYTHON_API.md", "Python API", "validate_command, build_correction, scan_text and the stable public Python API"),
    "configuration": ("site-src/configuration.md", "Configuration", "Policies, severity thresholds, exclusions, changed-line filtering and GitHub reporting"),
    "supported-commands": ("docs/COMMAND_SPECIFICATIONS.md", "Supported commands", "The nine built-in version-aware CLI specifications and provenance rules"),
    "comparison": ("docs/COMPARISON.md", "Comparison with adjacent tools", "A factual comparison of CmdProof with ShellCheck, tldr, explainshell, shell linters and agent guardrails"),
    "benchmarks": ("docs/BENCHMARK.md", "Benchmarks", "Benchmark methodology and results on the curated 247-case corpus"),
    "reliability": ("research/reliability/index.json", "Reliability dashboard", "Version-to-version reliability metrics from curated benchmarks, historical regression and independent holdout evaluation"),
    "research": ("research/report.md", "Command reliability research", "How often do AI coding agents generate invalid CLI commands? A reproducible research project"),
    "research/real-world": ("research/real-world/report.md", "State of CLI Command Reliability in Open Source", "A pinned-snapshot field study of documentation commands in 30 open-source repositories with CmdProof 0.2.0"),
    "research/real-world/methodology": ("research/real-world/methodology.md", "Real-world CLI docs study — methodology", "Sampling, classifier rules, verification protocol and threats to validity for the 30-repository field study"),
    "research/intelligence": ("research/intelligence/report.md", "Terminal Intelligence Index", "An independent evaluation harness and methodology for how accurately AI systems understand CLI syntax and version-dependent behavior"),
    "research/intelligence/methodology": ("research/intelligence/methodology.md", "Terminal Intelligence Index — methodology", "Datasets, leakage controls, metrics and participant protocol for the Terminal Intelligence Index"),
    "research/contracts": ("research/contracts/report.md", "Machine-readable CLI contracts", "A landscape review and small proof of concept for machine-readable contracts between CLI producers and AI consumers"),
    "limitations": ("site-src/limitations.md", "Limitations", "What CmdProof does not do: sandboxing, compound shell syntax, coverage and integration caveats"),
    "architecture": ("ARCHITECTURE.md", "Architecture", "How the parser, specification registry, validator and outputs fit together"),
    "security": ("SECURITY.md", "Security", "Security policy, supported versions and vulnerability reporting"),
    "contributing": ("CONTRIBUTING.md", "Contributing", "How to contribute tests, specs, fixes and integration improvements"),
    "adding-a-spec": ("docs/ADDING_A_SPEC.md", "Adding a CLI specification", "Step-by-step contributor path for adding an evidence-backed CLI spec"),
    "changelog": ("CHANGELOG.md", "Changelog", "CmdProof release history"),
    "roadmap": ("ROADMAP.md", "Roadmap", "Planned work and out-of-scope areas"),
    "support": ("SUPPORT.md", "Support", "Where to get help and report issues"),
    "articles": ("docs/articles/README.md", "Articles", "CmdProof technical articles on CLI command reliability"),
    "articles/01-why-agents-hallucinate-cli-commands": ("docs/articles/01-why-agents-hallucinate-cli-commands.md", "Why AI agents hallucinate CLI commands", "The command-contract failure mode and how static validation catches it before execution"),
    "articles/02-validate-commands-in-docs-and-ci": ("docs/articles/02-validate-commands-in-docs-and-ci.md", "Validate CLI commands in docs and CI", "A GitHub Actions walkthrough for validating CLI commands in documentation and scripts"),
    "articles/03-what-247-curated-cases-tell-us": ("docs/articles/03-what-247-curated-cases-tell-us.md", "What 247 curated validation cases actually tell us", "Benchmark methodology, synthetic mutation study and honest limits"),
    "articles/04-static-command-validation-with-mcp": ("docs/articles/04-static-command-validation-with-mcp.md", "Static command validation with MCP", "Serving CmdProof validation tools to AI coding agents over MCP"),
    "articles/05-two-broken-docker-cli-examples": ("docs/articles/05-two-broken-docker-cli-examples.md", "Two broken Docker CLI examples — and which one CmdProof actually caught", "What CmdProof caught in Docker's documentation — and which finding needed human review"),
}

NAV_TITLES = {slug: title for _, items in NAV for slug, title, _ in items}
NAV_GROUPS = {slug: group for group, items in NAV for slug, _, _ in items}
SOURCE_TO_SLUG = {src: slug for slug, (src, _, _) in PAGE_SOURCES.items()}


def depth_of(slug: str) -> int:
    return 0 if slug == "index" else len(slug.split("/"))


def page_dir(slug: str) -> str:
    return "" if slug == "index" else slug


def rel_link(from_slug: str, to_slug: str, frag: str = "") -> str:
    start = page_dir(from_slug) or "."
    target = page_dir(to_slug) or "."
    rel = posixpath.relpath(target, start)
    if rel == ".":
        href = "./"
    else:
        href = rel + "/"
    if frag:
        href += "#" + frag
    return href


def asset_prefix(slug: str) -> str:
    d = depth_of(slug)
    return "../" * d if d else "./"


def collect_assets() -> dict[str, str]:
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for folder in (ROOT / "docs" / "assets", ROOT / "assets"):
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            if not f.is_file():
                continue
            rel = f.relative_to(ROOT).as_posix()
            name = f.name
            if name in used:
                name = ("docs-" if "docs/assets" in rel else "root-") + f.name
            used.add(name)
            mapping[rel] = "assets/" + name
    charts_dir = ROOT / "research" / "real-world" / "charts"
    if charts_dir.is_dir():
        for f in sorted(charts_dir.glob("*.svg")):
            rel = f.relative_to(ROOT).as_posix()
            mapping[rel] = "assets/research/" + f.name
    return mapping


ASSET_MAP = collect_assets()


def make_resolver(src_rel: str, from_slug: str):
    def resolve(target: str) -> str:
        target = html.unescape(target)
        if not target or target.startswith(("http://", "https://", "mailto:", "data:", "#", "//")):
            return target
        path_part, _, frag = target.partition("#")
        path_part = unquote(path_part)
        if not path_part:
            return target
        candidates: list[str] = []
        src_dir = posixpath.dirname(src_rel)
        for base in (src_dir, ""):
            cand = posixpath.normpath(posixpath.join(base, path_part)) if base else posixpath.normpath(path_part)
            if not cand.startswith("../"):
                candidates.append(cand)
        for cand in candidates:
            if cand in SOURCE_TO_SLUG:
                return rel_link(from_slug, SOURCE_TO_SLUG[cand], frag)
            if cand in ASSET_MAP:
                return asset_prefix(from_slug) + ASSET_MAP[cand] + (("#" + frag) if frag else "")
            full = ROOT / cand
            if full.exists():
                if full.is_dir():
                    return GITHUB_TREE + cand + ("#" + frag if frag else "")
                return GITHUB_BLOB + cand + ("#" + frag if frag else "")
        if candidates:
            first = candidates[0]
            if first.startswith("docs/") or (ROOT / first).exists():
                return GITHUB_BLOB + first + (("#" + frag) if frag else "")
        return target

    return resolve


LINK_ATTR_RE = re.compile(r'(href|src)="([^"]+)"')


def rewrite_html_links(html_text: str, src_rel: str, from_slug: str) -> str:
    resolve = make_resolver(src_rel, from_slug)

    def repl(match: re.Match[str]) -> str:
        attr, value = match.group(1), match.group(2)
        return f'{attr}="{html.escape(resolve(value), quote=True)}"'

    return LINK_ATTR_RE.sub(repl, html_text)


SITE_CSS = """
:root{--bg:#0d1117;--panel:#161b22;--panel2:#1c2129;--border:#30363d;--text:#e6edf3;--muted:#9aa4b2;--accent:#58a6ff;--accent2:#3fb950;--danger:#ff7b72;--radius:10px}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.65;font-size:16px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
main p a:not([class]),main li a:not([class]),main dd a:not([class]),main blockquote a:not([class]),main table a:not([class]){text-decoration:underline;text-underline-offset:2px}
.skip{position:absolute;left:-999px;top:0;background:var(--accent);color:#000;padding:8px 12px;z-index:100}.skip:focus{left:8px}
header.top{display:flex;align-items:center;gap:16px;padding:12px 24px;border-bottom:1px solid var(--border);background:rgba(13,17,23,.95);position:sticky;top:0;z-index:50;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:18px;color:var(--text)}
.brand img{width:28px;height:28px}
.search-box{position:relative;margin-left:auto;flex:1;max-width:420px;min-width:200px}
.search-box input{width:100%;padding:8px 12px;border-radius:8px;border:1px solid var(--border);background:var(--panel);color:var(--text);font-size:14px}
.search-results{position:absolute;top:110%;left:0;right:0;background:var(--panel2);border:1px solid var(--border);border-radius:8px;max-height:420px;overflow:auto;display:none;z-index:60}
.search-results.active{display:block}
.search-results a{display:block;padding:10px 12px;border-bottom:1px solid var(--border);color:var(--text)}
.search-results a:hover{background:var(--panel);text-decoration:none}
.search-results .snippet{display:block;color:var(--muted);font-size:12.5px;margin-top:2px}
.top-links{display:flex;gap:14px;font-size:14px;align-items:center}
.layout{display:grid;grid-template-columns:270px minmax(0,1fr);gap:32px;max-width:1260px;margin:0 auto;padding:28px 24px 60px}
nav.sidebar{position:sticky;top:72px;align-self:start;max-height:calc(100vh - 92px);overflow:auto;font-size:14px;padding-right:8px}
nav.sidebar summary{display:none;cursor:pointer;font-weight:700;padding:8px 0}
nav.sidebar .group{margin-bottom:18px}
nav.sidebar .group-title{font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:0 0 6px;font-weight:700}
nav.sidebar ul{list-style:none;margin:0;padding:0}
nav.sidebar li{margin:1px 0}
nav.sidebar a{display:block;padding:4px 8px;border-radius:6px;color:var(--muted)}
nav.sidebar a:hover{color:var(--text);background:var(--panel);text-decoration:none}
nav.sidebar a[aria-current="page"]{color:var(--text);background:var(--panel);font-weight:600;border-left:2px solid var(--accent)}
main{min-width:0}
main h1{font-size:2.1rem;line-height:1.2;margin:.2em 0 .6em;letter-spacing:-.02em}
main h2{font-size:1.5rem;margin:2em 0 .6em;padding-bottom:.25em;border-bottom:1px solid var(--border)}
main h3{font-size:1.18rem;margin:1.6em 0 .5em}
main p,main li{color:#d5dde6}
main img{max-width:100%;height:auto;border-radius:8px}
main code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace;font-size:.9em;background:var(--panel);padding:.15em .35em;border-radius:5px}
main pre{position:relative;background:var(--term,#14161a);border:1px solid var(--border);border-radius:8px;padding:14px 16px;overflow:auto;font-size:13.5px;line-height:1.5}
main pre code{background:none;padding:0;font-size:inherit}
.copy-btn{position:absolute;top:8px;right:8px;background:var(--panel2);border:1px solid var(--border);color:var(--muted);border-radius:6px;padding:3px 8px;font-size:11.5px;cursor:pointer}
.copy-btn:hover{color:var(--text)} .copy-btn.copied{color:var(--accent2)}
main table{border-collapse:collapse;width:100%;display:block;overflow:auto;margin:1em 0;font-size:14.5px}
main th,main td{border:1px solid var(--border);padding:8px 10px;text-align:left;vertical-align:top}
main th{background:var(--panel)}
main blockquote{margin:1em 0;padding:.4em 1em;border-left:3px solid var(--accent);background:var(--panel);border-radius:0 8px 8px 0}
.hero-actions{display:flex;gap:10px;flex-wrap:wrap;margin:1.2em 0}
.btn{display:inline-block;padding:9px 16px;border-radius:8px;border:1px solid var(--border);color:var(--text);background:var(--panel);font-weight:600;font-size:14.5px}
.btn:hover{text-decoration:none;border-color:var(--accent)}
.btn.primary{background:#1f6feb;border-color:#1f6feb;color:#fff}
details.toc{margin:.5em 0 1.6em;background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:8px 12px;font-size:14px}
details.toc summary{cursor:pointer;color:var(--muted);font-weight:600}
details.toc ul{margin:.4em 0 0;padding-left:1.2em}
footer.site{border-top:1px solid var(--border);padding:22px 24px 40px;color:var(--muted);font-size:13.5px;text-align:center}
footer.site a{color:var(--muted)}
@media (max-width:900px){.layout{grid-template-columns:1fr;padding:16px 16px 40px}nav.sidebar{position:static;max-height:none;border:1px solid var(--border);border-radius:8px;padding:8px 12px;background:var(--panel)}nav.sidebar summary{display:block}header.top{padding:10px 14px}.top-links{display:none}main h1{font-size:1.7rem}}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
"""

SITE_JS = """
(function(){
  const root = document.documentElement.dataset.root || '.';
  // Open the sidebar by default on desktop; keep it collapsed on small screens.
  const sidebar = document.getElementById('sidebar-details');
  if (sidebar && window.matchMedia('(min-width: 901px)').matches) { sidebar.open = true; }
  // Copy buttons
  document.querySelectorAll('main pre').forEach(function(pre){
    const btn = document.createElement('button');
    btn.className = 'copy-btn'; btn.type = 'button'; btn.textContent = 'Copy';
    btn.setAttribute('aria-label', 'Copy code block');
    btn.addEventListener('click', function(){
      const code = pre.querySelector('code');
      const text = code ? code.innerText : pre.innerText;
      const done = function(){ btn.textContent = 'Copied'; btn.classList.add('copied'); setTimeout(function(){btn.textContent='Copy';btn.classList.remove('copied');}, 1500); };
      if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(text).then(done).catch(function(){fallback(text,done);}); } else { fallback(text, done); }
    });
    pre.appendChild(btn);
  });
  function fallback(text, done){ const ta=document.createElement('textarea'); ta.value=text; document.body.appendChild(ta); ta.select(); try{document.execCommand('copy'); done();}catch(e){} document.body.removeChild(ta); }
  // Search
  const input = document.getElementById('site-search');
  const results = document.getElementById('search-results');
  let index = null;
  function esc(s){ return s.replace(/[&<>"']/g, function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];}); }
  function run(q){
    if(!index) return;
    const terms = q.toLowerCase().split(/\\s+/).filter(Boolean);
    if(!terms.length){ results.classList.remove('active'); results.innerHTML=''; return; }
    const scored = [];
    index.forEach(function(page){
      const title = page.title.toLowerCase(); const body = (page.text||'').toLowerCase();
      let score = 0; let all = true;
      terms.forEach(function(t){
        if(title.indexOf(t) >= 0) score += 10;
        if(page.path.toLowerCase().indexOf(t) >= 0) score += 5;
        const pos = body.indexOf(t);
        if(pos >= 0){ score += 2; } else { all = false; }
      });
      if(score > 0 && all) scored.push({page:page, score:score});
    });
    scored.sort(function(a,b){return b.score - a.score;});
    if(!scored.length){ results.innerHTML = '<div style="padding:10px 12px;color:var(--muted)">No results</div>'; results.classList.add('active'); return; }
    results.innerHTML = scored.slice(0,8).map(function(item){
      const p = item.page; const lower = (p.text||'').toLowerCase(); let pos = -1;
      terms.forEach(function(t){ const i = lower.indexOf(t); if(i >= 0 && pos < 0) pos = i; });
      const snippet = pos >= 0 ? p.text.slice(Math.max(0,pos-40), pos+120) : (p.text||'').slice(0,120);
      const href = root + '/' + (p.url || '') + (p.url ? '/' : '');
      return '<a href="'+esc(href)+'"><strong>'+esc(p.title)+'</strong><span class="snippet">'+esc(snippet)+'</span></a>';
    }).join('');
    results.classList.add('active');
  }
  function load(cb){ if(index){cb();return;} fetch(root+'/search-index.json').then(function(r){return r.json();}).then(function(d){index=d;cb();}).catch(function(){}); }
  if(input){
    input.addEventListener('focus', function(){ load(function(){ if(input.value) run(input.value); }); });
    input.addEventListener('input', function(){ load(function(){ run(input.value); }); });
    input.addEventListener('keydown', function(e){ if(e.key === 'Escape'){ input.value=''; results.classList.remove('active'); } });
    document.addEventListener('click', function(e){ if(!input.contains(e.target) && !results.contains(e.target)){ results.classList.remove('active'); } });
  }
})();
"""

PAGE_TEMPLATE = """<!doctype html>
<html lang="en" data-root="{root}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · CmdProof</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="CmdProof">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{description}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{site_base}assets/social-preview.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{og_title}">
<meta name="twitter:description" content="{description}">
<meta name="twitter:image" content="{site_base}assets/social-preview.png">
<link rel="icon" href="{root}/assets/logo.svg" type="image/svg+xml">
<link rel="stylesheet" href="{root}/assets/site.css">
{extra_head}
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="top">
  <a class="brand" href="{root}/"><img src="{root}/assets/logo.svg" alt="">CmdProof</a>
  <div class="search-box">
    <input id="site-search" type="search" placeholder="Search documentation…" aria-label="Search documentation" autocomplete="off">
    <div id="search-results" class="search-results" role="listbox" aria-label="Search results"></div>
  </div>
  <div class="top-links">
    <a href="https://github.com/MajidAsghariTabrizi/cmdproof">GitHub</a>
    <a href="https://github.com/marketplace/actions/cmdproof">Marketplace</a>
  </div>
</header>
<div class="layout">
<nav class="sidebar" aria-label="Documentation">
<details id="sidebar-details">
<summary>Documentation menu</summary>
{nav}
</details>
</nav>
<main id="content">
{toc}
{body}
</main>
</div>
<footer class="site">
  <p>CmdProof is MIT-licensed. <a href="https://github.com/MajidAsghariTabrizi/cmdproof">Source on GitHub</a> · <a href="https://github.com/marketplace/actions/cmdproof">GitHub Marketplace</a></p>
  <p>CmdProof validates commands statically and never executes them. <code>VALID</code> is not execution approval and CmdProof is not a sandbox.</p>
</footer>
<script src="{root}/assets/site.js"></script>
</body>
</html>
"""


def build_nav(current_slug: str) -> str:
    parts: list[str] = []
    exact_nav = any(slug == current_slug for _, items in NAV for slug, _, _ in items)
    for group, items in NAV:
        parts.append('<div class="group"><p class="group-title">' + html.escape(group) + "</p><ul>")
        for slug, title, _ in items:
            is_current = slug == current_slug or (
                not exact_nav and current_slug.startswith(slug + "/") and slug in ("autopsy", "challenge")
            )
            current = ' aria-current="page"' if is_current else ""
            parts.append(f'<li><a href="{rel_link(current_slug, slug)}"{current}>{html.escape(title)}</a></li>')
        parts.append("</ul></div>")
    return "\n".join(parts)


def strip_html(text: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def read_package_version() -> str:
    text = (ROOT / "src" / "cmdproof" / "_version.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    if not match:
        raise RuntimeError("Could not read __version__ from src/cmdproof/_version.py")
    return match.group(1)


def playground_wheel_name() -> str:
    return f"cmdproof-{read_package_version()}-py3-none-any.whl"


def docker_case_study_link() -> tuple[str, str]:
    """Point the playground CTA at a Docker/case-study article when one exists, else the articles index."""
    for slug, (_src, title, desc) in PAGE_SOURCES.items():
        if not slug.startswith("articles/"):
            continue
        hay = f"{slug} {title or ''} {desc or ''}".lower()
        if "docker" in hay or "case study" in hay or "case-study" in hay:
            label = "Read the Docker case study" if "docker" in hay else "Read the case study"
            return rel_link(PLAYGROUND_SLUG, slug), label
    if "articles" in PAGE_SOURCES:
        return rel_link(PLAYGROUND_SLUG, "articles"), "Browse the CmdProof technical articles"
    return rel_link(PLAYGROUND_SLUG, "examples"), "Browse CmdProof examples"


def render_playground_html(template: str, wheel_ok: bool) -> str:
    root = asset_prefix(PLAYGROUND_SLUG).rstrip("/") or "."
    case_url, case_label = docker_case_study_link()
    replacements = {
        "{{ROOT}}": root,
        "{{VERSION}}": read_package_version(),
        "{{PYODIDE_VERSION}}": PLAYGROUND_PYODIDE_VERSION,
        "{{PYODIDE_BASE}}": PLAYGROUND_PYODIDE_BASE,
        "{{WHEEL_URL}}": f"{root}/assets/playground/{playground_wheel_name()}",
        "{{WHEEL_AVAILABLE}}": "true" if wheel_ok else "false",
        "{{DOCKER_CASE_STUDY_URL}}": case_url,
        "{{DOCKER_CASE_STUDY_LABEL}}": html.escape(case_label),
    }
    rendered = template
    for key, value in replacements.items():
        rendered = rendered.replace(key, value)
    if "{{" in rendered:
        raise RuntimeError("Unreplaced placeholder in playground content")
    return rendered


def inject_home_playground_cta(body: str) -> str:
    marker = '<p class="hero-actions">'
    if marker not in body:
        print("warning: home hero-actions block not found; playground CTA not injected", file=sys.stderr)
        return body
    end = body.find("</p>", body.find(marker))
    block = body[body.find(marker):end] if end > 0 else ""
    if 'href="playground/"' in block or "href=\"playground/\"" in block:
        # The home page authors its hero explicitly (Mission 07); keep it as-is.
        return body
    href = rel_link("index", PLAYGROUND_SLUG)
    cta = f'{marker}\n<a class="btn primary" href="{href}">Try the live playground — no install</a>'
    body = body.replace(marker, cta, 1)
    # Keep a single primary action in the hero: the previous lead button becomes secondary.
    body = body.replace('<a class="btn primary" href="github-actions/">', '<a class="btn" href="github-actions/">', 1)
    return body


def _pct(num: int | float, den: int | float) -> str:
    if not den:
        return "not measured (0/0)"
    return f"{num}/{den} ({100.0 * num / den:.2f}%)"


def _rate(value: float | None) -> str:
    return "not measured (0/0)" if value is None else f"{100.0 * value:.2f}%"


def render_reliability_html() -> tuple[str, str]:
    """Generate the /reliability/ dashboard from versioned JSON files."""
    index = json.loads((RELIABILITY_DIR / "index.json").read_text(encoding="utf-8"))
    data = {
        entry["version"]: json.loads((RELIABILITY_DIR / entry["path"]).read_text(encoding="utf-8"))
        for entry in index["versions"]
    }
    old = data["0.2.0"]
    new = data[index["latest"]]
    ho_old = old["holdout_36_repos"]
    ho_new = new["holdout_36_repos"]
    hi_old = old["historical_30_repos"]
    hi_new = new["historical_30_repos"]
    bm_old = old["curated_benchmark"]
    bm_new = new["curated_benchmark"]

    def esc(value: object) -> str:
        return html.escape(str(value))

    rows = [
        ("Curated benchmark: exact status+codes", _pct(bm_old["status_and_codes_correct"], bm_old["dataset_total"]), _pct(bm_new["status_and_codes_correct"], bm_new["dataset_total"]), "247-case dataset preserved unchanged"),
        ("Historical false alerts resolved", _pct(hi_old["false_alerts_resolved"], hi_old["false_alerts"]), _pct(hi_new["false_alerts_resolved_with_plugin_context"], hi_new["false_alerts_known"]), "Out of 118 manually reviewed false alerts from the 30-repo study; default strict mode resolves " + _pct(hi_new["false_alerts_resolved_default_strict"], hi_new["false_alerts_known"])),
        ("Known genuine defects detected", _pct(hi_old["genuine_defects_detected"], hi_old["known_genuine_defects"]), _pct(hi_new["genuine_defects_detected"], hi_new["known_genuine_defects"]), "4 previously INVALID + 1 previously UNVERIFIED (docker image --platform=...)"),
        ("Historical freshly-reviewed blocking precision", _pct(hi_old["blocking_precision"]["numerator"], hi_old["blocking_precision"]["denominator"]), _pct(hi_new["blocking_precision_context_adjusted"]["numerator"], hi_new["blocking_precision_context_adjusted"]["denominator"]), "v0.2.0: 4 genuine / 122 INVALID. v0.3.0 context-adjusted rescan: 5 genuine / 10 INVALID (5 residual trade-offs listed below)"),
        ("Holdout blocking findings (INVALID occurrences)", _pct(ho_old["raw_counts"]["INVALID"], ho_old["occurrences"]), _pct(ho_new["raw_counts"]["INVALID"], ho_new["occurrences"]), "36 pinned repositories, 6,786 files in both scans"),
        ("Holdout blocking precision (manual review)", _pct(ho_old["invalid_review"]["confirmed_defects"], ho_old["invalid_review"]["reviewed"]), "not measured (0 reviewed / 0 INVALID)", "v0.2.0: 0 confirmed defects / 22 reviewed INVALID (Wilson 95% CI 0.00%-14.87%). v0.3.0: zero INVALID findings; no precision claim is made from zero events"),
        ("Holdout supported-CLI occurrences", _pct(ho_old["supported_cli"]["occurrences"], ho_old["occurrences"]), _pct(ho_new["supported_cli"]["occurrences"], ho_new["occurrences"]), "Supported CLIs: git, docker, kubectl, gh, npm, pnpm, pytest, uv, python"),
        ("Holdout supported-CLI VALID findings", _pct(ho_old["supported_cli"]["VALID"], ho_old["supported_cli"]["occurrences"]), _pct(ho_new["supported_cli"]["VALID"], ho_new["supported_cli"]["occurrences"]), "Coverage preserved or improved (3318 to 3339 VALID supported-CLI occurrences)"),
        ("Holdout abstention rate (UNVERIFIED)", _rate(ho_old["rates"]["abstention_unverified"]), _rate(ho_new["rates"]["abstention_unverified"]), "Lower is better; " + _pct(ho_old["raw_counts"]["UNVERIFIED"], ho_old["occurrences"]) + " vs " + _pct(ho_new["raw_counts"]["UNVERIFIED"], ho_new["occurrences"])),
        ("Holdout unsupported/skipped rate", _rate(ho_old["rates"]["unsupported_skipped"]), _rate(ho_new["rates"]["unsupported_skipped"]), _pct(ho_old["raw_counts"]["SKIPPED"], ho_old["occurrences"]) + " vs " + _pct(ho_new["raw_counts"]["SKIPPED"], ho_new["occurrences"])),
        ("Holdout extracted occurrences", f"{ho_old['occurrences']:,}", f"{ho_new['occurrences']:,}", "Output lines, captured help text and template placeholders are no longer extracted as commands; supported-CLI counts are preserved"),
        ("Holdout mean scan latency", f"{ho_old['latency_seconds']['mean']:.3f} s", f"{ho_new['latency_seconds']['mean']:.3f} s", "36 repository scans, machine-specific"),
    ]
    table_rows = "\n".join(
        f"<tr><td>{esc(name)}</td><td>{esc(before)}</td><td>{esc(after)}</td><td>{esc(note)}</td></tr>"
        for name, before, after, note in rows
    )
    residual = "".join(f"<li>{esc(item)}</li>" for item in hi_new["residual_false_alerts"]["items"])
    version_links = "".join(
        f'<li><a href="data/{esc(entry["path"])}">data/{esc(entry["path"])}</a> — {esc(entry["label"])}</li>'
        for entry in index["versions"]
    )
    body = f"""
<h1>Reliability dashboard</h1>
<p>CmdProof's reliability is measured on three separate corpora: the preserved
247-case curated benchmark, the 30-repository real-world documentation study
(historical regression), and a pre-registered independent holdout of 36 pinned
repositories. Every number below carries its denominator; an empty denominator
is reported as <em>not measured</em>, never as 0%.</p>
<p>The v0.2.0 baseline is immutable and is never rewritten. Raw machine-readable
data for each version is published alongside this page:
<code>data/v0.2.0.json</code>, <code>data/v{esc(index['latest'])}.json</code> and
<code>data/index.json</code>.</p>

<h2 id="comparison">Version-to-version comparison</h2>
<table>
<thead><tr><th>Metric</th><th>v0.2.0</th><th>v{esc(index['latest'])}</th><th>Notes</th></tr></thead>
<tbody>
{table_rows}
</tbody>
</table>

<h2 id="historical">Historical 30-repository regression</h2>
<p>The Mission 03 study scanned documentation commands in 30 pinned repositories
with CmdProof 0.2.0: {hi_old['occurrences']:,} extracted occurrences, of which
{hi_old['raw_counts']['INVALID']} were <code>INVALID</code>. Manual review found
{hi_old['confirmed_documentation_defects']} confirmed documentation defects and
{hi_old['false_alerts']} false alerts (blocking precision
{_pct(hi_old['blocking_precision']['numerator'], hi_old['blocking_precision']['denominator'])}).</p>
<p>The v{esc(index['latest'])} rescan extracts {hi_new['occurrences']:,} occurrences
(placeholders are skipped with an explicit reason; captured help/output lines are
no longer extracted). After repository plugin-context evaluation, {hi_new['false_alerts_resolved_with_plugin_context']}/{hi_new['false_alerts_known']}
({100.0 * hi_new['false_alerts_resolved_with_plugin_context_rate']:.2f}%) of
the historical false alerts are resolved, and all {hi_new['genuine_defects_detected']}/{hi_new['known_genuine_defects']}
known genuine defects are detected. Default strict mode without plugin context
resolves {hi_new['false_alerts_resolved_default_strict']}/{hi_new['false_alerts_known']}
({100.0 * hi_new['false_alerts_resolved_default_strict_rate']:.2f}%).</p>
<p>Residual known false alerts ({hi_new['residual_false_alerts']['count']}):</p>
<ul>{residual}</ul>

<h2 id="holdout">Independent holdout (36 pinned repositories)</h2>
<p>The holdout was pinned before optimization. On the v0.2.0 baseline the
independent evaluator manually reviewed all {ho_old['invalid_review']['reviewed']}
<code>INVALID</code> occurrences and confirmed
{ho_old['invalid_review']['confirmed_defects']} genuine defects: precision
{_pct(ho_old['invalid_review']['confirmed_defects'], ho_old['invalid_review']['reviewed'])},
false discovery proportion {_rate(ho_old['invalid_review']['false_discovery_proportion'])}
(Wilson 95% CI {ho_old['invalid_review']['wilson_95_ci'][0] * 100:.2f}%-{ho_old['invalid_review']['wilson_95_ci'][1] * 100:.2f}%).
A stratified review of {ho_old['missed_defect_review']['sample']} non-blocking
occurrences found {ho_old['missed_defect_review']['genuine_defects_found']} additional genuine defects.</p>
<p>The v{esc(index['latest'])} rescan of the same pinned clones produces
{ho_new['raw_counts']['INVALID']} <code>INVALID</code> findings out of
{ho_new['occurrences']:,} extracted occurrences. For the {ho_new['baseline_ledger_replay']['total']}
previously reviewed baseline commands, {ho_new['baseline_ledger_replay']['changed_standalone_check']}
change status under standalone <code>cmdproof check</code>
({ho_new['baseline_ledger_replay']['transitions']['INVALID_to_VALID']} to VALID,
{ho_new['baseline_ledger_replay']['transitions']['INVALID_to_UNVERIFIED']} to UNVERIFIED,
{ho_new['baseline_ledger_replay']['transitions']['INVALID_to_INVALID']} remains strictly INVALID and
{ho_new['baseline_ledger_replay']['not_extracted_in_rescan']} is no longer extracted by the scanner).
Because there are zero blocking findings after the fix, blocking precision is
<em>not measured (0/0)</em> and CmdProof does not claim a 90% blocking-precision
result from zero events. Enforcement therefore stays opt-in: the GitHub Action
default is report-only <code>warn</code> in v{esc(index['latest'])}.</p>

<h2 id="benchmark">Preserved curated benchmark</h2>
<p>{bm_new['status_and_codes_correct']}/{bm_new['dataset_total']} cases match the
expected status and finding codes, including {bm_new['invalid_detected_correct']}/{bm_new['invalid_expected']}
invalid cases and {bm_new['false_invalid_on_non_invalid']}/192 false INVALID
results on non-invalid cases. The dataset files are unchanged from v0.2.0.</p>

<h2 id="method">How to read these metrics</h2>
<ul>
<li><strong>Precision / false discovery proportion</strong> is only reported for
manually reviewed blocking findings; a zero denominator is shown as not measured.</li>
<li><strong>Abstention</strong> is the share of extracted occurrences reported as
<code>UNVERIFIED</code>; <strong>unsupported</strong> is the share skipped as
<code>UNSUPPORTED</code> shell syntax or placeholders. Neither is silently treated
as valid.</li>
<li><strong>Occurrence counts</strong> changed between versions because the
extractor no longer treats captured help text, program output and documentation
placeholders as commands; supported-CLI coverage is reported separately.</li>
<li><strong>v0.2.0 is an immutable baseline</strong>; historical study results are
not rewritten.</li>
</ul>

<h2 id="data">Machine-readable data</h2>
<ul>
{version_links}
<li><a href="data/index.json">data/index.json</a> — version index</li>
</ul>
<p>Methodology for the 30-repository study:
<a href="../research/real-world/methodology/">real-world study methodology</a>.
Findings ledger and regression mapping are available in the repository's
private research workspace.</p>
"""
    toc = (
        '<details class="toc"><summary>On this page</summary><ul>'
        '<li><a href="#comparison">Version-to-version comparison</a></li>'
        '<li><a href="#historical">Historical 30-repository regression</a></li>'
        '<li><a href="#holdout">Independent holdout</a></li>'
        '<li><a href="#benchmark">Curated benchmark</a></li>'
        '<li><a href="#method">How to read these metrics</a></li>'
        '<li><a href="#data">Machine-readable data</a></li>'
        "</ul></details>"
    )
    return body, toc


def render_agent_execution_html(src_rel: str) -> tuple[str, str]:
    """Render /agent-execution/ with build-time real engine output for the interactive demo."""
    module = _load_module("cmdproof_site_agent_execution", AGENT_EXECUTION_SRC_DIR / "render.py")
    body, toc = module.render_page((ROOT / src_rel).read_text(encoding="utf-8"))
    body = rewrite_html_links(body, src_rel, AGENT_EXECUTION_SLUG)
    toc = rewrite_html_links(toc, src_rel, AGENT_EXECUTION_SLUG)
    if toc:
        toc = '<details class="toc"><summary>On this page</summary>' + toc + "</details>"
    return body, toc


def render_app_html(template: str, slug: str, wheel_ok: bool) -> str:
    """Render an app-page HTML fragment with the standard placeholders."""
    root = asset_prefix(slug).rstrip("/") or "."
    replacements = {
        "{{ROOT}}": root,
        "{{VERSION}}": read_package_version(),
        "{{PYODIDE_VERSION}}": PLAYGROUND_PYODIDE_VERSION,
        "{{PYODIDE_BASE}}": PLAYGROUND_PYODIDE_BASE,
        "{{WHEEL_URL}}": f"{root}/assets/playground/{playground_wheel_name()}",
        "{{WHEEL_AVAILABLE}}": "true" if wheel_ok else "false",
    }
    rendered = template
    for key, value in replacements.items():
        rendered = rendered.replace(key, value)
    if "{{" in rendered:
        raise RuntimeError(f"Unreplaced placeholder in {slug} content")
    return rendered


def bundle_app_assets(out_dir: Path) -> list[str]:
    """Copy static assets for the Mission 07 app pages into assets/<app>/."""
    copied: list[str] = []
    for app, src_dir in APP_ASSET_DIRS.items():
        if not src_dir.is_dir():
            continue
        dest_dir = out_dir / "assets" / app
        dest_dir.mkdir(parents=True, exist_ok=True)
        for src in sorted(src_dir.rglob("*")):
            if not src.is_file():
                continue
            if src.suffix.lower() not in APP_ASSET_SUFFIXES:
                continue
            rel = src.relative_to(src_dir)
            target = dest_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
            copied.append(f"assets/{app}/{rel.as_posix()}")
    return copied


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_dynamic_pages() -> dict[str, dict]:
    """Pages rendered by helper modules (autopsy cases, knowledge base)."""
    pages: dict[str, dict] = {}
    autopsy_render = AUTOPSY_SRC_DIR / "render.py"
    if autopsy_render.is_file():
        module = _load_module("cmdproof_site_autopsy", autopsy_render)
        for page in module.get_pages():
            pages[page["slug"]] = page
    knowledge_render = KNOWLEDGE_SRC_DIR / "render.py"
    if knowledge_render.is_file():
        module = _load_module("cmdproof_site_knowledge", knowledge_render)
        page = module.render_knowledge_page()
        pages[page["slug"]] = page
    return pages


def bundle_playground_assets(asset_dir: Path, wheel: Path | None, require_wheel: bool) -> tuple[bool, bool]:
    """Copy playground CSS/JS/worker and (when available) the cmdproof wheel. Returns (assets_ok, wheel_ok)."""
    for name in PLAYGROUND_STATIC_FILES:
        src = PLAYGROUND_SRC_DIR / name
        if not src.is_file():
            print(f"Missing playground asset: {src}", file=sys.stderr)
            return False, False
        shutil.copy2(src, asset_dir / name)
    wheel_name = playground_wheel_name()
    wheel_source = wheel
    if wheel_source is None:
        for candidate in (ROOT / "dist" / wheel_name, PLAYGROUND_SRC_DIR / wheel_name):
            if candidate.is_file():
                wheel_source = candidate
                break
    wheel_ok = False
    if wheel_source is not None:
        wheel_source = Path(wheel_source)
        if not wheel_source.is_file():
            print(f"Playground wheel not found: {wheel_source}", file=sys.stderr)
        elif wheel_source.name != wheel_name:
            print(f"Playground wheel filename {wheel_source.name!r} does not match expected {wheel_name!r}", file=sys.stderr)
        else:
            shutil.copy2(wheel_source, asset_dir / wheel_name)
            wheel_ok = True
    if not wheel_ok:
        print(
            f"warning: playground wheel not bundled ({wheel_name}); /{PLAYGROUND_SLUG}/ will show an engine-unavailable notice. "
            "Pass --playground-wheel PATH or place the wheel in dist/.",
            file=sys.stderr,
        )
    if require_wheel and not wheel_ok:
        print("error: --require-playground-wheel was set but no valid wheel was bundled", file=sys.stderr)
    return True, wheel_ok


def build(out_dir: Path, playground_wheel: Path | None = None, require_playground_wheel: bool = False) -> int:
    try:
        import markdown
        from markdown.extensions.toc import slugify
    except ImportError:
        print("The 'markdown' package is required: python -m pip install markdown", file=sys.stderr)
        return 1
    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "assets").mkdir(parents=True, exist_ok=True)
    assets_ok: set[str] = set()
    for repo_rel, out_rel in ASSET_MAP.items():
        target = out_dir / out_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / repo_rel, target)
        assets_ok.add(out_rel)
    (out_dir / "assets" / "site.css").write_text(SITE_CSS, encoding="utf-8")
    (out_dir / "assets" / "site.js").write_text(SITE_JS, encoding="utf-8")
    assets_ok.update({"assets/site.css", "assets/site.js"})
    playground_asset_dir = out_dir / "assets" / "playground"
    playground_asset_dir.mkdir(parents=True, exist_ok=True)
    pg_assets_ok, pg_wheel_ok = bundle_playground_assets(
        playground_asset_dir, playground_wheel, require_playground_wheel
    )
    if not pg_assets_ok or (require_playground_wheel and not pg_wheel_ok):
        return 1
    for name in PLAYGROUND_STATIC_FILES:
        assets_ok.add(f"assets/playground/{name}")
    if pg_wheel_ok:
        assets_ok.add(f"assets/playground/{playground_wheel_name()}")
    assets_ok.update(bundle_app_assets(out_dir))
    rel_data_dir = out_dir / "reliability" / "data"
    rel_data_dir.mkdir(parents=True, exist_ok=True)
    for rel_file in sorted(RELIABILITY_DIR.glob("*.json")):
        shutil.copy2(rel_file, rel_data_dir / rel_file.name)
        assets_ok.add(f"reliability/data/{rel_file.name}")

    today = dt.date.today().isoformat()
    search_index: list[dict] = []
    built_pages: list[str] = []
    missing_sources: list[str] = []
    dynamic_pages = load_dynamic_pages()
    page_plan: list[tuple[str, tuple[str | None, str | None, str | None]]] = list(PAGE_SOURCES.items())
    for dyn_slug in dynamic_pages:
        if dyn_slug not in PAGE_SOURCES:
            page_plan.append((dyn_slug, (None, None, None)))
    for slug, (src_rel, title_override, desc_override) in page_plan:
        src = ROOT / src_rel if src_rel else None
        if src_rel is not None and (src is None or not src.is_file()):
            missing_sources.append(src_rel)
            continue
        if slug in dynamic_pages:
            page = dynamic_pages[slug]
            title = title_override or page.get("title") or NAV_TITLES.get(slug) or slug
            description = desc_override or page.get("description") or f"CmdProof documentation: {title}"
            body = page["body_html"]
            toc = page.get("toc", "")
        elif slug == PLAYGROUND_SLUG:
            body = render_playground_html(src.read_text(encoding="utf-8"), wheel_ok=pg_wheel_ok)
            toc = PLAYGROUND_TOC
        elif slug in CHALLENGE_PAGES:
            body = render_app_html(src.read_text(encoding="utf-8"), slug, wheel_ok=pg_wheel_ok)
            toc = ""
        elif slug == "report-card":
            body = render_app_html(src.read_text(encoding="utf-8"), slug, wheel_ok=pg_wheel_ok)
            toc = ""
        elif slug == AGENT_EXECUTION_SLUG:
            body, toc = render_agent_execution_html(src_rel)
        elif slug == RELIABILITY_SLUG:
            body, toc = render_reliability_html()
        else:
            md = markdown.Markdown(
                extensions=["fenced_code", "tables", "toc", "attr_list", "sane_lists"],
                extension_configs={"toc": {"permalink": False}},
            )
            body = md.convert(src.read_text(encoding="utf-8"))
            toc = md.toc or ""
            body = rewrite_html_links(body, src_rel, slug)
            toc = rewrite_html_links(toc, src_rel, slug)
            if toc:
                toc = '<details class="toc"><summary>On this page</summary>' + toc + "</details>"
        if slug not in dynamic_pages:
            title = title_override or NAV_TITLES.get(slug) or slug
            description = desc_override or f"CmdProof documentation: {title}"
        canonical = SITE_BASE + ("" if slug == "index" else slug + "/")
        root_prefix = asset_prefix(slug).rstrip("/") or "."
        if slug == "index":
            body = inject_home_playground_cta(body)
        extra_head = ""
        if slug == PLAYGROUND_SLUG:
            extra_head = (
                f'<link rel="stylesheet" href="{root_prefix}/assets/playground/playground.css">\n'
                f'<script defer src="{root_prefix}/assets/playground/playground.js"></script>'
            )
        elif slug in CHALLENGE_PAGES:
            extra_head = (
                f'<link rel="stylesheet" href="{root_prefix}/assets/challenge/challenge.css">\n'
                f'<script defer src="{root_prefix}/assets/challenge/challenge.js"></script>'
            )
        elif slug == "report-card":
            extra_head = (
                f'<link rel="stylesheet" href="{root_prefix}/assets/report-card/report-card.css">\n'
                f'<script defer src="{root_prefix}/assets/report-card/report-card.js"></script>'
            )
        elif slug == AGENT_EXECUTION_SLUG:
            extra_head = (
                f'<link rel="stylesheet" href="{root_prefix}/assets/agent-execution/agent-execution.css">\n'
                f'<script defer src="{root_prefix}/assets/agent-execution/agent-execution.js"></script>'
            )
        elif slug == "autopsy" or slug.startswith("autopsy/"):
            if (AUTOPSY_SRC_DIR / "autopsy.css").is_file():
                extra_head = f'<link rel="stylesheet" href="{root_prefix}/assets/autopsy/autopsy.css">'
        elif slug == "knowledge":
            if (KNOWLEDGE_SRC_DIR / "knowledge.css").is_file():
                extra_head = f'<link rel="stylesheet" href="{root_prefix}/assets/knowledge/knowledge.css">'
        nav = build_nav(slug)
        page_html = PAGE_TEMPLATE.format(
            root=root_prefix,
            title=html.escape(title),
            og_title=html.escape(title + " · CmdProof"),
            description=html.escape(description, quote=True),
            canonical=html.escape(canonical, quote=True),
            site_base=SITE_BASE,
            nav=nav,
            toc=toc,
            body=body,
            extra_head=extra_head,
        )
        target = out_dir / (page_dir(slug) if slug != "index" else "") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_html, encoding="utf-8")
        if slug != "index":
            built_pages.append(slug)
        plain = strip_html(body)
        search_index.append(
            {
                "title": title,
                "url": page_dir(slug),
                "group": NAV_GROUPS.get(slug, ""),
                "text": plain[:12000],
            }
        )
    if missing_sources:
        print("Missing page sources: " + ", ".join(missing_sources), file=sys.stderr)
        return 1
    (out_dir / "search-index.json").write_text(json.dumps(search_index, ensure_ascii=False), encoding="utf-8")
    # Sitemap, robots, 404
    urls = [SITE_BASE] + [SITE_BASE + slug + "/" for slug in built_pages]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url in urls:
        sitemap.append(f"  <url><loc>{html.escape(url)}</loc><lastmod>{today}</lastmod></url>")
    sitemap.append("</urlset>")
    (out_dir / "sitemap.xml").write_text("\n".join(sitemap) + "\n", encoding="utf-8")
    (out_dir / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_BASE}sitemap.xml\n", encoding="utf-8")
    not_found = PAGE_TEMPLATE.replace("{body}", "<h1>Page not found</h1><p>The page you requested does not exist. Try the <a href=\"./\">home page</a> or search above.</p>").replace("{toc}", "")
    not_found = (
        not_found.replace("{root}", ".")
        .replace("{title}", "Page not found")
        .replace("{og_title}", "Page not found · CmdProof")
        .replace("{description}", "Page not found")
        .replace("{canonical}", SITE_BASE + "404.html")
        .replace("{site_base}", SITE_BASE)
        .replace("{nav}", build_nav("index"))
        .replace("{extra_head}", "")
    )
    (out_dir / "404.html").write_text(not_found, encoding="utf-8")

    # Broken internal link check
    broken: list[tuple[str, str]] = []
    page_files = list(out_dir.rglob("index.html"))
    for pf in page_files:
        text = pf.read_text(encoding="utf-8")
        for m in re.finditer(r'(?:href|src)="([^"]+)"', text):
            href = html.unescape(m.group(1))
            if href.startswith(("http://", "https://", "mailto:", "data:", "#", "//")):
                continue
            path = unquote(href.split("#", 1)[0].split("?", 1)[0])
            if not path:
                continue
            candidate = (pf.parent / path).resolve()
            if path.endswith("/"):
                ok = (candidate / "index.html").exists()
            else:
                ok = candidate.exists()
            if not ok:
                broken.append((pf.relative_to(out_dir).as_posix(), href))
    print(
        f"built {len(page_files)} pages into {out_dir} ({len(search_index)} search entries, {len(assets_ok)} assets, "
        f"playground wheel: {'bundled' if pg_wheel_ok else 'MISSING'})"
    )
    if broken:
        for page, href in broken:
            print(f"BROKEN LINK {page} -> {href}", file=sys.stderr)
        return 1
    print("internal link check: 0 broken")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "site"))
    parser.add_argument(
        "--playground-wheel",
        default=None,
        help="Path to cmdproof-<version>-py3-none-any.whl to bundle for the browser playground",
    )
    parser.add_argument(
        "--require-playground-wheel",
        action="store_true",
        help="Fail the build if the playground wheel is not bundled (used by the docs workflow)",
    )
    args = parser.parse_args()
    return build(
        Path(args.out),
        playground_wheel=Path(args.playground_wheel) if args.playground_wheel else None,
        require_playground_wheel=args.require_playground_wheel,
    )


if __name__ == "__main__":
    raise SystemExit(main())
