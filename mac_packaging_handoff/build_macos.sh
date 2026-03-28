#!/usr/bin/env bash
set -euo pipefail

HANDOFF_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$HANDOFF_DIR/.." && pwd)"
cd "$PROJECT_DIR"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "[ERROR] build_macos.sh must be run on macOS."
  exit 1
fi

if ! command -v node >/dev/null 2>&1; then
  echo "[ERROR] Node.js is required to run the unified macOS build."
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 is required to run the unified macOS build."
  exit 1
fi

if [[ ! -f "$PROJECT_DIR/package-lock.json" ]]; then
  echo "[1/4] Installing Node.js tooling..."
  npm install
else
  echo "[1/4] Restoring Node.js tooling from package-lock.json..."
  npm ci
fi

echo "[2/4] Ensuring Python build dependencies are available..."
python3 -m pip install --upgrade pip setuptools wheel
python3 -m pip install -r "$PROJECT_DIR/requirements.txt" pyinstaller

echo "[3/4] Building unified macOS artifacts..."
node "$PROJECT_DIR/scripts/build-desktop.mjs" --target mac

echo "[4/4] Mirroring artifacts into handoff/dist..."
rm -rf "$HANDOFF_DIR/dist"
mkdir -p "$HANDOFF_DIR/dist"
cp -R "$PROJECT_DIR/artifacts/macos/." "$HANDOFF_DIR/dist/"

echo
echo "Build output:"
echo "  Project artifacts: $PROJECT_DIR/artifacts/macos"
echo "  Handoff mirror:   $HANDOFF_DIR/dist"
echo
echo "Double-click in Finder:"
echo "  $HANDOFF_DIR/dist/NCS_Register_macOS/Run_NCS_Register.command"
