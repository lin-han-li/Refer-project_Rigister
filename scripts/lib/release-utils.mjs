// @ts-check

import { spawnSync } from "node:child_process";
import fs from "node:fs";
import fsp from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const libDir = path.dirname(fileURLToPath(import.meta.url));

export const scriptsDir = path.resolve(libDir, "..");
export const projectDir = path.resolve(scriptsDir, "..");
export const repoRootDir = projectDir;
export const packageJsonPath = path.join(projectDir, "package.json");

/**
 * @typedef {{ name: string; email: string }} AuthorMetadata
 */

/**
 * @typedef {{ packageName: string; maintainer: string; section: string; priority: string }} LinuxReleaseMetadata
 */

/**
 * @typedef {{ dmgVolumeName: string }} MacReleaseMetadata
 */

/**
 * @typedef {{
 *   appId: string;
 *   publisher: string;
 *   executableName: string;
 *   installerBaseName: string;
 *   runtimeEnvVar: string;
 *   linux: LinuxReleaseMetadata;
 *   mac: MacReleaseMetadata;
 * }} DesktopReleaseMetadata
 */

/**
 * @typedef {{
 *   name: string;
 *   version: string;
 *   description: string;
 *   productName: string;
 *   homepage?: string;
  *   author: AuthorMetadata;
  *   desktopRelease: DesktopReleaseMetadata;
 * }} ReleaseManifest
 */

/**
 * @typedef {"win" | "linux" | "mac"} TargetPlatform
 */

/**
 * @typedef {{
 *   cwd?: string;
 *   env?: NodeJS.ProcessEnv;
 *   input?: string;
 *   stdio?: "inherit" | "pipe";
 * }} CommandOptions
 */

/**
 * @returns {ReleaseManifest}
 */
export function readReleaseManifest() {
  /** @type {ReleaseManifest} */
  const manifest = JSON.parse(fs.readFileSync(packageJsonPath, "utf8"));
  const missing = [];
  if (!manifest.version) missing.push("version");
  if (!manifest.productName) missing.push("productName");
  if (!manifest.author?.name) missing.push("author.name");
  if (!manifest.author?.email) missing.push("author.email");
  if (!manifest.desktopRelease?.appId) missing.push("desktopRelease.appId");
  if (!manifest.desktopRelease?.publisher) missing.push("desktopRelease.publisher");
  if (!manifest.desktopRelease?.executableName) missing.push("desktopRelease.executableName");
  if (!manifest.desktopRelease?.installerBaseName) missing.push("desktopRelease.installerBaseName");
  if (!manifest.desktopRelease?.runtimeEnvVar) missing.push("desktopRelease.runtimeEnvVar");
  if (!manifest.desktopRelease?.linux?.maintainer) missing.push("desktopRelease.linux.maintainer");
  if (missing.length > 0) {
    throw new Error(`package.json is missing required release metadata: ${missing.join(", ")}`);
  }
  return manifest;
}

/**
 * @param {string | undefined} value
 * @returns {TargetPlatform}
 */
export function normalizeTarget(value) {
  switch ((value ?? "").trim().toLowerCase()) {
    case "win":
    case "windows":
    case "win32":
      return "win";
    case "linux":
      return "linux";
    case "mac":
    case "macos":
    case "darwin":
      return "mac";
    default:
      throw new Error(`Unsupported target platform: ${value ?? "(missing)"}`);
  }
}

/**
 * @param {TargetPlatform} target
 * @returns {"win32" | "linux" | "darwin"}
 */
export function expectedHostPlatform(target) {
  switch (target) {
    case "win":
      return "win32";
    case "linux":
      return "linux";
    case "mac":
      return "darwin";
  }
}

/**
 * @param {TargetPlatform} target
 */
export function assertNativeBuildHost(target) {
  const expected = expectedHostPlatform(target);
  if (process.platform !== expected) {
    throw new Error(
      `Refusing to build ${target} artifacts on ${process.platform}. Use a native ${expected} host instead.`,
    );
  }
}

/**
 * @param {TargetPlatform} target
 * @returns {string}
 */
export function artifactDirForTarget(target) {
  const folder = target === "win" ? "windows" : target === "linux" ? "linux" : "macos";
  return path.join(projectDir, "artifacts", folder);
}

/**
 * @param {TargetPlatform} target
 * @returns {string}
 */
export function buildDirForTarget(target) {
  return path.join(projectDir, "build", "desktop-release", target);
}

/**
 * @param {TargetPlatform} target
 * @returns {string}
 */
export function pyInstallerWorkDirForTarget(target) {
  return path.join(projectDir, "build", "pyinstaller", target);
}

/**
 * @param {TargetPlatform} target
 * @returns {string}
 */
export function pyInstallerDistDirForTarget(target) {
  return path.join(projectDir, "build", "pyinstaller-dist", target);
}

/**
 * @param {TargetPlatform} target
 * @param {string} executableName
 * @returns {string}
 */
export function binaryNameForTarget(target, executableName) {
  return target === "win" ? `${executableName}.exe` : executableName;
}

/**
 * @returns {string}
 */
export function architectureLabel() {
  switch (os.arch()) {
    case "x64":
      return "x64";
    case "arm64":
      return "arm64";
    default:
      return os.arch();
  }
}

/**
 * @param {TargetPlatform} target
 * @param {ReleaseManifest} manifest
 * @returns {string}
 */
export function releaseAssetPrefix(target, manifest) {
  const arch = architectureLabel();
  const platformLabel = target === "win" ? "windows" : target === "linux" ? "linux" : "macos";
  return `${manifest.desktopRelease.executableName}-${manifest.version}-${platformLabel}-${arch}`;
}

/**
 * @param {TargetPlatform} target
 * @param {ReleaseManifest} manifest
 * @returns {string}
 */
export function portableFolderName(target, manifest) {
  if (target === "linux") {
    return `${manifest.desktopRelease.executableName}_linux`;
  }
  if (target === "mac") {
    return `${manifest.desktopRelease.executableName}_macOS`;
  }
  return `${manifest.desktopRelease.executableName}_windows`;
}

/**
 * @param {string} dirPath
 */
export async function ensureDir(dirPath) {
  await fsp.mkdir(dirPath, { recursive: true });
}

/**
 * @param {string} dirPath
 */
export async function ensureCleanDir(dirPath) {
  await fsp.rm(dirPath, { recursive: true, force: true });
  await ensureDir(dirPath);
}

/**
 * @param {string} source
 * @param {string} destination
 */
export async function copyFile(source, destination) {
  await ensureDir(path.dirname(destination));
  await fsp.copyFile(source, destination);
}

/**
 * @param {string} source
 * @param {string} destination
 */
export async function copyDirectory(source, destination) {
  await ensureDir(path.dirname(destination));
  await fsp.cp(source, destination, { recursive: true });
}

/**
 * @param {string} destination
 * @param {string} contents
 */
export async function writeTextFile(destination, contents) {
  await ensureDir(path.dirname(destination));
  await fsp.writeFile(destination, contents, "utf8");
}

/**
 * @param {string} destination
 * @param {unknown} value
 */
export async function writeJsonFile(destination, value) {
  await writeTextFile(destination, `${JSON.stringify(value, null, 2)}\n`);
}

/**
 * @param {TargetPlatform} target
 * @returns {string[]}
 */
export function requiredProjectFiles(target) {
  const base = [
    "ncs_register.py",
    "auto_scheduler.py",
    "ncs_register.spec",
    "requirements.txt",
    "config.json",
    "zhuce5_cfmail_accounts.json",
    "README.md",
    "CHANGELOG.md",
    ".env.example",
    "package.json",
    "scripts/build-desktop.mjs",
    "scripts/check-web-syntax.mjs",
  ];
  if (target === "win") {
    base.push("ncs_register_installer.iss");
  }
  return base;
}

/**
 * @param {ReleaseManifest} manifest
 * @returns {Promise<Record<string, unknown>>}
 */
export async function createSanitizedConfig(manifest) {
  const configPath = path.join(projectDir, "config.json");
  /** @type {Record<string, unknown>} */
  const raw = JSON.parse(await fsp.readFile(configPath, "utf8"));
  raw.duckmail_bearer = "";
  raw.upload_api_token = "";
  raw.upload_api_url = typeof raw.upload_api_url === "string" ? raw.upload_api_url : "";
  raw.token_json_dir = "codex_tokens";
  raw.ak_file = "ak.txt";
  raw.rk_file = "rk.txt";
  raw._comment = `${manifest.productName} release template. Fill in sensitive values locally before running.`;
  return raw;
}

/**
 * @returns {Promise<Record<string, unknown>>}
 */
export async function createSanitizedCfmailConfig() {
  /** @type {Record<string, unknown>} */
  const raw = JSON.parse(await fsp.readFile(path.join(projectDir, "zhuce5_cfmail_accounts.json"), "utf8"));
  raw.accounts = [];
  return raw;
}

/**
 * @param {string} directory
 * @param {ReleaseManifest} manifest
 */
export async function writeCommonDistributionFiles(directory, manifest) {
  await copyFile(path.join(projectDir, "README.md"), path.join(directory, "README.md"));
  await copyFile(path.join(projectDir, "CHANGELOG.md"), path.join(directory, "CHANGELOG.md"));
  await copyFile(path.join(projectDir, ".env.example"), path.join(directory, ".env.example"));
  await writeJsonFile(path.join(directory, "config.json"), await createSanitizedConfig(manifest));
  await writeJsonFile(path.join(directory, "zhuce5_cfmail_accounts.json"), await createSanitizedCfmailConfig());
  await ensureDir(path.join(directory, "codex_tokens"));
}

/**
 * @param {string} filePath
 * @returns {boolean}
 */
export function fileExists(filePath) {
  return fs.existsSync(filePath);
}

/**
 * @param {string} command
 * @param {string[]} args
 * @param {CommandOptions} [options]
 */
export function runCommand(command, args, options = {}) {
  const result = spawnSync(command, args, {
    cwd: options.cwd ?? projectDir,
    env: options.env ?? process.env,
    input: options.input,
    stdio: options.stdio ?? "inherit",
    shell: false,
    encoding: "utf8",
  });

  if (result.error) {
    throw result.error;
  }

  if (result.status !== 0) {
    throw new Error(`Command failed (${result.status}): ${command} ${args.join(" ")}`);
  }

  return result;
}

/**
 * @returns {string}
 */
export function pythonCommand() {
  return process.env.PYTHON ?? "python";
}

/**
 * @param {string} command
 * @returns {boolean}
 */
export function hasCommand(command) {
  const probe = process.platform === "win32" ? "where" : "which";
  const result = spawnSync(probe, [command], { stdio: "ignore", shell: false });
  return result.status === 0;
}

/**
 * @param {string[]} argv
 * @param {string} name
 * @returns {string | undefined}
 */
export function readFlag(argv, name) {
  const prefixed = `${name}=`;
  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === name) {
      return argv[index + 1];
    }
    if (current.startsWith(prefixed)) {
      return current.slice(prefixed.length);
    }
  }
  return undefined;
}

/**
 * @param {string} filePath
 * @returns {Promise<void>}
 */
export async function makeExecutable(filePath) {
  if (process.platform !== "win32") {
    await fsp.chmod(filePath, 0o755);
  }
}
