#!/usr/bin/env python3
"""Record a real terminal demo from actual CmdProof runs.

Runs the real CLI, captures real outputs and timings, and writes:
  assets/demo.cast         (asciinema v2 cast, playable with `asciinema play`)
  assets/terminal-demo.txt (plain transcript)
  assets/terminal-demo.svg (SVG rendered from the captured output)

Nothing is hand-written: every line in the demo comes from executing CmdProof.
The demo commands themselves are validation inputs and are never executed by
CmdProof; the demo only runs `cmdproof ...` commands.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"

DEMO = [
    ["check", "pytest --verbsoe"],
    ["check", "docker compose up --invalid-flag"],
    ["check", "git comit -m 'fix'"],
    ["check", "kubectl get pods --namespce prod -n prod"],
    ["check", "pytest -q tests/ --tb=short"],
    ["check", "--format", "json", "gh pr create --titel 'fix'"],
    ["check", "pip install requests"],
    ["scan", "--policy", "warn", "benchmarks/fixtures/sample_repo/README.md"],
]


def run(args: list[str], env: dict[str, str]) -> tuple[int, str, float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "cmdproof.cli", *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    elapsed = time.perf_counter() - t0
    out = proc.stdout
    if proc.stderr.strip():
        out += ("\n" if out and not out.endswith("\n") else "") + proc.stderr
    return proc.returncode, out.rstrip("\n"), elapsed


def main() -> int:
    ASSETS.mkdir(exist_ok=True)
    env = dict(os.environ)
    env["NO_COLOR"] = "1"
    env["CMDPROOF_CACHE_DIR"] = str(Path(os.environ.get("TEMP", ".")) / "cmdproof-demo-cache")
    env["PYTHONIOENCODING"] = "utf-8"

    stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    header = {
        "version": 2,
        "width": 100,
        "height": 34,
        "timestamp": int(stamp.timestamp()),
        "title": "CmdProof — a type checker for terminal commands",
        "env": {"TERM": "xterm-256color", "SHELL": "/bin/sh"},
    }
    cast_lines = [json.dumps(header)]
    transcript: list[tuple[str, str, int]] = []
    t = 0.4

    def emit(kind: str, text: str) -> None:
        nonlocal t
        data = text + "\r\n"
        cast_lines.append(json.dumps([round(t, 3), kind, data]))
        t += min(0.35 + len(text) / 6000, 1.5)

    emit("o", "\x1b[1;36m# CmdProof — a type checker for terminal commands (real run, captured by scripts/record_demo.py)\x1b[0m")
    for args in DEMO:
        shown = "cmdproof " + " ".join(f'"{a}"' if " " in a else a for a in args)
        emit("o", "\x1b[1;32m$ \x1b[0m" + shown)
        code, out, elapsed = run(args, env)
        for line in out.splitlines():
            emit("o", line)
        emit("o", f"\x1b[2m(exit code {code}, {elapsed * 1000:.0f} ms wall including interpreter start)\x1b[0m")
        emit("o", "")
        transcript.append((shown, out, code))
        time.sleep(0.05)

    (ASSETS / "demo.cast").write_text("\n".join(cast_lines) + "\n", encoding="utf-8")
    plain = []
    for shown, out, code in transcript:
        plain.append("$ " + shown)
        plain.append(out)
        plain.append(f"(exit code {code})")
        plain.append("")
    (ASSETS / "terminal-demo.txt").write_text("\n".join(plain), encoding="utf-8")

    # Render an SVG from the real captured text (first ~46 lines).
    lines: list[tuple[str, str]] = []
    for shown, out, code in transcript:
        lines.append(("cmd", "$ " + shown))
        for ln in out.splitlines():
            color = "fg"
            if "INVALID COMMAND" in ln or "UNKNOWN_OPTION" in ln or "INVALID " in ln:
                color = "red"
            elif "VALID COMMAND" in ln or "VALID " in ln:
                color = "green"
            elif "UNVERIFIED" in ln:
                color = "yellow"
            elif ln.startswith("Suggested correction") or ln.startswith("--verbose") or "--verbose" in ln or "--namespace" in ln:
                color = "green"
            elif ln.startswith("$"):
                color = "blue"
            lines.append((color, ln))
        lines.append(("dim", f"(exit {code})"))
        lines.append(("dim", ""))
    lines = lines[:64]
    width, line_h, pad = 1180, 19, 18
    height = pad * 2 + 46 + line_h * len(lines)
    colors = {"fg": "#e9e4d8", "red": "#ff6b6b", "green": "#4ade80", "yellow": "#fbbf24", "blue": "#60a5fa", "dim": "#8b93a1", "cmd": "#f5f1e8"}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, \'DejaVu Sans Mono\', monospace">',
        '<rect width="100%" height="100%" rx="14" fill="#14161a"/>',
        f'<rect x="0" y="0" width="{width}" height="38" rx="14" fill="#1c1f26"/>',
        '<rect x="0" y="26" width="100%" height="12" fill="#1c1f26"/>',
        '<circle cx="22" cy="19" r="6" fill="#ff5f57"/><circle cx="42" cy="19" r="6" fill="#febc2e"/><circle cx="62" cy="19" r="6" fill="#28c840"/>',
        f'<text x="{width/2}" y="24" text-anchor="middle" fill="#8b93a1" font-size="13">cmdproof — real captured output (scripts/record_demo.py)</text>',
        f'<text x="{pad}" y="{pad + 46}" fill="#8b93a1" font-size="12">assets/demo.cast · asciinema v2 · generated {stamp.isoformat()}</text>',
    ]
    y = pad + 46 + 22
    for color, text in lines:
        esc = html.escape(text)
        if text == "":
            y += line_h
            continue
        weight = ' font-weight="600"' if color == "cmd" else ""
        parts.append(f'<text x="{pad}" y="{y}" fill="{colors.get(color, colors["fg"])}" font-size="13.5"{weight} xml:space="preserve">{esc}</text>')
        y += line_h
    parts.append("</svg>")
    (ASSETS / "terminal-demo.svg").write_text("\n".join(parts) + "\n", encoding="utf-8")
    print("wrote assets/demo.cast, assets/terminal-demo.txt, assets/terminal-demo.svg")
    print("demo steps:", len(transcript), "svg lines:", len(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
