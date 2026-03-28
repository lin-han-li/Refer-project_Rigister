// @ts-check

import fs from "node:fs/promises";
import path from "node:path";

import YAML from "yaml";

import { projectDir } from "./lib/release-utils.mjs";

const workflowPath = path.join(projectDir, ".github", "workflows", "build-desktop.yml");
const workflowText = await fs.readFile(workflowPath, "utf8");
const workflow = YAML.parse(workflowText);

if (!Object.prototype.hasOwnProperty.call(workflow?.on ?? {}, "workflow_dispatch")) {
  throw new Error("Workflow must support workflow_dispatch.");
}

const tagRules = workflow?.on?.push?.tags ?? [];
if (!Array.isArray(tagRules) || !tagRules.some((value) => String(value).startsWith("v"))) {
  throw new Error("Workflow must trigger on version tags such as v*.");
}

if (workflow?.permissions?.contents !== "write") {
  throw new Error("Workflow must request permissions.contents = write for release uploads.");
}

const include = workflow?.jobs?.build?.strategy?.matrix?.include;
if (!Array.isArray(include)) {
  throw new Error("Workflow build matrix is missing.");
}

for (const runner of ["windows-latest", "ubuntu-latest", "macos-latest"]) {
  if (!include.some((entry) => entry?.os === runner)) {
    throw new Error(`Workflow matrix must include ${runner}.`);
  }
}

if (!workflow?.jobs?.release) {
  throw new Error("Workflow must define a release job.");
}

if (!String(workflowText).includes("path: ${{ matrix.artifact_dir }}")) {
  throw new Error("Workflow artifact upload path should point at ${{ matrix.artifact_dir }} from the dedicated repo root.");
}

if (/\bshell:\s*\$\{\{/.test(workflowText)) {
  throw new Error("Workflow shell values must be static. GitHub Actions does not support expressions such as shell: ${{ matrix.shell }}.");
}

if (!String(workflowText).includes("softprops/action-gh-release")) {
  throw new Error("Workflow must publish release assets with softprops/action-gh-release.");
}

if (!String(workflowText).includes("actions/setup-go")) {
  throw new Error("Workflow must install Go before building Linux packages so nfpm can be installed reproducibly.");
}

console.log("[check:workflow] GitHub Actions workflow structure and artifact paths look valid.");
