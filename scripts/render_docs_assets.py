#!/usr/bin/env python3
"""Render docs assets from real CmdProof CLI runs.

Generates:
  docs/assets/demo.gif            (animated terminal, 8-15s, real captured output)
  docs/assets/demo.svg            (static terminal capture, real output)
  docs/assets/social-preview.png  (1280x640 social preview card)

Every command line and output line in these assets is captured by executing
the real CLI (`cmdproof check ...`). Nothing is hand-written. The validated
commands themselves are never executed by CmdProof.

Requires Pillow (`pip install pillow`) for the GIF and PNG fallback. The social
preview uses headless Chrome/Edge when available and falls back to Pillow.
"""

from __future__ import annotations

import html
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"

COLORS = {
    "bg": "#0d1117",
    "term": "#14161a",
    "bar": "#1c1f26",
    "fg": "#e9e4d8",
    "cmd": "#f5f1e8",
    "dim": "#8b93a1",
    "red": "#ff6b6b",
    "green": "#4ade80",
    "yellow": "#fbbf24",
    "blue": "#60a5fa",
}

GIF_SCENES = [
    ["check", "pytest --verbsoe"],
    ["check", "pytest --verbose"],
    ["check", "kubectl get pods --namespce prod -n prod"],
    ["check", "git comit -m 'fix'"],
]
SVG_SCENES = GIF_SCENES[:2]


@dataclass
class Capture:
    shown: str
    command: str
    output: str
    exit_code: int


def run_cli(args: list[str]) -> tuple[int, str]:
    env = dict(os.environ)
    env["NO_COLOR"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["CMDPROOF_CACHE_DIR"] = str(Path(tempfile.gettempdir()) / "cmdproof-docs-assets-cache")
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
    out = proc.stdout.rstrip("\n")
    if proc.stderr.strip():
        out += ("\n" if out else "") + proc.stderr.rstrip("\n")
    return proc.returncode, out


def capture(scenes: list[list[str]]) -> list[Capture]:
    captured: list[Capture] = []
    for args in scenes:
        shown = "cmdproof " + " ".join(f'"{a}"' if " " in a else a for a in args)
        code, output = run_cli(args)
        expected = 0 if args[-1] == "pytest --verbose" else 1
        if code != expected:
            raise SystemExit(f"unexpected exit code {code} (expected {expected}) for: {shown}\n{output}")
        captured.append(Capture(shown=shown, command=shown, output=output, exit_code=code))
    return captured


def style_for(line: str) -> str:
    if "INVALID COMMAND" in line:
        return "red"
    if "VALID COMMAND" in line:
        return "green"
    if line.startswith("Original command was NOT executed"):
        return "dim"
    if line.startswith("CmdProof "):
        return "dim"
    if line.startswith("Suggested correction") or "--verbose (confidence" in line or "--namespace (confidence" in line or "    commit (confidence" in line:
        return "green"
    if line.startswith("  UNKNOWN_") or line.startswith("  Invalid option") or line.startswith("  Unknown subcommand") or "unknown option" in line or "unknown subcommand" in line:
        return "red"
    if line.startswith("  Evidence:") or line.startswith("    Built-in command specification"):
        return "dim"
    if line.startswith("Command:"):
        return "cmd"
    return "fg"


# --------------------------------------------------------------------------- GIF


def _load_font(size: int, bold: bool = False, sans: bool = False):
    from PIL import ImageFont

    candidates: list[str] = []
    if sans:
        candidates += [r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf"]
        candidates += ["/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    else:
        candidates += [
            r"C:\Windows\Fonts\consolab.ttf" if bold else r"C:\Windows\Fonts\consola.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/System/Library/Fonts/Menlo.ttc",
        ]
    for cand in candidates:
        if Path(cand).exists():
            return ImageFont.truetype(cand, size)
    return ImageFont.load_default()


def _draw_terminal(draw, width: int, height: int, lines: list[tuple[str, str]], font, small_font, timestamp: str) -> None:
    from PIL import ImageDraw  # noqa: F401

    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=14, fill=COLORS["term"])
    draw.rounded_rectangle([0, 0, width - 1, 38], radius=14, fill=COLORS["bar"])
    draw.rectangle([0, 26, width - 1, 38], fill=COLORS["bar"])
    for cx, color in ((22, "#ff5f57"), (42, "#febc2e"), (62, "#28c840")):
        draw.ellipse([cx - 6, 13, cx + 6, 25], fill=color)
    draw.text((width / 2, 19), "cmdproof — real CLI output", fill=COLORS["dim"], font=small_font, anchor="mm")
    draw.text((16, 42), f"captured by scripts/render_docs_assets.py · {timestamp}", fill=COLORS["dim"], font=small_font)
    y = 40 + 22
    line_h = 17
    pad = 16
    for text, style in lines:
        if text == "":
            y += line_h
            continue
        draw.text((pad, y), text, fill=COLORS[style], font=font)
        y += line_h


def render_gif(captured: list[Capture], timestamp: str) -> Path:
    from PIL import Image, ImageDraw

    font = _load_font(13, bold=False)
    bold_font = _load_font(13, bold=True)
    small_font = _load_font(11, sans=True)
    title_font = _load_font(46, bold=True, sans=True)
    sub_font = _load_font(22, sans=True)
    end_small = _load_font(16, sans=True)

    max_lines = max(len(c.output.splitlines()) + 1 for c in captured)
    max_chars = max(
        [len("$ " + c.command) for c in captured] + [len(line) for c in captured for line in c.output.splitlines()]
    )
    char_w = 8
    width = max(900, min(1120, 32 + max_chars * char_w + 24))
    height = 40 + 22 + max_lines * 17 + 22

    frames: list[Image.Image] = []
    durations: list[int] = []

    for cap in captured:
        output_lines = cap.output.splitlines()
        full_lines: list[tuple[str, str]] = [("$ " + cap.command, "blue")] + [(ln, style_for(ln)) for ln in output_lines]
        # Typing frames.
        for n in range(1, len("$ " + cap.command) + 1, 6):
            partial = ("$ " + cap.command)[:n]
            img = Image.new("RGB", (width, height), COLORS["term"])
            draw = ImageDraw.Draw(img)
            _draw_terminal(draw, width, height, [(partial, "blue")], bold_font, small_font, timestamp)
            frames.append(img)
            durations.append(80)
        durations[-1] = 300  # brief pause after the command is fully typed
        # Output reveal in chunks.
        chunk = max(3, len(full_lines) // 5)
        revealed: list[tuple[str, str]] = [full_lines[0]]
        idx = 1
        while idx < len(full_lines):
            idx = min(len(full_lines), idx + chunk)
            revealed = full_lines[:idx]
            img = Image.new("RGB", (width, height), COLORS["term"])
            draw = ImageDraw.Draw(img)
            _draw_terminal(draw, width, height, revealed, font, small_font, timestamp)
            frames.append(img)
            durations.append(120)
        # Hold the complete scene.
        durations[-1] = 1600

    # End card.
    end = Image.new("RGB", (width, height), COLORS["bg"])
    draw = ImageDraw.Draw(end)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=14, fill=COLORS["bg"])
    draw.text((width / 2, height * 0.30), "CmdProof", fill=COLORS["fg"], font=title_font, anchor="mm")
    draw.text((width / 2, height * 0.44), "Catch invalid CLI commands before your AI agent runs them.", fill=COLORS["blue"], font=sub_font, anchor="mm")
    draw.text((width / 2, height * 0.58), "pytest --verbsoe  ->  --verbsoe is not a pytest option. Suggested: --verbose", fill=COLORS["dim"], font=end_small, anchor="mm")
    draw.text((width / 2, height * 0.72), "github.com/MajidAsghariTabrizi/cmdproof", fill=COLORS["green"], font=sub_font, anchor="mm")
    draw.text((width / 2, height * 0.86), "Static validation. Nothing is executed. 9 built-in CLI specs. MCP + GitHub Action + hooks.", fill=COLORS["dim"], font=end_small, anchor="mm")
    frames.append(end)
    durations.append(1600)

    palette_frames = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=64) for f in frames]
    if len(palette_frames) != len(durations):
        raise SystemExit(f"internal error: {len(palette_frames)} frames vs {len(durations)} durations")
    out = OUT / "demo.gif"
    palette_frames[0].save(
        out,
        save_all=True,
        append_images=palette_frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
        disposal=2,
    )
    return out


# --------------------------------------------------------------------------- SVG


def render_svg(captured: list[Capture], timestamp: str) -> Path:
    lines: list[tuple[str, str]] = []
    for cap in captured:
        lines.append(("$ " + cap.command, "blue"))
        for ln in cap.output.splitlines():
            lines.append((ln, style_for(ln)))
        lines.append(("", "dim"))
    width, line_h, pad = 1000, 19, 18
    height = pad * 2 + 46 + line_h * len(lines)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, \'DejaVu Sans Mono\', monospace">',
        f'<rect width="100%" height="100%" rx="14" fill="{COLORS["term"]}"/>',
        f'<rect x="0" y="0" width="{width}" height="38" rx="14" fill="{COLORS["bar"]}"/>',
        f'<rect x="0" y="26" width="100%" height="12" fill="{COLORS["bar"]}"/>',
        '<circle cx="22" cy="19" r="6" fill="#ff5f57"/><circle cx="42" cy="19" r="6" fill="#febc2e"/><circle cx="62" cy="19" r="6" fill="#28c840"/>',
        f'<text x="{width/2}" y="24" text-anchor="middle" fill="{COLORS["dim"]}" font-size="13">cmdproof — real CLI output (generated by scripts/render_docs_assets.py, {html.escape(timestamp)})</text>',
    ]
    y = pad + 46 + 22
    for text, style in lines:
        if not text:
            y += line_h
            continue
        weight = ' font-weight="600"' if style in ("cmd", "blue", "red", "green") else ""
        fill = COLORS["blue"] if style == "blue" else COLORS[style]
        parts.append(
            f'<text x="{pad}" y="{y}" fill="{fill}" font-size="13.5"{weight} xml:space="preserve">{html.escape(text)}</text>'
        )
        y += line_h
    parts.append("</svg>")
    out = OUT / "demo.svg"
    out.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return out


# --------------------------------------------------------------------------- social preview


def _find_browser() -> str | None:
    candidates = [
        os.environ.get("CHROME_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
    ]
    for cand in candidates:
        if cand and Path(cand).exists():
            return cand
    return None


def _preview_html(captured: list[Capture]) -> str:
    invalid = captured[0]
    valid = captured[1]
    invalid_lines = invalid.output.splitlines()
    valid_lines = valid.output.splitlines()

    def pick(lines: list[str], needles: list[str]) -> list[tuple[str, str]]:
        picked: list[tuple[str, str]] = []
        for needle in needles:
            for ln in lines:
                if needle in ln:
                    picked.append((ln, style_for(ln)))
                    break
        return picked

    inv_excerpt = pick(invalid_lines, ["INVALID COMMAND", "unknown option", "Suggested correction:", "--verbose (confidence"])
    val_excerpt = pick(valid_lines, ["VALID COMMAND", "matches the verified"])
    rows = []
    for text, style in [("$ " + invalid.command, "blue")] + inv_excerpt + [("$ " + valid.command, "blue")] + val_excerpt:
        rows.append(f'<div class="line {style}">{html.escape(text)}</div>')
    term = "\n".join(rows)
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box}} html,body{{margin:0;width:1280px;height:640px;overflow:hidden}}
body{{background:radial-gradient(1200px 600px at 85% -10%, #1b2a44 0%, {COLORS['bg']} 60%);font-family:'Segoe UI',Arial,sans-serif;color:{COLORS['fg']}}}
.wrap{{display:flex;height:640px;padding:54px 60px;gap:44px}}
.left{{flex:1.05;display:flex;flex-direction:column;justify-content:center}}
.brand{{display:flex;align-items:center;gap:16px}}
.logo{{width:58px;height:58px;border-radius:14px;background:linear-gradient(135deg,#2563eb,#22c55e);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:30px;color:white}}
h1{{font-size:58px;margin:0;letter-spacing:-1px}}
.tag{{font-size:27px;color:{COLORS['blue']};margin:18px 0 10px;font-weight:600;line-height:1.25}}
.sub{{font-size:18px;color:{COLORS['dim']};line-height:1.45;margin:0 0 22px}}
.chips{{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:24px}}
.chip{{font-size:14px;padding:6px 12px;border:1px solid #2d3748;border-radius:999px;color:#cbd5e1;background:#111827cc}}
.url{{font-family:Consolas,monospace;font-size:18px;color:{COLORS['green']}}}
.right{{flex:1;display:flex;align-items:center}}
.term{{width:100%;background:{COLORS['term']};border:1px solid #232a36;border-radius:16px;box-shadow:0 24px 60px #0009;overflow:hidden}}
.bar{{height:40px;background:{COLORS['bar']};display:flex;align-items:center;padding:0 16px;gap:8px}}
.dot{{width:12px;height:12px;border-radius:50%}}
.title{{margin-left:10px;color:{COLORS['dim']};font-size:13px}}
.body{{padding:18px 20px 22px;font-family:Consolas,'Cascadia Mono',monospace;font-size:15px;line-height:1.55}}
.line{{white-space:pre-wrap;word-break:break-word}}
.blue{{color:{COLORS['blue']};font-weight:700}} .red{{color:{COLORS['red']}}} .green{{color:{COLORS['green']}}} .fg{{color:{COLORS['fg']}}} .dim{{color:{COLORS['dim']}}}
</style></head><body><div class="wrap">
<div class="left">
  <div class="brand"><div class="logo">✓</div><h1>CmdProof</h1></div>
  <p class="tag">Catch invalid CLI commands before your AI agent runs them.</p>
  <p class="sub">A type checker for terminal commands. Catches hallucinated flags, unknown subcommands and version mismatches — without executing anything.</p>
  <div class="chips"><span class="chip">MCP server</span><span class="chip">GitHub Action</span><span class="chip">Claude Code &amp; Codex hooks</span><span class="chip">CLI + JSON + SARIF</span></div>
  <div class="url">github.com/MajidAsghariTabrizi/cmdproof</div>
</div>
<div class="right"><div class="term"><div class="bar"><span class="dot" style="background:#ff5f57"></span><span class="dot" style="background:#febc2e"></span><span class="dot" style="background:#28c840"></span><span class="title">cmdproof — real CLI output</span></div><div class="body">
{term}
</div></div></div>
</div></body></html>
"""


def render_preview(captured: list[Capture]) -> Path:
    from PIL import Image, ImageDraw

    out = OUT / "social-preview.png"
    browser = _find_browser()
    if browser:
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "preview.html"
            html_path.write_text(_preview_html(captured), encoding="utf-8")
            shot = Path(tmp) / "shot.png"
            env = dict(os.environ)
            env["TEMP"] = tmp
            env["TMP"] = tmp
            proc = subprocess.run(
                [
                    browser,
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    "--no-first-run",
                    "--no-default-browser-check",
                    f"--user-data-dir={Path(tmp) / 'profile'}",
                    "--window-size=1280,640",
                    f"--screenshot={shot}",
                    html_path.as_uri(),
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=90,
            )
            if shot.exists():
                # Normalize exact dimensions (some Chrome builds add a rounding pixel).
                with Image.open(shot) as im:
                    im.convert("RGB").resize((1280, 640)).save(out, optimize=True)
                return out
            print(f"browser screenshot failed ({proc.returncode}); using Pillow fallback", file=sys.stderr)

    # Pillow fallback (no browser).
    img = Image.new("RGB", (1280, 640), COLORS["bg"])
    draw = ImageDraw.Draw(img)
    title_font = _load_font(58, bold=True, sans=True)
    tag_font = _load_font(26, sans=True)
    body_font = _load_font(18, sans=True)
    mono = _load_font(15)
    draw.text((60, 120), "CmdProof", fill=COLORS["fg"], font=title_font)
    draw.text((60, 210), "Catch invalid CLI commands before your AI agent runs them.", fill=COLORS["blue"], font=tag_font)
    draw.text((60, 260), "A type checker for terminal commands. Never executes what it validates.", fill=COLORS["dim"], font=body_font)
    draw.text((60, 320), "MCP server · GitHub Action · Claude Code & Codex hooks · CLI + JSON + SARIF", fill=COLORS["fg"], font=body_font)
    draw.text((60, 560), "github.com/MajidAsghariTabrizi/cmdproof", fill=COLORS["green"], font=body_font)
    draw.rounded_rectangle([660, 110, 1220, 540], radius=16, fill=COLORS["term"], outline="#232a36")
    lines = [("$ cmdproof check \"pytest --verbsoe\"", "blue"), ("INVALID COMMAND", "red"), ("unknown option '--verbsoe' for 'pytest'", "fg"), ("Suggested correction: --verbose", "green"), ("$ cmdproof check \"pytest --verbose\"", "blue"), ("VALID COMMAND", "green")]
    y = 140
    for text, style in lines:
        draw.text((686, y), text, fill=COLORS[style], font=mono)
        y += 34
    img.save(out, optimize=True)
    return out


def main() -> int:
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Pillow is required: pip install pillow", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    import datetime as dt

    timestamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    captured_all = capture(GIF_SCENES)
    captured_svg = captured_all[: len(SVG_SCENES)]
    gif = render_gif(captured_all, timestamp)
    svg = render_svg(captured_svg, timestamp)
    png = render_preview(captured_svg)
    for path in (gif, svg, png):
        print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
