#!/bin/sh
# Regenerates the frontend's API types after a change to the backend.
set -eu
cd "$(dirname "$0")/../backend"
python=$([ -x .venv/bin/python ] && echo .venv/bin/python || echo "uv run --frozen python")
$python -c "import json; from app.main import app; print(json.dumps(app.openapi()))" > ../frontend/openapi.json
cd ../frontend && npx openapi-typescript openapi.json -o lib/schema.d.ts
