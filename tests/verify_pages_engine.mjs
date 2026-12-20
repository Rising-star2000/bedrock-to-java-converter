import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { convertAddon } from "../pages/js/engine.js";

const require = createRequire(import.meta.url);
const JSZip = require("../pages/vendor/jszip.min.js");

const [inputPath, outRoot, loader = "fabric", mcVersion = "1.21.1"] = process.argv.slice(2);
if (!inputPath || !outRoot) {
  console.error("Usage: node verify_pages_engine.mjs <input.mcaddon> <outRoot> [loader] [mcVersion]");
  process.exit(1);
}

const buf = fs.readFileSync(inputPath);
const res = await convertAddon(buf, path.basename(inputPath), { loader, mcVersion, aiAssist: true }, JSZip);

const projectDir = path.join(outRoot, res.modId);
fs.rmSync(projectDir, { recursive: true, force: true });
for (const [relPath, content] of res.files.entries()) {
  const full = path.join(projectDir, relPath);
  fs.mkdirSync(path.dirname(full), { recursive: true });
  if (content instanceof Uint8Array) {
    fs.writeFileSync(full, content);
  } else {
    fs.writeFileSync(full, content, "utf-8");
  }
}

console.log(JSON.stringify({
  modId: res.modId,
  loader: res.loader,
  mcVersion: res.mcVersion,
  fileCount: res.files.size,
  projectDir,
  validation: res.validation,
  summary: res.summary,
}));

if (!res.validation.passed) {
  process.exit(2);
}
