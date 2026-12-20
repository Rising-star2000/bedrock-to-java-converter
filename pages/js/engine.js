/**
 * Public browser & Node.js conversion engine entry point.
 */

import { loadBedrockAddon, toPascalCase } from "./parser.js";
import { detectFeatures } from "./detector.js";
import {
  convertAnimations,
  convertAssets,
  convertBlocks,
  convertEntities,
  convertItems,
  convertLootTables,
  convertRecipes,
  convertScripts,
  enrichWithOfflineAI,
  getVersionAdapter,
} from "./converters.js";
import { generateProjectFiles } from "./generators.js";
import { computeSummary, validateProject } from "./validator.js";

export async function analyzeAddon(buffer, fileName, JSZipLib = globalThis.JSZip) {
  const addon = await loadBedrockAddon(buffer, fileName, JSZipLib);
  const report = detectFeatures(addon);
  return { addon, report };
}

export async function convertAddon(buffer, fileName, options = {}, JSZipLib = globalThis.JSZip) {
  const loader = (options.loader || "fabric").toLowerCase();
  const mcVersion = options.mcVersion || "1.21.1";
  const aiAssist = options.aiAssist !== false;
  const adapter = getVersionAdapter(mcVersion);
  const logs = [];

  logs.push(`Extracting and parsing '${fileName}' locally in browser...`);
  const addon = await loadBedrockAddon(buffer, fileName, JSZipLib);
  logs.push(`Detected mod '${addon.displayName}' (id=${addon.modId}, version=${addon.version}).`);

  const modIr = {
    modId: addon.modId,
    displayName: addon.displayName,
    version: addon.version,
    description: addon.description,
    authors: addon.authors,
    packageName: `com.bedrock2java.${addon.modId}`,
    mainClassName: `${toPascalCase(addon.modId)}Mod`,
    mcVersion,
    loader,
    blocks: [], items: [], entities: [], recipes: [], brewingRecipes: [],
    lootTables: [], animations: [], animationControllers: [], geometries: {},
    sounds: [], scriptHandlers: [], langEntries: {},
    binaryAssets: [], textAssets: [], particleJsons: {}, geckolibFiles: {},
    packIconBytes: null,
    texturesTotal: 0, texturesConverted: 0, texturesFailed: 0,
    soundFilesTotal: 0, soundFilesConverted: 0, soundFilesUnsupported: 0,
    particlesTotal: 0, uiDefinitionsTotal: 0, functionsTotal: 0,
    issues: [],
  };

  logs.push("Converting assets, textures, geometries, sounds, and translations...");
  convertAssets(addon, modIr);
  logs.push(`Converting ${addon.bpItems.length} item(s), ${addon.bpBlocks.length} block(s)...`);
  convertItems(addon, modIr);
  convertBlocks(addon, modIr);
  logs.push(`Converting ${addon.recipes.length} recipe(s) and ${addon.lootTables.length} loot table(s)...`);
  convertRecipes(addon, modIr, adapter);
  convertLootTables(addon, modIr);
  logs.push(`Converting ${addon.animations.length} animation file(s) and ${addon.bpEntities.length} entity(s)...`);
  convertAnimations(addon, modIr);
  convertEntities(addon, modIr);
  logs.push(`Analyzing ${addon.scripts.length} script file(s)...`);
  convertScripts(addon, modIr);

  if (aiAssist) {
    const n = enrichWithOfflineAI(modIr);
    logs.push(`Offline assistant enriched ${n} unsupported/partial issue(s) with Java templates.`);
  }

  logs.push(`Generating ${loader.toUpperCase()} Gradle project for Minecraft ${mcVersion}...`);
  const files = generateProjectFiles(modIr, adapter);

  const validation = validateProject(files, modIr.modId, loader, mcVersion);
  logs.push(`Validation: ${validation.passed ? "PASSED" : "FAILED"} (${validation.errorCount} error(s), ${validation.warningCount} warning(s)).`);

  const summary = computeSummary(modIr, validation);

  return {
    modId: modIr.modId,
    displayName: modIr.displayName,
    loader,
    mcVersion,
    files,
    summary,
    issues: modIr.issues,
    validation,
    logs,
  };
}

export async function buildProjectZip(files, modId, JSZipLib = globalThis.JSZip, outputType = "blob") {
  const zip = new JSZipLib();
  const root = zip.folder(modId);
  for (const [path, content] of files.entries()) {
    root.file(path, content);
  }
  return await zip.generateAsync({ type: outputType, compression: "DEFLATE" });
}
