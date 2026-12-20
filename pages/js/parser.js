/**
 * Browser & Node.js Bedrock addon archive extractor and pack loader.
 * Supports .mcaddon (recursive nested .mcpack/.zip), .mcpack, and .zip.
 */

import { parseJsonc } from "./jsonc.js";

const ARCHIVE_EXTS = [".mcaddon", ".mcpack", ".zip"];
const NESTED_EXTS = [".mcpack", ".zip"];
const TEXTURE_EXTS = [".png", ".tga", ".jpg", ".jpeg"];
const SOUND_EXTS = [".ogg", ".wav", ".fsb"];
const SCRIPT_EXTS = [".js", ".mjs", ".ts"];

function hasExt(name, exts) {
  const low = name.toLowerCase();
  return exts.some((e) => low.endsWith(e));
}

function normalizePath(p) {
  return String(p || "").replace(/\\/g, "/").replace(/^\.\//, "").replace(/^\/+/, "");
}

function isUnsafePath(p) {
  const norm = String(p || "").replace(/\\/g, "/");
  if (norm.startsWith("/")) return true;
  return norm.split("/").some((seg) => seg === "..");
}

function stemOf(path) {
  const base = path.split("/").pop() || path;
  const idx = base.lastIndexOf(".");
  return idx > 0 ? base.slice(0, idx) : base;
}

function extOf(path) {
  const base = path.split("/").pop() || path;
  const idx = base.lastIndexOf(".");
  return idx > 0 ? base.slice(idx).toLowerCase() : "";
}

export function sanitizeModId(name, fallback = "converted_addon") {
  let cleaned = (name || "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  cleaned = cleaned.replace(/_+/g, "_");
  if (!cleaned) cleaned = fallback;
  if (!/^[a-z]/.test(cleaned)) cleaned = `mod_${cleaned}`;
  cleaned = cleaned.slice(0, 63).replace(/_+$/g, "");
  if (cleaned.length < 2) cleaned = `${cleaned}_mod`;
  return cleaned;
}

export function sanitizeIdentifier(rawId, modId) {
  const s = String(rawId || "");
  let ns = modId;
  let path = s;
  const colon = s.indexOf(":");
  if (colon !== -1) {
    ns = s.slice(0, colon).trim().toLowerCase();
    path = s.slice(colon + 1);
  }
  if (ns !== "minecraft") ns = modId;
  const pathClean = path.trim().toLowerCase().replace(/[^a-z0-9_./-]+/g, "_").replace(/^_+|_+$/g, "") || "unnamed";
  return [ns, pathClean];
}

export function toPascalCase(value) {
  const tokens = String(value || "").split(/[^a-zA-Z0-9]+/).filter(Boolean);
  let res = tokens.map((t) => t[0].toUpperCase() + t.slice(1)).join("");
  if (!res) return "Converted";
  if (/^\d/.test(res)) res = `Mod${res}`;
  return res;
}

function parseVersionTuple(raw) {
  if (Array.isArray(raw) && raw.length > 0) {
    const nums = raw.slice(0, 3).map((v) => parseInt(v, 10) || 0);
    while (nums.length < 3) nums.push(0);
    return nums;
  }
  if (typeof raw === "string") {
    const nums = (raw.match(/\d+/g) || []).slice(0, 3).map((v) => parseInt(v, 10) || 0);
    while (nums.length < 3) nums.push(0);
    return nums;
  }
  return [1, 0, 0];
}

async function unpackRecursive(buffer, prefix, outFiles, JSZipLib, depth) {
  if (depth > 3) return;
  const zip = await JSZipLib.loadAsync(buffer);
  const entries = Object.values(zip.files);

  for (const entry of entries) {
    if (entry.dir) continue;
    const rawName = entry.name;
    if (isUnsafePath(rawName)) {
      throw new Error(`Unsafe archive entry rejected (path traversal): ${rawName}`);
    }
    const norm = normalizePath(rawName);
    if (!norm || norm.includes("__MACOSX/") || norm.endsWith(".DS_Store")) continue;

    const fullPath = prefix ? `${prefix}/${norm}` : norm;
    if (hasExt(norm, NESTED_EXTS)) {
      const nestedBuf = await entry.async("uint8array");
      const subPrefix = `${fullPath}_unpacked`;
      await unpackRecursive(nestedBuf, subPrefix, outFiles, JSZipLib, depth + 1);
    } else {
      outFiles.set(fullPath, entry);
    }
  }
}

async function readText(entry) {
  return await entry.async("string");
}

async function readBytes(entry) {
  return await entry.async("uint8array");
}

function classifyPack(manifestData, packFiles) {
  const modules = Array.isArray(manifestData?.modules) ? manifestData.modules : [];
  const moduleTypes = modules
    .map((m) => String(m?.type || "").toLowerCase())
    .filter(Boolean);

  if (moduleTypes.includes("resources")) return { packType: "resource", moduleTypes };
  if (moduleTypes.includes("data") || moduleTypes.includes("client_data")) return { packType: "behavior", moduleTypes };
  if (moduleTypes.includes("script")) return { packType: "script", moduleTypes };

  if (packFiles.some((f) => f.rel.startsWith("textures/") || f.rel.startsWith("models/"))) {
    return { packType: "resource", moduleTypes };
  }
  if (packFiles.some((f) => f.rel.startsWith("entities/") || f.rel.startsWith("blocks/") || f.rel.startsWith("items/"))) {
    return { packType: "behavior", moduleTypes };
  }
  return { packType: "unknown", moduleTypes };
}

export async function loadBedrockAddon(arrayBuffer, fileName = "addon.mcaddon", JSZipLib = globalThis.JSZip) {
  if (!JSZipLib) {
    throw new Error("JSZip library is not loaded.");
  }
  if (!hasExt(fileName, ARCHIVE_EXTS)) {
    throw new Error(`Unsupported file format '${extOf(fileName) || fileName}'. Expected .mcaddon, .mcpack, or .zip.`);
  }

  const allEntries = new Map();
  await unpackRecursive(arrayBuffer, "", allEntries, JSZipLib, 0);

  // Discover all manifest.json roots
  const manifestPaths = [];
  for (const path of allEntries.keys()) {
    if (path === "manifest.json" || path.endsWith("/manifest.json")) {
      manifestPaths.push(path);
    }
  }
  manifestPaths.sort();

  if (manifestPaths.length === 0) {
    throw new Error(`No Bedrock manifest.json found inside '${fileName}'. Ensure it is a valid .mcaddon or .mcpack.`);
  }

  const parseErrors = [];
  const manifests = [];

  for (const mPath of manifestPaths) {
    const rootPrefix = mPath === "manifest.json" ? "" : mPath.slice(0, -"/manifest.json".length);
    try {
      const rawText = await readText(allEntries.get(mPath));
      const data = parseJsonc(rawText, mPath);
      if (!data || typeof data !== "object") {
        throw new Error("Expected JSON object");
      }
      const packFiles = [];
      for (const [fp, entry] of allEntries.entries()) {
        if (rootPrefix === "") {
          // Ensure we don't scoop nested sub-packs into the root
          const inChildPack = manifestPaths.some((other) => {
            if (other === mPath) return false;
            const otherPrefix = other.slice(0, -"/manifest.json".length);
            return fp.startsWith(`${otherPrefix}/`);
          });
          if (!inChildPack) packFiles.push({ rel: fp, entry });
        } else if (fp.startsWith(`${rootPrefix}/`)) {
          packFiles.push({ rel: fp.slice(rootPrefix.length + 1), entry });
        }
      }
      const { packType, moduleTypes } = classifyPack(data, packFiles);
      const header = data.header || {};
      const authors = Array.isArray(data.metadata?.authors)
        ? data.metadata.authors.map(String).filter((s) => s.trim())
        : [];
      manifests.push({
        rootPrefix,
        manifestPath: mPath,
        name: String(header.name || rootPrefix || stemOf(fileName)).trim(),
        description: String(header.description || "Converted from Minecraft Bedrock Addon").trim(),
        uuid: String(header.uuid || ""),
        version: parseVersionTuple(header.version),
        packType,
        moduleTypes,
        authors,
        files: packFiles,
      });
    } catch (err) {
      parseErrors.push(`Failed to parse ${mPath}: ${err.message}`);
    }
  }

  if (manifests.length === 0) {
    throw new Error(`Found manifest.json files, but none could be parsed: ${parseErrors.join("; ")}`);
  }

  const primary = manifests.find((m) => m.packType === "behavior") || manifests[0];
  let cleanName = primary.name;
  for (const sfx of [" BP", " RP", " Behavior Pack", " Resource Pack", "_BP", "_RP"]) {
    if (cleanName.endsWith(sfx)) {
      cleanName = cleanName.slice(0, -sfx.length).trim();
    }
  }

  const allAuthors = [];
  for (const m of manifests) {
    for (const a of m.authors) {
      if (!allAuthors.includes(a)) allAuthors.push(a);
    }
  }

  const addon = {
    sourceName: fileName,
    modId: sanitizeModId(cleanName || stemOf(fileName)),
    displayName: cleanName || stemOf(fileName),
    description: primary.description,
    version: primary.version.join("."),
    authors: allAuthors.length ? allAuthors : ["Bedrock2Java Converter"],
    behaviorPacks: [],
    resourcePacks: [],
    scriptPacks: [],
    unknownPacks: [],
    bpEntities: [],
    bpBlocks: [],
    bpItems: [],
    recipes: [],
    lootTables: [],
    spawnRules: [],
    functions: [],
    scripts: [],
    rpEntities: [],
    rpBlocksJson: [],
    rpItems: [],
    animations: [],
    animationControllers: [],
    models: [],
    textures: [],
    terrainTextureMap: {},
    itemTextureMap: {},
    soundDefinitions: {},
    soundFiles: [],
    particles: [],
    uiDefinitions: [],
    langFiles: [],
    packIcon: null,
    parseErrors,
  };

  for (const m of manifests) {
    if (m.packType === "behavior") addon.behaviorPacks.push(m);
    else if (m.packType === "resource") addon.resourcePacks.push(m);
    else if (m.packType === "script") addon.scriptPacks.push(m);
    else addon.unknownPacks.push(m);

    for (const { rel, entry } of m.files) {
      const low = rel.toLowerCase();
      try {
        if (low.startsWith("entities/") && low.endsWith(".json")) {
          addon.bpEntities.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("blocks/") && low.endsWith(".json")) {
          addon.bpBlocks.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("items/") && low.endsWith(".json")) {
          const parsed = parseJsonc(await readText(entry), rel);
          if (m.packType === "resource") addon.rpItems.push({ relPath: rel, packType: m.packType, data: parsed });
          addon.bpItems.push({ relPath: rel, packType: m.packType, data: parsed });
        } else if (low.startsWith("recipes/") && low.endsWith(".json")) {
          addon.recipes.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("loot_tables/") && low.endsWith(".json")) {
          addon.lootTables.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("spawn_rules/") && low.endsWith(".json")) {
          addon.spawnRules.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("functions/") && low.endsWith(".mcfunction")) {
          addon.functions.push({ relPath: rel, packType: m.packType, text: await readText(entry) });
        } else if (low.startsWith("scripts/") && hasExt(low, SCRIPT_EXTS)) {
          addon.scripts.push({ relPath: rel, packType: m.packType, text: await readText(entry) });
        } else if (low.startsWith("entity/") && low.endsWith(".json")) {
          addon.rpEntities.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low === "blocks.json") {
          addon.rpBlocksJson.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("animations/") && low.endsWith(".json")) {
          addon.animations.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("animation_controllers/") && low.endsWith(".json")) {
          addon.animationControllers.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("models/") && low.endsWith(".json")) {
          addon.models.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low === "textures/terrain_texture.json") {
          const data = parseJsonc(await readText(entry), rel);
          if (data?.texture_data && typeof data.texture_data === "object") {
            Object.assign(addon.terrainTextureMap, data.texture_data);
          }
        } else if (low === "textures/item_texture.json") {
          const data = parseJsonc(await readText(entry), rel);
          if (data?.texture_data && typeof data.texture_data === "object") {
            Object.assign(addon.itemTextureMap, data.texture_data);
          }
        } else if (low.startsWith("textures/") && hasExt(low, TEXTURE_EXTS)) {
          addon.textures.push({ relPath: rel, packType: m.packType, bytes: await readBytes(entry) });
        } else if (low === "sounds/sound_definitions.json") {
          const data = parseJsonc(await readText(entry), rel);
          if (data?.sound_definitions && typeof data.sound_definitions === "object") {
            Object.assign(addon.soundDefinitions, data.sound_definitions);
          }
        } else if (low.startsWith("sounds/") && hasExt(low, SOUND_EXTS)) {
          addon.soundFiles.push({ relPath: rel, packType: m.packType, bytes: await readBytes(entry) });
        } else if (low.startsWith("particles/") && low.endsWith(".json")) {
          addon.particles.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("ui/") && low.endsWith(".json")) {
          addon.uiDefinitions.push({ relPath: rel, packType: m.packType, data: parseJsonc(await readText(entry), rel) });
        } else if (low.startsWith("texts/") && low.endsWith(".lang")) {
          addon.langFiles.push({ relPath: rel, packType: m.packType, text: await readText(entry) });
        } else if (low === "pack_icon.png" && (!addon.packIcon || m.packType === "resource")) {
          addon.packIcon = await readBytes(entry);
        }
      } catch (err) {
        addon.parseErrors.push(`Failed to parse ${rel}: ${err.message}`);
      }
    }
  }

  return addon;
}
