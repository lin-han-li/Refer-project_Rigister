## Packaging Handoff

This directory now mirrors the main project instead of acting as an independent source tree.

What changed:

- The real build logic lives in the project root under `package.json` and `scripts/`.
- `build_macos.sh` and `build_macos_dmg.sh` delegate back to the main `dist:mac` pipeline.
- The duplicated source/config files in this directory are synced from the main project so the handoff copy cannot silently drift.

Recommended macOS deliverable:

- `NCS_Register_macOS.dmg`

Why:

- The app is terminal-first, not a native GUI app.
- The default macOS target is unsigned and not notarized yet.
- The DMG keeps the release flow simple while still leaving room to add signing/notarization later.

Important notes:

- Do not try to build the macOS package from Windows. Use a native macOS host or the repository's `macos-latest` GitHub Actions runner.
- Use the repository root `README.md` for the authoritative release flow.
- Use `.github/workflows/build-desktop.yml` as the authoritative CI release workflow.
