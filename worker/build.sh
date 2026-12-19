#!/usr/bin/env bash
# Build the worker image in Google Cloud Build from a minimal staging folder (worker code + one
# model file, ~20 MB). Uploading from the repo root makes gcloud walk the 58 GB data/ folder.
set -euo pipefail
cd "$(dirname "$0")/.."
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
rsync -a --exclude tests --exclude __pycache__ worker "$STAGE/"
mkdir -p "$STAGE/models/vistas_v2_kaggle"
cp models/vistas_v2_kaggle/best.pt "$STAGE/models/vistas_v2_kaggle/"
gcloud builds submit --config "$STAGE/worker/cloudbuild.yaml" --ignore-file=/dev/null "$STAGE"
