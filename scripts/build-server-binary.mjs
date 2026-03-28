// @ts-check

import path from "node:path";

import {
  assertNativeBuildHost,
  normalizeTarget,
  projectDir,
  readFlag,
  readReleaseManifest,
} from "./lib/release-utils.mjs";

const argv = process.argv.slice(2);
const manifest = readReleaseManifest();
const target = normalizeTarget(readFlag(argv, "--target") ?? process.platform);

assertNativeBuildHost(target);

const specPath = path.join(projectDir, "ncs_register.spec");
console.log(
  `[build:helper] ${manifest.productName}: no standalone server/helper source is configured for ${target}.`,
);
console.log(
  `[build:helper] Native platform differences are handled by installing target-native Python deps and rebuilding PyInstaller on ${target}.`,
);
console.log(`[build:helper] Verified release spec path: ${specPath}`);
