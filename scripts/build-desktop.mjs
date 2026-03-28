// @ts-check

import fs from "node:fs/promises";
import path from "node:path";

import {
  architectureLabel,
  artifactDirForTarget,
  assertNativeBuildHost,
  binaryNameForTarget,
  buildDirForTarget,
  copyDirectory,
  copyFile,
  ensureCleanDir,
  ensureDir,
  fileExists,
  hasCommand,
  makeExecutable,
  normalizeTarget,
  portableFolderName,
  projectDir,
  pyInstallerDistDirForTarget,
  pyInstallerWorkDirForTarget,
  pythonCommand,
  readFlag,
  readReleaseManifest,
  releaseAssetPrefix,
  runCommand,
  writeCommonDistributionFiles,
  writeJsonFile,
  writeTextFile,
} from "./lib/release-utils.mjs";

const argv = process.argv.slice(2);
const manifest = readReleaseManifest();
const target = normalizeTarget(readFlag(argv, "--target"));
const mode = readFlag(argv, "--mode") ?? "full";

assertNativeBuildHost(target);

runCommand("node", [path.join(projectDir, "scripts", "check-package-inputs.mjs"), "--target", target]);
runCommand("node", [path.join(projectDir, "scripts", "build-server-binary.mjs"), "--target", target]);

const artifactDir = artifactDirForTarget(target);
const buildDir = buildDirForTarget(target);
const pyInstallerWorkDir = pyInstallerWorkDirForTarget(target);
const pyInstallerDistDir = pyInstallerDistDirForTarget(target);
const binaryFileName = binaryNameForTarget(target, manifest.desktopRelease.executableName);
const binaryPath = path.join(pyInstallerDistDir, binaryFileName);
const assetPrefix = releaseAssetPrefix(target, manifest);
const arch = architectureLabel();

await ensureCleanDir(artifactDir);
await ensureCleanDir(buildDir);
await ensureCleanDir(pyInstallerWorkDir);
await ensureCleanDir(pyInstallerDistDir);

runCommand(pythonCommand(), [
  "-m",
  "PyInstaller",
  "--noconfirm",
  "--clean",
  "--distpath",
  pyInstallerDistDir,
  "--workpath",
  pyInstallerWorkDir,
  path.join(projectDir, "ncs_register.spec"),
]);

if (!fileExists(binaryPath)) {
  throw new Error(`Expected PyInstaller output not found: ${binaryPath}`);
}

/**
 * @param {string} destinationDir
 * @returns {Promise<void>}
 */
async function stagePortableBundle(destinationDir) {
  await ensureCleanDir(destinationDir);
  await copyFile(binaryPath, path.join(destinationDir, binaryFileName));
  await writeCommonDistributionFiles(destinationDir, manifest);
}

if (target === "win") {
  const portableDir = path.join(buildDir, portableFolderName(target, manifest));
  await stagePortableBundle(portableDir);
  const portableExePath = path.join(artifactDir, `${assetPrefix}.exe`);
  await copyFile(path.join(portableDir, binaryFileName), portableExePath);

  if (mode !== "portable-only") {
    const issPath = path.join(projectDir, "ncs_register_installer.iss");
    const bundledIsccPath = "D:\\Inno Setup 6\\ISCC.exe";
    const isccCommand = process.env.ISCC_PATH && process.env.ISCC_PATH.trim()
      ? process.env.ISCC_PATH
      : fileExists(bundledIsccPath)
        ? bundledIsccPath
        : "ISCC.exe";

    if (!fileExists(String(isccCommand)) && !hasCommand(String(isccCommand))) {
      throw new Error("ISCC.exe was not found. Install Inno Setup or set ISCC_PATH.");
    }

    const installerBaseName = `${manifest.desktopRelease.installerBaseName}-${manifest.version}-windows-${arch}`;
    runCommand(String(isccCommand), [
      `/DMyAppName=${manifest.productName}`,
      `/DMyAppVersion=${manifest.version}`,
      `/DMyAppPublisher=${manifest.desktopRelease.publisher}`,
      `/DMyAppExeName=${binaryFileName}`,
      `/DMyAppId=${manifest.desktopRelease.appId}`,
      `/DMySourceDir=${portableDir}`,
      `/DMyOutputDir=${artifactDir}`,
      `/DMyOutputBaseFilename=${installerBaseName}`,
      issPath,
    ]);
  }

  await writeJsonFile(path.join(artifactDir, "build-manifest.json"), {
    target,
    version: manifest.version,
    productName: manifest.productName,
    artifacts: await fs.readdir(artifactDir),
  });
} else if (target === "linux") {
  const portableDir = path.join(buildDir, portableFolderName(target, manifest));
  await stagePortableBundle(portableDir);
  const portableLauncher = path.join(portableDir, "Run_NCS_Register.sh");
  await writeTextFile(
    portableLauncher,
    `#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

export ${manifest.desktopRelease.runtimeEnvVar}="$SCRIPT_DIR"
chmod +x "$SCRIPT_DIR/${binaryFileName}"
exec "$SCRIPT_DIR/${binaryFileName}"
`,
  );
  await makeExecutable(portableLauncher);
  await makeExecutable(path.join(portableDir, binaryFileName));

  const tarballPath = path.join(artifactDir, `${assetPrefix}.tar.gz`);
  runCommand("tar", ["-czf", tarballPath, "-C", buildDir, path.basename(portableDir)]);

  const packageRoot = path.join(buildDir, "linux-package-root");
  const optRoot = path.join(packageRoot, "opt", manifest.desktopRelease.linux.packageName);
  const binRoot = path.join(packageRoot, "usr", "bin");
  await stagePortableBundle(optRoot);
  await ensureDir(binRoot);
  const launcherName = manifest.desktopRelease.linux.packageName;
  const launcherTarget = path.join(binRoot, launcherName);
  await writeTextFile(
    launcherTarget,
    `#!/usr/bin/env bash
set -euo pipefail

RUNTIME_DIR="\${XDG_DATA_HOME:-$HOME/.local/share}/ncs-register"
mkdir -p "$RUNTIME_DIR"
export ${manifest.desktopRelease.runtimeEnvVar}="$RUNTIME_DIR"
exec "/opt/${manifest.desktopRelease.linux.packageName}/${binaryFileName}" "$@"
`,
  );
  await makeExecutable(launcherTarget);
  await makeExecutable(path.join(optRoot, binaryFileName));

  if (!hasCommand("nfpm")) {
    throw new Error("nfpm was not found on this Linux host. Install nfpm before building .deb/.rpm packages.");
  }

  const nfpmConfigPath = path.join(buildDir, "nfpm.yaml");
  const nfpmOutputDir = path.join(buildDir, "nfpm-output");
  await ensureCleanDir(nfpmOutputDir);
  const linuxSummary = manifest.description.replace(/"/g, "'");
  await writeTextFile(
    nfpmConfigPath,
    `name: ${manifest.desktopRelease.linux.packageName}
arch: ${arch === "x64" ? "amd64" : arch}
platform: linux
version: ${manifest.version}
section: ${manifest.desktopRelease.linux.section}
priority: ${manifest.desktopRelease.linux.priority}
maintainer: ${manifest.desktopRelease.linux.maintainer}
description: "${linuxSummary}"
homepage: ${String(manifest.homepage ?? "https://github.com/lin-han-li/Refer-project_Rigister").replace(/\\/g, "/")}
contents:
  - src: ${optRoot.replace(/\\/g, "/")}/
    dst: /opt/${manifest.desktopRelease.linux.packageName}
    type: tree
  - src: ${launcherTarget.replace(/\\/g, "/")}
    dst: /usr/bin/${launcherName}
    type: file
`,
  );

  runCommand("nfpm", [
    "package",
    "--packager",
    "deb",
    "--config",
    nfpmConfigPath,
    "--target",
    nfpmOutputDir,
  ]);
  runCommand("nfpm", [
    "package",
    "--packager",
    "rpm",
    "--config",
    nfpmConfigPath,
    "--target",
    nfpmOutputDir,
  ]);

  for (const artifactName of await fs.readdir(nfpmOutputDir)) {
    await copyFile(path.join(nfpmOutputDir, artifactName), path.join(artifactDir, artifactName));
  }

  await writeJsonFile(path.join(artifactDir, "build-manifest.json"), {
    target,
    version: manifest.version,
    productName: manifest.productName,
    artifacts: await fs.readdir(artifactDir),
  });
} else {
  const portableDir = path.join(buildDir, portableFolderName(target, manifest));
  await stagePortableBundle(portableDir);
  const launcherPath = path.join(portableDir, "Run_NCS_Register.command");
  await writeTextFile(
    launcherPath,
    `#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

export ${manifest.desktopRelease.runtimeEnvVar}="$SCRIPT_DIR"
chmod +x "$SCRIPT_DIR/${binaryFileName}"
exec "$SCRIPT_DIR/${binaryFileName}" "$@"
`,
  );
  await makeExecutable(launcherPath);
  await makeExecutable(path.join(portableDir, binaryFileName));

  const bundleCopy = path.join(artifactDir, path.basename(portableDir));
  await copyDirectory(portableDir, bundleCopy);
  const tarballPath = path.join(artifactDir, `${assetPrefix}.tar.gz`);
  runCommand("tar", ["-czf", tarballPath, "-C", buildDir, path.basename(portableDir)]);

  const dmgPath = path.join(artifactDir, `${assetPrefix}.dmg`);
  if (!hasCommand("hdiutil")) {
    throw new Error("hdiutil is required to build the macOS DMG.");
  }
  runCommand("hdiutil", [
    "create",
    "-volname",
    manifest.desktopRelease.mac.dmgVolumeName,
    "-srcfolder",
    portableDir,
    "-ov",
    "-format",
    "UDZO",
    dmgPath,
  ]);

  await writeJsonFile(path.join(artifactDir, "build-manifest.json"), {
    target,
    version: manifest.version,
    productName: manifest.productName,
    signed: false,
    notarized: false,
    artifacts: await fs.readdir(artifactDir),
  });
}

runCommand("node", [path.join(projectDir, "scripts", "sync-handoff.mjs")]);
console.log(`[build-desktop] Built ${target} artifacts in ${artifactDir}.`);
