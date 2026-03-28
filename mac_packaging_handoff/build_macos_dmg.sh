#!/usr/bin/env bash
set -euo pipefail

HANDOFF_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$HANDOFF_DIR"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "[ERROR] build_macos_dmg.sh must be run on macOS."
  exit 1
fi

echo "[INFO] Delegating to build_macos.sh so the main release pipeline remains the single source of truth..."
"$HANDOFF_DIR/build_macos.sh"

echo "DMG available at:"
printf '  %s\n' "$HANDOFF_DIR"/dist/*.dmg
