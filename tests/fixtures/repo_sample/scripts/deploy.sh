#!/usr/bin/env bash
# Deployment script used by the scanner tests. Never executed.
set -euo pipefail
FOO=bar
docker build -t app:1.0 .
kubectl get pods --namespce prod
git status
