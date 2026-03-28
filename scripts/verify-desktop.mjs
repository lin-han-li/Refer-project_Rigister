// @ts-check

import path from "node:path";

import { projectDir, pythonCommand, runCommand } from "./lib/release-utils.mjs";

runCommand("node", [
  path.join(projectDir, "node_modules", "typescript", "bin", "tsc"),
  "-p",
  path.join(projectDir, "tsconfig.scripts.json"),
]);
runCommand("node", [path.join(projectDir, "scripts", "check-package-inputs.mjs")]);
runCommand("node", [path.join(projectDir, "scripts", "check-syntax.mjs")]);
runCommand("node", [path.join(projectDir, "scripts", "check-web-syntax.mjs")]);
runCommand(pythonCommand(), [path.join(projectDir, "scripts", "smoke_desktop.py")]);
runCommand("node", [path.join(projectDir, "scripts", "sync-handoff.mjs"), "--check"]);
runCommand("node", [path.join(projectDir, "scripts", "check-workflow.mjs")]);

console.log("[verify:desktop] Release checks completed successfully.");
