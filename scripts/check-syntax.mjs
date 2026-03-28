// @ts-check

import fs from "node:fs/promises";
import path from "node:path";

import { hasCommand, projectDir, pythonCommand, runCommand } from "./lib/release-utils.mjs";

const excludedDirectories = new Set([
  ".git",
  "artifacts",
  "build",
  "dist",
  "node_modules",
  "__pycache__",
]);

/**
 * @typedef {{
 *   python: string[];
 *   json: string[];
 *   node: string[];
 *   shell: string[];
 *   powershell: string[];
 * }} FileBuckets
 */

/**
 * @param {string} directory
 * @param {FileBuckets} buckets
 * @returns {Promise<void>}
 */
async function collectFiles(directory, buckets) {
  const entries = await fs.readdir(directory, { withFileTypes: true });
  for (const entry of entries) {
    const absolutePath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      if (excludedDirectories.has(entry.name)) {
        continue;
      }
      await collectFiles(absolutePath, buckets);
      continue;
    }

    if (entry.name.endsWith(".py") || entry.name.endsWith(".spec")) {
      buckets.python.push(absolutePath);
      continue;
    }
    if (entry.name.endsWith(".json")) {
      buckets.json.push(absolutePath);
      continue;
    }
    if (entry.name.endsWith(".mjs") || entry.name.endsWith(".cjs") || entry.name.endsWith(".js")) {
      buckets.node.push(absolutePath);
      continue;
    }
    if (entry.name.endsWith(".sh")) {
      buckets.shell.push(absolutePath);
      continue;
    }
    if (entry.name.endsWith(".ps1")) {
      buckets.powershell.push(absolutePath);
    }
  }
}

/** @type {FileBuckets} */
const buckets = {
  python: [],
  json: [],
  node: [],
  shell: [],
  powershell: [],
};

await collectFiles(projectDir, buckets);

if (buckets.python.length > 0) {
  runCommand(pythonCommand(), ["-m", "py_compile", ...buckets.python]);
}

for (const jsonPath of buckets.json) {
  JSON.parse(await fs.readFile(jsonPath, "utf8"));
}

for (const nodePath of buckets.node) {
  runCommand("node", ["--check", nodePath]);
}

if (buckets.shell.length > 0 && process.platform === "win32") {
  console.log("[check:syntax] Shell syntax checks are skipped on Windows hosts. Linux/macOS runners validate .sh files natively.");
} else if (buckets.shell.length > 0 && hasCommand("bash")) {
  for (const shellPath of buckets.shell) {
    runCommand("bash", ["-n", shellPath]);
  }
} else if (buckets.shell.length > 0) {
  console.log("[check:syntax] bash not found. Shell syntax checks were skipped on this host.");
}

const powershellCommand = hasCommand("pwsh")
  ? "pwsh"
  : hasCommand("powershell")
    ? "powershell"
    : null;

if (buckets.powershell.length > 0 && powershellCommand === null) {
  throw new Error("PowerShell is required to validate .ps1 syntax.");
}

for (const powershellPath of buckets.powershell) {
  const escapedPath = powershellPath.replace(/'/g, "''");
  runCommand(String(powershellCommand), [
    "-NoLogo",
    "-NoProfile",
    "-Command",
    `$tokens=$null; $parseErrors=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('${escapedPath}', [ref]$tokens, [ref]$parseErrors); if ($parseErrors.Count -gt 0) { $parseErrors | ForEach-Object { Write-Error $_.Message }; exit 1 }`,
  ]);
}

console.log("[check:syntax] Python, JSON, Node.js, PowerShell, and shell syntax checks passed.");
