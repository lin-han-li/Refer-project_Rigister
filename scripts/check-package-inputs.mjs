// @ts-check

import path from "node:path";

import {
  assertNativeBuildHost,
  fileExists,
  normalizeTarget,
  projectDir,
  readFlag,
  readReleaseManifest,
  requiredProjectFiles,
} from "./lib/release-utils.mjs";

const argv = process.argv.slice(2);
const manifest = readReleaseManifest();
const requestedTarget = readFlag(argv, "--target");

if (!/^\d+\.\d+\.\d+([-.][0-9A-Za-z.]+)?$/.test(manifest.version)) {
  throw new Error(`package.json version must be release-friendly. Got: ${manifest.version}`);
}

if (!manifest.desktopRelease.linux.maintainer.includes("<")) {
  throw new Error("desktopRelease.linux.maintainer must include a maintainer email.");
}

if (requestedTarget) {
  assertNativeBuildHost(normalizeTarget(requestedTarget));
}

for (const relativePath of requiredProjectFiles(requestedTarget ? normalizeTarget(requestedTarget) : "win")) {
  const absolutePath = path.join(projectDir, relativePath);
  if (!fileExists(absolutePath)) {
    throw new Error(`Missing required release input: ${absolutePath}`);
  }
}

console.log(`[check:package-inputs] Release metadata OK for ${manifest.productName} ${manifest.version}.`);
