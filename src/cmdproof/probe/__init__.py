"""Explicit, allowlisted help probing (Mode B).

Help probing is never automatic. It only runs when a human explicitly invokes
``cmdproof specs refresh <tool> --allow-help-probe`` for a tool on the trusted
allowlist. Probe runs use argv arrays (``shell=False``), a minimal environment,
``stdin=DEVNULL``, a short timeout, a temporary working directory and a bounded
output size. The user's original command is never executed.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field

from cmdproof.limits import HELP_PROBE_TIMEOUT_SECONDS, MAX_HELP_PROBE_BYTES
from cmdproof.models import CommandSpec, OptionSpec, SpecSource
from cmdproof.registry import SpecStore, get_default_store, write_cached_spec, write_cached_version
from cmdproof.registry.versions import extract_version

# Trusted allowlist: spec name -> {executable names that may be probed}.
TRUSTED_PROBE_TOOLS: dict[str, tuple[str, ...]] = {
    "git": ("git",),
    "docker": ("docker",),
    "kubectl": ("kubectl",),
    "gh": ("gh",),
    "npm": ("npm",),
    "pnpm": ("pnpm",),
    "pytest": ("pytest",),
    "uv": ("uv",),
    "python": ("python", "python3"),
}

_LONG_OPT_RE = re.compile(r"(?<![\w-])--([a-z][a-z0-9][a-z0-9-]{0,40})")
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


@dataclass
class ProbeResult:
    tool: str
    ok: bool
    executable: str | None = None
    executable_path: str | None = None
    version: str | None = None
    exit_code: int | None = None
    timed_out: bool = False
    truncated: bool = False
    new_options: list[str] = field(default_factory=list)
    cached_spec_path: str | None = None
    duration_ms: float = 0.0
    message: str = ""
    help_snapshot: str | None = None


def _sanitized_env(temp_dir: str) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "TERM": "dumb",
        "HOME": temp_dir,
        "TMP": temp_dir,
        "TEMP": temp_dir,
    }
    if sys.platform == "win32":
        for key in ("SYSTEMROOT", "COMSPEC", "PATHEXT", "USERPROFILE", "WINDIR"):
            if key in os.environ:
                env[key] = os.environ[key]
    return env


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """Kill a timed-out probe, including any child processes it spawned."""
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                shell=False,
            )
        else:
            import signal

            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _run_probe(argv: list[str], *, cwd: str, timeout: float) -> tuple[int | None, str, bool, bool]:
    """Run one probe argv. Returns (exit_code, output, timed_out, truncated)."""
    env = _sanitized_env(cwd)
    kwargs: dict = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    else:
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=cwd,
        env=env,
        shell=False,
        **kwargs,
    )
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_process_tree(proc)
        try:
            out, _ = proc.communicate(timeout=3)
        except Exception:
            out = b""
    text = (out or b"").decode("utf-8", errors="replace")
    text = _ANSI_RE.sub("", text)
    truncated = False
    if len(text) > MAX_HELP_PROBE_BYTES:
        text = text[:MAX_HELP_PROBE_BYTES]
        truncated = True
    return proc.returncode, text, timed_out, truncated


def _discover_long_options(help_text: str) -> set[str]:
    return {"--" + m.group(1) for m in _LONG_OPT_RE.finditer(help_text)}


def probe_tool(
    tool: str,
    *,
    store: SpecStore | None = None,
    timeout: float = HELP_PROBE_TIMEOUT_SECONDS,
    refresh_spec: bool = True,
) -> ProbeResult:
    """Probe a tool on the trusted allowlist and cache the verified result.

    Raises ``ValueError`` when ``tool`` is not on the allowlist.
    """
    start = time.perf_counter()
    name = tool.strip().lower()
    if name not in TRUSTED_PROBE_TOOLS:
        allowed = ", ".join(sorted(TRUSTED_PROBE_TOOLS))
        raise ValueError(f"tool {tool!r} is not on the trusted help-probe allowlist ({allowed})")
    if "/" in tool or "\\" in tool or ".." in tool:
        raise ValueError("executable paths are not accepted; only allowlisted tool names may be probed")
    store = store or get_default_store()
    exe_path = None
    exe_name = None
    for candidate in TRUSTED_PROBE_TOOLS[name]:
        found = shutil.which(candidate)
        if found:
            exe_path = found
            exe_name = candidate
            break
    if not exe_path or not exe_name:
        return ProbeResult(tool=name, ok=False, message=f"executable for '{name}' was not found on PATH")

    # On Windows, npm/pnpm are .cmd shims that need cmd.exe; still pass a fixed
    # argv array with no user-controlled content.
    argv_prefix = [exe_path]
    if sys.platform == "win32" and exe_path.lower().endswith((".cmd", ".bat")):
        argv_prefix = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", exe_path]
        base = argv_prefix
    else:
        base = argv_prefix

    with tempfile.TemporaryDirectory(prefix="cmdproof-probe-", ignore_cleanup_errors=True) as temp_dir:
        version_code, version_out, v_timeout, _ = _run_probe(base + ["--version"], cwd=temp_dir, timeout=timeout)
        version = extract_version(version_out) if not v_timeout else None
        exit_code, help_out, timed_out, truncated = _run_probe(base + ["--help"], cwd=temp_dir, timeout=timeout)

    duration = round((time.perf_counter() - start) * 1000, 2)
    if timed_out:
        return ProbeResult(
            tool=name, ok=False, executable=exe_name, executable_path=exe_path, version=version,
            exit_code=exit_code, timed_out=True, duration_ms=duration,
            message="help probe timed out and was terminated",
        )

    resolved = store.resolve(name)
    discovered = _discover_long_options(help_out)
    new_options: list[str] = []
    cached_path: str | None = None
    if refresh_spec:
        now = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()
        base_spec = resolved.spec if resolved is not None else CommandSpec(
            name=name, executable=exe_name, description=f"{name} (probed)", version_tested=version or "0.0.0",
            version_range="*", source=SpecSource(type="trusted-help-probe"),
        )
        existing_names = {o.long for o in base_spec.global_options if o.long}
        for sub in base_spec.subcommands.values():
            existing_names |= {o.long for o in sub.options if o.long}
        additions: list[OptionSpec] = []
        # Bound how many discovered names are trusted: help output is untrusted
        # data, so cap the number of new top-level options accepted per probe.
        max_new_options = 200
        for opt_name in sorted(discovered - existing_names)[:max_new_options]:
            # Discovery only: value semantics are unknown, so accept both
            # `--opt` and `--opt=value` without claiming more.
            additions.append(
                OptionSpec(
                    long=opt_name,
                    takes_value=True,
                    value_optional=True,
                    value_name="VALUE",
                    description="Discovered by trusted help probe; value semantics not verified",
                )
            )
            new_options.append(opt_name)
        updated = base_spec.model_copy(deep=True)
        updated.global_options = list(updated.global_options) + additions
        updated.source = SpecSource(
            type="trusted-help-probe",
            references=list(base_spec.source.references),
            snapshot="trusted-help-probe (in-memory, not stored)",
            verified_at=now,
            verified_version=version or "unknown",
            notes=(
                "Produced by an explicit `cmdproof specs refresh --allow-help-probe` run. "
                "Existing option metadata was preserved; top-level options discovered in --help "
                "output were added with provisional value semantics (confidence: medium)."
            ),
        )
        if updated is base_spec:
            updated = base_spec.model_copy(deep=True)
        if version:
            updated.version_tested = version
        if additions:
            from cmdproof.models import Confidence

            updated.confidence = Confidence.MEDIUM
        written = write_cached_spec(updated, store.cache_root)
        cached_path = str(written)
        if version:
            write_cached_version(name, version, store.cache_root)
        store.invalidate()
        # Force re-read of cached specs/versions for the default store too.
        try:
            get_default_store().invalidate()
        except Exception:
            pass

    return ProbeResult(
        tool=name,
        ok=True,
        executable=exe_name,
        executable_path=exe_path,
        version=version,
        exit_code=exit_code,
        timed_out=False,
        truncated=truncated,
        new_options=new_options,
        cached_spec_path=cached_path,
        duration_ms=duration,
        message="probe completed; cached specification updated" if cached_path else "probe completed",
        help_snapshot=help_out[:4000] if help_out else None,
    )
