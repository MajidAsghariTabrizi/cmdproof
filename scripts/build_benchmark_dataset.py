#!/usr/bin/env python3
"""Build the deterministic CmdProof benchmark datasets (JSONL).

Each record: id, category, tool, command (or argv), target_version,
expected_status, expected_codes, expected_suggestion.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "datasets"

VALID: list[tuple[str, str]] = [
    ("pytest", "pytest --verbose tests/"),
    ("pytest", "pytest -q -x --maxfail=3 tests/test_api.py"),
    ("pytest", "pytest -k 'not slow' -m smoke tests/"),
    ("pytest", "pytest --tb=short --color=yes --capture=no --durations=10"),
    ("pytest", "pytest --junit-xml=report.xml --import-mode=importlib --doctest-modules"),
    ("pytest", "pytest -p no:cacheprovider --no-header --no-summary --lf"),
    ("python", "python --version"),
    ("python", "python -m pytest -x"),
    ("python", "python -X dev -W error -u -OO script.py"),
    ("python", "python -c 'print(1)' --anything-after"),
    ("python3", "python3 -m venv .venv"),
    ("git", "git status -sb"),
    ("git", "git commit -m 'fix: typo' --amend --no-verify"),
    ("git", "git push origin main --force-with-lease"),
    ("git", "git pull --rebase origin main"),
    ("git", "git log --oneline --graph --decorate -n 10"),
    ("git", "git log --author='Jane' --grep='fix' --since='2 weeks ago'"),
    ("git", "git diff --staged --stat"),
    ("git", "git checkout -b feature/login"),
    ("git", "git switch -c feature/login"),
    ("git", "git stash push -u -m wip"),
    ("git", "git stash pop --index"),
    ("git", "git remote add origin git@example.com:x.git"),
    ("git", "git worktree add ../wt -b topic"),
    ("git", "git config --global user.name 'A'"),
    ("git", "git config --type=path --get core.excludesfile"),
    ("git", "git rev-parse --abbrev-ref HEAD"),
    ("git", "git clone https://example.com/repo.git target"),
    ("git", "git -C repo -c user.name=X commit -m x"),
    ("docker", "docker ps -a --format json"),
    ("docker", "docker run -it --rm -p 8080:80 nginx:latest"),
    ("docker", "docker run --rm alpine sh -c 'echo hi'"),
    ("docker", "docker build -t myapp:1.0 ."),
    ("docker", "docker exec -it web sh"),
    ("docker", "docker logs -f --tail 100 web"),
    ("docker", "docker image ls --filter dangling=true"),
    ("docker", "docker image prune -a -f"),
    ("docker", "docker container ls -a"),
    ("docker", "docker network ls"),
    ("docker", "docker volume rm data"),
    ("docker", "docker system df"),
    ("docker", "docker system prune -af"),
    ("docker", "docker tag src:1 dst:2"),
    ("docker", "docker compose up -d --build"),
    ("docker", "docker compose down -v"),
    ("docker", "docker compose logs -f --tail=50 web"),
    ("docker", "docker compose exec web sh"),
    ("docker", "docker compose run --rm web pytest -q"),
    ("docker", "docker compose ps --format json"),
    ("docker", "docker compose build --no-cache"),
    ("docker", "docker compose config --quiet"),
    ("kubectl", "kubectl get pods"),
    ("kubectl", "kubectl get pods -n prod -o wide"),
    ("kubectl", "kubectl get pods --all-namespaces"),
    ("kubectl", "kubectl describe pod web"),
    ("kubectl", "kubectl apply -f deployment.yaml"),
    ("kubectl", "kubectl create deployment web --image=nginx"),
    ("kubectl", "kubectl delete pod web --grace-period=0 --force"),
    ("kubectl", "kubectl logs -f pod/web -c app"),
    ("kubectl", "kubectl exec -it web -- sh"),
    ("kubectl", "kubectl port-forward svc/web 8080:80"),
    ("kubectl", "kubectl rollout status deployment/web"),
    ("kubectl", "kubectl rollout restart deployment/web"),
    ("kubectl", "kubectl config get-contexts"),
    ("kubectl", "kubectl config use-context prod"),
    ("kubectl", "kubectl config set-context prod --namespace=prod"),
    ("kubectl", "kubectl explain pod.spec --recursive"),
    ("kubectl", "kubectl top pods"),
    ("kubectl", "kubectl top nodes"),
    ("kubectl", "kubectl auth can-i create pods"),
    ("kubectl", "kubectl set image deployment/web web=nginx:1.27"),
    ("kubectl", "kubectl scale deployment web --replicas=3"),
    ("gh", "gh auth status"),
    ("gh", "gh auth login --with-token"),
    ("gh", "gh repo clone owner/repo"),
    ("gh", "gh repo view owner/repo --web"),
    ("gh", "gh issue create --title 'Bug' --body 'Details'"),
    ("gh", "gh issue list --state closed --limit 10"),
    ("gh", "gh pr create --title 'x' --body 'y' --base main --fill"),
    ("gh", "gh pr list --state open --assignee @me"),
    ("gh", "gh pr view 12 --json title,state --jq .title"),
    ("gh", "gh pr new --fill"),
    ("gh", "gh pr merge 12 --squash --delete-branch"),
    ("gh", "gh run list --workflow ci.yml"),
    ("gh", "gh run view 12345 --log-failed"),
    ("gh", "gh workflow run deploy.yml -f env=prod"),
    ("gh", "gh release create v1.0 --generate-notes"),
    ("gh", "gh api repos/{owner}/{repo} --jq .id"),
    ("gh", "gh search repos cmdproof --limit 5"),
    ("npm", "npm install"),
    ("npm", "npm install --save-dev typescript"),
    ("npm", "npm i -D typescript"),
    ("npm", "npm ci --no-audit --no-fund"),
    ("npm", "npm test -- --watch"),
    ("npm", "npm run build -- --mode production"),
    ("npm", "npm publish --access public --dry-run"),
    ("npm", "npm view react version"),
    ("npm", "npm ls --depth=0"),
    ("npm", "npm audit fix"),
    ("npm", "npm config get registry"),
    ("npm", "npm cache clean --force"),
    ("npm", "npm install --no-save"),
    ("npm", "npm install --save-dev=false"),
    ("npm", "npm --version"),
    ("pnpm", "pnpm install"),
    ("pnpm", "pnpm add -D typescript"),
    ("pnpm", "pnpm add --save-dev vitest"),
    ("pnpm", "pnpm remove lodash"),
    ("pnpm", "pnpm run build"),
    ("pnpm", "pnpm test -- --watch"),
    ("pnpm", "pnpm --filter web run build"),
    ("pnpm", "pnpm -r exec tsc"),
    ("pnpm", "pnpm dlx create-vite"),
    ("pnpm", "pnpm exec vitest run"),
    ("pnpm", "pnpm publish --access public"),
    ("pnpm", "pnpm store prune"),
    ("pnpm", "pnpm why react"),
    ("pnpm", "pnpm --version"),
    ("uv", "uv --version"),
    ("uv", "uv sync --all-extras --frozen"),
    ("uv", "uv lock --upgrade"),
    ("uv", "uv add --dev requests"),
    ("uv", "uv remove httpx"),
    ("uv", "uv run pytest -x --tb=short"),
    ("uv", "uv run --with requests python script.py"),
    ("uv", "uv tool install ruff"),
    ("uv", "uv tool run ruff check ."),
    ("uv", "uv pip install -e '.[dev]'"),
    ("uv", "uv pip compile requirements.in -o requirements.txt"),
    ("uv", "uv python install 3.12"),
    ("uv", "uv venv --python 3.12"),
    ("uv", "uv build --wheel"),
    ("uv", "uv cache clean"),
    ("uv", "uv init myproj --lib"),
    ("wrapper", "sudo -u root git status"),
    ("wrapper", "env FOO=1 FOO2=2 pytest -q"),
    ("wrapper", "timeout 30 docker ps -a"),
    ("wrapper", "command git status"),
    ("wrapper", "time -p pytest -q"),
    ("wrapper", "nohup pytest -x"),
    ("wrapper", "sudo env FOO=1 pytest -q"),
]

INVALID: list[tuple[str, str, list[str], str | None]] = [
    ("pytest", "pytest --verbsoe", ["UNKNOWN_OPTION"], "--verbose"),
    ("pytest", "pytest --tb=wrong", ["INVALID_OPTION_VALUE"], None),
    ("pytest", "pytest --color=maybe", ["INVALID_OPTION_VALUE"], None),
    ("pytest", "pytest --maxfail", ["MISSING_OPTION_VALUE"], None),
    ("pytest", "pytest -k", ["MISSING_OPTION_VALUE"], None),
    ("pytest", "pytest --unknown-flag", ["UNKNOWN_OPTION"], None),
    ("pytest", "pytest -Z", ["UNKNOWN_OPTION"], None),
    ("pytest", "pytest --verbsoe --tb=wrong", ["UNKNOWN_OPTION", "INVALID_OPTION_VALUE"], None),
    ("python", "python --badopt", ["UNKNOWN_OPTION"], None),
    ("python", "python -m", ["MISSING_OPTION_VALUE"], None),
    ("python", "python -c", ["MISSING_OPTION_VALUE"], None),
    ("python", "python --check-hash-based-pycs=sometimes", ["INVALID_OPTION_VALUE"], None),
    ("python", "python -z script.py", ["UNKNOWN_OPTION"], None),
    ("git", "git comit -m x", ["UNKNOWN_SUBCOMMAND"], "commit"),
    ("git", "git status --badopt", ["UNKNOWN_OPTION"], None),
    ("git", "git status --verbos", ["UNKNOWN_OPTION"], "--verbose"),
    ("git", "git commit -m", ["MISSING_OPTION_VALUE"], None),
    ("git", "git commit --amend --no-verify=yes", ["INVALID_OPTION_VALUE"], None),
    ("git", "git remote add origin", ["MISSING_REQUIRED_ARGUMENT"], None),
    ("git", "git stash pop --bad", ["UNKNOWN_OPTION"], None),
    ("git", "git stash foo", ["UNKNOWN_SUBCOMMAND"], None),
    ("git", "git --badglobal status", ["UNKNOWN_OPTION"], None),
    ("docker", "docker run --invalid-flag", ["UNKNOWN_OPTION", "MISSING_REQUIRED_ARGUMENT"], None),
    ("docker", "docker run", ["MISSING_REQUIRED_ARGUMENT"], None),
    ("docker", "docker ps --formatt json", ["UNKNOWN_OPTION"], "--format"),
    ("docker", "docker push", ["MISSING_REQUIRED_ARGUMENT"], None),
    ("docker", "docker exec", ["MISSING_REQUIRED_ARGUMENT"], None),
    ("docker", "docker build --tag", ["MISSING_OPTION_VALUE"], None),
    ("docker", "docker compose up --invalid-flag", ["UNKNOWN_OPTION"], None),
    ("docker", "docker compose up --detatch", ["UNKNOWN_OPTION"], "--detach"),
    ("docker", "docker compose exec", ["MISSING_REQUIRED_ARGUMENT"], None),
    ("kubectl", "kubectl get pods --namespce prod", ["UNKNOWN_OPTION"], "--namespace"),
    ("kubectl", "kubectl rollut status deploy/web", ["UNKNOWN_SUBCOMMAND"], "rollout"),
    ("kubectl", "kubectl get pods --namespace", ["MISSING_OPTION_VALUE"], None),
    ("kubectl", "kubectl apply --fil deployment.yaml", ["UNKNOWN_OPTION"], "--filename"),
    ("kubectl", "kubectl get pods -Z", ["UNKNOWN_OPTION"], None),
    ("kubectl", "kubectl config use-contxt prod", ["UNKNOWN_SUBCOMMAND"], "use-context"),
    ("gh", "gh pr create --titel x", ["UNKNOWN_OPTION"], "--title"),
    ("gh", "gh pr creat", ["UNKNOWN_SUBCOMMAND"], "create"),
    ("gh", "gh pr create --bogus", ["UNKNOWN_OPTION"], None),
    ("gh", "gh issue list --stae open", ["UNKNOWN_OPTION"], "--state"),
    ("gh", "gh auth statu", ["UNKNOWN_SUBCOMMAND"], "status"),
    ("npm", "npm install --save-devv", ["UNKNOWN_OPTION"], "--save-dev"),
    ("npm", "npm instaall", ["UNKNOWN_SUBCOMMAND"], "install"),
    ("npm", "npm install --save-dev=maybe", ["INVALID_OPTION_VALUE"], None),
    ("pnpm", "pnpm instal", ["UNKNOWN_SUBCOMMAND"], "install"),
    ("pnpm", "pnpm add --save-devv", ["UNKNOWN_OPTION"], "--save-dev"),
    ("uv", "uv pip instll foo", ["UNKNOWN_SUBCOMMAND"], "install"),
    ("uv", "uv sync --no-such-flag", ["UNKNOWN_OPTION"], None),
    ("uv", "uv pip install --index-url", ["MISSING_OPTION_VALUE", "DEPRECATED_OPTION"], None),
    ("wrapper", "sudo -Z ls", ["UNKNOWN_OPTION"], None),
    ("wrapper", "timeout abc docker ps", ["INVALID_ARGUMENT_VALUE"], None),
    ("wrapper", "timeout 5", ["MISSING_REQUIRED_ARGUMENT"], None),
    ("wrapper", "nohup", ["MISSING_REQUIRED_ARGUMENT"], None),
    ("wrapper", "sudo git comit -m x", ["UNKNOWN_SUBCOMMAND"], "commit"),
]

# Warnings only: still VALID but with a finding
WARNING_VALID: list[tuple[str, str, list[str]]] = [
    ("pytest", "pytest --tb=short --tb=long", ["DUPLICATE_CONFLICT"]),
]

UNVERIFIED: list[tuple[str, list[str]]] = [
    ("pip install requests", ["UNVERIFIED_COMMAND"]),
    ("foo --bar", ["UNVERIFIED_COMMAND"]),
    ("sudo -E apt-get update", ["UNVERIFIED_COMMAND"]),
    ("env -S 'pytest -q'", ["UNVERIFIED_COMMAND"]),
    ("git my-custom-alias --flag", ["UNVERIFIED_COMMAND"]),
    ("docker buildx build --platform linux/amd64 .", ["UNVERIFIED_COMMAND"]),
    ("npm install --some-unknown-config-key", ["UNVERIFIED_COMMAND"]),
    ("pnpm lint", ["UNVERIFIED_COMMAND"]),
    ("pnpm add --unknown-rc-key foo", ["UNVERIFIED_COMMAND"]),
]

# With target_version: expected UNVERIFIED VERSION_MISMATCH unless in range.
VERSION_CASES: list[tuple[str, str, str, str, list[str]]] = [
    ("pytest --verbose", "pytest", "9.1.0", "VALID", []),
    ("pytest --verbose", "pytest", "10.1.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("python -V", "python", "3.12.4", "VALID", []),
    ("python -V", "python", "3.9.1", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("docker ps", "docker", "27.5.0", "VALID", []),
    ("docker ps", "docker", "30.0.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("uv sync", "uv", "0.9.0", "VALID", []),
    ("uv sync", "uv", "1.2.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("kubectl get pods", "kubectl", "1.30.0", "VALID", []),
    ("kubectl get pods", "kubectl", "1.27.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("gh pr list", "gh", "2.50.0", "VALID", []),
    ("gh pr list", "gh", "1.9.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("npm install", "npm", "10.8.0", "VALID", []),
    ("npm install", "npm", "12.0.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("pnpm install", "pnpm", "10.0.0", "VALID", []),
    ("pnpm install", "pnpm", "13.0.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
    ("git status", "git", "2.40.0", "VALID", []),
    ("git status", "git", "3.0.0", "UNVERIFIED", ["VERSION_MISMATCH"]),
]

UNSUPPORTED: list[str] = [
    "git status && git add .",
    "git status || true",
    "git status; git add .",
    "git status | cat",
    "git status &",
    "git status > out.txt",
    "git status < in.txt",
    "pytest $(echo hi)",
    "pytest `echo hi`",
    "pytest $HOME",
    "pytest ${HOME}",
    "pytest $(echo test)",
    "pytest \n git status",
    "git status\ngit add .",
    "(cd repo && git status)",
    "FOO=bar",
    "",
    "   ",
    "pytest 'unterminated",
    'pytest "unterminated',
    "pytest trailing\\",
    "pytest --verbose \x07",
]


def _rec(id_: str, category: str, tool: str, *, command: str | None = None, argv: list[str] | None = None,
         target_version: str | None = None, expected_status: str, expected_codes: list[str],
         expected_suggestion: str | None = None) -> dict:
    rec = {
        "id": id_,
        "category": category,
        "tool": tool,
        "expected_status": expected_status,
        "expected_codes": expected_codes,
        "expected_suggestion": expected_suggestion,
    }
    if command is not None:
        rec["command"] = command
    if argv is not None:
        rec["argv"] = argv
    if target_version is not None:
        rec["target_version"] = target_version
    return rec


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files: dict[str, list[dict]] = {
        "valid.jsonl": [],
        "invalid.jsonl": [],
        "unverified.jsonl": [],
        "version_mismatch.jsonl": [],
        "unsupported_syntax.jsonl": [],
    }
    n = 0
    for tool, cmd in VALID:
        n += 1
        files["valid.jsonl"].append(_rec(f"valid-{n:03d}", "valid", tool, command=cmd, expected_status="VALID", expected_codes=[]))
    # argv sample
    n += 1
    files["valid.jsonl"].append(_rec(f"valid-{n:03d}", "valid", "pytest", argv=["pytest", "--verbose", "tests/"], expected_status="VALID", expected_codes=[]))
    for tool, cmd, codes in WARNING_VALID:
        n += 1
        files["valid.jsonl"].append(_rec(f"valid-{n:03d}", "valid-warning", tool, command=cmd, expected_status="VALID", expected_codes=codes))
    n = 0
    for tool, cmd, codes, sugg in INVALID:
        n += 1
        files["invalid.jsonl"].append(_rec(f"invalid-{n:03d}", "invalid", tool, command=cmd, expected_status="INVALID", expected_codes=codes, expected_suggestion=sugg))
    n = 0
    for cmd, codes in UNVERIFIED:
        n += 1
        files["unverified.jsonl"].append(_rec(f"unverified-{n:03d}", "unverified", "unknown", command=cmd, expected_status="UNVERIFIED", expected_codes=codes))
    n = 0
    for cmd, tool, tv, status, codes in VERSION_CASES:
        n += 1
        files["version_mismatch.jsonl"].append(_rec(f"version-{n:03d}", "version", tool, command=cmd, target_version=tv, expected_status=status, expected_codes=codes))
    n = 0
    for cmd in UNSUPPORTED:
        n += 1
        files["unsupported_syntax.jsonl"].append(_rec(f"unsupported-{n:03d}", "unsupported-syntax", "shell", command=cmd, expected_status="UNSUPPORTED", expected_codes=["UNSUPPORTED_SYNTAX"]))
    total = 0
    for fname, recs in files.items():
        path = OUT / fname
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
        total += len(recs)
        print(f"{fname}: {len(recs)}")
    print("total:", total)


if __name__ == "__main__":
    main()
