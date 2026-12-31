#!/usr/bin/env bash
# GitHub Action entrypoint for CmdProof (composite action).
# Inputs arrive via CMDPROOF_INPUT_* environment variables; no input is eval'd.
set -uo pipefail

py="${CMDPROOF_PYTHON:-python}"
die() { echo "CmdProof: $*" >&2; exit 3; }
truthy() {
  case "${1:-}" in
    true|TRUE|True|1|yes|YES) return 0 ;;
    *) return 1 ;;
  esac
}

[ -n "${CMDPROOF_INPUT_PATHS:-}" ] || die "no paths provided"
mapfile -t paths < <(printf '%s\n' "$CMDPROOF_INPUT_PATHS" | tr -s '[:space:]' '\n' | sed '/^$/d') || true
[ "${#paths[@]}" -gt 0 ] || die "no paths provided"

args=(scan --policy "${CMDPROOF_INPUT_POLICY:-block-invalid}" --format "${CMDPROOF_INPUT_FORMAT:-text}")
if [ -n "${CMDPROOF_INPUT_TARGET_VERSION:-}" ]; then
  args+=(--target-version "$CMDPROOF_INPUT_TARGET_VERSION")
fi
if [ -n "${CMDPROOF_INPUT_SEVERITY_THRESHOLD:-}" ]; then
  args+=(--severity-threshold "$CMDPROOF_INPUT_SEVERITY_THRESHOLD")
fi
if [ -n "${CMDPROOF_INPUT_EXCLUDE:-}" ]; then
  mapfile -t excludes < <(printf '%s\n' "$CMDPROOF_INPUT_EXCLUDE" | tr -s '[:space:]' '\n' | sed '/^$/d') || true
  for pat in "${excludes[@]}"; do
    args+=(--exclude "$pat")
  done
fi

# Changed-file/line mode: diff the pull request base (or push base commit)
# against HEAD. If the base cannot be resolved, fall back to scanning all
# requested paths with a visible warning instead of failing silently.
if truthy "${CMDPROOF_INPUT_CHANGED_ONLY:-false}"; then
  base="${CMDPROOF_DIFF_BASE:-}"
  if [ -n "$base" ] && ! git cat-file -e "${base}^{commit}" 2>/dev/null; then
    git fetch --no-tags --quiet --depth=1 origin "$base" >/dev/null 2>&1 || true
  fi
  if [ -n "$base" ] && git cat-file -e "${base}^{commit}" 2>/dev/null; then
    diff_file="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/cmdproof-pr.diff"
    if git diff --unified=0 --no-color --no-ext-diff --diff-filter=ACMR "$base" HEAD -- > "$diff_file"; then
      args+=(--diff-file "$diff_file")
    else
      echo "::warning title=CmdProof::changed-only scan could not compute a git diff; scanning all requested paths"
    fi
  else
    echo "::warning title=CmdProof::changed-only scan could not resolve the base commit; scanning all requested paths"
  fi
fi

if truthy "${CMDPROOF_INPUT_ANNOTATIONS:-true}"; then
  args+=(--github-annotations)
fi
if truthy "${CMDPROOF_INPUT_SUMMARY:-true}"; then
  args+=(--github-summary)
fi
if truthy "${CMDPROOF_INPUT_COMMENT:-false}"; then
  args+=(--github-comment)
  if [ -n "${CMDPROOF_PR_NUMBER:-}" ]; then
    args+=(--pr "$CMDPROOF_PR_NUMBER")
  fi
fi

for p in "${paths[@]}"; do
  if [ -e "$p" ]; then
    args+=("$p")
  else
    echo "CmdProof: path not found: $p" >&2
    exit 3
  fi
done

"$py" -m cmdproof.cli "${args[@]}"
status=$?
exit "$status"
