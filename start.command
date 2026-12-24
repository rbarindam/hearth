#!/usr/bin/env bash
set -euo pipefail

cd "$(cd "$(dirname "$0")" && pwd)"
DATA_DIR="$HOME/Library/Mobile Documents/com~apple~CloudDocs/Home Inventory"
mkdir -p "$DATA_DIR/data" "$DATA_DIR/media/items"
export HEARTH_DATA_DIR="$DATA_DIR/data"
if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
else
  echo "Missing project virtualenv at .venv/bin/python" >&2
  exit 1
fi

echo "Starting Hearth..."
echo "Use the power button or press Ctrl+C to stop."
exec "$PYTHON_BIN" server.py --open
