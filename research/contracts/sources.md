# Sources checked — CLI contracts research (Mission 07, Section 14)

**Verification date:** 2026-12-31 (UTC). Final link-verification pass ran
2026-12-31T20:56:21Z – 2026-12-31T20:59:13Z with `curl -L --max-time 45 -sS`
(read-only GET, no writes, no authentication). Earlier exploratory fetches for
this report happened 2026-12-31 between 20:47Z and 20:55Z. Page text below was
inspected from the fetched bodies; GitHub repository metrics come from the
GitHub REST API snapshot in the same pass and are point-in-time only.

No claim in `report.md` about a project's features goes beyond what was read in
these fetched pages/sources. "No manifest found" statements mean *not found in
the fetched documentation or source*, not proof that none exists anywhere.

## Primary sources (all cited in `report.md`)

| URL | Fetched (UTC) | HTTP | Bytes | What was verified |
|---|---|---:|---:|---|
| https://github.com/MajidAsghariTabrizi/cmdproof | 2026-12-31T20:56:21Z | 200 | 447,753 | CmdProof repository root (self-reference). |
| https://docs.rs/clap/latest/clap/ | 2026-12-31T20:56:25Z | 200 | 28,150 | clap crate docs: "Command Line Argument Parser for Rust"; derive/builder APIs; no JSON manifest product on the fetched page. |
| https://docs.rs/clap_complete/latest/clap_complete/ | 2026-12-31T20:56:26Z | 200 | 20,098 | "Shell completion generation for clap"; `generate`, `Generator`, `Shell` example producing a completion script. |
| https://docs.rs/clap_mangen/latest/clap_mangen/ | 2026-12-31T20:56:27Z | 200 | 15,489 | "Manpage generation for clap"; "Generate ROFF from a `clap::Command`". |
| https://cobra.dev/docs/how-to-guides/shell-completion/ | 2026-12-31T20:56:27Z | 200 | 27,766 | Cobra "provides built-in support for generating completion scripts" for bash, zsh, fish, PowerShell (`your-cli completion bash`). |
| https://cobra.dev/docs/how-to-guides/clis-for-llms/ | 2026-12-31T20:56:29Z | 200 | 41,457 | "Generate LLM‑Ready CLI Docs with Cobra": walks the command tree and generates Markdown (optionally Man/ReST) for LLM consumption using built-in generators; docs, not a typed contract. |
| https://github.com/oclif/oclif | 2026-12-31T20:56:29Z | 200 | 309,029 | README: `oclif manifest` "Generates plugin manifest json (oclif.manifest.json)". |
| https://raw.githubusercontent.com/oclif/oclif/main/docs/manifest.md | 2026-12-31T20:56:31Z | 200 | 567 | Command reference: `oclif manifest [PATH]` generates `oclif.manifest.json` plugin manifest. |
| https://raw.githubusercontent.com/oclif/core/main/src/command.ts | 2026-12-31T20:56:32Z | 200 | 14,648 | `Command.Cached` fields: `id`, `aliases`, `args`, `flags`, `description`, `examples`, `hidden`, `hiddenAliases`, `state` (`'beta' \| 'deprecated' \| string`), `deprecationOptions`, `strict`, `summary`, `usage`, plugin metadata. |
| https://raw.githubusercontent.com/oclif/core/main/src/interfaces/manifest.ts | 2026-12-31T20:56:33Z | 200 | 129 | `Manifest = {commands: Record<string, Command.Cached>; version: string}`. |
| https://click.palletsprojects.com/en/stable/shell-completion/ | 2026-12-31T20:56:34Z | 200 | 33,826 | Click shell completion for Bash/Zsh/Fish/PowerShell; `shell_complete()` overrides return `CompletionItem`s. No published manifest described on the fetched page. |
| https://typer.tiangolo.com/tutorial/options-autocompletion/ | 2026-12-31T20:56:35Z | 200 | 164,369 | Typer shell autocompletion for options/arguments/subcommands and custom `autocompletion` callables for values (HTML page is JS-rendered; raw markdown source also checked). |
| https://github.com/kislyuk/argcomplete | 2026-12-31T20:56:36Z | 200 | 352,264 | "Bash/zsh tab completion for argparse". |
| https://github.com/withfig/autocomplete | 2026-12-31T20:56:40Z | 200 | 309,030 | README: Amazon Q Developer CLI (formerly Fig) completions; "A completion spec is a declarative schema that specifies the subcommands, options and args for a CLI tool"; points to `aws/amazon-q-developer-cli`. |
| https://raw.githubusercontent.com/withfig/autocomplete/master/README.md | 2026-12-31T20:56:42Z | 200 | 6,110 | Raw README confirming the completion-spec definition and Amazon Q migration notice. |
| https://github.com/aws/amazon-q-developer-cli | 2026-12-31T20:56:43Z | 200 | 313,243 | README banner: project "is no longer being actively maintained and will only receive critical security fixes"; successor Kiro CLI is closed-source. |
| https://raw.githubusercontent.com/aws/amazon-q-developer-cli/main/README.md | 2026-12-31T20:56:45Z | 200 | 2,849 | Raw README confirming the maintenance/closed-source notice. |
| https://github.com/carapace-sh/carapace | 2026-12-31T20:56:46Z | 200 | 316,374 | "A multi-shell completion library"; supported shells list (Bash, Cmd, Elvish, Fish, Nushell, Oil, PowerShell, Tcsh, Xonsh, Zsh); README cross-references cobra. (Former `rsteube/carapace` URL redirects here.) |
| https://github.com/carapace-sh/carapace-spec | 2026-12-31T20:56:48Z | 200 | 298,933 | "A multi-shell completion spec." |
| https://raw.githubusercontent.com/carapace-sh/carapace-spec/master/README.md | 2026-12-31T20:56:50Z | 200 | 2,314 | YAML spec example (`name`, `flags`, `persistentflags`, `completion`, `commands`): "Define simple completions using a spec file". |
| https://github.com/microsoft/inshellisense | 2026-12-31T20:56:51Z | 200 | 331,052 | "IDE style command line auto complete"; terminal-native runtime for Fig autocomplete with support for 600+ command line tools. |
| https://github.com/jdx/usage | 2026-12-31T20:56:53Z | 200 | 357,668 | Repo description "A specification for CLIs"; README: portable KDL specification, CLI and Rust framework; generates parser, help, shell completions, Markdown docs, man pages, typed clients. |
| https://raw.githubusercontent.com/jdx/usage/main/README.md | 2026-12-31T20:56:55Z | 200 | 4,275 | Raw README confirming the KDL spec description and use cases. |
| https://usage.jdx.dev/spec/reference/ | 2026-12-31T20:56:57Z | 200 | 64,761 (of 89,586) | **Partial transfer:** curl timed out after 64,761 of 89,586 bytes (earlier pass retrieved all 89,586 bytes). Verified in fetched text: spec reference navigation (Arguments/Flags/Commands/Completions/Configuration/Shared flags/Argument groups/Outputs and exit codes/Clauses), identity metadata (`min_usage_version`, `name`, `bin`, `version`), and `deprecated_env` handling. |
| https://www.gnu.org/software/help2man/ | 2026-12-31T20:57:42Z | 200 | 31,002 | "help2man produces simple manual pages from the ‘--help’ and ‘--version’ output of other commands." |
| https://github.com/scop/bash-completion | 2026-12-31T20:57:43Z | 200 | 355,272 | bash-completion project repository (programmable completion functions for bash). |
| https://clig.dev/ | 2026-12-31T20:57:46Z | 200 | 68,198 | **Partial transfer:** curl timed out after 68,198 bytes; loaded text confirms "human-first" command-line design guide framing. Not a machine-readable format. |
| https://modelcontextprotocol.io/specification/2025-06-18/server/tools | 2026-12-31T20:58:31Z | 200 | 339,329 | MCP Tools spec: `tools/list` result items carry `name`, optional `title`, `description`, `inputSchema` (JSON Schema), optional `outputSchema` (JSON Schema), annotations; `tools/call`; `notifications/tools/list_changed`. |
| https://platform.openai.com/docs/guides/function-calling | 2026-12-31T20:58:32Z | 200 | 1,587,963 | Redirects to `https://developers.openai.com/api/docs/guides/function-calling`. Verified: "A function is a specific kind of tool, defined by a JSON schema"; fields `name`, `description`, `parameters` (JSON schema), `strict`; `tool_choice` options. |
| https://docs.anthropic.com/en/docs/build-with-claude/tool-use/overview | 2026-12-31T20:58:43Z | 200 | 1,014,650 | Redirects to `https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview`. Verified: pass tools with `name`, `description`, `input_schema`; model returns `tool_use` block; client runs the tool and returns results. |
| https://docs.langchain.com/oss/python/langchain/tools | 2026-12-31T20:58:54Z | 200 | 1,169,622 | LangChain tools docs: "The simplest way to create a tool is with the `@tool` decorator"; supports `args_schema` with a Pydantic model or JSON schema for structured arguments. |
| https://json-schema.org/ | 2026-12-31T20:58:56Z | 200 | 112,376 | JSON Schema home: "JSON Schema enables the confident and reliable use of the JSON data format." |
| https://spec.openapis.org/oas/latest.html | 2026-12-31T20:58:57Z | 200 | 678,358 | OpenAPI Specification v3.2.1, dated 10 September 2026. |
| https://api.github.com/repos/spf13/cobra | 2026-12-31T20:59:00Z | 200 | 5,125 | `spf13/cobra`: 45,002 stars, not archived, pushed_at 2026-12-19T18:12:35Z. |
| https://api.github.com/repos/oclif/oclif | 2026-12-31T20:59:01Z | 200 | 5,935 | `oclif/oclif`: 9,614 stars, not archived, pushed_at 2026-12-31T17:09:54Z. |
| https://api.github.com/repos/clap-rs/clap | 2026-12-31T20:59:03Z | 200 | 6,136 | `clap-rs/clap`: 17,083 stars, not archived, pushed_at 2026-12-27T20:25:44Z. |
| https://api.github.com/repos/carapace-sh/carapace | 2026-12-31T20:59:04Z | 200 | 6,518 | `carapace-sh/carapace`: 1,523 stars, not archived, pushed_at 2026-12-31T17:37:10Z. |
| https://api.github.com/repos/carapace-sh/carapace-spec | 2026-12-31T20:59:05Z | 200 | 6,648 | `carapace-sh/carapace-spec`: 37 stars, not archived, pushed_at 2026-12-28T03:52:42Z. |
| https://api.github.com/repos/withfig/autocomplete | 2026-12-31T20:59:06Z | 200 | 6,444 | `withfig/autocomplete`: 25,203 stars, not archived, pushed_at 2025-05-05T17:15:31Z. |
| https://api.github.com/repos/aws/amazon-q-developer-cli | 2026-12-31T20:59:09Z | 200 | 12,703 | `aws/amazon-q-developer-cli`: 1,984 stars, not archived, pushed_at 2026-12-08T18:30:15Z. |
| https://api.github.com/repos/microsoft/inshellisense | 2026-12-31T20:59:10Z | 200 | 6,744 | `microsoft/inshellisense`: 10,822 stars, not archived, pushed_at 2026-12-28T19:33:58Z. |
| https://api.github.com/repos/jdx/usage | 2026-12-31T20:59:11Z | 200 | 4,745 | `jdx/usage`: 1,112 stars, not archived, pushed_at 2026-12-31T20:48:15Z. |

## Other URLs checked during exploratory passes (not cited)

| URL | Observed on 2026-12-31 | Status / note |
|---|---|---|
| https://oclif.io/docs/commands | ~20:47Z | 200 but partial (curl timed out after 31,410 of 64,472 bytes); not used — raw `docs/manifest.md` and oclif/core sources used instead. |
| https://cobra.dev/docs/how-to-guides/manpage/ | ~20:47Z | 404; not used. |
| https://raw.githubusercontent.com/oclif/oclif/main/README.md | ~20:47Z | 200; verified `oclif manifest` line before final pass (repo page listed above). |
| https://raw.githubusercontent.com/oclif/core/main/src/interfaces/plugin.ts | ~20:51Z | 200; context on plugin types, not cited. |
| https://raw.githubusercontent.com/oclif/plugin-help/main/oclif.manifest.json | ~20:52Z | 404; attempted example manifest, not used. |
| https://raw.githubusercontent.com/kislyuk/argcomplete/main/README.rst | ~20:48Z | 200; raw README confirming bash/zsh completion for argparse. |
| https://raw.githubusercontent.com/spf13/cobra/main/README.md | ~20:47Z | 200; raw README (no completion/manifest detail needed beyond docs pages). |
| https://raw.githubusercontent.com/rsteube/carapace/master/README.md | ~20:48Z | 200 (raw README via old org path; references `carapace-sh` in badges/links). |
| https://api.github.com/repos/rsteube/carapace | ~20:50Z | 200 redirect to repository id 248004667 (now `carapace-sh/carapace`). |
| https://raw.githubusercontent.com/rsteube/carapace-spec/main/README.md | ~20:48Z | 404 (default branch is `master`); retried via `carapace-sh/carapace-spec/master`. |
| https://raw.githubusercontent.com/fastapi/typer/master/docs/tutorial/options-autocompletion.md | ~20:52Z | 200; raw markdown source for the Typer completion tutorial (page listed above is JS-rendered). |
| https://python.langchain.com/docs/concepts/tools/ | ~20:48Z | 200 but redirected to the LangChain overview page without the tool-schema specifics; not used — `docs.langchain.com/oss/python/langchain/tools` used instead. |
| https://raw.githubusercontent.com/langchain-ai/docs/main/src/oss/python/langchain/tools.mdx | ~20:52Z | 404; not used. |
| https://raw.githubusercontent.com/spf13/cobra/main/site/content/how-to-guides/_index.md | ~20:52Z | 404; not used. |
| https://modelcontextprotocol.io/specification/latest/server/tools | ~20:48Z | 200 but partial (curl timed out after 327,680 bytes); not used — complete 2025-06-18 spec page used instead. |

## Local verification commands run for the POC (2026-12-31 UTC)

- `.venv\Scripts\python.exe research\contracts\poc\run_poc.py` — exported `uv pip`
  and `pytest` specs, diffed synthetic `acme-deploy` 1.0.0 -> 1.1.0, ran bridge
  validation, wrote `research/contracts/results.json` and `poc/generated/*`.
- `.venv\Scripts\python.exe -m pytest -q tests/unit/test_contracts_poc.py` — POC
  test suite (see final test log in the handoff evidence).
- `.venv\Scripts\python.exe research\contracts\poc\export_contract.py --tool uv --subtree pip ...`
  and `check_compatibility.py ... --fail-on-breaking` — CLI smoke checks.

No HTTP requests were made by the POC scripts; they read local `specs/` only.
