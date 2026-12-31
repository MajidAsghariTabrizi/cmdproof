#!/usr/bin/env bash
# Example: validate a command and show the suggestion. Nothing is executed.
set -euo pipefail
cmd="${1:?usage: validate-and-fix.sh '<command>'}"
cmdproof check --format json "$cmd" || true
