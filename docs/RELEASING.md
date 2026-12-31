# Releasing CmdProof

This is a maintainer checklist. Releases are cut from `main` only after CI is
green, and published tags are never moved.

## 1. Prepare the version

1. Update the version in **all** of these places (a unit test enforces
   consistency):
   - `pyproject.toml` (`project.version`)
   - `src/cmdproof/_version.py` (`__version__`)
   - `CITATION.cff` (`version`, `date-released`)
   - `CHANGELOG.md` (add a `## [x.y.z] - YYYY-MM-DD` section)
   - `.github/RELEASE_NOTES_vx.y.z.md` (starts with `# CmdProof vx.y.z`)
2. If the package metadata changed, rebuild docs/assets only when user-facing
   demo output changed:
   `python scripts/render_docs_assets.py` (needs `pillow`).
3. Regenerate the benchmark and research outputs when validation changed:
   `python scripts/run_benchmarks.py` and `python research/scripts/run_research.py`.

## 2. Verify locally

```bash
python -m pytest -q                        # full suite (unit, security, hooks, CLI, MCP, integrations)
python scripts/run_benchmarks.py           # rewrites benchmarks/reports/REPORT.md
python -m build                            # sdist + wheel
```

Install the wheel in a clean virtual environment without extras and check
`cmdproof check "pytest --verbsoe"` (exit 1, suggests `--verbose`),
`cmdproof check "pytest --verbose"` (exit 0) and the MCP server tools.

## 3. Commit, push and verify CI

```bash
git add -A && git commit -m "release: vx.y.z"
git push origin main
gh run list --branch main --limit 5
```

Wait for **CI** to pass on the release commit (test matrix on Ubuntu/Windows,
framework jobs, wheel smoke tests). For documentation changes, also wait for
the **Docs site** workflow.

## 4. Tag and publish the GitHub Release

```bash
git tag -a vx.y.z -m "CmdProof vx.y.z"
git push origin vx.y.z
```

The `Release` workflow (`.github/workflows/release.yml`) then:

1. verifies the tag matches `pyproject.toml` version;
2. runs the test suite and benchmark;
3. builds the sdist and wheel;
4. creates the GitHub Release with both artifacts, using
   `.github/RELEASE_NOTES_vx.y.z.md` when present and GitHub's generated notes
   otherwise.

Verify the release page and assets, and confirm the GitHub Marketplace listing
still resolves:
`https://github.com/marketplace/actions/cmdproof`.

## 5. Publish to PyPI (owner action, Trusted Publishing)

PyPI publishing is intentionally a separate manual workflow
(`.github/workflows/publish-pypi.yml`) because it uses OIDC Trusted Publishing
and no long-lived token is stored in the repository. One-time setup by the
repository owner:

1. Log in to <https://pypi.org> and open
   <https://pypi.org/manage/account/publishing/>.
2. Add a **pending trusted publisher** with:
   - PyPI project name: `cmdproof`
   - Owner: `MajidAsghariTabrizi`
   - Repository name: `cmdproof`
   - Workflow filename: `publish-pypi.yml`
   - Environment name: `pypi`
3. In GitHub, run **Actions → Publish to PyPI → Run workflow** on `main`.

The workflow runs tests and the benchmark, builds distributions, smoke-tests
the wheel in a clean virtual environment, and publishes with
`pypa/gh-action-pypi-publish`. After publishing, verify:

```bash
pip download --no-deps cmdproof==x.y.z
# or: https://pypi.org/pypi/cmdproof/json
```

The published README must keep the MCP ownership marker
`<!-- mcp-name: io.github.MajidAsghariTabrizi/cmdproof -->` so the official MCP
Registry can verify PyPI ownership.

## 6. Optional: MCP Registry listing

After the PyPI release exists, the owner can publish the repository `server.json`
(update its version fields first) with the official `mcp-publisher` CLI:

```bash
mcp-publisher login github          # interactive device flow
mcp-publisher validate server.json --offline
mcp-publisher publish server.json
```

Alternatively use `mcp-publisher login github-oidc` in a dedicated workflow with
`id-token: write`. Never claim the server is listed until the registry API
returns it.

## Rollback and safety rules

- Never delete, move or re-tag a published version tag.
- If a release is broken, publish a new patch version; do not rewrite history.
- Do not publish from a working tree with failing tests or a red CI run.
- Never commit tokens, private analytics or contact lists.
