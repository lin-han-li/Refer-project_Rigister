// @ts-check

import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { ensureDir, hasCommand, projectDir, runCommand } from "./lib/release-utils.mjs";

const excludedDirectories = new Set([
  ".git",
  "artifacts",
  "build",
  "dist",
  "node_modules",
  "__pycache__",
]);

/**
 * @param {string} directory
 * @param {string[]} results
 * @returns {Promise<void>}
 */
async function collectHtmlFiles(directory, results) {
  const entries = await fs.readdir(directory, { withFileTypes: true });
  for (const entry of entries) {
    const absolutePath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      if (excludedDirectories.has(entry.name)) {
        continue;
      }
      await collectHtmlFiles(absolutePath, results);
      continue;
    }

    if (entry.name.endsWith(".html") || entry.name.endsWith(".htm")) {
      results.push(absolutePath);
    }
  }
}

/**
 * @param {string} htmlPath
 * @returns {Promise<void>}
 */
async function checkInlineScripts(htmlPath) {
  const source = await fs.readFile(htmlPath, "utf8");
  const scriptPattern = /<script\b(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi;
  const snippets = [...source.matchAll(scriptPattern)];
  if (snippets.length === 0) {
    return;
  }

  if (!hasCommand("node")) {
    throw new Error(`Found inline scripts in ${htmlPath}, but Node.js is not available for syntax checks.`);
  }

  const tempRoot = path.join(os.tmpdir(), "ncs-register-inline-js");
  await ensureDir(tempRoot);

  for (let index = 0; index < snippets.length; index += 1) {
    const snippet = snippets[index]?.[1] ?? "";
    const tempFile = path.join(tempRoot, `${path.basename(htmlPath)}.${index + 1}.inline.js`);
    await fs.writeFile(tempFile, snippet, "utf8");
    runCommand("node", ["--check", tempFile]);
    await fs.rm(tempFile, { force: true });
  }
}

const htmlFiles = /** @type {string[]} */ ([]);
await collectHtmlFiles(projectDir, htmlFiles);

if (htmlFiles.length === 0) {
  console.log("[check:web-syntax] No source HTML pages were found. Skipping web syntax validation.");
  process.exit(0);
}

for (const htmlPath of htmlFiles) {
  await checkInlineScripts(htmlPath);
}

console.log(`[check:web-syntax] Checked ${htmlFiles.length} source HTML page(s).`);
