# Validate kubectl commands before they reach the cluster

A typo in a kubectl flag fails after the client has already parsed the command,
and a misspelled subcommand can print help instead of doing what the operator
intended. CmdProof validates kubectl invocations statically against a built-in
specification (`kubectl 1.38.0`, target range `>=1.28,<2`) without contacting a
cluster or executing anything.

## Example 1 — misspelled namespace flag

```bash
kubectl get pods --namespce prod
```

```console
$ cmdproof check "kubectl get pods --namespce prod"
CmdProof 0.2.0

INVALID COMMAND

Command: kubectl get pods --namespce prod
Executable: kubectl
Subcommand: get
Specification: kubectl 1.38.0 (range >=1.28,<2, source: builtin, confidence: high)
Summary: INVALID: 1 error(s) found in 'kubectl get'.

Finding 1/1:
  UNKNOWN_OPTION
  unknown option '--namespce' for 'kubectl get'
  Invalid option:
    --namespce
  Suggested correction:
    --namespace (confidence: high)
  Confidence:
    HIGH (definitive)

Original command was NOT executed.
```

Exit code `1`. Corrected forms validate:

```console
$ cmdproof check "kubectl get pods --namespace prod"
VALID COMMAND
Summary: VALID: matches the verified kubectl get 1.38.0 specification.
exit=0

$ cmdproof check "kubectl get pods -n prod"
VALID COMMAND
Summary: VALID: matches the verified kubectl get 1.38.0 specification.
exit=0
```

## Example 2 — misspelled subcommand

```console
$ cmdproof check "kubectl delet pod nginx"
INVALID COMMAND
Summary: INVALID: 1 error(s) found in 'kubectl'.

Finding 1/1:
  UNKNOWN_SUBCOMMAND
  unknown subcommand 'delet' for 'kubectl'
  Suggested correction:
    delete (confidence: high)
exit=1
```

## Check kubectl commands in docs and CI

Install (PyPI publication is pending; install from GitHub today):

```bash
uv tool install "cmdproof[mcp] @ git+https://github.com/MajidAsghariTabrizi/cmdproof"
cmdproof check "kubectl get pods --namespce prod"
```

In GitHub Actions:

```yaml
- uses: actions/checkout@v7
- uses: MajidAsghariTabrizi/cmdproof@v0.2.0
  with:
    paths: docs
    policy: block-invalid
```

For an AI agent that writes kubectl commands, expose the optional MCP tools:
`validate_command` / `validate_argv` return `VALID`, `INVALID`, `UNVERIFIED` or
`UNSUPPORTED`; the agent should fix `INVALID` results and treat `UNVERIFIED` /
`UNSUPPORTED` as unresolved. Configuration snippets are in
[the MCP guide](../MCP.md) and [agent integrations](../integrations/README.md).

## What this does not verify

- **Cluster state and manifests are out of scope.** CmdProof checks command
  syntax, flags, required arguments and version range — not whether the pod,
  namespace, resource or context exists, and not whether the operation is safe.
- **Shell composition is out of scope.** Pipes, `&&`/`||`, redirections and
  substitutions return `UNSUPPORTED`; validate each simple command separately.
- **Some valid forms are deliberately not treated as proof.** The specification
  is evidence-backed (captured from the real CLI); if CmdProof cannot verify a
  token or the target version is outside the spec range, it returns
  `UNVERIFIED` with a version-mismatch finding rather than guessing.
- `VALID` is not execution approval. The host's approval and RBAC still apply.

## References

- [Supported commands and specification provenance](../COMMAND_SPECIFICATIONS.md)
- [Limitations](../../site-src/limitations.md) · [GitHub Actions](../GITHUB_ACTIONS.md) · [MCP server](../MCP.md)
- Kubernetes kubectl reference: <https://kubernetes.io/docs/reference/kubectl/>

*Disclosure: this page is by the CmdProof maintainer. Outputs are real CmdProof
0.2.0 runs; no kubectl command was executed to produce them.*
