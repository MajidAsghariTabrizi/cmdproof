"""Regression tests for the Mission 04 reliability work.

Each test maps a generalized fix to the real-world false alerts recorded in
``.handoff/growth/mission-03/REAL_WORLD_FINDINGS.csv`` (RW-xxx ids in the
docstrings) or to the Mission 04 independent holdout (M04-xxx).
"""

from __future__ import annotations

import json

import pytest

from cmdproof import validate_command
from cmdproof.models import Confidence, Status
from cmdproof.parser import parse_command
from cmdproof.registry import SpecStore
from cmdproof.scanner import scan_paths
from cmdproof.suggestions import closest_match


def _status(cmd: str, store: SpecStore | None = None, **kw) -> tuple[Status, list[str]]:
    res = validate_command(cmd, store=store, **kw)
    return res.status, [f.code.value for f in res.findings]


# ---------------------------------------------------------------------------
# SPEC_GAP fixes (RW-001, 012-014, 019-041, 052-061, 068-070, 090-112, 121-123)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        # RW-001/121-123: gh pr group flags inherited by leaf subcommands
        'gh pr create --repo QwenLM/qwen-code --draft --title "feat: add loop"',
        "gh pr list --repo vllm-project/vllm --state open --search x",
        "gh pr list --repo vllm-project/vllm --state merged --limit 200 --json number,title",
        # RW-012: docker compose build hidden deprecated --force-rm (compose v5.8.1)
        "docker compose build --force-rm",
        # RW-013/031: buildx flags on docker build
        "docker build -t uv-builder -f crates/uv-dev/builder.dockerfile --load .",
        "docker build . --progress plain --no-cache",
        # RW-014-018/020: uv hidden global preview flags
        "uv cache clean --preview-features cache-physical-space",
        "uv run --preview",
        "uv run --preview-features foo,bar",
        "uv add --preview-features index-by-name torch --index pytorch",
        # RW-019/028-030: uv hidden aliases (--constraint/--override/--build-constraint)
        "uv build --build-constraint constraints.txt --require-hashes",
        "uv pip compile requirements.in --constraint constraints.txt",
        "uv pip compile requirements.in --build-constraint build-constraints.txt --require-build-hashes",
        "uv pip compile requirements.in --override overrides.txt",
        # RW-021/022/023/024/025: uv hidden flags
        "uv add --no-editable ./path/foo",
        'uv init example-bare --bare --description "Hello world" --author-from git --vcs git --pin-python',
        "uv tool upgrade black --upgrade-package click",
        "uv pip install --no-installer-metadata --no-compile-bytecode --python-platform x86_64-manylinux2014 --python 3.13 --target packages -r requirements.txt",
        # RW-027: uv version --bump repeatable with component=value
        "uv version --bump patch --bump dev=66463664",
        # RW-033-039: docker run --net hidden alias and bool literals
        "docker run -d --net=net1 --name=test1 ubuntu top",
        "docker run --name test --net mynet -d nginx:alpine",
        "docker build --rm=false .",
        # RW-035-037: docker port optional PRIVATE_PORT positional
        "docker port test 7890/tcp",
        "docker port test 7890",
        # RW-040: help short-circuit
        "docker run --help",
        # RW-052/053/056/057/059/060/061/109: kubectl pflag boolean literals
        "kubectl api-resources --namespaced=true",
        "kubectl api-resources --namespaced=false",
        "kubectl --kubeconfig=cluster-config config set-credentials my-user --client-certificate=a --embed-certs=true",
        "kubectl rollout status deployment configmap-env-var --watch=true",
        "kubectl describe pods --show-events=true",
        # RW-055: kubectl create deploy alias for deployment
        "kubectl create deploy --image=dev.example.com/nginx invalid",
        # RW-058/110/112: kubectl help + proxy --accept-hosts
        "kubectl create service nodeport -h",
        "kubectl explain --help",
        "kubectl proxy --address 0.0.0.0 --accept-hosts '.*'",
        # RW-068/069/070: npm shorthands (--ws, -m, -d in a short cluster)
        "npm pkg set funding=https://example.com --ws",
        'npm version patch -m "Upgrade to %s for reasons"',
        "npm ls -gpld",
        # RW-090: git notes subcommand options
        "git notes --ref=refs/notes/semantic-release-v2.99.0-beta.2 add -f -m '{\"channels\":[\"beta\"]}'",
        # RW-093/097/103/104/107/108: git missing/optional/aliased options
        "git blame -w -C -C -C path/to/file",
        "git gc --no-prune",
        "git ls-remote --heads",
        'git notes append --message="message"',
        'git rev-list --since "2019-12-01 00:00:00" main',
        "git rev-list --merges main",
        # RW-095: dash-leading option value
        "git for-each-ref --sort -committerdate",
    ],
)
def test_spec_gaps_are_valid(command: str, store: SpecStore) -> None:
    status, codes = _status(command, store)
    assert status == Status.VALID, (command, status, codes)


# ---------------------------------------------------------------------------
# OUT_OF_SCOPE / EXTENSION handling (RW-002, 006-011, 032, 071-089, 092, 098-102)
# ---------------------------------------------------------------------------


def test_pytest_plugin_profiles_are_shipped(store: SpecStore) -> None:
    # RW-002/006-011: pytest-xdist and pytest-cov options
    for cmd in ("pytest -n auto", "pytest --cov=superset", "pytest --cov=mcp_use tests/unit"):
        status, codes = _status(cmd, store)
        assert status == Status.VALID, (cmd, status, codes)


def test_pytest_extension_context_turns_unknown_options_unverified(store: SpecStore) -> None:
    # RW-081-089: project-defined pytest options in pytest's own documentation
    for cmd in (
        "pytest -E stage2",
        "pytest -q --all",
        "pytest -q --cmdopt=type2",
        "pytest --runslow",
        "pytest -q --stringinput=hello test_strings.py",
        "pytest --pydantic-evals-report=all",
    ):
        strict_status, strict_codes = _status(cmd, store)
        assert strict_status == Status.INVALID and "UNKNOWN_OPTION" in strict_codes
        ctx_status, ctx_codes = _status(cmd, store, extension_context=True)
        assert ctx_status == Status.UNVERIFIED, (cmd, ctx_status, ctx_codes)


def test_pytest_strict_defaults_preserve_curated_benchmark(store: SpecStore) -> None:
    for cmd in ("pytest --unknown-flag", "pytest -Z", "pytest --verbsoe"):
        status, codes = _status(cmd, store)
        assert status == Status.INVALID and "UNKNOWN_OPTION" in codes, (cmd, status, codes)


def test_gh_extensions_are_unverified_at_root_only(store: SpecStore) -> None:
    # RW-032/074-080: gh aw is a gh extension
    for cmd in ("gh aw compile", "gh aw version", "gh aw status"):
        status, codes = _status(cmd, store)
        assert status == Status.UNVERIFIED and "UNVERIFIED_COMMAND" in codes, (cmd, status, codes)
    # Nested command groups keep strict typo detection
    status, codes = _status("gh pr creat", store)
    assert status == Status.INVALID and "UNKNOWN_SUBCOMMAND" in codes


def test_powershell_stop_parsing_is_unsupported() -> None:
    # RW-092
    parsed = parse_command('gh --% search issues -- "query"')
    assert not parsed.ok
    assert parsed.issues[0].code == "UNSUPPORTED_SYNTAX"
    assert parsed.issues[0].token == "--%"


def test_template_placeholders_are_unsupported() -> None:
    # RW-096/105/106/111/117-120 and the tldr placeholder rows
    for cmd in (
        "git format-patch -{{n}}",
        "git remote set-url {{remote_name}} {{new_url}}",
        "kubectl logs --all-containers={{true}} {{pod_name}}",
        "uv version --bump {{patch}} --dry-run",
    ):
        parsed = parse_command(cmd)
        assert not parsed.ok, cmd
        assert parsed.issues[0].code == "UNSUPPORTED_SYNTAX"
        assert "placeholder" in parsed.issues[0].message


# ---------------------------------------------------------------------------
# Parser / scanner improvements (RW-003, 004-005, 026, 042-051, 062-067, 091)
# ---------------------------------------------------------------------------


def test_scp_like_remote_url_is_valid_positional(store: SpecStore) -> None:
    # RW-003: git remote set-url arity bug (parser was never at fault)
    status, codes = _status("git remote set-url origin git@github.com:aaif-goose/goose.git", store)
    assert status == Status.VALID, (status, codes)
    status, codes = _status("git remote add origin", store)
    assert status == Status.INVALID and "MISSING_REQUIRED_ARGUMENT" in codes


def test_console_output_is_not_extracted_as_commands(tmp_path, store: SpecStore) -> None:
    doc = tmp_path / "guide.md"
    doc.write_text(
        "# Guide\n\n"
        "```bash\n"
        "$ npm outdated\n"
        "Package      Current   Wanted   Latest  Location\n"
        "npm          3.5.1     3.5.2    3.5.1   node_modules/npm\n"
        "```\n\n"
        "```console\n"
        "$ docker version\n"
        "Client: Docker Engine - Community\n"
        " Version:           28.5.1\n"
        " Git commit:        e180ab8\n"
        "```\n\n"
        "```bash\n"
        "npm notice PING https://registry.npmjs.org/\n"
        "npm ERR! code EACCES\n"
        "```\n\n"
        "```shell\n"
        "cmdliner error: bad\n"
        "       --secrets-timeout=INT (absent=30)\n"
        "           Timeout in seconds for each secrets validation HTTP request. If\n"
        "```\n",
        encoding="utf-8",
    )
    result = scan_paths([doc], root=tmp_path, policy="warn", store=store)
    commands = [o.command for o in result.occurrences]
    assert "npm outdated" in commands
    assert "docker version" in commands
    assert not any(c.startswith(("npm  ", "npm ERR!", "npm notice", "Git commit:", "Timeout in seconds")) for c in commands)
    assert not any(o.status == Status.INVALID for o in result.occurrences)


def test_placeholder_commands_are_skipped_with_reason(tmp_path, store: SpecStore) -> None:
    doc = tmp_path / "tldr.md"
    doc.write_text(
        "```bash\n"
        "git format-patch -{{n}}\n"
        "git for-each-ref --sort -committerdate\n"
        "```\n",
        encoding="utf-8",
    )
    result = scan_paths([doc], root=tmp_path, policy="warn", store=store)
    skipped = [o for o in result.occurrences if o.skipped_reason == "placeholder-template"]
    assert [o.command for o in skipped] == ["git format-patch -{{n}}"]
    assert result.counts.get("skipped_placeholder") == 1
    valid = [o for o in result.occurrences if o.status == Status.VALID]
    assert [o.command for o in valid] == ["git for-each-ref --sort -committerdate"]


def test_pytest_plugin_context_is_auto_detected(tmp_path, store: SpecStore) -> None:
    (tmp_path / "conftest.py").write_text("def pytest_addoption(parser):\n    pass\n", encoding="utf-8")
    doc = tmp_path / "docs.md"
    doc.write_text("```bash\npytest --runslow\npytest --unknown-flag\n```\n", encoding="utf-8")
    result = scan_paths([doc], root=tmp_path, policy="warn", store=store)
    assert result.counts.get("extension_context_pytest") == 1
    by_cmd = {o.command: o for o in result.occurrences}
    assert by_cmd["pytest --runslow"].status == Status.UNVERIFIED
    # Even under plugin context, unknown pytest options are never blocking errors.
    assert by_cmd["pytest --unknown-flag"].status == Status.UNVERIFIED
    # Forcing the context off restores strict INVALID classification.
    strict = scan_paths([doc], root=tmp_path, policy="warn", store=store, extension_context=False)
    assert {o.status for o in strict.occurrences} == {Status.INVALID}


def test_unknown_short_option_respects_open_policy(store: SpecStore) -> None:
    # M04-005 (pnpm -rc exec): open-policy tools report unknown short options as UNVERIFIED
    status, codes = _status("pnpm -rc exec pnpm view x", store)
    assert status == Status.UNVERIFIED and "UNVERIFIED_COMMAND" in codes


def test_pnpm_documented_fixes(store: SpecStore) -> None:
    # M04-001/002/003/006
    for cmd in ("pnpm install --prod=false", "pnpm install --prod=true", "pnpm pm clean", "pnpm --env-file .env pm rebuild -r sqlite3"):
        status, codes = _status(cmd, store)
        assert status == Status.VALID, (cmd, status, codes)
    # M04-004/007: package.json scripts/bins are project-defined
    for cmd in ("pnpm jest", "pnpm --silent watch"):
        status, _ = _status(cmd, store)
        assert status == Status.UNVERIFIED, (cmd, status)
    # Curated benchmark typo detection stays strict
    status, codes = _status("pnpm instal", store)
    assert status == Status.INVALID and "UNKNOWN_SUBCOMMAND" in codes


def test_npm_global_prefix_config_placement(store: SpecStore) -> None:
    # M04-008/009/014/015
    for cmd in ("npm --prefix src/frontend ci", "npm --prefix code-scan-action run build"):
        status, codes = _status(cmd, store)
        assert status == Status.VALID, (cmd, status, codes)


def test_uv_holdout_hidden_flags(store: SpecStore) -> None:
    # M04-010/011/017/018/022
    for cmd in (
        "uv pip install --pre lfx",
        "uv tool install specify-cli --from git+https://github.com/github/spec-kit.git",
        "uv sync --frozen --all-extras --dev",
        "uv tool install pre-commit --with pre-commit-uv --force-reinstall",
        "uv sync --dev --frozen",
    ):
        status, codes = _status(cmd, store)
        assert status == Status.VALID, (cmd, status, codes)


def test_confirmed_genuine_defects_remain_invalid(store: SpecStore) -> None:
    # RW-045/046/047/054 (previously confirmed) and RW-044 (previously UNVERIFIED,
    # now detected after removing the implicit open policy on option-less groups).
    for cmd in (
        "docker plugins set myplugin mymount.source=/bar",
        "docker plugins set myplugin mydevice.path=/dev/bar",
        "docker plugins set myplugin myargs=\"foo bar baz\"",
        "kubectl autoscale deployment/nginx-deployment --min=10 --max=15 --cpu-percent=80%",
        "docker image --platform=linux/amd64,linux/ppc64le --force alpine",
    ):
        status, codes = _status(cmd, store)
        assert status == Status.INVALID, (cmd, status, codes)


def test_suggestion_confidence_requires_high_similarity() -> None:
    # "jest" vs "test" and "watch" vs "patch" are one edit apart but only 75-80% similar.
    assert closest_match("jest", ["test", "install"], options=False)[1] != Confidence.HIGH
    assert closest_match("watch", ["patch", "run"], options=False)[1] != Confidence.HIGH
    # "instal" vs "install" is ~86% similar and stays high-confidence.
    assert closest_match("instal", ["install", "add"], options=False)[1] == Confidence.HIGH


def test_extension_options_have_provenance(store: SpecStore) -> None:
    spec = store.resolve("pytest").spec  # type: ignore[union-attr]
    assert spec.plugin_capable is True
    ext = [o for o in spec.global_options if o.long in ("--cov", "--numprocesses")]
    assert len(ext) == 2
    assert all(o.doc_ref and "github.com" in o.doc_ref for o in ext)
