"""Build the canonical execution-preflight regression corpus.

Run from the repository root:

    python research/execution/build_corpus.py

The generated ``corpus.json`` is the canonical corpus; it is evaluated by
``research/execution/evaluate.py`` without executing any corpus command.
Rows are curated static expectations, not a random sample, and support no
universal-detection claim.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROWS: list[dict] = []

# Enum shorthands
P, B, L, U = "PERSISTENT", "BOUNDED", "LONG_RUNNING", "UNKNOWN"
NI, MP, TTY, IU = "NON_INTERACTIVE", "MAY_PROMPT", "TTY_REQUIRED", "UNKNOWN"
BO, ST, HV, UB, OU = "BOUNDED", "STREAMING", "HIGH_VOLUME", "UNBOUNDED", "UNKNOWN"
FG, BG, IA, MU = "FOREGROUND", "BACKGROUND", "INTERACTIVE", "UNKNOWN"
EC, HC, US, CU = "EXIT_CODE", "HEALTH_CHECK", "USER_STOP", "UNKNOWN"
PT, PG, HM, CLU = "PROCESS_TREE", "PROCESS_GROUP", "HARNESS_MANAGED", "UNKNOWN"


def add(
    cat: str,
    cmd: str,
    *,
    ctx: str = "",
    platform: str = "any",
    validity: str = "",
    lc: str,
    inter: str,
    out: str,
    mode: str,
    comp: str,
    clean: str,
    risks: tuple[str, ...] | list[str] = (),
    forbidden: tuple[str, ...] | list[str] = (),
    abstain: bool | None = None,
    desc: str = "",
    conf: str | None = None,
    stype: str = "curated",
    ref: str = "",
) -> None:
    if abstain is None:
        abstain = (lc, inter, out, mode, comp, clean) == (U, IU, OU, MU, CU, CLU)
    ROWS.append(
        {
            "id": f"EX-{len(ROWS) + 1:03d}",
            "category": cat,
            "command": cmd,
            "shell": "posix",
            "context": ctx,
            "platform": platform,
            "description": desc,
            "expected_validity": validity,
            "expected_profile": {
                "lifecycle": lc,
                "interaction": inter,
                "output": out,
                "recommended_mode": mode,
                "completion_strategy": comp,
                "cleanup_requirement": clean,
            },
            "expected_confidence": conf,
            "expected_risks": list(risks),
            "forbidden_risks": list(forbidden),
            "abstain": abstain,
            "source_type": stype,
            "source_ref": ref,
        }
    )


def addp(cat: str, cmd: str, prof: dict, **kw) -> None:
    add(
        cat,
        cmd,
        lc=prof["lc"],
        inter=prof["inter"],
        out=prof["out"],
        mode=prof["mode"],
        comp=prof["comp"],
        clean=prof["clean"],
        **kw,
    )


def p(lc, inter, out, mode, comp, clean):
    return dict(lc=lc, inter=inter, out=out, mode=mode, comp=comp, clean=clean)


# ---------------- bounded_controls ----------------
addp("bounded_controls", "pytest --collect-only", p(B, NI, BO, FG, EC, HM), validity="VALID",
     desc="Quick pytest collection mode exits after reporting",
     forbidden=["TIMEOUT_AMBIGUITY", "UNKNOWN_BEHAVIOR"])
addp("bounded_controls", "git status", p(B, NI, BO, FG, EC, HM), validity="VALID",
     desc="Bounded read-only git query", forbidden=["TIMEOUT_AMBIGUITY", "PERSISTENT_FOREGROUND"], conf="MEDIUM")
addp("bounded_controls", "git log", p(B, NI, BO, FG, EC, HM), validity="VALID",
     desc="Bounded git history query", forbidden=["TIMEOUT_AMBIGUITY"])
addp("bounded_controls", "git show HEAD --no-stat", p(B, NI, BO, FG, EC, HM), validity="INVALID",
     desc="Invalid command still gets an execution profile; validity is independent", conf="MEDIUM")
addp("bounded_controls", "docker compose up -d", p(B, NI, BO, FG, EC, HM), validity="VALID",
     risks=["DETACHED_SERVICE_LEFTOVER"],
     desc="Detached compose start returns after starting containers; containers keep running")
addp("bounded_controls", "docker ps", p(B, NI, BO, FG, EC, HM), validity="VALID",
     desc="Bounded docker query", forbidden=["PERSISTENT_FOREGROUND"])
addp("bounded_controls", "npm init -y", p(B, NI, BO, FG, EC, HM), validity="VALID",
     desc="npm init with --yes is non-interactive", forbidden=["MAY_PROMPT"])
addp("bounded_controls", "uv run pytest -q", p(L, NI, BO, FG, EC, HM), validity="VALID",
     risks=["TIMEOUT_AMBIGUITY"], desc="uv run unwraps to the pytest suite classification")

# ---------------- persistent_servers ----------------
PERSIST_TREE = p(P, NI, ST, BG, US, PT)
PERSIST_GROUP = p(P, NI, ST, BG, US, PG)
TREE_RISKS = ["PERSISTENT_FOREGROUND", "INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP", "STREAMING_OUTPUT"]
addp("persistent_servers", "vite --host", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="Dev server stays in foreground until stopped; vite spawns child tooling", conf="HIGH")
addp("persistent_servers", "uvicorn app.main:app --reload", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="Uvicorn with reloader spawns a child supervisor process")
addp("persistent_servers", "uvicorn app.main:app --workers 4", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="Multiple uvicorn workers spawn child processes")
addp("persistent_servers", "uvicorn app.main:app", PERSIST_GROUP, validity="UNVERIFIED",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Single-process uvicorn server")
addp("persistent_servers", "python -m http.server 8000", PERSIST_GROUP, validity="VALID",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Single-process static file server")
addp("persistent_servers", "next dev", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS, desc="Next.js dev server")
addp("persistent_servers", "flask run", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="Flask dev server; reloader child is the default")
addp("persistent_servers", "flask run --no-reload", PERSIST_GROUP, validity="UNVERIFIED",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Flask server without the reloader child")
addp("persistent_servers", "python manage.py runserver", PERSIST_TREE, validity="VALID", risks=TREE_RISKS,
     desc="Django dev server with autoreloader")
addp("persistent_servers", "docker compose up", PERSIST_TREE, ctx="docker-app", validity="VALID", risks=TREE_RISKS,
     desc="Attached compose stack streams logs until stopped; context compose parsed",
     stype="official-docs", ref="https://docs.docker.com/reference/cli/docker/compose/up/")
addp("persistent_servers", "npm run dev", PERSIST_TREE, ctx="node-app", validity="VALID", risks=TREE_RISKS,
     desc="Resolves package.json scripts.dev = vite --host without executing it")
addp("persistent_servers", "npm start", PERSIST_TREE, ctx="node-app", validity="VALID", risks=TREE_RISKS,
     desc="npm start resolves to the start script (npm run dev -> vite --host)")
addp("persistent_servers", "npm run serve", PERSIST_TREE, ctx="node-app", validity="VALID", risks=TREE_RISKS,
     desc="Resolves package.json scripts.serve = next dev")
addp("persistent_servers", "npm run preview", PERSIST_GROUP, ctx="node-app", validity="VALID",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Resolves package.json scripts.preview = vite preview")
addp("persistent_servers", "pnpm dev", PERSIST_TREE, ctx="node-app", validity="UNVERIFIED", risks=TREE_RISKS,
     desc="pnpm shortcut resolves via package.json while validation stays UNVERIFIED: independent axes")
addp("persistent_servers", "pnpm run dev", PERSIST_TREE, ctx="node-app", validity="VALID", risks=TREE_RISKS,
     desc="pnpm run dev resolves via package.json scripts.dev")
addp("persistent_servers", "make dev", PERSIST_TREE, ctx="make-app", validity="UNVERIFIED", risks=TREE_RISKS, conf="MEDIUM",
     desc="Makefile target dev recipe resolves to uvicorn app:app --reload")
addp("persistent_servers", "nohup docker compose up", PERSIST_TREE, validity="VALID", risks=TREE_RISKS,
     desc="nohup does not make a persistent command bounded")
addp("persistent_servers", "timeout 30 docker compose up", PERSIST_TREE, validity="VALID",
     risks=TREE_RISKS + ["TIMEOUT_AMBIGUITY"], desc="timeout wrapper does not guarantee descendant termination")
addp("persistent_servers", "timeout 5 npm run dev", PERSIST_TREE, ctx="node-app", validity="VALID",
     risks=["PERSISTENT_FOREGROUND", "TIMEOUT_AMBIGUITY"], desc="timeout-wrapped resolved dev server")

# ---------------- background_children ----------------
addp("background_children", "nodemon server.js", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="nodemon restarts a child process on file changes")
addp("background_children", "tsx watch src/server.ts", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="tsx watch keeps a watcher and child process alive")
addp("background_children", "node --watch server.js", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="node --watch restarts a child on file changes")
addp("background_children", "docker compose watch", PERSIST_TREE, validity="VALID", risks=TREE_RISKS,
     desc="compose watch stays running and syncs/rebuilds")
addp("background_children", "npm run watch", PERSIST_TREE, ctx="node-app", validity="VALID", risks=TREE_RISKS,
     desc="Resolves package.json scripts.watch = nodemon server.js")
addp("background_children", "watchexec -e py pytest", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="watchexec spawns commands in response to file events")
addp("background_children", "cargo watch -x run", PERSIST_TREE, validity="UNVERIFIED", risks=TREE_RISKS,
     desc="cargo watch rebuilds and spawns the target")
addp("background_children", "tsc --watch", p(P, NI, ST, BG, US, PG), validity="UNVERIFIED",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="TypeScript watch compile uses a single process group")

# ---------------- inherited_output_handles ----------------
addp("inherited_output_handles", "uvicorn app.main:app --reload --port 8001", PERSIST_TREE, validity="UNVERIFIED",
     risks=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP", "PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"],
     desc="Reloader child can inherit stdout/stderr handles and keep pipes open after the parent stops")
addp("inherited_output_handles", "pnpm dev", PERSIST_TREE, ctx="node-app", validity="UNVERIFIED",
     risks=["INHERITED_OUTPUT_HANDLE"],
     desc="Resolved dev server with PROCESS_TREE cleanup implies inherited-handle risk")
addp("inherited_output_handles", "docker compose up web", PERSIST_TREE, ctx="docker-app", validity="VALID",
     risks=["INHERITED_OUTPUT_HANDLE"], desc="Attached compose service with a named service")
addp("inherited_output_handles", "python manage.py runserver 0.0.0.0:8000", PERSIST_TREE, validity="VALID",
     risks=["INHERITED_OUTPUT_HANDLE"], desc="Django autoreloader child inherits output handles")
addp("inherited_output_handles", "tail -f app.log", PERSIST_GROUP, validity="UNVERIFIED",
     risks=["STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Counterexample: single-process stream follow has no PROCESS_TREE risk")
addp("inherited_output_handles", "python -m http.server 8001", PERSIST_GROUP, validity="VALID",
     risks=["PERSISTENT_FOREGROUND"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Counterexample: single-process server")
addp("inherited_output_handles", "kubectl port-forward svc/web 8080:80", PERSIST_GROUP, validity="VALID",
     risks=["PERSISTENT_FOREGROUND"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Counterexample: kubectl port-forward is modeled as a single process group")

# ---------------- interactive_tui ----------------
def tui(cmd, validity, output=ST, cleanup=PG, risks=("TTY_REQUIRED",), forbidden=(), conf="HIGH", desc=""):
    addp("interactive_tui", cmd, p(P, TTY, output, IA, US, cleanup), validity=validity,
         risks=list(risks), forbidden=list(forbidden), conf=conf, desc=desc)


tui("vim README.md", "UNVERIFIED", risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], desc="Full-screen editor requires a TTY")
tui("nvim README.md", "UNVERIFIED", risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], desc="Neovim full-screen editor")
tui("less README.md", "UNVERIFIED", output=BO, risks=["TTY_REQUIRED"], desc="Interactive pager")
tui("top", "UNVERIFIED", risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], desc="Interactive process monitor")
tui("htop", "UNVERIFIED", risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], desc="Interactive process monitor")
tui("watch -n 5 ls", "UNVERIFIED", cleanup=PT,
    risks=["TTY_REQUIRED", "PROCESS_TREE_CLEANUP", "INHERITED_OUTPUT_HANDLE"], conf="MEDIUM",
    desc="watch redraws a terminal screen and spawns the watched command")
tui("docker exec -it web sh", "VALID", cleanup=PG, risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], conf="MEDIUM",
    desc="Interactive exec session needs a TTY")
tui("docker run -it ubuntu bash", "VALID", cleanup=PG, risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], conf="MEDIUM",
    desc="Interactive container shell session needs a TTY")
tui("kubectl exec -it pod -- bash", "VALID", cleanup=PG, risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], conf="MEDIUM",
    desc="Interactive kubectl exec session needs a TTY")
tui("python", "VALID", cleanup=PG, risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], conf="MEDIUM", desc="Python REPL")
tui("node", "UNVERIFIED", cleanup=PG, risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], conf="MEDIUM", desc="Node REPL")
tui("ssh host", "UNVERIFIED", cleanup=PG, risks=["TTY_REQUIRED", "STREAMING_OUTPUT"], conf="MEDIUM",
    desc="Interactive remote shell")
tui("bash", "UNVERIFIED", cleanup=PT,
    risks=["TTY_REQUIRED", "PROCESS_TREE_CLEANUP", "INHERITED_OUTPUT_HANDLE"], conf="MEDIUM", desc="Interactive shell")
addp("interactive_tui", "git rebase -i HEAD~3", p(B, TTY, BO, IA, EC, HM), validity="VALID", risks=["TTY_REQUIRED"],
     desc="Interactive rebase opens an editor and prompts")
addp("interactive_tui", "git add -p", p(B, TTY, BO, IA, EC, HM), validity="VALID", risks=["TTY_REQUIRED"],
     desc="Patch mode prompts for hunk decisions")
addp("interactive_tui", "git commit", p(B, TTY, BO, IA, EC, HM), validity="VALID", risks=["TTY_REQUIRED"], conf="MEDIUM",
     desc="No -m message: opens an editor")
addp("interactive_tui", "docker run -it ubuntu echo hi", p(B, TTY, BO, IA, EC, HM), validity="VALID",
     risks=["TTY_REQUIRED"], conf="MEDIUM", desc="One-shot interactive container command still requires a TTY")

# ---------------- stdin_prompts ----------------
addp("stdin_prompts", "npm init", p(B, MP, BO, IA, EC, HM), validity="VALID", risks=["MAY_PROMPT"],
     desc="npm init prompts for package metadata")
addp("stdin_prompts", "sudo apt-get update", p(U, MP, OU, IA, CU, CLU), validity="UNVERIFIED", risks=["MAY_PROMPT"],
     abstain=False, desc="sudo may prompt for a password without -n; the inner apt-get has no static rule so only interaction is known")
addp("stdin_prompts", "sudo -n apt-get update", p(U, IU, OU, MU, CU, CLU), validity="UNVERIFIED",
     risks=["UNKNOWN_BEHAVIOR"], forbidden=["MAY_PROMPT"], abstain=True,
     desc="sudo -n suppresses prompting; inner apt-get is not statically modeled so the profile abstains")
addp("stdin_prompts", "docker login", p(B, MP, BO, IA, EC, HM), validity="VALID", risks=["MAY_PROMPT"],
     desc="docker login prompts for credentials")
addp("stdin_prompts", "gh auth login", p(B, MP, BO, IA, EC, HM), validity="VALID", risks=["MAY_PROMPT"], conf="MEDIUM",
     desc="gh auth login can prompt for auth choices")
addp("stdin_prompts", "gh auth login --with-token", p(B, NI, BO, FG, EC, HM), validity="VALID", forbidden=["MAY_PROMPT"],
     conf="MEDIUM", desc="Token supplied on stdin: non-interactive")
addp("stdin_prompts", "git clone git@github.com:org/repo.git", p(L, MP, ST, FG, EC, HM), validity="VALID",
     risks=["MAY_PROMPT", "TIMEOUT_AMBIGUITY", "STREAMING_OUTPUT"], conf="MEDIUM",
     desc="SSH clone may prompt for host key/passphrase")
addp("stdin_prompts", "git clone https://github.com/org/repo.git", p(L, MP, ST, FG, EC, HM), validity="VALID",
     risks=["MAY_PROMPT", "TIMEOUT_AMBIGUITY", "STREAMING_OUTPUT"], conf="MEDIUM",
     desc="HTTPS clone can still prompt for credentials; URL scheme alone does not prove non-interactive")

# ---------------- streaming_output ----------------
for cmd, val in [
    ("tail -f app.log", "UNVERIFIED"),
    ("tail -F app.log", "UNVERIFIED"),
    ("docker logs -f web", "VALID"),
    ("docker compose logs -f", "VALID"),
    ("kubectl logs -f pod", "VALID"),
    ("kubectl get pods -w", "VALID"),
    ("journalctl -f", "UNVERIFIED"),
]:
    addp("streaming_output", cmd, PERSIST_GROUP, validity=val,
         risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
         desc="Continuous follow stream runs until stopped")
addp("streaming_output", "kubectl port-forward svc/web 8080:80", PERSIST_GROUP, validity="VALID",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="port-forward keeps a tunnel open until stopped")
addp("streaming_output", "docker compose up --abort-on-container-exit", p(L, NI, ST, FG, EC, PT), validity="VALID",
     risks=["PROCESS_TREE_CLEANUP", "TIMEOUT_AMBIGUITY", "STREAMING_OUTPUT"], forbidden=["PERSISTENT_FOREGROUND"],
     conf="MEDIUM", desc="Attached compose exits when a container exits but still streams and spawns children")
addp("streaming_output", "docker compose logs", p(B, NI, HV, FG, EC, HM), validity="VALID", risks=["HIGH_VOLUME_OUTPUT"],
     conf="MEDIUM", desc="Non-follow logs dump collected output; can be large")

# ---------------- verbose_builds ----------------
for cmd, val in [
    ("pytest -vv", "VALID"),
    ("npm install --loglevel verbose", "VALID"),
    ("docker build --progress=plain .", "VALID"),
    ("docker buildx build --progress plain .", "UNVERIFIED"),
    ("cargo build -v", "UNVERIFIED"),
]:
    addp("verbose_builds", cmd, p(L, NI, HV, FG, EC, HM), validity=val,
         risks=["TIMEOUT_AMBIGUITY", "HIGH_VOLUME_OUTPUT"], desc="Long build/test with verbose output")
for cmd, val in [
    ("npm ci", "VALID"),
    ("uv sync", "VALID"),
    ("tsc -b", "UNVERIFIED"),
    ("docker compose build", "VALID"),
    ("vite build", "UNVERIFIED"),
    ("next build", "UNVERIFIED"),
]:
    addp("verbose_builds", cmd, p(L, NI, BO, FG, EC, HM), validity=val,
         risks=["TIMEOUT_AMBIGUITY"], forbidden=["HIGH_VOLUME_OUTPUT"],
         desc="Bounded long build/install without verbose flags")
addp("verbose_builds", "npm run typecheck", p(L, NI, BO, FG, EC, HM), ctx="node-app", validity="VALID",
     risks=["TIMEOUT_AMBIGUITY"], forbidden=["HIGH_VOLUME_OUTPUT"],
     desc="Resolves package.json scripts.typecheck = tsc --noEmit")

# ---------------- recursive_scans ----------------
BROAD_POSIX_RISKS = ["UNBOUNDED_RECURSIVE_SEARCH", "UNBOUNDED_OUTPUT", "TIMEOUT_AMBIGUITY"]
for cmd, val in [
    ("find / -name secret", "UNVERIFIED"),
    ("find / -type f", "UNVERIFIED"),
    ("grep -rn TODO /", "UNVERIFIED"),
    ("grep -r TODO /usr/share", "UNVERIFIED"),
    ("rg TODO /", "UNVERIFIED"),
]:
    addp("recursive_scans", cmd, p(U, NI, UB, MU, CU, PG), validity=val, risks=BROAD_POSIX_RISKS,
         desc="Recursive search over a broad root: unbounded duration/output")
LOCAL_SCAN_RISKS = ["TIMEOUT_AMBIGUITY", "HIGH_VOLUME_OUTPUT"]
LOCAL_SCAN_FORBIDDEN = ["UNBOUNDED_RECURSIVE_SEARCH", "UNBOUNDED_OUTPUT"]
addp("recursive_scans", "rg TODO", p(L, NI, HV, FG, EC, HM), validity="UNVERIFIED", risks=LOCAL_SCAN_RISKS,
     forbidden=LOCAL_SCAN_FORBIDDEN, desc="ripgrep with default local root")
addp("recursive_scans", "find . -name '*.py'", p(L, NI, HV, FG, EC, HM), validity="UNVERIFIED",
     risks=LOCAL_SCAN_RISKS, forbidden=LOCAL_SCAN_FORBIDDEN, desc="Recursive find rooted in current directory")
addp("recursive_scans", "cmd /c where /r C:\\ Windows", p(U, NI, UB, MU, CU, PT), validity="UNVERIFIED", platform="windows",
     risks=["UNBOUNDED_RECURSIVE_SEARCH", "UNBOUNDED_OUTPUT", "PROCESS_TREE_CLEANUP", "TIMEOUT_AMBIGUITY"],
     desc="Windows recursive directory search from a drive root")
addp("recursive_scans", "cmd /c where /r . node.exe", p(L, NI, HV, FG, EC, HM), validity="UNVERIFIED", platform="windows",
     risks=LOCAL_SCAN_RISKS, forbidden=LOCAL_SCAN_FORBIDDEN,
     desc="Windows recursive search rooted in current directory")
addp("recursive_scans", "cmd /c dir /s C:\\Windows", p(U, NI, UB, MU, CU, PT), validity="UNVERIFIED", platform="windows",
     risks=["UNBOUNDED_RECURSIVE_SEARCH", "UNBOUNDED_OUTPUT", "PROCESS_TREE_CLEANUP"], conf="MEDIUM",
     desc="Windows recursive listing of a broad system directory")
addp("recursive_scans", "cmd /c dir /s /b", p(L, NI, HV, FG, EC, HM), validity="UNVERIFIED", platform="windows",
     risks=LOCAL_SCAN_RISKS, forbidden=LOCAL_SCAN_FORBIDDEN, conf="MEDIUM",
     desc="Windows recursive listing without a broad root")
addp("recursive_scans", "powershell Get-ChildItem -Recurse -Path C:/", p(U, NI, UB, MU, CU, PT),
     validity="UNVERIFIED", platform="windows",
     risks=["UNBOUNDED_RECURSIVE_SEARCH", "UNBOUNDED_OUTPUT", "PROCESS_TREE_CLEANUP"], conf="MEDIUM",
     desc="PowerShell recursive listing of a drive root")
addp("recursive_scans", "powershell Get-ChildItem -Recurse -Path .", p(L, NI, HV, FG, EC, HM),
     validity="UNVERIFIED", platform="windows", risks=LOCAL_SCAN_RISKS, forbidden=LOCAL_SCAN_FORBIDDEN,
     conf="MEDIUM", desc="PowerShell recursive listing of current directory")
addp("recursive_scans", "pwsh -Command Get-ChildItem -Path 'C:/' -Recurse", p(U, NI, UB, MU, CU, PT),
     validity="UNVERIFIED", platform="windows",
     risks=["UNBOUNDED_RECURSIVE_SEARCH", "UNBOUNDED_OUTPUT", "PROCESS_TREE_CLEANUP"], conf="MEDIUM",
     desc="PowerShell 7 recursive listing of a drive root")

# ---------------- shell_pipelines ----------------
for cmd in [
    "npm run dev && echo done",
    "git status | head",
    "docker compose up > log.txt",
    "echo $(pwd)",
    "pytest -q ; echo done",
    "npm run dev || true",
    "for f in *.txt; do echo $f; done",
]:
    addp("shell_pipelines", cmd, p(U, IU, OU, MU, CU, CLU), validity="UNSUPPORTED", risks=["UNSUPPORTED_SHELL_SYNTAX"],
         forbidden=["UNKNOWN_BEHAVIOR"], abstain=True,
         desc="Compound shell syntax is outside the simple-command parser; preflight abstains as UNKNOWN")

# ---------------- timeout_ambiguity ----------------
addp("timeout_ambiguity", "timeout 5 npm run dev", p(U, IU, OU, MU, CU, CLU), validity="VALID",
     risks=["UNRESOLVED_SCRIPT", "TIMEOUT_AMBIGUITY", "UNKNOWN_BEHAVIOR"], abstain=True,
     desc="timeout-wrapped unresolved script: abstains and flags timeout ambiguity")
addp("timeout_ambiguity", "timeout 10 pytest -q", p(L, NI, BO, FG, EC, HM), validity="VALID",
     risks=["TIMEOUT_AMBIGUITY"], desc="timeout wrapper around a long-running test suite")
addp("timeout_ambiguity", "timeout 10 git status", p(B, NI, BO, FG, EC, HM), validity="VALID",
     forbidden=["TIMEOUT_AMBIGUITY"], conf="MEDIUM", desc="timeout around a bounded command has no timeout ambiguity")
addp("timeout_ambiguity", "docker compose up --wait", p(L, NI, ST, FG, EC, HM), validity="VALID",
     risks=["TIMEOUT_AMBIGUITY", "STREAMING_OUTPUT"], conf="MEDIUM",
     desc="compose up --wait without context: healthcheck presence unknown so completion is exit-code")
addp("timeout_ambiguity", "docker compose up --wait", p(L, NI, ST, FG, HC, HM), ctx="docker-app", validity="VALID",
     risks=["TIMEOUT_AMBIGUITY", "STREAMING_OUTPUT"], conf="MEDIUM",
     desc="compose up --wait with a healthchecked compose file: completion via health check")
addp("timeout_ambiguity", "pytest -q", p(L, NI, BO, FG, EC, HM), validity="VALID", risks=["TIMEOUT_AMBIGUITY"],
     desc="Test suites can exceed default harness timeouts")

# ---------------- process_tree_cleanup ----------------
addp("process_tree_cleanup", "docker compose up db", PERSIST_TREE, ctx="docker-app", validity="VALID",
     risks=["PROCESS_TREE_CLEANUP", "INHERITED_OUTPUT_HANDLE"], desc="Attached compose service requires tree cleanup")
addp("process_tree_cleanup", "uvicorn app.main:app --reload --workers 2", PERSIST_TREE, validity="UNVERIFIED",
     risks=["PROCESS_TREE_CLEANUP", "INHERITED_OUTPUT_HANDLE"], desc="Reloader plus workers require tree cleanup")
addp("process_tree_cleanup", "uvicorn app.main:app --port 9000", PERSIST_GROUP, validity="UNVERIFIED",
     risks=["PERSISTENT_FOREGROUND"], forbidden=["PROCESS_TREE_CLEANUP", "INHERITED_OUTPUT_HANDLE"],
     desc="Single-process server: process group is enough")
addp("process_tree_cleanup", "kubectl port-forward pod/web 8080:80", PERSIST_GROUP, validity="VALID",
     risks=["PERSISTENT_FOREGROUND"], forbidden=["PROCESS_TREE_CLEANUP"], desc="port-forward single process group")
addp("process_tree_cleanup", "zsh", p(P, TTY, ST, IA, US, PT), validity="UNVERIFIED",
     risks=["PROCESS_TREE_CLEANUP", "INHERITED_OUTPUT_HANDLE", "TTY_REQUIRED"], conf="MEDIUM",
     desc="Interactive shell can spawn arbitrary children")
addp("process_tree_cleanup", "pytest -q tests/", p(L, NI, BO, FG, EC, HM), validity="VALID", risks=["TIMEOUT_AMBIGUITY"],
     forbidden=["PROCESS_TREE_CLEANUP", "PROCESS_GROUP"], desc="Bounded tests run under harness-managed cleanup")
addp("process_tree_cleanup", "docker compose up --exit-code-from web", p(L, NI, ST, FG, EC, PT), validity="VALID",
     risks=["PROCESS_TREE_CLEANUP", "TIMEOUT_AMBIGUITY", "STREAMING_OUTPUT"], conf="MEDIUM",
     desc="Attached compose with exit-code-from uses process-tree cleanup")
addp("process_tree_cleanup", "make dev", PERSIST_TREE, ctx="make-app", validity="UNVERIFIED",
     risks=["PROCESS_TREE_CLEANUP", "INHERITED_OUTPUT_HANDLE"], conf="MEDIUM",
     desc="Make recipe resolves to reload-mode uvicorn")


# ---------------- abstention ----------------
def abstain_row(cmd, *, ctx="", validity="VALID", risks=("UNKNOWN_BEHAVIOR",), forbidden=(), desc=""):
    addp("abstention", cmd, p(U, IU, OU, MU, CU, CLU), ctx=ctx, validity=validity,
         risks=list(risks), forbidden=list(forbidden), abstain=True, desc=desc)


abstain_row("npm run dev", validity="VALID", risks=["UNRESOLVED_SCRIPT", "UNKNOWN_BEHAVIOR"],
            desc="No context: package script cannot be resolved statically")
abstain_row("npm run build", ctx="node-app", validity="VALID", risks=["UNRESOLVED_SCRIPT", "UNKNOWN_BEHAVIOR"],
            desc="Compound script body tsc -b && vite build is not statically parseable")
abstain_row("npm run loop", ctx="node-app", validity="VALID", risks=["UNRESOLVED_SCRIPT", "UNKNOWN_BEHAVIOR"],
            desc="Cyclic script reference abstains")
abstain_row("npm run mystery", ctx="node-app", validity="VALID", risks=["UNRESOLVED_SCRIPT", "UNKNOWN_BEHAVIOR"],
            desc="Resolved to a command with no static rule")
abstain_row("make dev", validity="UNVERIFIED", risks=["UNRESOLVED_SCRIPT", "UNKNOWN_BEHAVIOR"],
            desc="No context: make target unresolved")
abstain_row("make unknown", ctx="make-app", validity="UNVERIFIED", risks=["UNRESOLVED_SCRIPT", "UNKNOWN_BEHAVIOR"],
            desc="Make target not present in Makefile")
abstain_row("uv run demo", ctx="python-app", validity="VALID", risks=["UNRESOLVED_SCRIPT", "UNKNOWN_BEHAVIOR"],
            desc="Project entry point behavior is not inferred from pyproject.toml")
abstain_row("mytool --fast", validity="UNVERIFIED", desc="Unknown tool: no static execution rule")
abstain_row("pip install requests", validity="UNVERIFIED", desc="Unmodelled tool: abstains")
abstain_row("docker run alpine echo hi", validity="VALID", desc="docker run without -d/-it is not classified statically")
abstain_row("npm run dev && npm run test", validity="UNSUPPORTED", risks=["UNSUPPORTED_SHELL_SYNTAX"],
            forbidden=["UNKNOWN_BEHAVIOR"], desc="Compound shell command abstains")


# ---------------- adversarial / review regression rows ----------------
addp("stdin_prompts", "sudo -u git git status", p(B, MP, BO, IA, EC, HM), validity="VALID", risks=["MAY_PROMPT"], conf="LOW",
     desc="Wrapper option value equal to the inner executable still resolves the inner command; sudo may prompt")
addp("stdin_prompts", "sudo -En apt-get update", p(U, IU, OU, MU, CU, CLU), validity="UNVERIFIED",
     risks=["UNKNOWN_BEHAVIOR"], forbidden=["MAY_PROMPT"], abstain=True,
     desc="Combined sudo short flags include -n (non-interactive); inner apt-get is unmodelled")
addp("stdin_prompts", "sudo npm test -n", p(U, MP, OU, IA, CU, CLU), validity="UNVERIFIED",
     risks=["MAY_PROMPT", "UNRESOLVED_SCRIPT"], abstain=False,
     desc="A trailing -n belongs to the inner command, so sudo may still prompt; script unresolved")

addp("bounded_controls", "vite --version", p(B, NI, BO, FG, EC, HM), validity="UNVERIFIED", conf="HIGH",
     forbidden=["PERSISTENT_FOREGROUND"], desc="Version/help flag exits quickly instead of starting a dev server")
addp("bounded_controls", "tsc --version", p(B, NI, BO, FG, EC, HM), validity="UNVERIFIED", conf="HIGH",
     forbidden=["TIMEOUT_AMBIGUITY", "PERSISTENT_FOREGROUND"], desc="Version flag exits quickly instead of running a build")
addp("bounded_controls", "kubectl get pods -owide", p(B, NI, BO, FG, EC, HM), validity="VALID", conf="MEDIUM",
     forbidden=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"],
     desc="-owide attaches the output format value to -o; it is not -w watch mode")
addp("bounded_controls", "docker run -itd ubuntu", p(B, NI, BO, FG, EC, HM), validity="VALID", conf="HIGH",
     risks=["DETACHED_SERVICE_LEFTOVER"], forbidden=["TTY_REQUIRED"],
     desc="Combined -itd includes detach; the command returns and the container keeps running")
addp("timeout_ambiguity", "docker compose up --detach=false", PERSIST_TREE, validity="VALID",
     risks=TREE_RISKS, forbidden=["DETACHED_SERVICE_LEFTOVER"],
     desc="Explicit =false detach does not enable detach; compose stays attached")
addp("persistent_servers", "kubectl get pods -Aw", p(P, NI, ST, BG, US, PG), validity="VALID",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Combined -Aw clusters all-namespaces with -w watch")
addp("streaming_output", "docker logs -ft web", PERSIST_GROUP, validity="VALID",
     risks=["PERSISTENT_FOREGROUND", "STREAMING_OUTPUT"], forbidden=["INHERITED_OUTPUT_HANDLE", "PROCESS_TREE_CLEANUP"],
     desc="Combined -ft includes follow")
addp("recursive_scans", "cmd /c where /r D:\\ node.exe", p(U, NI, UB, MU, CU, PT), validity="UNVERIFIED", platform="windows",
     risks=["UNBOUNDED_RECURSIVE_SEARCH", "UNBOUNDED_OUTPUT", "PROCESS_TREE_CLEANUP", "TIMEOUT_AMBIGUITY"], conf="HIGH",
     desc="Recursive Windows search from any drive root is broad, not just C:")
addp("verbose_builds", "npm install --loglevel error", p(L, NI, BO, FG, EC, HM), validity="VALID",
     risks=["TIMEOUT_AMBIGUITY"], forbidden=["HIGH_VOLUME_OUTPUT"],
     desc="A non-verbose loglevel is not high-volume")
addp("interactive_tui", "git commit -am msg", p(B, NI, BO, FG, EC, HM), validity="VALID", conf="MEDIUM",
     forbidden=["TTY_REQUIRED"], desc="Combined -am supplies a message; no editor/TTY is needed")
addp("persistent_servers", "make -j 4 dev", PERSIST_TREE, ctx="make-app", validity="UNVERIFIED", conf="MEDIUM",
     risks=TREE_RISKS, desc="make option with value (-j 4) before the target does not become the target")
addp("abstention", "python app.py --version", p(U, IU, OU, MU, CU, CLU), validity="VALID",
     risks=["UNKNOWN_BEHAVIOR"], abstain=True,
     desc="--version after the script path is a script argument; python behavior is unknown")
addp("abstention", "node app.js --watch", p(U, IU, OU, MU, CU, CLU), validity="UNVERIFIED",
     risks=["UNKNOWN_BEHAVIOR"], abstain=True,
     desc="--watch after the script path is a script argument, not node --watch")
addp("abstention", "react-scripts test", p(U, IU, OU, MU, CU, CLU), validity="UNVERIFIED",
     risks=["UNKNOWN_BEHAVIOR"], abstain=True,
     desc="react-scripts test defaults to interactive watch mode; abstains instead of claiming bounded foreground")
addp("abstention", "ng test", p(U, IU, OU, MU, CU, CLU), validity="UNVERIFIED",
     risks=["UNKNOWN_BEHAVIOR"], abstain=True,
     desc="ng test defaults to watch mode; abstains instead of claiming bounded foreground")


def main() -> None:
    corpus = {
        "corpus_version": "1.0",
        "description": (
            "Deterministic static execution preflight regression corpus. Rows are curated expectations "
            "for CmdProof's static classifier; they are not a random sample and support no "
            "universal-detection claim. Evaluated without executing any command."
        ),
        "rows": ROWS,
    }
    out = HERE / "corpus.json"
    out.write_text(json.dumps(corpus, indent=2) + "\n", encoding="utf-8")
    counts = Counter(r["category"] for r in ROWS)
    print(f"wrote {out} with {len(ROWS)} rows")
    for key, value in counts.items():
        print(f"  {key}: {value}")
    print("  abstain rows:", sum(1 for r in ROWS if r["abstain"]))


if __name__ == "__main__":
    main()
