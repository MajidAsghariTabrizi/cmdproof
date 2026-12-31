"""Deterministic command-validation corpus (well over 100 cases).

Each case asserts the resulting status, the exact list of finding codes, and
optionally the suggested correction / evidence source.
"""

from __future__ import annotations

import pytest

from cmdproof import validate_argv, validate_command
from cmdproof.models import EvidenceSource, Status

V = Status.VALID
I = Status.INVALID
U = Status.UNVERIFIED
X = Status.UNSUPPORTED

# (command, expected_status, expected_codes, extra)
CASES: list[tuple[str, str, Status, list[str], dict]] = [
    # ------------------------------------------------------------------ pytest
    ("pytest", "pytest", V, [], {}),
    ("pytest --verbose tests/", "pytest --verbose tests/", V, [], {}),
    ("pytest -v -q tests/test_a.py", "pytest -v -q tests/test_a.py", V, [], {}),
    ("pytest -vv", "pytest -vv", V, [], {}),
    ("pytest -x --maxfail=3 tests/", "pytest -x --maxfail=3 tests/", V, [], {}),
    ("pytest -k 'not slow' -m smoke tests/test_a.py::test_one", "pytest -k 'not slow' -m smoke tests/test_a.py::test_one", V, [], {}),
    ("pytest --tb=short --color=yes --capture=no", "pytest --tb=short --color=yes --capture=no", V, [], {}),
    ("pytest --no-header --no-summary", "pytest --no-header --no-summary", V, [], {}),
    ("pytest -p no:cacheprovider", "pytest -p no:cacheprovider", V, [], {}),
    ("pytest --durations=10 --ignore=tests/slow.py --deselect tests/x.py::t", "pytest --durations=10 --ignore=tests/slow.py --deselect tests/x.py::t", V, [], {}),
    ("pytest --import-mode=importlib --doctest-modules", "pytest --import-mode=importlib --doctest-modules", V, [], {}),
    ("pytest --rootdir . --basetemp /tmp/bt -o cache_dir=cache", "pytest --rootdir . --basetemp /tmp/bt -o cache_dir=cache", V, [], {}),
    ("pytest --lfnf=none", "pytest --lfnf=none", V, [], {}),
    ("pytest --ff --lf", "pytest --ff --lf", V, [], {}),
    ("pytest --junit-xml=report.xml", "pytest --junit-xml=report.xml", V, [], {}),
    ("pytest --junitxml=report.xml", "pytest --junitxml=report.xml", V, [], {}),
    ("pytest -r aE", "pytest -r aE", V, [], {}),
    ("pytest --help", "pytest --help", V, [], {}),
    ("pytest --tb=short --tb=long", "pytest --tb=short --tb=long", V, ["DUPLICATE_CONFLICT"], {}),
    ("pytest --verbsoe", "pytest --verbsoe", I, ["UNKNOWN_OPTION"], {"suggestion": "--verbose"}),
    ("pytest --tb=wrong", "pytest --tb=wrong", I, ["INVALID_OPTION_VALUE"], {}),
    ("pytest --color=maybe", "pytest --color=maybe", I, ["INVALID_OPTION_VALUE"], {}),
    ("pytest --maxfail", "pytest --maxfail", I, ["MISSING_OPTION_VALUE"], {}),
    ("pytest -k", "pytest -k", I, ["MISSING_OPTION_VALUE"], {}),
    ("pytest --unknown-flag", "pytest --unknown-flag", I, ["UNKNOWN_OPTION"], {}),
    ("pytest -Z", "pytest -Z", I, ["UNKNOWN_OPTION"], {}),
    ("pytest --verbsoe --tb=wrong", "pytest --verbsoe --tb=wrong", I, ["UNKNOWN_OPTION", "INVALID_OPTION_VALUE"], {}),
    # ------------------------------------------------------------------ python
    ("python --version", "python --version", V, [], {}),
    ("python -V", "python -V", V, [], {}),
    ("python", "python", V, [], {}),
    ("python -m pytest -x", "python -m pytest -x", V, [], {}),
    ("python -m http.server 8000", "python -m http.server 8000", V, [], {}),
    ("python script.py --foo -x", "python script.py --foo -x", V, [], {}),
    ("python -c 'print(1)' --whatever", "python -c 'print(1)' --whatever", V, [], {}),
    ("python -X dev -W error -u -OO script.py", "python -X dev -W error -u -OO script.py", V, [], {}),
    ("python -bB script.py", "python -bB script.py", V, [], {}),
    ("python3 -m venv .venv", "python3 -m venv .venv", V, [], {}),
    ("python --badopt", "python --badopt", I, ["UNKNOWN_OPTION"], {}),
    ("python -m", "python -m", I, ["MISSING_OPTION_VALUE"], {}),
    ("python -c", "python -c", I, ["MISSING_OPTION_VALUE"], {}),
    ("python --check-hash-based-pycs=sometimes", "python --check-hash-based-pycs=sometimes", I, ["INVALID_OPTION_VALUE"], {}),
    ("python --check-hash-based-pycs sometimes", "python --check-hash-based-pycs sometimes", I, ["INVALID_OPTION_VALUE"], {}),
    ("python --check-hash-based-pycs=always script.py", "python --check-hash-based-pycs=always script.py", V, [], {}),
    ("python -z script.py", "python -z script.py", I, ["UNKNOWN_OPTION"], {}),
    # --------------------------------------------------------------------- git
    ("git status", "git status", V, [], {}),
    ("git status -s", "git status -s", V, [], {}),
    ("git status -sb", "git status -sb", V, [], {}),
    ("git status --porcelain=v2", "git status --porcelain=v2", V, [], {}),
    ("git commit -am 'msg'", "git commit -am 'msg'", V, [], {}),
    ("git commit -m 'msg' --amend --no-verify", "git commit -m 'msg' --amend --no-verify", V, [], {}),
    ("git push origin main --force-with-lease", "git push origin main --force-with-lease", V, [], {}),
    ("git pull --rebase origin main", "git pull --rebase origin main", V, [], {}),
    ("git fetch --all --prune", "git fetch --all --prune", V, [], {}),
    ("git clone https://example.com/repo.git target", "git clone https://example.com/repo.git target", V, [], {}),
    ("git checkout -b feature", "git checkout -b feature", V, [], {}),
    ("git switch -c feature", "git switch -c feature", V, [], {}),
    ("git restore --staged file.py", "git restore --staged file.py", V, [], {}),
    ("git log --oneline -n 5", "git log --oneline -n 5", V, [], {}),
    ("git log --graph --decorate --all", "git log --graph --decorate --all", V, [], {}),
    ("git log --pretty=format:%H -3", "git log --pretty=format:%H -3", V, [], {}),
    ("git log --author='Jane' --grep='fix' --since='2 weeks ago'", "git log --author='Jane' --grep='fix' --since='2 weeks ago'", V, [], {}),
    ("git diff --staged --stat", "git diff --staged --stat", V, [], {}),
    ("git show HEAD --stat", "git show HEAD --stat", V, [], {}),
    ("git branch -D old", "git branch -D old", V, [], {}),
    ("git tag -a v1.0 -m 'release'", "git tag -a v1.0 -m 'release'", V, [], {}),
    ("git stash push -u -m wip", "git stash push -u -m wip", V, [], {}),
    ("git stash pop --index", "git stash pop --index", V, [], {}),
    ("git stash list", "git stash list", V, [], {}),
    ("git remote add origin git@example.com:x.git", "git remote add origin git@example.com:x.git", V, [], {}),
    ("git remote -v", "git remote -v", V, [], {}),
    ("git config --global user.name 'A'", "git config --global user.name 'A'", V, [], {}),
    ("git config user.email a@b.c", "git config user.email a@b.c", V, [], {}),
    ("git -C repo status", "git -C repo status", V, [], {}),
    ("git -c user.name=X commit -m x", "git -c user.name=X commit -m x", V, [], {}),
    ("git cherry-pick abc123", "git cherry-pick abc123", V, [], {}),
    ("git clean -fd", "git clean -fd", V, [], {}),
    ("git rev-parse --abbrev-ref HEAD", "git rev-parse --abbrev-ref HEAD", V, [], {}),
    ("git blame -L 1,10 file.py", "git blame -L 1,10 file.py", V, [], {}),
    ("git rebase -i HEAD~3", "git rebase -i HEAD~3", V, [], {}),
    ("git merge --no-ff feature", "git merge --no-ff feature", V, [], {}),
    ("git", "git", V, [], {}),
    ("git comit -m x", "git comit -m x", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "commit"}),
    ("git status --badopt", "git status --badopt", I, ["UNKNOWN_OPTION"], {}),
    ("git status --verbos", "git status --verbos", I, ["UNKNOWN_OPTION"], {"suggestion": "--verbose"}),
    ("git commit -m", "git commit -m", I, ["MISSING_OPTION_VALUE"], {}),
    ("git commit --amend --no-verify=yes", "git commit --amend --no-verify=yes", I, ["INVALID_OPTION_VALUE"], {}),
    ("git remote add origin", "git remote add origin", I, ["MISSING_REQUIRED_ARGUMENT"], {}),
    ("git stash pop --bad", "git stash pop --bad", I, ["UNKNOWN_OPTION"], {}),
    ("git stash foo", "git stash foo", I, ["UNKNOWN_SUBCOMMAND"], {}),
    ("git --badglobal status", "git --badglobal status", I, ["UNKNOWN_OPTION"], {}),
    ("git worktree list", "git worktree list", V, [], {}),
    ("git my-custom-alias --flag", "git my-custom-alias --flag", U, ["UNVERIFIED_COMMAND"], {}),
    # ------------------------------------------------------------------ docker
    ("docker ps", "docker ps", V, [], {}),
    ("docker ps -a --format json", "docker ps -a --format json", V, [], {}),
    ("docker run -it --rm -p 8080:80 nginx:latest", "docker run -it --rm -p 8080:80 nginx:latest", V, [], {}),
    ("docker run --rm alpine sh -c 'echo hi'", "docker run --rm alpine sh -c 'echo hi'", V, [], {}),
    ("docker build -t myapp:1.0 .", "docker build -t myapp:1.0 .", V, [], {}),
    ("docker pull alpine:3.20", "docker pull alpine:3.20", V, [], {}),
    ("docker exec -it web sh", "docker exec -it web sh", V, [], {}),
    ("docker logs -f --tail 100 web", "docker logs -f --tail 100 web", V, [], {}),
    ("docker inspect web", "docker inspect web", V, [], {}),
    ("docker stop web db", "docker stop web db", V, [], {}),
    ("docker rm -f web", "docker rm -f web", V, [], {}),
    ("docker images -q", "docker images -q", V, [], {}),
    ("docker rmi old:latest", "docker rmi old:latest", V, [], {}),
    ("docker tag src:1 dst:2", "docker tag src:1 dst:2", V, [], {}),
    ("docker login -u user", "docker login -u user", V, [], {}),
    ("docker image ls --filter dangling=true", "docker image ls --filter dangling=true", V, [], {}),
    ("docker image prune -a -f", "docker image prune -a -f", V, [], {}),
    ("docker container ls -a", "docker container ls -a", V, [], {}),
    ("docker network ls", "docker network ls", V, [], {}),
    ("docker volume rm data", "docker volume rm data", V, [], {}),
    ("docker system df", "docker system df", V, [], {}),
    ("docker system prune -af", "docker system prune -af", V, [], {}),
    ("docker", "docker", V, [], {}),
    ("docker run --invalid-flag", "docker run --invalid-flag", I, ["UNKNOWN_OPTION", "MISSING_REQUIRED_ARGUMENT"], {}),
    ("docker run", "docker run", I, ["MISSING_REQUIRED_ARGUMENT"], {}),
    ("docker run alpine --invalid-flag-not-validated", "docker run alpine --invalid-flag-not-validated", V, [], {}),
    ("docker ps --formatt json", "docker ps --formatt json", I, ["UNKNOWN_OPTION"], {"suggestion": "--format"}),
    ("docker push", "docker push", I, ["MISSING_REQUIRED_ARGUMENT"], {}),
    ("docker exec", "docker exec", I, ["MISSING_REQUIRED_ARGUMENT"], {}),
    ("docker build --tag", "docker build --tag", I, ["MISSING_OPTION_VALUE"], {}),
    ("docker buildx build --platform linux/amd64 .", "docker buildx build --platform linux/amd64 .", U, ["UNVERIFIED_COMMAND"], {}),
    # Regression pins from the docker/cli docs audit (2026-12-31, commit 0fd4807).
    # Mission 04: option-less command groups are no longer given an implicit
    # "open" option policy, so this documented docker/cli error is now caught.
    ("docker image --platform=linux/amd64,linux/ppc64le --force alpine", "docker image --platform=linux/amd64,linux/ppc64le --force alpine", I, ["UNKNOWN_OPTION", "UNKNOWN_OPTION", "UNVERIFIED_COMMAND"], {}),
    ("docker image rm --platform=linux/amd64,linux/ppc64le --force alpine", "docker image rm --platform=linux/amd64,linux/ppc64le --force alpine", V, [], {}),
    ("docker plugins set myplugin mymount.source=/bar", "docker plugins set myplugin mymount.source=/bar", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "plugin"}),
    ("docker plugin set myplugin mymount.source=/bar", "docker plugin set myplugin mymount.source=/bar", V, [], {}),
    # ---------------------------------------------------------- docker compose
    ("docker compose up -d --build", "docker compose up -d --build", V, [], {}),
    ("docker compose up", "docker compose up", V, [], {}),
    ("docker compose down -v", "docker compose down -v", V, [], {}),
    ("docker compose logs -f --tail=50 web", "docker compose logs -f --tail=50 web", V, [], {}),
    ("docker compose exec web sh", "docker compose exec web sh", V, [], {}),
    ("docker compose run --rm web pytest", "docker compose run --rm web pytest", V, [], {}),
    ("docker compose ps --format json", "docker compose ps --format json", V, [], {}),
    ("docker compose build --no-cache", "docker compose build --no-cache", V, [], {}),
    ("docker compose", "docker compose", V, [], {}),
    ("docker compose up --invalid-flag", "docker compose up --invalid-flag", I, ["UNKNOWN_OPTION"], {}),
    ("docker compose up --detatch", "docker compose up --detatch", I, ["UNKNOWN_OPTION"], {"suggestion": "--detach"}),
    ("docker compose exec", "docker compose exec", I, ["MISSING_REQUIRED_ARGUMENT"], {}),
    # ----------------------------------------------------------------- kubectl
    ("kubectl get pods", "kubectl get pods", V, [], {}),
    ("kubectl get pods -n prod -o wide", "kubectl get pods -n prod -o wide", V, [], {}),
    ("kubectl get pods --all-namespaces", "kubectl get pods --all-namespaces", V, [], {}),
    ("kubectl describe pod web", "kubectl describe pod web", V, [], {}),
    ("kubectl apply -f deployment.yaml", "kubectl apply -f deployment.yaml", V, [], {}),
    ("kubectl create deployment web --image=nginx", "kubectl create deployment web --image=nginx", V, [], {}),
    ("kubectl delete pod web --grace-period=0 --force", "kubectl delete pod web --grace-period=0 --force", V, [], {}),
    ("kubectl logs -f pod/web -c app", "kubectl logs -f pod/web -c app", V, [], {}),
    ("kubectl exec -it web -- sh", "kubectl exec -it web -- sh", V, [], {}),
    ("kubectl port-forward svc/web 8080:80", "kubectl port-forward svc/web 8080:80", V, [], {}),
    ("kubectl rollout status deployment/web", "kubectl rollout status deployment/web", V, [], {}),
    ("kubectl rollout restart deployment/web", "kubectl rollout restart deployment/web", V, [], {}),
    ("kubectl config get-contexts", "kubectl config get-contexts", V, [], {}),
    ("kubectl config use-context prod", "kubectl config use-context prod", V, [], {}),
    ("kubectl config set-context prod --namespace=prod", "kubectl config set-context prod --namespace=prod", V, [], {}),
    ("kubectl explain pod.spec --recursive", "kubectl explain pod.spec --recursive", V, [], {}),
    ("kubectl top pods", "kubectl top pods", V, [], {}),
    ("kubectl auth can-i create pods", "kubectl auth can-i create pods", V, [], {}),
    ("kubectl set image deployment/web web=nginx:1.27", "kubectl set image deployment/web web=nginx:1.27", V, [], {}),
    ("kubectl scale deployment web --replicas=3", "kubectl scale deployment web --replicas=3", V, [], {}),
    ("kubectl version --client", "kubectl version --client", V, [], {}),
    ("kubectl", "kubectl", V, [], {}),
    ("kubectl get pods --namespce prod", "kubectl get pods --namespce prod", I, ["UNKNOWN_OPTION"], {"suggestion": "--namespace"}),
    ("kubectl rollut status deploy/web", "kubectl rollut status deploy/web", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "rollout"}),
    ("kubectl get pods --namespace", "kubectl get pods --namespace", I, ["MISSING_OPTION_VALUE"], {}),
    ("kubectl apply --fil deployment.yaml", "kubectl apply --fil deployment.yaml", I, ["UNKNOWN_OPTION"], {"suggestion": "--filename"}),
    ("kubectl get pods -Z", "kubectl get pods -Z", I, ["UNKNOWN_OPTION"], {}),
    ("kubectl config use-contxt prod", "kubectl config use-contxt prod", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "use-context"}),
    # ---------------------------------------------------------------------- gh
    ("gh --version", "gh --version", V, [], {}),
    ("gh auth status", "gh auth status", V, [], {}),
    ("gh auth login --with-token", "gh auth login --with-token", V, [], {}),
    ("gh repo clone owner/repo", "gh repo clone owner/repo", V, [], {}),
    ("gh repo view owner/repo --web", "gh repo view owner/repo --web", V, [], {}),
    ("gh issue create --title 'Bug' --body 'Details'", "gh issue create --title 'Bug' --body 'Details'", V, [], {}),
    ("gh issue list --state closed --limit 10", "gh issue list --state closed --limit 10", V, [], {}),
    ("gh pr create --title 'x' --body 'y' --base main --fill", "gh pr create --title 'x' --body 'y' --base main --fill", V, [], {}),
    ("gh pr list --state open --assignee @me", "gh pr list --state open --assignee @me", V, [], {}),
    ("gh pr view 12 --json title,state --jq .title", "gh pr view 12 --json title,state --jq .title", V, [], {}),
    ("gh pr checkout 12", "gh pr checkout 12", V, [], {}),
    ("gh pr merge 12 --squash --delete-branch", "gh pr merge 12 --squash --delete-branch", V, [], {}),
    ("gh pr new --fill", "gh pr new --fill", V, [], {}),
    ("gh run list --workflow ci.yml", "gh run list --workflow ci.yml", V, [], {}),
    ("gh run view 12345 --log-failed", "gh run view 12345 --log-failed", V, [], {}),
    ("gh workflow run deploy.yml -f env=prod", "gh workflow run deploy.yml -f env=prod", V, [], {}),
    ("gh release create v1.0 --generate-notes", "gh release create v1.0 --generate-notes", V, [], {}),
    ("gh api repos/{owner}/{repo} --jq .id", "gh api repos/{owner}/{repo} --jq .id", V, [], {}),
    ("gh search repos cmdproof --limit 5", "gh search repos cmdproof --limit 5", V, [], {}),
    ("gh pr create --titel x", "gh pr create --titel x", I, ["UNKNOWN_OPTION"], {"suggestion": "--title"}),
    ("gh pr creat", "gh pr creat", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "create"}),
    ("gh pr create --bogus", "gh pr create --bogus", I, ["UNKNOWN_OPTION"], {}),
    ("gh issue list --stae open", "gh issue list --stae open", I, ["UNKNOWN_OPTION"], {"suggestion": "--state"}),
    ("gh auth statu", "gh auth statu", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "status"}),
    # --------------------------------------------------------------------- npm
    ("npm install", "npm install", V, [], {}),
    ("npm install --save-dev typescript", "npm install --save-dev typescript", V, [], {}),
    ("npm i --save-dev typescript", "npm i --save-dev typescript", V, [], {}),
    ("npm ci --no-audit --no-fund", "npm ci --no-audit --no-fund", V, [], {}),
    ("npm test -- --watch", "npm test -- --watch", V, [], {}),
    ("npm run build -- --mode production", "npm run build -- --mode production", V, [], {}),
    ("npm run", "npm run", V, [], {}),
    ("npm start", "npm start", V, [], {}),
    ("npm publish --access public --dry-run", "npm publish --access public --dry-run", V, [], {}),
    ("npm view react version", "npm view react version", V, [], {}),
    ("npm ls --depth=0", "npm ls --depth=0", V, [], {}),
    ("npm audit fix", "npm audit fix", V, [], {}),
    ("npm outdated", "npm outdated", V, [], {}),
    ("npm config get registry", "npm config get registry", V, [], {}),
    ("npm cache clean --force", "npm cache clean --force", V, [], {}),
    ("npm exec -- eslint .", "npm exec -- eslint .", V, [], {}),
    ("npm install --no-save", "npm install --no-save", V, [], {}),
    ("npm install --save-dev=false", "npm install --save-dev=false", V, [], {}),
    ("npm --version", "npm --version", V, [], {}),
    ("npm -v", "npm -v", V, [], {}),
    ("npm --help", "npm --help", V, [], {}),
    ("npm install --save-devv", "npm install --save-devv", I, ["UNKNOWN_OPTION"], {"suggestion": "--save-dev"}),
    ("npm instaall", "npm instaall", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "install"}),
    ("npm instal", "npm instal", V, [], {}),  # real npm alias of `npm install`
    ("npm install --save-dev=maybe", "npm install --save-dev=maybe", I, ["INVALID_OPTION_VALUE"], {}),
    ("npm install --some-unknown-config-key", "npm install --some-unknown-config-key", U, ["UNVERIFIED_COMMAND"], {}),
    # -------------------------------------------------------------------- pnpm
    ("pnpm install", "pnpm install", V, [], {}),
    ("pnpm add -D typescript", "pnpm add -D typescript", V, [], {}),
    ("pnpm add --save-dev vitest", "pnpm add --save-dev vitest", V, [], {}),
    ("pnpm remove lodash", "pnpm remove lodash", V, [], {}),
    ("pnpm run build", "pnpm run build", V, [], {}),
    ("pnpm test -- --watch", "pnpm test -- --watch", V, [], {}),
    ("pnpm --filter web run build", "pnpm --filter web run build", V, [], {}),
    ("pnpm -r exec tsc", "pnpm -r exec tsc", V, [], {}),
    ("pnpm dlx create-vite", "pnpm dlx create-vite", V, [], {}),
    ("pnpm exec vitest run", "pnpm exec vitest run", V, [], {}),
    ("pnpm publish --access public", "pnpm publish --access public", V, [], {}),
    ("pnpm store prune", "pnpm store prune", V, [], {}),
    ("pnpm why react", "pnpm why react", V, [], {}),
    ("pnpm outdated", "pnpm outdated", V, [], {}),
    ("pnpm config set registry https://registry.npmjs.org", "pnpm config set registry https://registry.npmjs.org", V, [], {}),
    ("pnpm --version", "pnpm --version", V, [], {}),
    ("pnpm lint", "pnpm lint", U, ["UNVERIFIED_COMMAND"], {}),
    ("pnpm instal", "pnpm instal", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "install"}),
    ("pnpm add --save-devv", "pnpm add --save-devv", I, ["UNKNOWN_OPTION"], {"suggestion": "--save-dev"}),
    ("pnpm add --unknown-rc-key foo", "pnpm add --unknown-rc-key foo", U, ["UNVERIFIED_COMMAND"], {}),
    # ---------------------------------------------------------------------- uv
    ("uv --version", "uv --version", V, [], {}),
    ("uv sync --all-extras --frozen", "uv sync --all-extras --frozen", V, [], {}),
    ("uv lock --upgrade", "uv lock --upgrade", V, [], {}),
    ("uv add --dev requests", "uv add --dev requests", V, [], {}),
    ("uv remove httpx", "uv remove httpx", V, [], {}),
    ("uv run pytest -x --tb=short", "uv run pytest -x --tb=short", V, [], {}),
    ("uv run --with requests python script.py", "uv run --with requests python script.py", V, [], {}),
    ("uv tool install ruff", "uv tool install ruff", V, [], {}),
    ("uv tool run ruff check .", "uv tool run ruff check .", V, [], {}),
    ("uv pip install -e '.[dev]'", "uv pip install -e '.[dev]'", V, [], {}),
    ("uv pip compile requirements.in -o requirements.txt", "uv pip compile requirements.in -o requirements.txt", V, [], {}),
    ("uv python install 3.12", "uv python install 3.12", V, [], {}),
    ("uv venv --python 3.12", "uv venv --python 3.12", V, [], {}),
    ("uv build --wheel", "uv build --wheel", V, [], {}),
    ("uv cache clean", "uv cache clean", V, [], {}),
    ("uv init myproj --lib", "uv init myproj --lib", V, [], {}),
    ("uv pip instll foo", "uv pip instll foo", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "install"}),
    ("uv sync --no-such-flag", "uv sync --no-such-flag", I, ["UNKNOWN_OPTION"], {}),
    ("uv pip install --index-url", "uv pip install --index-url", I, ["MISSING_OPTION_VALUE", "DEPRECATED_OPTION"], {}),
    # ----------------------------------------------- unknown, wrappers, syntax
    ("pip install requests", "pip install requests", U, ["UNVERIFIED_COMMAND"], {}),
    ("foo --bar", "foo --bar", U, ["UNVERIFIED_COMMAND"], {}),
    ("sudo -u root git status", "sudo -u root git status", V, [], {}),
    ("sudo -E apt-get update", "sudo -E apt-get update", U, ["UNVERIFIED_COMMAND"], {}),
    ("sudo -Z ls", "sudo -Z ls", I, ["UNKNOWN_OPTION"], {}),
    ("sudo", "sudo", V, [], {}),
    ("sudo -l", "sudo -l", V, [], {}),
    ("env FOO=1 pytest -q", "env FOO=1 pytest -q", V, [], {}),
    ("env -i git status", "env -i git status", V, [], {}),
    ("env -S 'pytest -q'", "env -S 'pytest -q'", U, ["UNVERIFIED_COMMAND"], {}),
    ("timeout 5 docker ps", "timeout 5 docker ps", V, [], {}),
    ("timeout -s KILL 10 pytest", "timeout -s KILL 10 pytest", V, [], {}),
    ("timeout abc docker ps", "timeout abc docker ps", I, ["INVALID_ARGUMENT_VALUE"], {}),
    ("timeout 5", "timeout 5", I, ["MISSING_REQUIRED_ARGUMENT"], {}),
    ("nohup pytest -x", "nohup pytest -x", V, [], {}),
    ("nohup", "nohup", I, ["MISSING_REQUIRED_ARGUMENT"], {}),
    ("command -v git", "command -v git", V, [], {}),
    ("command git status", "command git status", V, [], {}),
    ("time -p pytest -q", "time -p pytest -q", V, [], {}),
    ("time", "time", V, [], {}),
    ("sudo env FOO=1 pytest -q", "sudo env FOO=1 pytest -q", V, [], {}),
    ("sudo timeout 5 docker ps -a", "sudo timeout 5 docker ps -a", V, [], {}),
    ("FOO=bar BAZ=qux pytest -q", "FOO=bar BAZ=qux pytest -q", V, [], {}),
    ("sudo git comit -m x", "sudo git comit -m x", I, ["UNKNOWN_SUBCOMMAND"], {"suggestion": "commit"}),
    ("git status && git add .", "git status && git add .", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("git status | cat", "git status | cat", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("echo hi; pytest -q", "echo hi; pytest -q", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("pytest $(echo test)", "pytest $(echo test)", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("pytest `echo test`", "pytest `echo test`", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("pytest > out.txt", "pytest > out.txt", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("pytest $HOME", "pytest $HOME", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("git status\ngit add .", "git status\ngit add .", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("", "", X, ["UNSUPPORTED_SYNTAX"], {}),
    ("FOO=bar", "FOO=bar", X, ["UNSUPPORTED_SYNTAX"], {}),
]

CASES = [pytest.param(cmd, status, codes, extra, id=f"{i:03d}-{cmd[:48]}") for i, (_, cmd, status, codes, extra) in enumerate(CASES)]


@pytest.mark.parametrize("command,status,codes,extra", CASES)
def test_command_corpus(command: str, status: Status, codes: list[str], extra: dict, store) -> None:
    result = validate_command(command, store=store)
    assert result.status == status, f"{command!r} -> {result.status}: {[f.model_dump() for f in result.findings]}"
    assert [f.code.value for f in result.findings] == codes, command
    assert result.original_command_executed is False
    assert result.original_command == command
    for f in result.findings:
        assert f.message
        assert f.evidence is not None
        assert f.evidence.source != EvidenceSource.NONE or f.code.value in ("UNSUPPORTED_SYNTAX", "UNVERIFIED_COMMAND")
        assert f.confidence is not None
    if "suggestion" in extra:
        assert result.findings[0].suggestion == extra["suggestion"]
    if status == Status.VALID and result.spec is not None:
        assert result.findings == [] or all(f.severity.value in ("warning", "info") for f in result.findings)


# ---------------------------------------------------------------------------
# argv, target versions and precedence
# ---------------------------------------------------------------------------


def test_validate_argv_valid(store) -> None:
    result = validate_argv(["pytest", "--verbose", "tests/"], store=store)
    assert result.status == Status.VALID
    assert result.shell == "argv"
    assert result.original_command is None
    assert result.argv == ["pytest", "--verbose", "tests/"]


def test_validate_argv_invalid_suggestion(store) -> None:
    result = validate_argv(["pytest", "--verbsoe"], store=store)
    assert result.status == Status.INVALID
    assert result.findings[0].suggestion == "--verbose"


def test_validate_argv_unsupported_for_empty(store) -> None:
    assert validate_argv([], store=store).status == Status.UNSUPPORTED


def test_validate_argv_windows_executable_path(store) -> None:
    result = validate_argv(["C:\\Program Files\\Git\\cmd\\git.exe", "status"], store=store)
    assert result.status == Status.VALID
    assert result.executable == "git"
    assert result.executable_path == "C:\\Program Files\\Git\\cmd\\git.exe"


def test_validate_command_windows_executable_path_quoted(store) -> None:
    result = validate_command("\"C:\\Program Files\\Git\\cmd\\git.exe\" status", store=store)
    assert result.status == Status.VALID
    assert result.executable == "git"


def test_validate_argv_keeps_windows_paths_as_data(store) -> None:
    result = validate_argv(["git", "add", "C:\\Users\\me\\file.txt"], store=store)
    assert result.status == Status.VALID


def test_target_version_within_range(store) -> None:
    result = validate_command("pytest --verbose", target_version="9.1.0", store=store)
    assert result.status == Status.VALID
    assert result.findings == []


def test_target_version_outside_range(store) -> None:
    result = validate_command("pytest --verbose", target_version="10.1.0", store=store)
    assert result.status == Status.UNVERIFIED
    assert [f.code.value for f in result.findings] == ["VERSION_MISMATCH"]
    assert result.findings[0].cli_version == "10.1.0"


def test_target_version_python_old_is_unverified(store) -> None:
    result = validate_command("python -V", target_version="3.9.1", store=store)
    assert result.status == Status.UNVERIFIED
    assert result.findings[0].code.value == "VERSION_MISMATCH"


def test_evidence_source_is_builtin_spec_for_known_tool(store) -> None:
    result = validate_command("pytest --verbsoe", store=store)
    assert result.findings[0].evidence.source == EvidenceSource.BUILTIN_SPEC
    assert result.findings[0].evidence.spec_name == "pytest"
    assert result.findings[0].evidence.spec_version == "9.0.2"
    assert result.findings[0].evidence.reference == "specs/pytest/spec.json"
    assert "https://docs.pytest.org" in (result.findings[0].doc_ref or result.findings[0].evidence.reference)


def test_evidence_source_for_unknown_is_none(store) -> None:
    result = validate_command("unknown-tool --x", store=store)
    assert result.findings[0].evidence.source == EvidenceSource.NONE
    assert result.confidence.value == "low"


def test_evidence_source_for_wrapper_is_builtin_wrapper(store) -> None:
    result = validate_command("timeout abc docker ps", store=store)
    assert result.findings[0].evidence.source == EvidenceSource.BUILTIN_WRAPPER


def test_wrapper_chain_recorded(store) -> None:
    result = validate_command("sudo env FOO=1 git status", store=store)
    assert result.wrapper_chain == ["sudo", "env"]
    assert result.executable == "git"
    assert result.status == Status.VALID


def test_valid_with_warning_stays_valid(store) -> None:
    result = validate_command("pytest --tb=short --tb=long", store=store)
    assert result.status == Status.VALID
    assert result.findings[0].code.value == "DUPLICATE_CONFLICT"
