"""MCP server integration tests using the official MCP Python client over stdio."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

pytest.importorskip("mcp")

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def _session(workspace: Path, cache: Path):
    env = dict(os.environ)
    env["CMDPROOF_CACHE_DIR"] = str(cache)
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "cmdproof.mcp.server", "--workspace-root", str(workspace)],
        env=env,
        cwd=str(REPO),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture()
def workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "README.md").write_text("```bash\npytest --verbsoe\ndocker compose up -d\n```\n", encoding="utf-8")
    (ws / ".env.md").write_text("```bash\npytest -q\n```\n", encoding="utf-8")
    return ws


@pytest.mark.mcp
def test_mcp_tool_discovery(workspace, tmp_path) -> None:
    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            tools = await session.list_tools()
            return tools.tools

    tools = _run(go())
    names = [t.name for t in tools]
    assert names == [
        "validate_command",
        "validate_argv",
        "scan_script",
        "list_supported_commands",
        "get_validation_explanation",
        "plan_command",
    ]
    by_name = {t.name: t for t in tools}
    for t in tools:
        assert t.description and len(t.description) > 30

    def schema(tool):
        return getattr(tool, "input_schema", None) or tool.inputSchema

    for t in tools:
        assert schema(t)["type"] == "object"
    vc = schema(by_name["validate_command"])
    assert "command" in vc["properties"] and "shell" in vc["properties"]
    assert vc["required"] == ["command"]
    va = schema(by_name["validate_argv"])
    assert "argv" in va["properties"] and va["required"] == ["argv"]
    ss = schema(by_name["scan_script"])
    assert "path" in ss["properties"]
    exp = schema(by_name["get_validation_explanation"])
    assert {"code", "command", "argv"} <= set(exp["properties"])
    pc = schema(by_name["plan_command"])
    assert {"command", "shell", "harness", "context"} <= set(pc["properties"])
    assert pc["required"] == ["command"]


@pytest.mark.mcp
def test_mcp_validate_command_structured_output(workspace, tmp_path) -> None:
    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            res = await session.call_tool("validate_command", {"command": "docker compose up --invalid-flag"})
            again = await session.call_tool("validate_command", {"command": "docker compose up --invalid-flag"})
            return res, again

    res, again = _run(go())
    assert res.is_error is False
    sc = res.structured_content
    assert sc["status"] == "INVALID"
    assert sc["executable"] == "docker"
    assert sc["subcommand"] == ["compose", "up"]
    assert sc["original_command_executed"] is False
    f = sc["findings"][0]
    assert f["code"] == "UNKNOWN_OPTION"
    assert f["token"] == "--invalid-flag"
    assert f["confidence"] == "high"
    assert f["evidence"]["source"] == "builtin-spec"
    # text content mirrors the structured payload
    text_payload = json.loads(res.content[0].text)
    assert text_payload == sc
    # deterministic output
    assert again.structured_content == sc


@pytest.mark.mcp
def test_mcp_validate_argv_and_statuses(workspace, tmp_path) -> None:
    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            out = {}
            out["valid"] = await session.call_tool("validate_argv", {"argv": ["pytest", "--verbose", "tests/"]})
            out["invalid"] = await session.call_tool("validate_argv", {"argv": ["pytest", "--verbsoe"]})
            out["unsupported"] = await session.call_tool("validate_command", {"command": "git status && git add ."})
            out["unverified"] = await session.call_tool("validate_command", {"command": "pip install requests"})
            out["manual"] = await session.call_tool("validate_command", {"command": "pytest --verbose", "shell": "powershell"})
            return out

    out = _run(go())
    assert out["valid"].structured_content["status"] == "VALID"
    inv = out["invalid"].structured_content
    assert inv["status"] == "INVALID"
    assert inv["findings"][0]["suggestion"] == "--verbose"
    assert out["unsupported"].structured_content["status"] == "UNSUPPORTED"
    assert out["unsupported"].structured_content["findings"][0]["code"] == "UNSUPPORTED_SYNTAX"
    assert out["unverified"].structured_content["status"] == "UNVERIFIED"
    assert out["unverified"].structured_content["findings"][0]["code"] == "UNVERIFIED_COMMAND"
    assert out["manual"].structured_content["status"] == "UNSUPPORTED"


@pytest.mark.mcp
def test_mcp_scan_script_and_confinement(workspace, tmp_path) -> None:
    outside = tmp_path / "outside.md"
    outside.write_text("```bash\npytest -q\n```\n", encoding="utf-8")

    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            out = {}
            out["ok"] = await session.call_tool("scan_script", {"path": "README.md"})
            out["traversal"] = await session.call_tool("scan_script", {"path": "../outside.md"})
            out["absolute_outside"] = await session.call_tool("scan_script", {"path": str(outside)})
            out["sensitive"] = await session.call_tool("scan_script", {"path": ".env.md"})
            out["missing"] = await session.call_tool("scan_script", {"path": "nope.md"})
            out["bad_root"] = await session.call_tool("scan_script", {"path": "README.md", "workspace_root": str(tmp_path)})
            return out

    out = _run(go())
    ok = out["ok"].structured_content
    assert ok["original_commands_executed"] is False
    assert ok["counts"]["invalid"] == 1
    assert ok["counts"]["valid"] == 1
    assert ok["occurrences"][0]["file"] == "README.md"
    assert ok["occurrences"][0]["line"] == 2
    for key in ("traversal", "absolute_outside", "sensitive", "missing", "bad_root"):
        sc = out[key].structured_content
        assert "error" in sc, key
        assert sc["status"] == "UNVERIFIED"
        assert sc["original_command_executed"] is False


@pytest.mark.mcp
def test_mcp_list_supported_commands(workspace, tmp_path) -> None:
    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            return await session.call_tool("list_supported_commands", {})

    sc = _run(go()).structured_content
    names = [c["name"] for c in sc["commands"]]
    assert {"git", "docker", "kubectl", "gh", "npm", "pnpm", "pytest", "uv", "python"} <= set(names)
    docker = next(c for c in sc["commands"] if c["name"] == "docker")
    assert "compose" in docker["subcommands"]
    assert docker["source"]["type"] == "local-help-snapshot"


@pytest.mark.mcp
def test_mcp_get_validation_explanation(workspace, tmp_path) -> None:
    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            return {
                "code_only": await session.call_tool("get_validation_explanation", {"code": "UNKNOWN_OPTION"}),
                "with_command": await session.call_tool("get_validation_explanation", {"command": "pytest --verbsoe"}),
                "filtered": await session.call_tool("get_validation_explanation", {"code": "UNKNOWN_OPTION", "command": "pytest --verbsoe"}),
                "argv": await session.call_tool("get_validation_explanation", {"argv": ["pytest", "--verbsoe"]}),
                "bad_code": await session.call_tool("get_validation_explanation", {"code": "NOPE"}),
                "nothing": await session.call_tool("get_validation_explanation", {}),
            }

    out = _run(go())
    code_only = out["code_only"].structured_content
    assert code_only["validation_status"] is None
    assert code_only["explanations"][0]["code"] == "UNKNOWN_OPTION"
    assert code_only["original_command_executed"] is False
    with_cmd = out["with_command"].structured_content
    assert with_cmd["validation_status"] == "INVALID"
    assert with_cmd["explanations"][0]["findings"][0]["token"] == "--verbsoe"
    assert out["filtered"].structured_content["explanations"][0]["code"] == "UNKNOWN_OPTION"
    assert out["argv"].structured_content["validation_status"] == "INVALID"
    assert "error" in out["bad_code"].structured_content
    assert "error" in out["nothing"].structured_content


@pytest.mark.mcp
def test_mcp_size_limits_and_error_recovery(workspace, tmp_path) -> None:
    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            out = {}
            out["long"] = await session.call_tool("validate_command", {"command": "pytest " + "a" * 9000})
            out["many_argv"] = await session.call_tool("validate_argv", {"argv": ["pytest"] + ["--verbose"] * 300})
            try:
                out["bad_schema"] = await session.call_tool("validate_argv", {"argv": "pytest --verbose"})
            except Exception as exc:  # protocol-level validation error is acceptable too
                out["bad_schema"] = repr(exc)
            out["after"] = await session.call_tool("validate_command", {"command": "pytest -q"})
            return out

    out = _run(go())
    assert out["long"].structured_content["status"] == "UNSUPPORTED"
    assert out["many_argv"].structured_content["status"] == "UNSUPPORTED"
    assert out["bad_schema"] is not None
    assert out["after"].structured_content["status"] == "VALID"


@pytest.mark.mcp
def test_mcp_plan_command_profile_and_confinement(workspace, tmp_path) -> None:
    app = workspace / "app"
    app.mkdir()
    (app / "package.json").write_text(
        json.dumps({"scripts": {"dev": "vite --host", "build": "tsc -b"}}), encoding="utf-8"
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "package.json").write_text(
        json.dumps({"scripts": {"dev": "vite --host"}}), encoding="utf-8"
    )

    async def go():
        async with _session(workspace, tmp_path / "cache") as session:
            out = {}
            out["persistent"] = await session.call_tool(
                "plan_command", {"command": "docker compose up", "harness": "claude-code"}
            )
            out["resolved"] = await session.call_tool(
                "plan_command", {"command": "npm run dev", "context": "app"}
            )
            out["unresolved"] = await session.call_tool("plan_command", {"command": "npm run dev"})
            out["traversal"] = await session.call_tool(
                "plan_command", {"command": "npm run dev", "context": "../outside"}
            )
            out["absolute"] = await session.call_tool(
                "plan_command", {"command": "npm run dev", "context": str(outside)}
            )
            out["bad_harness"] = await session.call_tool(
                "plan_command", {"command": "pytest -q", "harness": "not-a-harness"}
            )
            out["missing"] = await session.call_tool(
                "plan_command", {"command": "npm run dev", "context": "nope"}
            )
            out["again"] = await session.call_tool(
                "plan_command", {"command": "docker compose up", "harness": "claude-code"}
            )
            return out

    out = _run(go())
    persistent = out["persistent"].structured_content
    assert persistent["schema_version"] == "1.0"
    assert persistent["contract"] == "cmdproof-execution-preflight-v1"
    assert persistent["command_validity"]["status"] == "VALID"
    profile = persistent["execution_profile"]
    assert profile["lifecycle"] == "PERSISTENT"
    assert profile["recommended_mode"] == "BACKGROUND"
    assert profile["completion_strategy"] == "USER_STOP"
    assert profile["cleanup_requirement"] == "PROCESS_TREE"
    assert persistent["execution_authorization"] == "NOT_EVALUATED"
    assert persistent["original_command_executed"] is False
    assert persistent["recommended_harness_behavior"]["harness"] == "claude-code"
    assert persistent["recommended_harness_behavior"]["enforcement"] == "guidance_only"
    assert persistent["recommended_harness_behavior"]["background_required"] is True
    assert out["again"].structured_content == persistent

    resolved = out["resolved"].structured_content
    assert resolved["command_validity"]["status"] == "VALID"
    assert resolved["execution_profile"]["lifecycle"] == "PERSISTENT"
    assert resolved["context"]["resolved_command"] == "vite --host"
    assert "package.json" in resolved["context"]["inspected_files"]

    unresolved = out["unresolved"].structured_content
    assert unresolved["execution_profile"]["lifecycle"] == "UNKNOWN"
    assert unresolved["execution_profile"]["recommended_mode"] == "UNKNOWN"
    assert any(r["code"] == "UNRESOLVED_SCRIPT" for r in unresolved["risk_findings"])
    assert unresolved["context"] is None

    for key in ("traversal", "absolute", "missing", "bad_harness"):
        sc = out[key].structured_content
        assert "error" in sc, key
        assert sc["original_command_executed"] is False
        # Error payloads are not preflight results: they carry no profile and no authorization claim.
        assert "execution_authorization" not in sc
        assert "execution_profile" not in sc
