"""Harness-specific execution guidance for static preflight.

Capabilities were checked against official documentation/source on 2027-01-01.
Interfaces change; this module produces *guidance only* and never claims that
CmdProof can enforce background execution, cancellation or process cleanup in a
host harness. When a harness's behavior could not be verified here it is
described conservatively.
"""

from __future__ import annotations

from .models import (
    CleanupRequirement,
    ExecutionProfile,
    HarnessGuidance,
    Interaction,
    Lifecycle,
    OutputBehavior,
    RecommendedMode,
    TimeoutRisk,
)

HARNESS_IDS = ("opencode", "claude-code", "codex", "cline", "vscode-copilot")
KNOWN_HARNESS_IDS = ("generic", *HARNESS_IDS)

_HARNESS_INFO: dict[str, dict[str, object]] = {
    "opencode": {
        "display_name": "OpenCode",
        "background": (
            "Use the shell tool with background: true; background calls return immediately, "
            "have no timeout unless one is supplied, and notify the session when they finish."
        ),
        "timeout": "The shell tool foreground timeout defaults to two minutes; pass timeout in ms when needed.",
        "cancel": "Use the host's task/session stop controls and verify the process and descendants are gone.",
        "output": "Large output is shortened and complete output is retained in a managed file.",
        "cleanup": "The shell runs with the host user's process authority; do not assume descendants are terminated automatically.",
        "sources": [
            "https://github.com/anomalyco/opencode/blob/dev/services/site/src/docs/content/tools.mdx",
        ],
    },
    "claude-code": {
        "display_name": "Claude Code",
        "background": (
            "Use the Bash tool with run_in_background: true and keep the returned backgroundTaskId; "
            "stop it with TaskStop (or the task controls) when done."
        ),
        "timeout": (
            "Foreground Bash calls default to a two-minute timeout with a ten-minute ceiling "
            "(BASH_DEFAULT_TIMEOUT_MS / BASH_MAX_TIMEOUT_MS). Unattended sessions apply a background "
            "time limit (30 minutes by default, capped at two hours unless raised)."
        ),
        "cancel": "TaskStop stops a running background task; stopping the task is not a guarantee that every descendant process was killed in all environments.",
        "output": "stdout and stderr are merged; long inline output is saved to a file (bashOutputMaxChars limits inline output).",
        "cleanup": "Verify process-tree cleanup after stopping a task; public issue reports describe orphaned descendants on some platforms.",
        "sources": [
            "https://code.claude.com/docs/en/tools-reference",
            "https://code.claude.com/docs/en/agent-sdk/python",
        ],
    },
    "codex": {
        "display_name": "OpenAI Codex",
        "background": (
            "Avoid a blocking exec_command call for a persistent process. exec_command runs in a PTY "
            "and returns output or a session_id for ongoing interaction; continue with write_stdin."
        ),
        "timeout": "Long-running exec_command calls can return output or a session_id before the process exits; do not assume foreground completion implies termination.",
        "cancel": "Use the session/tool controls for ongoing sessions; public issue reports describe descendant cleanup failures on Windows, so do not assume process-tree cleanup.",
        "output": "Output can be truncated; a session_id keeps the process available for further output or input.",
        "cleanup": "Verify no descendant processes remain after stopping a command.",
        "sources": [
            "https://github.com/openai/codex/blob/main/codex-rs/core/src/tools/handlers/shell_spec.rs",
            "https://github.com/openai/codex/blob/main/codex-rs/core/src/unified_exec/process_manager.rs",
        ],
    },
    "cline": {
        "display_name": "Cline",
        "background": (
            "Prefer the foreground terminal for long-running bounded work. Background Console run_commands "
            "was reported (issue #13246, open at 2027-01-01) to have a hard-coded 30-second timeout; "
            "verify the behavior in your installed Cline version."
        ),
        "timeout": "Background Console may time out after about 30 seconds according to issue #13246; the foreground terminal allows much longer commands in the reported versions.",
        "cancel": "The CLI abort path propagates to in-flight run_commands and kills the process tree; verify the extension/version you use.",
        "output": "Terminal output handling depends on the selected mode; very large output should be redirected or narrowed.",
        "cleanup": "The CLI abort path kills the in-flight run_commands process tree; verify the installed version's behavior.",
        "sources": [
            "https://github.com/cline/cline/issues/13246",
            "https://github.com/cline/cline/blob/main/apps/cli/src/runtime/run-agent.ts",
            "https://github.com/cline/cline/blob/main/docs/usage/cli-overview.mdx",
        ],
    },
    "vscode-copilot": {
        "display_name": "VS Code / GitHub Copilot Agent",
        "background": (
            "Start the terminal call in the background (for example with Continue in Background) and use "
            "awaitTerminal to wait for completion; use killTerminal to stop background terminals."
        ),
        "timeout": "The agent terminal tool requires a timeout value for calls (0 means no timeout); chat.tools.terminal.enforceTimeoutFromModel controls honoring it.",
        "cancel": "killTerminal stops background terminals; verify descendant cleanup where shells spawn processes.",
        "output": "Background terminal output remains available in chat; awaitTerminal returns collected output.",
        "cleanup": "Background terminals are cleaned up when their command finishes; use killTerminal for explicit cleanup.",
        "sources": [
            "https://github.com/microsoft/vscode-docs/blob/main/docs/agents/run/tools.md",
            "https://github.com/microsoft/vscode-docs/blob/main/release-notes/v1_109.md",
        ],
    },
    "generic": {
        "display_name": "Generic agent harness",
        "background": "Start it as a background/background-task command; do not wait for it in a foreground call.",
        "timeout": "No generic harness timeout is assumed; use the harness's own limit and expect ambiguity if it expires.",
        "cancel": "Use the host's stop/cancel control and verify the process and descendants are gone.",
        "output": "Streamed or large output may be truncated by the host; retain a file or session if you need the full output.",
        "cleanup": "Cleanup requirements depend on the host; do not assume the whole process tree is killed.",
        "sources": [],
    },
}


def normalize_harness(harness: str | None) -> str:
    """Validate a harness identifier; return ``"generic"`` when omitted."""
    if harness is None or harness == "":
        return "generic"
    normalized = str(harness).strip().lower()
    aliases = {"claude": "claude-code", "claudecode": "claude-code", "copilot": "vscode-copilot", "vscode": "vscode-copilot"}
    normalized = aliases.get(normalized, normalized)
    if normalized not in KNOWN_HARNESS_IDS:
        valid = ", ".join(KNOWN_HARNESS_IDS)
        raise ValueError(f"unknown harness {harness!r}; valid values: {valid}")
    return normalized


def _timeout_risk(profile: ExecutionProfile) -> TimeoutRisk:
    if profile.lifecycle == Lifecycle.PERSISTENT or profile.output == OutputBehavior.UNBOUNDED:
        return TimeoutRisk.HIGH
    if profile.interaction == Interaction.TTY_REQUIRED:
        return TimeoutRisk.HIGH
    if profile.lifecycle == Lifecycle.LONG_RUNNING or profile.interaction == Interaction.MAY_PROMPT:
        return TimeoutRisk.MEDIUM
    if profile.lifecycle == Lifecycle.UNKNOWN:
        return TimeoutRisk.UNKNOWN
    return TimeoutRisk.LOW


def recommend_harness(profile: ExecutionProfile, harness: str | None) -> HarnessGuidance:
    """Build deterministic guidance from the execution profile and verified harness docs."""
    key = normalize_harness(harness)
    info = _HARNESS_INFO[key]
    run_mode = profile.recommended_mode
    tty_required = profile.interaction == Interaction.TTY_REQUIRED
    may_prompt = profile.interaction == Interaction.MAY_PROMPT
    background_required = run_mode == RecommendedMode.BACKGROUND
    interactive_required = tty_required or (may_prompt and run_mode == RecommendedMode.INTERACTIVE)
    timeout_risk = _timeout_risk(profile)

    background_text = str(info["background"])
    timeout_text = str(info["timeout"])
    cancel_text = str(info["cancel"])
    output_text = str(info["output"])
    cleanup_text = str(info["cleanup"])

    if run_mode == RecommendedMode.INTERACTIVE and tty_required:
        action = (
            "Requires a terminal (TTY); do not run through a non-interactive agent shell. "
            "Ask the user to run it in an interactive terminal."
        )
    elif run_mode == RecommendedMode.INTERACTIVE and may_prompt:
        action = (
            "May wait for input. Prefer an explicit non-interactive flag; otherwise run it in an "
            "interactive terminal instead of an agent shell without a TTY."
        )
    elif run_mode == RecommendedMode.BACKGROUND:
        action = background_text
    elif run_mode == RecommendedMode.FOREGROUND:
        if profile.lifecycle == Lifecycle.LONG_RUNNING:
            action = "Foreground command is long-running: allow enough time or run it in the background if the host supports it. " + timeout_text
        elif profile.lifecycle == Lifecycle.BOUNDED:
            action = "Run in the foreground and wait for the exit code."
        else:
            action = "Run in the foreground; the static profile has limited evidence about its duration."
    elif run_mode == RecommendedMode.UNKNOWN:
        if profile.output == OutputBehavior.UNBOUNDED or profile.lifecycle == Lifecycle.UNKNOWN:
            action = (
                "Do not run this unguarded. Narrow the command or inspect the unresolved script/target first; "
                "if it must run, use an explicit timeout and verify termination and cleanup."
            )
        else:
            action = "Do not guess: inspect the command or project context before running it in the harness."
    else:  # pragma: no cover - exhaustive enum
        action = "Do not guess: inspect the command before running it."

    if profile.cleanup_requirement == CleanupRequirement.PROCESS_TREE:
        cleanup = "Expect child processes/descendants (PROCESS_TREE). " + cleanup_text
    elif profile.cleanup_requirement == CleanupRequirement.PROCESS_GROUP:
        cleanup = "Stop the process group; verify no child remains. " + cleanup_text
    elif profile.cleanup_requirement == CleanupRequirement.HARNESS_MANAGED:
        cleanup = "Normal harness job cleanup is expected for this bounded command."
    else:
        cleanup = "Cleanup requirement is UNKNOWN; do not assume the whole process tree is killed."

    if profile.interaction == Interaction.TTY_REQUIRED:
        cancellation = "The command needs an interactive terminal; the agent shell should not start it."
    elif profile.recommended_mode == RecommendedMode.BACKGROUND or timeout_risk in (TimeoutRisk.HIGH, TimeoutRisk.MEDIUM):
        cancellation = cancel_text
    else:
        cancellation = "Normal harness cancellation is sufficient; verify the exit status."

    if profile.output == OutputBehavior.UNBOUNDED:
        output_handling = "Output may be unbounded; narrow scope or redirect output to a file before running. " + output_text
    elif profile.output == OutputBehavior.HIGH_VOLUME:
        output_handling = "Output may be large; expect truncation and redirect to a file if full output is needed. " + output_text
    elif profile.output == OutputBehavior.STREAMING:
        output_handling = "Output streams continuously; a foreground call may collect or truncate endless output. " + output_text
    else:
        output_handling = output_text

    return HarnessGuidance(
        harness=key,
        display_name=str(info["display_name"]),
        run_mode=run_mode,
        background_required=background_required,
        interactive_terminal_required=interactive_required,
        timeout_risk=timeout_risk,
        action=action.strip(),
        cancellation=cancellation,
        output_handling=output_handling,
        cleanup=cleanup,
        enforcement="guidance_only",
        source_refs=list(info["sources"]),  # type: ignore[arg-type]
    )
