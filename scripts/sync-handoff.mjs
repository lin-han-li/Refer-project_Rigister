// @ts-check

import fs from "node:fs/promises";
import path from "node:path";

import {
  createSanitizedCfmailConfig,
  createSanitizedConfig,
  fileExists,
  projectDir,
  readReleaseManifest,
  writeJsonFile,
} from "./lib/release-utils.mjs";

const handoffDir = path.join(projectDir, "mac_packaging_handoff");
const manifest = readReleaseManifest();
const checkOnly = process.argv.includes("--check");

/**
 * @param {string | null} value
 * @returns {string | null}
 */
function normalizeText(value) {
  return value === null ? null : value.replace(/\r\n/g, "\n");
}

/**
 * @typedef {{ source: string; destination: string }} SyncItem
 */

/** @type {SyncItem[]} */
const syncItems = [
  { source: "ncs_register.py", destination: "ncs_register.py" },
  { source: "auto_scheduler.py", destination: "auto_scheduler.py" },
  { source: "requirements.txt", destination: "requirements.txt" },
  { source: "ncs_register.spec", destination: "ncs_register.spec" },
  { source: ".env.example", destination: ".env.example" },
  { source: "CHANGELOG.md", destination: "CHANGELOG.md" },
];

for (const item of syncItems) {
  const sourcePath = path.join(projectDir, item.source);
  const destinationPath = path.join(handoffDir, item.destination);

  if (!fileExists(sourcePath)) {
    throw new Error(`Missing handoff source file: ${sourcePath}`);
  }

  const sourceContents = await fs.readFile(sourcePath, "utf8");
  const destinationContents = fileExists(destinationPath)
    ? await fs.readFile(destinationPath, "utf8")
    : null;

  if (checkOnly) {
    if (normalizeText(destinationContents) !== normalizeText(sourceContents)) {
      throw new Error(`Handoff file is out of sync: ${destinationPath}`);
    }
  } else if (destinationContents !== sourceContents) {
    await fs.writeFile(destinationPath, sourceContents, "utf8");
  }
}

const sanitizedConfig = JSON.stringify(await createSanitizedConfig(manifest), null, 2) + "\n";
const sanitizedConfigPath = path.join(handoffDir, "config.json");
const currentConfig = fileExists(sanitizedConfigPath)
  ? await fs.readFile(sanitizedConfigPath, "utf8")
  : null;

if (checkOnly) {
  if (normalizeText(currentConfig) !== normalizeText(sanitizedConfig)) {
    throw new Error(`Handoff file is out of sync: ${sanitizedConfigPath}`);
  }
} else {
  await writeJsonFile(sanitizedConfigPath, await createSanitizedConfig(manifest));
}

const sanitizedCfmail = JSON.stringify(await createSanitizedCfmailConfig(), null, 2) + "\n";
const sanitizedCfmailPath = path.join(handoffDir, "zhuce5_cfmail_accounts.json");
const currentCfmail = fileExists(sanitizedCfmailPath)
  ? await fs.readFile(sanitizedCfmailPath, "utf8")
  : null;

if (checkOnly) {
  if (normalizeText(currentCfmail) !== normalizeText(sanitizedCfmail)) {
    throw new Error(`Handoff file is out of sync: ${sanitizedCfmailPath}`);
  }
} else {
  await writeJsonFile(sanitizedCfmailPath, await createSanitizedCfmailConfig());
}

console.log(
  checkOnly
    ? "[sync:handoff] mac_packaging_handoff is in sync with the main project."
    : "[sync:handoff] mac_packaging_handoff was refreshed from the main project.",
);
