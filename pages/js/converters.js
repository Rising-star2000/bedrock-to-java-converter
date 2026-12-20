/**
 * Client-side Bedrock-to-Java feature converters & VersionAdapters.
 * Full parity with Python converter/ modules for offline browser execution.
 */

import { sanitizeIdentifier, toPascalCase } from "./parser.js";
import {
  PARTIAL_BLOCK_COMPONENTS,
  PARTIAL_ENTITY_COMPONENTS,
  PARTIAL_ITEM_COMPONENTS,
  SUPPORTED_BLOCK_COMPONENTS,
  SUPPORTED_ENTITY_COMPONENTS,
  SUPPORTED_ITEM_COMPONENTS,
} from "./detector.js";

export const VERSION_ADAPTERS = {
  "1.21.1": {
    mcVersion: "1.21.1",
    javaVersion: 21,
    recipeDir: "recipe",
    lootTableDir: "loot_table",
    recipeResultKey: "id",
    foodSaturationMethod: "saturationModifier",
    rl: (ns, path) => `ResourceLocation.fromNamespaceAndPath("${ns}", "${path}")`,
    rlExpr: (nsExpr, pathExpr) => `ResourceLocation.fromNamespaceAndPath(${nsExpr}, ${pathExpr})`,
    mcRangeFabric: "~1.21.1",
    mcRangeNeoforge: "[1.21.1,1.22)",
    mcRangeForge: "[1.21.1,1.22)",
    fabricLoomVersion: "1.7.4",
    fabricLoaderVersion: "0.16.10",
    fabricApiVersion: "0.116.19+1.21.1",
    neoforgePluginVersion: "2.0.91",
    neoforgeVersion: "21.1.176",
    neoforgeVersionRange: "[21.1.0,)",
    neoforgeLoaderRange: "[4,)",
    forgeGradleRange: "[6.0.24,6.2)",
    forgeVersion: "52.1.22",
    forgeLoaderRange: "[52,)",
  },
  "1.21.4": {
    mcVersion: "1.21.4",
    javaVersion: 21,
    recipeDir: "recipe",
    lootTableDir: "loot_table",
    recipeResultKey: "id",
    foodSaturationMethod: "saturationModifier",
    rl: (ns, path) => `ResourceLocation.fromNamespaceAndPath("${ns}", "${path}")`,
    rlExpr: (nsExpr, pathExpr) => `ResourceLocation.fromNamespaceAndPath(${nsExpr}, ${pathExpr})`,
    mcRangeFabric: "~1.21.4",
    mcRangeNeoforge: "[1.21.4,1.22)",
    mcRangeForge: "[1.21.4,1.22)",
    fabricLoomVersion: "1.9.2",
    fabricLoaderVersion: "0.16.10",
    fabricApiVersion: "0.119.4+1.21.4",
    neoforgePluginVersion: "2.0.91",
    neoforgeVersion: "21.4.124",
    neoforgeVersionRange: "[21.4.0,)",
    neoforgeLoaderRange: "[4,)",
    forgeGradleRange: "[6.0.24,6.2)",
    forgeVersion: "54.1.0",
    forgeLoaderRange: "[54,)",
  },
  "1.20.1": {
    mcVersion: "1.20.1",
    javaVersion: 17,
    recipeDir: "recipes",
    lootTableDir: "loot_tables",
    recipeResultKey: "item",
    foodSaturationMethod: "saturationMod",
    rl: (ns, path) => `new ResourceLocation("${ns}", "${path}")`,
    rlExpr: (nsExpr, pathExpr) => `new ResourceLocation(${nsExpr}, ${pathExpr})`,
    mcRangeFabric: "~1.20.1",
    mcRangeNeoforge: "[1.20.1,1.21)",
    mcRangeForge: "[1.20.1,1.21)",
    fabricLoomVersion: "1.7.4",
    fabricLoaderVersion: "0.16.10",
    fabricApiVersion: "0.92.13+1.20.1",
    neoforgePluginVersion: "2.0.91",
    neoforgeVersion: "47.1.106",
    neoforgeVersionRange: "[47.1,)",
    neoforgeLoaderRange: "[47,)",
    forgeGradleRange: "[6.0,6.2)",
    forgeVersion: "47.4.32",
    forgeLoaderRange: "[47,)",
  },
};

export function getVersionAdapter(mcVersion) {
  const a = VERSION_ADAPTERS[mcVersion];
  if (!a) throw new Error(`Unsupported Minecraft version: ${mcVersion}`);
  return a;
}

function stem(rel) {
  const b = rel.split("/").pop() || rel;
  const i = b.lastIndexOf(".");
  return i > 0 ? b.slice(0, i) : b;
}

function humanize(id) {
  return id.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function sanitizeAssetPath(relPath) {
  return relPath
    .replace(/\\/g, "/")
    .split("/")
    .map((part) => {
      if (part.includes(".")) {
        const idx = part.lastIndexOf(".");
        const s = part.slice(0, idx).toLowerCase().replace(/[^a-z0-9_.-]+/g, "_").replace(/^_+|_+$/g, "") || "asset";
        const e = part.slice(idx + 1).toLowerCase();
        return `${s}.${e}`;
      }
      return part.toLowerCase().replace(/[^a-z0-9_-]+/g, "_").replace(/^_+|_+$/g, "") || "dir";
    })
    .join("/");
}

function parseVec3(raw, fallback = [0, 0, 0]) {
  if (Array.isArray(raw) && raw.length >= 3) {
    return [Number(raw[0]) || 0, Number(raw[1]) || 0, Number(raw[2]) || 0];
  }
  return fallback;
}

export function resolveTextureKey(key, textureMap, fallbackSubdir) {
  if (!key) return null;
  const entry = textureMap[key];
  let texVal = null;
  if (entry && typeof entry === "object") {
    const raw = entry.textures;
    if (typeof raw === "string") texVal = raw;
    else if (Array.isArray(raw) && raw.length) {
      texVal = typeof raw[0] === "object" ? raw[0].path : String(raw[0]);
    }
  } else if (typeof entry === "string") {
    texVal = entry;
  }
  if (texVal) {
    let norm = texVal.replace(/\\/g, "/");
    if (norm.startsWith("textures/")) norm = norm.slice("textures/".length);
    if (norm.startsWith("blocks/")) norm = "block/" + norm.slice("blocks/".length);
    else if (norm.startsWith("items/")) norm = "item/" + norm.slice("items/".length);
    if (norm.endsWith(".png")) norm = norm.slice(0, -4);
    return sanitizeAssetPath(norm);
  }
  return sanitizeAssetPath(`${fallbackSubdir}/${key}`);
}

function parseGeometryJson(data) {
  const result = {};
  if (!data || typeof data !== "object") return result;

  if (Array.isArray(data["minecraft:geometry"])) {
    for (const g of data["minecraft:geometry"]) {
      if (!g || typeof g !== "object") continue;
      const desc = g.description || {};
      const id = String(desc.identifier || "geometry.unknown");
      const bones = (g.bones || []).map((b) => ({
        name: String(b.name || "bone"),
        parent: b.parent ? String(b.parent) : null,
        pivot: parseVec3(b.pivot),
        rotation: parseVec3(b.rotation),
        cubes: (b.cubes || []).map((c) => ({
          origin: parseVec3(c.origin),
          size: parseVec3(c.size, [1, 1, 1]),
          uv: Array.isArray(c.uv) && c.uv.length >= 2 ? [Number(c.uv[0]) || 0, Number(c.uv[1]) || 0] : [0, 0],
          inflate: Number(c.inflate) || 0,
          rotation: parseVec3(c.rotation),
          pivot: c.pivot ? parseVec3(c.pivot) : null,
          mirror: Boolean(c.mirror),
        })),
      }));
      result[id] = {
        identifier: id,
        textureWidth: Number(desc.texture_width) || 64,
        textureHeight: Number(desc.texture_height) || 64,
        bones,
        raw: g,
      };
    }
    return result;
  }

  for (const [key, val] of Object.entries(data)) {
    if (key.startsWith("geometry.") && val && typeof val === "object") {
      const texW = Number(val.texturewidth || val.texture_width) || 64;
      const texH = Number(val.textureheight || val.texture_height) || 64;
      const bones = (val.bones || []).map((b) => ({
        name: String(b.name || "bone"),
        parent: b.parent ? String(b.parent) : null,
        pivot: parseVec3(b.pivot),
        rotation: parseVec3(b.rotation),
        cubes: (b.cubes || []).map((c) => ({
          origin: parseVec3(c.origin),
          size: parseVec3(c.size, [1, 1, 1]),
          uv: Array.isArray(c.uv) && c.uv.length >= 2 ? [Number(c.uv[0]) || 0, Number(c.uv[1]) || 0] : [0, 0],
          inflate: Number(c.inflate) || 0,
          rotation: parseVec3(c.rotation),
          pivot: null,
          mirror: Boolean(c.mirror),
        })),
      }));
      result[key] = {
        identifier: key,
        textureWidth: texW,
        textureHeight: texH,
        bones,
        raw: { description: { identifier: key, texture_width: texW, texture_height: texH }, bones: val.bones || [] },
      };
    }
  }
  return result;
}

function geometryToJavaBlockModel(geom, textureRef, issues, blockId) {
  const elements = [];
  let clampedWarned = false;
  const clamp = (v) => {
    if (v < -16 || v > 32) {
      clampedWarned = true;
      return Math.max(-16, Math.min(32, v));
    }
    return Math.round(v * 10000) / 10000;
  };
  for (const bone of geom.bones) {
    for (const c of bone.cubes) {
      const [ox, oy, oz] = c.origin;
      const [sx, sy, sz] = c.size;
      const fx = clamp(ox + 8);
      const fy = clamp(oy);
      const fz = clamp(oz + 8);
      const tx = clamp(ox + sx + 8);
      const ty = clamp(oy + sy);
      const tz = clamp(oz + sz + 8);
      const elem = {
        from: [Math.min(fx, tx), Math.min(fy, ty), Math.min(fz, tz)],
        to: [Math.max(fx, tx), Math.max(fy, ty), Math.max(fz, tz)],
        faces: {
          north: { texture: "#all" }, east: { texture: "#all" },
          south: { texture: "#all" }, west: { texture: "#all" },
          up: { texture: "#all" }, down: { texture: "#all" },
        },
      };
      const [rx, ry, rz] = c.rotation;
      const nonzero = [["x", rx], ["y", ry], ["z", rz]].filter(([, a]) => Math.abs(a) > 0.01);
      if (nonzero.length === 1) {
        const [axis, angle] = nonzero[0];
        const snapped = Math.max(-45, Math.min(45, Math.round(angle / 22.5) * 22.5));
        const piv = c.pivot || bone.pivot;
        elem.rotation = {
          origin: [Math.round((piv[0] + 8) * 10000) / 10000, Math.round(piv[1] * 10000) / 10000, Math.round((piv[2] + 8) * 10000) / 10000],
          axis,
          angle: snapped,
        };
      } else if (nonzero.length > 1) {
        issues.push({
          category: "Models", featureId: blockId, severity: "warning", bedrockComponent: "minecraft:geometry",
          message: `Multi-axis rotation in bone '${bone.name}' cannot be represented in vanilla Java block JSON.`,
          suggestion: "Use a BlockEntityRenderer or bake rotation into vertices.", aiSnippet: "",
        });
      }
      elements.push(elem);
    }
  }
  if (clampedWarned) {
    issues.push({
      category: "Models", featureId: blockId, severity: "warning", bedrockComponent: "minecraft:geometry",
      message: `Geometry '${geom.identifier}' exceeded Java [-16, 32] block bounds and was clamped.`,
      suggestion: "Split oversized blocks or use a BlockEntityRenderer.", aiSnippet: "",
    });
  }
  if (!elements.length) {
    return { parent: "minecraft:block/cube_all", textures: { all: textureRef } };
  }
  return { parent: "minecraft:block/block", textures: { all: textureRef, particle: textureRef }, elements };
}

function mapLangKey(rawKey, modId) {
  const k = rawKey.trim();
  if (k.startsWith("tile.") && k.endsWith(".name")) {
    const inner = k.slice("tile.".length, -".name".length);
    const [, p] = sanitizeIdentifier(inner, modId);
    return `block.${modId}.${p}`;
  }
  if (k.startsWith("item.") && k.endsWith(".name")) {
    let inner = k.slice("item.".length, -".name".length);
    if (inner.endsWith(".name")) inner = inner.slice(0, -5);
    const [, p] = sanitizeIdentifier(inner, modId);
    return `item.${modId}.${p}`;
  }
  if (k.startsWith("entity.") && k.endsWith(".name")) {
    const inner = k.slice("entity.".length, -".name".length);
    const [, p] = sanitizeIdentifier(inner, modId);
    return `entity.${modId}.${p}`;
  }
  if (k.startsWith("itemGroup.")) return k;
  return null;
}

export function convertAssets(addon, modIr) {
  for (const m of addon.models) {
    Object.assign(modIr.geometries, parseGeometryJson(m.data));
  }

  for (const tex of addon.textures) {
    modIr.texturesTotal += 1;
    let rel = tex.relPath.replace(/\\/g, "/");
    if (!rel.startsWith("textures/")) continue;
    let sub = rel.slice("textures/".length);
    if (sub.startsWith("blocks/")) sub = "block/" + sub.slice("blocks/".length);
    else if (sub.startsWith("items/")) sub = "item/" + sub.slice("items/".length);
    const safeSub = sanitizeAssetPath(sub);

    if (tex.relPath.toLowerCase().endsWith(".png")) {
      // Check PNG magic bytes
      const b = tex.bytes;
      const isPng = b && b.length >= 8 && b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47;
      if (isPng) {
        modIr.binaryAssets.push([`assets/${modIr.modId}/textures/${safeSub}`, b]);
        modIr.texturesConverted += 1;
      } else {
        modIr.texturesFailed += 1;
        modIr.issues.push({
          category: "Textures", featureId: tex.relPath, severity: "error",
          bedrockComponent: "", message: "Invalid PNG header signature.", suggestion: "Re-export as standard RGBA PNG.", aiSnippet: "",
        });
      }
    } else {
      // Copy with warning (browser canvas TGA decode omitted to keep bundle tiny)
      modIr.texturesFailed += 1;
      modIr.issues.push({
        category: "Textures", featureId: tex.relPath, severity: "warning",
        bedrockComponent: "", message: `Texture '${tex.relPath}' is not PNG; convert to PNG before compiling.`,
        suggestion: "Save as 32-bit RGBA PNG with the same filename.", aiSnippet: "",
      });
    }
  }

  if (addon.packIcon) modIr.packIconBytes = addon.packIcon;

  for (const snd of addon.soundFiles) {
    modIr.soundFilesTotal += 1;
    let rel = snd.relPath.replace(/\\/g, "/");
    const sub = rel.startsWith("sounds/") ? rel.slice("sounds/".length) : rel;
    const safeSub = sanitizeAssetPath(sub);
    if (snd.relPath.toLowerCase().endsWith(".ogg")) {
      modIr.binaryAssets.push([`assets/${modIr.modId}/sounds/${safeSub}`, snd.bytes]);
      modIr.soundFilesConverted += 1;
    } else {
      modIr.soundFilesUnsupported += 1;
      modIr.issues.push({
        category: "Sounds", featureId: snd.relPath, severity: "warning", bedrockComponent: "",
        message: `Audio format in '${snd.relPath}' is not natively supported by Java Edition.`,
        suggestion: "Transcode to mono OGG Vorbis (.ogg).", aiSnippet: "",
      });
    }
  }

  for (const [eventName, defn] of Object.entries(addon.soundDefinitions || {})) {
    if (!defn || typeof defn !== "object") continue;
    const soundNames = [];
    for (const s of defn.sounds || []) {
      const sp = typeof s === "object" ? s?.name : String(s);
      if (!sp) continue;
      let norm = sp.replace(/\\/g, "/");
      if (norm.startsWith("sounds/")) norm = norm.slice("sounds/".length);
      soundNames.push(`${modIr.modId}:${sanitizeAssetPath(norm)}`);
    }
    modIr.sounds.push({
      eventName: sanitizeAssetPath(eventName).replace(/\//g, "."),
      sounds: soundNames,
      category: String(defn.category || "neutral"),
    });
  }

  for (const part of addon.particles) {
    modIr.particlesTotal += 1;
    const desc = part.data?.particle_effect?.description || {};
    const ident = String(desc.identifier || stem(part.relPath));
    const [, pPath] = sanitizeIdentifier(ident, modIr.modId);
    const rawTex = String(desc.basic_render_parameters?.texture || "");
    const texRef = rawTex
      ? `${modIr.modId}:${sanitizeAssetPath(rawTex.replace(/^textures\//, ""))}`
      : `${modIr.modId}:particle/${pPath}`;
    modIr.particleJsons[pPath] = { textures: [texRef] };
    modIr.issues.push({
      category: "Particles", featureId: ident, severity: "warning", bedrockComponent: "particle_effect",
      message: `Particle '${ident}' exported as minimal texture metadata; custom emitters need a Java ParticleProvider.`,
      suggestion: "Implement a custom TextureSheetParticle & ParticleProvider on the client.", aiSnippet: "",
    });
  }

  modIr.langEntries[`itemGroup.${modIr.modId}`] = modIr.displayName;
  const hasEnUs = addon.langFiles.some((f) => f.relPath.toLowerCase().includes("en_us"));
  for (const lf of addon.langFiles) {
    if (hasEnUs && !lf.relPath.toLowerCase().includes("en_us")) continue;
    for (const line of lf.text.replace(/^\uFEFF/, "").split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) continue;
      const eq = trimmed.indexOf("=");
      const key = mapLangKey(trimmed.slice(0, eq), modIr.modId);
      const val = trimmed.slice(eq + 1).split("\t#")[0].trim();
      if (key) modIr.langEntries[key] = val;
    }
  }

  for (const ui of addon.uiDefinitions) {
    modIr.uiDefinitionsTotal += 1;
    modIr.issues.push({
      category: "UI definitions", featureId: ui.relPath, severity: "warning", bedrockComponent: "bedrock_json_ui",
      message: `Bedrock JSON UI '${ui.relPath}' cannot be auto-converted to Java Edition.`,
      suggestion: "Recreate UI layouts using Minecraft's Screen / AbstractContainerScreen Java API.", aiSnippet: "",
    });
  }

  for (const fn of addon.functions) {
    modIr.functionsTotal += 1;
    const rel = fn.relPath.replace(/\\/g, "/");
    const sub = rel.startsWith("functions/") ? rel.slice("functions/".length) : rel;
    modIr.textAssets.push([`data/${modIr.modId}/function/${sanitizeAssetPath(sub)}`, fn.text]);
    modIr.issues.push({
      category: "Functions", featureId: fn.relPath, severity: "warning", bedrockComponent: "mcfunction",
      message: `Function '${fn.relPath}' copied; review Bedrock-only command selectors/syntax.`, suggestion: "", aiSnippet: "",
    });
  }
}

export function convertItems(addon, modIr) {
  const seen = new Set();
  for (const asset of addon.bpItems) {
    const itm = asset.data?.["minecraft:item"];
    if (!itm || typeof itm !== "object") continue;
    const desc = itm.description || {};
    const rawId = String(desc.identifier || stem(asset.relPath));
    const [, itemPath] = sanitizeIdentifier(rawId, modIr.modId);
    if (seen.has(itemPath)) continue;
    seen.add(itemPath);

    const comps = itm.components || {};
    const langKey = `item.${modIr.modId}.${itemPath}`;
    const dispComp = comps["minecraft:display_name"];
    const displayName = modIr.langEntries[langKey] ||
      (typeof dispComp === "string" ? dispComp : dispComp?.value) ||
      humanize(itemPath);
    modIr.langEntries[langKey] = modIr.langEntries[langKey] || displayName;

    const lore = Array.isArray(comps["minecraft:lore"]) ? comps["minecraft:lore"].map(String) : [];
    let maxStackSize = Number(comps["minecraft:max_stack_size"]) || 64;
    const durComp = comps["minecraft:durability"];
    let durability = typeof durComp === "object" ? Number(durComp?.max_durability) || 0 : Number(durComp) || 0;
    if (durability > 0) maxStackSize = 1;

    const foodComp = comps["minecraft:food"];
    const isFood = foodComp && typeof foodComp === "object";
    const foodNutrition = isFood ? Number(foodComp.nutrition) || 2 : 0;
    const foodSaturation = isFood ? Number(foodComp.saturation_modifier) || 0.6 : 0.6;
    const alwaysEdible = isFood ? Boolean(foodComp.can_always_eat) : false;

    const dmgComp = comps["minecraft:damage"];
    const damage = typeof dmgComp === "object" ? Number(dmgComp?.value) || 0 : Number(dmgComp) || 0;

    const wearSlot = String(comps["minecraft:wearable"]?.slot || "").toLowerCase();
    const armorSlot = {
      "slot.armor.head": "HELMET",
      "slot.armor.chest": "CHESTPLATE",
      "slot.armor.legs": "LEGGINGS",
      "slot.armor.feet": "BOOTS",
    }[wearSlot] || null;

    const hasCustomUse = "minecraft:on_use" in comps || "minecraft:custom_components" in comps;
    let handheld = Boolean(comps["minecraft:hand_equipped"]);

    let toolKind = null;
    if (comps["minecraft:digger"]) {
      const s = JSON.stringify(comps["minecraft:digger"]).toLowerCase();
      if (s.includes("pickaxe") || s.includes("stone") || s.includes("ore")) toolKind = "pickaxe";
      else if (s.includes("axe") || s.includes("log") || s.includes("wood")) toolKind = "axe";
      else if (s.includes("shovel") || s.includes("dirt")) toolKind = "shovel";
      else if (s.includes("hoe") || s.includes("leaves")) toolKind = "hoe";
    }
    if (!toolKind) {
      if (itemPath.includes("pickaxe")) toolKind = "pickaxe";
      else if (itemPath.includes("axe") && !itemPath.includes("pickaxe")) toolKind = "axe";
      else if (itemPath.includes("shovel")) toolKind = "shovel";
      else if (itemPath.includes("hoe")) toolKind = "hoe";
    }

    let itemKind = "basic";
    if (armorSlot) { itemKind = "armor"; if (!durability) durability = 165; }
    else if (damage > 0 && (handheld || itemPath.includes("sword") || !toolKind)) { itemKind = "sword"; handheld = true; if (!durability) durability = 250; }
    else if (toolKind) { itemKind = toolKind; handheld = true; if (!durability) durability = 250; }
    else if (isFood) itemKind = "food";
    else if (hasCustomUse) itemKind = "custom";

    // Rarity
    let rarity = "";
    const rarComp = comps["minecraft:rarity"];
    const rarVal = typeof rarComp === "string"
      ? rarComp.trim().toLowerCase()
      : String(rarComp?.value || "").trim().toLowerCase();
    if (["common", "uncommon", "rare", "epic"].includes(rarVal)) {
      rarity = rarVal.toUpperCase();
    }

    // Entity / block placement components
    let placesEntityId = null;
    if (comps["minecraft:entity_placer"]?.entity) {
      const [, epPath] = sanitizeIdentifier(String(comps["minecraft:entity_placer"].entity), modIr.modId);
      placesEntityId = epPath;
    }
    let placesBlockId = null;
    if (comps["minecraft:block_placer"]?.block) {
      const [, bpPath] = sanitizeIdentifier(String(comps["minecraft:block_placer"].block), modIr.modId);
      placesBlockId = bpPath;
    }

    const iconComp = comps["minecraft:icon"];
    const iconKey = typeof iconComp === "string"
      ? iconComp
      : (iconComp?.texture || iconComp?.textures?.default || itemPath);
    const resolvedTex = resolveTextureKey(iconKey, addon.itemTextureMap, "item") || `item/${itemPath}`;

    let supportLevel = "supported";
    const unsupportedComponents = [];
    for (const cname of Object.keys(comps).sort()) {
      if (SUPPORTED_ITEM_COMPONENTS.has(cname)) continue;
      unsupportedComponents.push(cname);
      supportLevel = "partial";
      modIr.issues.push({
        category: "Items", featureId: rawId, severity: "warning", bedrockComponent: cname,
        message: `Item '${rawId}' component '${cname}' is partially converted or unsupported.`,
        suggestion: PARTIAL_ITEM_COMPONENTS[cname] || "Implement manually in the generated Item subclass.", aiSnippet: "",
      });
    }

    modIr.items.push({
      id: itemPath,
      className: `${toPascalCase(itemPath)}Item`,
      displayName,
      itemKind,
      maxStackSize,
      durability,
      damage,
      foodNutrition,
      foodSaturation,
      alwaysEdible,
      armorSlot,
      texturePath: `${modIr.modId}:${resolvedTex}`,
      lore,
      hasCustomUse,
      requiresCustomClass: lore.length > 0 || hasCustomUse || Boolean(placesEntityId) || Boolean(placesBlockId),
      handheld,
      rarity,
      placesEntityId,
      placesBlockId,
      supportLevel,
      unsupportedComponents,
    });
  }
}

export function convertBlocks(addon, modIr) {
  const seen = new Set();
  for (const asset of addon.bpBlocks) {
    const blk = asset.data?.["minecraft:block"];
    if (!blk || typeof blk !== "object") continue;
    const desc = blk.description || {};
    const rawId = String(desc.identifier || stem(asset.relPath));
    const [, blockPath] = sanitizeIdentifier(rawId, modIr.modId);
    if (seen.has(blockPath)) continue;
    seen.add(blockPath);

    const comps = blk.components || {};
    const langKey = `block.${modIr.modId}.${blockPath}`;
    const displayName = modIr.langEntries[langKey] || humanize(blockPath);
    modIr.langEntries[langKey] = modIr.langEntries[langKey] || displayName;

    const mining = comps["minecraft:destructible_by_mining"];
    const hardness = mining === false ? -1.0 : (typeof mining === "object" ? Number(mining.seconds_to_destroy ?? 1.5) : 1.5);
    const exp = comps["minecraft:destructible_by_explosion"];
    const resistance = exp === false ? 3600000.0 : (typeof exp === "object" ? Number(exp.explosion_resistance ?? 6.0) : 6.0);
    const lightLevel = Math.max(0, Math.min(15, Number(comps["minecraft:light_emission"]) || 0));

    let hasCollision = true;
    let collisionBox = null;
    const cbox = comps["minecraft:collision_box"];
    if (cbox === false) hasCollision = false;
    else if (cbox && typeof cbox === "object") {
      const o = cbox.origin || [-8, 0, -8];
      const s = cbox.size || [16, 16, 16];
      const minX = Math.max(0, Math.min(16, Number(o[0]) + 8));
      const minY = Math.max(0, Math.min(16, Number(o[1])));
      const minZ = Math.max(0, Math.min(16, Number(o[2]) + 8));
      collisionBox = [
        minX, minY, minZ,
        Math.max(minX + 0.1, Math.min(16, Number(o[0]) + Number(s[0]) + 8)),
        Math.max(minY + 0.1, Math.min(16, Number(o[1]) + Number(s[1]))),
        Math.max(minZ + 0.1, Math.min(16, Number(o[2]) + Number(s[2]) + 8)),
      ];
    }

    const textures = {};
    let renderLayer = "solid";
    const matInst = comps["minecraft:material_instances"];
    if (matInst && typeof matInst === "object") {
      for (const [fk, mat] of Object.entries(matInst)) {
        if (!mat || typeof mat !== "object") continue;
        const resolved = resolveTextureKey(String(mat.texture || blockPath), addon.terrainTextureMap, "block") || `block/${blockPath}`;
        textures[fk] = `${modIr.modId}:${resolved}`;
        const rm = String(mat.render_method || "opaque").toLowerCase();
        if (rm === "alpha_test" || rm === "alpha_test_single_sided") renderLayer = "cutout";
        else if (rm === "blend") renderLayer = "translucent";
      }
    }
    if (!textures["*"]) {
      textures["*"] = `${modIr.modId}:${resolveTextureKey(blockPath, addon.terrainTextureMap, "block") || `block/${blockPath}`}`;
    }

    let customModelJson = null;
    const geomComp = comps["minecraft:geometry"];
    const geomId = typeof geomComp === "string" ? geomComp : (geomComp?.identifier || null);
    if (geomId && geomId !== "minecraft:geometry.full_block") {
      const geomIr = modIr.geometries[geomId];
      if (geomIr) customModelJson = geometryToJavaBlockModel(geomIr, textures["*"], modIr.issues, rawId);
    }

    const stateProperties = [];
    for (const [rawName, rawVals] of Object.entries(desc.states || {})) {
      const cleanName = rawName.split(":").pop().toLowerCase().replace(/-/g, "_");
      if (Array.isArray(rawVals) && rawVals.length) {
        if (rawVals.every((v) => typeof v === "boolean")) {
          stateProperties.push({ name: cleanName, propType: "boolean", defaultValue: Boolean(rawVals[0]), values: [false, true] });
        } else if (rawVals.every((v) => Number.isInteger(v))) {
          stateProperties.push({ name: cleanName, propType: "integer", defaultValue: rawVals[0], values: [Math.min(...rawVals), Math.max(...rawVals)] });
        }
      }
    }

    const hasInteraction = "minecraft:on_interact" in comps || "minecraft:custom_components" in comps;

    let supportLevel = "supported";
    const unsupportedComponents = [];
    for (const cname of Object.keys(comps).sort()) {
      if (SUPPORTED_BLOCK_COMPONENTS.has(cname)) continue;
      unsupportedComponents.push(cname);
      supportLevel = "partial";
      modIr.issues.push({
        category: "Blocks", featureId: rawId, severity: "warning", bedrockComponent: cname,
        message: `Block '${rawId}' component '${cname}' is partially converted or unsupported.`,
        suggestion: PARTIAL_BLOCK_COMPONENTS[cname] || "Implement manually in the generated Block subclass.", aiSnippet: "",
      });
    }

    modIr.blocks.push({
      id: blockPath,
      className: `${toPascalCase(blockPath)}Block`,
      displayName,
      hardness,
      resistance,
      lightLevel,
      hasCollision,
      collisionBox,
      renderLayer,
      textures,
      geometryId: geomId,
      customModelJson,
      stateProperties,
      hasInteraction,
      requiresCustomClass: Boolean(collisionBox) || stateProperties.length > 0 || hasInteraction,
      soundType: "STONE",
      mapColor: "STONE",
      supportLevel,
      unsupportedComponents,
    });
  }
}

const BEDROCK_TAG_MAP = {
  "minecraft:planks": "#minecraft:planks",
  "minecraft:log": "#minecraft:logs",
  "minecraft:log2": "#minecraft:logs",
  "minecraft:wool": "#minecraft:wool",
  "minecraft:stone_brick": "minecraft:stone_bricks",
  "minecraft:wooden_slab": "#minecraft:wooden_slabs",
  "minecraft:sapling": "#minecraft:saplings",
  "minecraft:potion_type:awkward": "minecraft:awkward",
  "minecraft:potion_type:water": "minecraft:water",
  "minecraft:potion_type:mundane": "minecraft:mundane",
  "minecraft:potion_type:thick": "minecraft:thick",
  "minecraft:potion_type:swiftness": "minecraft:swiftness",
  "minecraft:potion_type:healing": "minecraft:healing",
  "minecraft:potion_type:strength": "minecraft:strength",
  "minecraft:potion_type:regeneration": "minecraft:regeneration",
  "minecraft:potion_type:poison": "minecraft:poison",
  "minecraft:potion_type:night_vision": "minecraft:night_vision",
};

function normItemId(raw, modId) {
  if (!raw) return "minecraft:air";
  const low = String(raw).trim().toLowerCase();
  if (BEDROCK_TAG_MAP[low]) return BEDROCK_TAG_MAP[low];
  if (low.startsWith("tag:")) return "#" + low.slice(4);
  const [ns, p] = sanitizeIdentifier(low, modId);
  return `${ns}:${p}`;
}

function toIng(ing, modId) {
  if (typeof ing === "string") {
    const n = normItemId(ing, modId);
    return n.startsWith("#") ? { tag: n.slice(1) } : { item: n };
  }
  if (ing && typeof ing === "object") {
    if (ing.tag) {
      const t = String(ing.tag);
      return { tag: (t.includes(":") ? t : `minecraft:${t}`).toLowerCase() };
    }
    const n = normItemId(ing.item || "", modId);
    return n.startsWith("#") ? { tag: n.slice(1) } : { item: n };
  }
  return { item: "minecraft:stone" };
}

function toRes(res, modId, adapter) {
  const r = Array.isArray(res) ? res[0] : res;
  if (typeof r === "string") {
    return { [adapter.recipeResultKey]: normItemId(r, modId).replace(/^#/, "") };
  }
  if (r && typeof r === "object") {
    const out = { [adapter.recipeResultKey]: normItemId(r.item || "minecraft:stone", modId).replace(/^#/, "") };
    const count = Number(r.count) || 1;
    if (count !== 1 || adapter.mcVersion.startsWith("1.21")) out.count = count;
    return out;
  }
  return { [adapter.recipeResultKey]: "minecraft:stone" };
}

export function convertRecipes(addon, modIr, adapter) {
  const seen = new Set();
  for (const asset of addon.recipes) {
    const d = asset.data;
    if (!d || typeof d !== "object") continue;
    if (d["minecraft:recipe_shaped"]) {
      const rec = d["minecraft:recipe_shaped"];
      const [, id] = sanitizeIdentifier(rec.description?.identifier || stem(asset.relPath), modIr.modId);
      if (seen.has(id)) continue; seen.add(id);
      const key = {};
      for (const [k, v] of Object.entries(rec.key || {})) key[k] = toIng(v, modIr.modId);
      modIr.recipes.push({
        id, recipeType: "minecraft:crafting_shaped",
        jsonData: { type: "minecraft:crafting_shaped", pattern: (rec.pattern || []).map(String), key, result: toRes(rec.result, modIr.modId, adapter) },
      });
    } else if (d["minecraft:recipe_shapeless"]) {
      const rec = d["minecraft:recipe_shapeless"];
      const [, id] = sanitizeIdentifier(rec.description?.identifier || stem(asset.relPath), modIr.modId);
      if (seen.has(id)) continue; seen.add(id);
      modIr.recipes.push({
        id, recipeType: "minecraft:crafting_shapeless",
        jsonData: { type: "minecraft:crafting_shapeless", ingredients: (rec.ingredients || []).map((i) => toIng(i, modIr.modId)), result: toRes(rec.result, modIr.modId, adapter) },
      });
    } else if (d["minecraft:recipe_furnace"]) {
      const rec = d["minecraft:recipe_furnace"];
      const [, baseId] = sanitizeIdentifier(rec.description?.identifier || stem(asset.relPath), modIr.modId);
      const tagMap = { furnace: "minecraft:smelting", blast_furnace: "minecraft:blasting", smoker: "minecraft:smoking", campfire: "minecraft:campfire_cooking", soul_campfire: "minecraft:campfire_cooking" };
      const chosen = [...new Set((rec.tags || ["furnace"]).map((t) => tagMap[String(t).toLowerCase()]).filter(Boolean))];
      if (!chosen.length) chosen.push("minecraft:smelting");
      chosen.forEach((rtype, idx) => {
        const id = idx === 0 ? baseId : `${baseId}_${rtype.split(":").pop()}`;
        if (seen.has(id)) return; seen.add(id);
        const outItem = normItemId(rec.output || "minecraft:stone", modIr.modId).replace(/^#/, "");
        const resVal = adapter.mcVersion.startsWith("1.21") ? { [adapter.recipeResultKey]: outItem } : outItem;
        const ct = (rtype === "minecraft:blasting" || rtype === "minecraft:smoking") ? 100 : (rtype === "minecraft:campfire_cooking" ? 600 : 200);
        modIr.recipes.push({
          id, recipeType: rtype,
          jsonData: { type: rtype, ingredient: toIng(rec.input, modIr.modId), result: resVal, experience: 0.35, cookingtime: ct },
        });
      });
    } else if (d["minecraft:recipe_smithing_transform"]) {
      const rec = d["minecraft:recipe_smithing_transform"];
      const [, id] = sanitizeIdentifier(rec.description?.identifier || stem(asset.relPath), modIr.modId);
      if (seen.has(id)) continue; seen.add(id);
      modIr.recipes.push({
        id, recipeType: "minecraft:smithing_transform",
        jsonData: {
          type: "minecraft:smithing_transform",
          template: toIng(rec.template, modIr.modId),
          base: toIng(rec.base, modIr.modId),
          addition: toIng(rec.addition, modIr.modId),
          result: toRes(rec.result, modIr.modId, adapter),
        },
      });
    } else if (d["minecraft:recipe_brewing_mix"]) {
      const rec = d["minecraft:recipe_brewing_mix"];
      const [, id] = sanitizeIdentifier(rec.description?.identifier || stem(asset.relPath), modIr.modId);
      modIr.brewingRecipes.push({
        id,
        inputPotion: normItemId(rec.input || "minecraft:awkward", modIr.modId).replace(/^#/, "").replace("potion_type_", ""),
        ingredientItem: normItemId(rec.reagent || "minecraft:sugar", modIr.modId).replace(/^#/, ""),
        outputPotion: normItemId(rec.output || "minecraft:swiftness", modIr.modId).replace(/^#/, "").replace("potion_type_", ""),
      });
    }
  }
}

export function convertLootTables(addon, modIr) {
  for (const asset of addon.lootTables) {
    const d = asset.data;
    if (!d || typeof d !== "object") continue;
    let rel = asset.relPath.replace(/\\/g, "/");
    if (rel.startsWith("loot_tables/")) rel = rel.slice("loot_tables/".length);
    rel = rel.toLowerCase();
    const isBlock = rel.startsWith("blocks/");
    const pools = [];
    for (const pool of d.pools || []) {
      const entries = [];
      for (const e of pool.entries || []) {
        const t = String(e.type || "item").toLowerCase();
        if (t === "item") {
          const je = { type: "minecraft:item", name: normItemId(e.name || "minecraft:air", modIr.modId).replace(/^#/, ""), weight: Number(e.weight) || 1 };
          const fns = (e.functions || [])
            .filter((f) => String(f?.function || "").endsWith("set_count"))
            .map((f) => ({ function: "minecraft:set_count", count: f.count ?? 1 }));
          if (fns.length) je.functions = fns;
          entries.push(je);
        } else if (t === "empty") {
          entries.push({ type: "minecraft:empty", weight: Number(e.weight) || 1 });
        }
      }
      if (entries.length) {
        const jp = { rolls: pool.rolls ?? 1, entries };
        if (isBlock) jp.conditions = [{ condition: "minecraft:survives_explosion" }];
        pools.push(jp);
      }
    }
    if (pools.length) {
      modIr.lootTables.push({ relPath: rel, jsonData: { type: isBlock ? "minecraft:block" : "minecraft:entity", pools } });
    }
  }
}

const MOLANG_REPL = [
  [/math\.sin\s*\(([^)]+)\)/gi, "Math.sin(Math.toRadians($1))"],
  [/math\.cos\s*\(([^)]+)\)/gi, "Math.cos(Math.toRadians($1))"],
  [/math\.abs\s*\(([^)]+)\)/gi, "Math.abs($1)"],
  [/query\.anim_time/gi, "animTime"],
  [/q\.anim_time/gi, "animTime"],
  [/query\.modified_distance_moved/gi, "limbSwing"],
  [/q\.modified_distance_moved/gi, "limbSwing"],
  [/query\.modified_move_speed/gi, "limbSwingAmount"],
  [/q\.modified_move_speed/gi, "limbSwingAmount"],
  [/query\.is_moving/gi, "(limbSwingAmount > 0.01F ? 1.0F : 0.0F)"],
  [/q\.is_moving/gi, "(limbSwingAmount > 0.01F ? 1.0F : 0.0F)"],
];

export function translateMolangExpr(expr) {
  const raw = String(expr || "").trim();
  if (!raw) return [null, false];
  if (/^-?\d+(\.\d+)?$/.test(raw)) return [`${parseFloat(raw).toFixed(4)}F`, true];
  if (/(variable\.|v\.|temp\.|t\.|query\.variant|query\.target_|query\.property)/i.test(raw)) return [null, false];
  let out = raw;
  for (const [re, repl] of MOLANG_REPL) out = out.replace(re, repl);
  if (/\b(?:query|q|math|c)\./.test(out)) return [null, false];
  if (!/^[0-9a-zA-Z_+\-*/().\s?:<>!=,F]+$/.test(out)) return [null, false];
  return [`(float) (${out})`, true];
}

export function convertAnimations(addon, modIr) {
  for (const asset of addon.animations) {
    const anims = asset.data?.animations || {};
    for (const [animId, body] of Object.entries(anims)) {
      if (!body || typeof body !== "object") continue;
      const boneChannels = [];
      let requiresReview = false;
      for (const [boneName, boneData] of Object.entries(body.bones || {})) {
        for (const ch of ["rotation", "position", "scale"]) {
          if (!(ch in (boneData || {}))) continue;
          const val = boneData[ch];
          if (Array.isArray(val) && val.length >= 3) {
            let okAll = true;
            const exprs = val.slice(0, 3).map((v) => {
              if (typeof v === "number") return `${v.toFixed(4)}F`;
              const [j, ok] = translateMolangExpr(v);
              if (!ok) { okAll = false; return "0.0F"; }
              return j;
            });
            boneChannels.push({ boneName, channel: ch, javaExpr: exprs, molangExpr: okAll ? null : JSON.stringify(val), isFullyTranslated: okAll });
            if (!okAll) requiresReview = true;
          } else {
            boneChannels.push({ boneName, channel: ch, javaExpr: null, molangExpr: JSON.stringify(val), isFullyTranslated: false });
            requiresReview = true;
          }
        }
      }
      modIr.animations.push({
        identifier: animId,
        shortName: animId.split(".").pop(),
        loop: body.loop === true,
        length: Number(body.animation_length) || 1.0,
        boneChannels,
        requiresReview,
      });
      const gkKey = `${stem(asset.relPath)}.animation.json`;
      if (!modIr.geckolibFiles[gkKey]) modIr.geckolibFiles[gkKey] = { format_version: "1.8.0", animations: {} };
      modIr.geckolibFiles[gkKey].animations[animId] = body;
      if (requiresReview) {
        modIr.issues.push({
          category: "Animations", featureId: animId, severity: "warning", bedrockComponent: "animation",
          message: `Animation '${animId}' partially converted; GeckoLib JSON exported for full fidelity.`,
          suggestion: "Review complex Molang expressions or add GeckoLib runtime support.", aiSnippet: "",
        });
      }
    }
  }

  for (const acAsset of addon.animationControllers) {
    for (const [acId, body] of Object.entries(acAsset.data?.animation_controllers || {})) {
      modIr.animationControllers.push({ identifier: acId, initialState: String(body?.initial_state || "default"), states: body?.states || {}, requiresReview: true });
      modIr.issues.push({
        category: "Animations", featureId: acId, severity: "warning", bedrockComponent: "animation_controller",
        message: `Animation controller '${acId}' requires manual state-machine wiring.`,
        suggestion: "Use exported GeckoLib JSON or AnimationState transitions.", aiSnippet: "",
      });
    }
  }
}

export function convertEntities(addon, modIr) {
  const clientMap = {};
  for (const a of addon.rpEntities) {
    const desc = a.data?.["minecraft:client_entity"]?.description;
    if (desc?.identifier) clientMap[desc.identifier] = desc;
  }
  const spawnMap = {};
  for (const a of addon.spawnRules) {
    const sr = a.data?.["minecraft:spawn_rules"];
    const id = sr?.description?.identifier;
    if (!id) continue;
    const c0 = (sr.conditions || [])[0] || {};
    const bf = String(c0["minecraft:biome_filter"]?.value || "").toLowerCase();
    let biomeTag = "minecraft:is_overworld";
    if (bf.includes("forest")) biomeTag = "minecraft:is_forest";
    else if (bf.includes("mountain") || bf.includes("hill")) biomeTag = "minecraft:is_mountain";
    else if (bf.includes("nether")) biomeTag = "minecraft:is_nether";
    else if (bf.includes("jungle")) biomeTag = "minecraft:is_jungle";
    spawnMap[id] = {
      weight: Math.max(1, Number(c0["minecraft:weight"]?.default) || 10),
      minGroupSize: Math.max(1, Number(c0["minecraft:herd"]?.min_size) || 1),
      maxGroupSize: Math.max(1, Number(c0["minecraft:herd"]?.max_size) || 3),
      biomeTag,
    };
  }

  const animById = Object.fromEntries(modIr.animations.map((a) => [a.identifier, a]));
  const seen = new Set();

  for (const asset of addon.bpEntities) {
    const ent = asset.data?.["minecraft:entity"];
    if (!ent || typeof ent !== "object") continue;
    const rawId = String(ent.description?.identifier || stem(asset.relPath));
    const [, entPath] = sanitizeIdentifier(rawId, modIr.modId);
    if (seen.has(entPath)) continue; seen.add(entPath);

    const comps = ent.components || {};
    const langKey = `entity.${modIr.modId}.${entPath}`;
    const displayName = modIr.langEntries[langKey] || humanize(entPath);
    modIr.langEntries[langKey] = modIr.langEntries[langKey] || displayName;

    const col = comps["minecraft:collision_box"] || {};
    const families = (comps["minecraft:type_family"]?.family || []).map((f) => String(f).toLowerCase());
    const isHostile = families.includes("monster") || families.includes("undead") || "minecraft:behavior.nearest_attackable_target" in comps;
    const navigation = "minecraft:navigation.fly" in comps ? "fly" : ("minecraft:navigation.swim" in comps ? "swim" : "walk");
    const baseClass = isHostile ? "Monster" : "PathfinderMob";
    const mobCategory = isHostile ? "MONSTER" : (navigation === "swim" ? "WATER_CREATURE" : "CREATURE");

    const goals = [];
    const prio = (c, d) => (typeof c?.priority === "number" ? c.priority : d);
    const spd = (c, d = 1.0) => (typeof c?.speed_multiplier === "number" ? c.speed_multiplier : d);
    if ("minecraft:behavior.float" in comps) goals.push({ priority: prio(comps["minecraft:behavior.float"], 0), goalType: "goal", javaExpr: "new FloatGoal(this)" });
    if ("minecraft:behavior.panic" in comps) goals.push({ priority: prio(comps["minecraft:behavior.panic"], 1), goalType: "goal", javaExpr: `new PanicGoal(this, ${spd(comps["minecraft:behavior.panic"], 1.25).toFixed(2)}D)` });
    if ("minecraft:behavior.leap_at_target" in comps) goals.push({ priority: prio(comps["minecraft:behavior.leap_at_target"], 2), goalType: "goal", javaExpr: `new LeapAtTargetGoal(this, ${(Number(comps["minecraft:behavior.leap_at_target"]?.yd) || 0.4).toFixed(2)}F)` });
    if ("minecraft:behavior.melee_attack" in comps) goals.push({ priority: prio(comps["minecraft:behavior.melee_attack"], 3), goalType: "goal", javaExpr: `new MeleeAttackGoal(this, ${spd(comps["minecraft:behavior.melee_attack"], 1.1).toFixed(2)}D, true)` });
    if ("minecraft:behavior.tempt" in comps) goals.push({ priority: prio(comps["minecraft:behavior.tempt"], 4), goalType: "goal", javaExpr: `new TemptGoal(this, ${spd(comps["minecraft:behavior.tempt"], 1.1).toFixed(2)}D, stack -> stack.is(Items.WHEAT), false)` });
    if ("minecraft:behavior.avoid_mob_type" in comps) goals.push({ priority: prio(comps["minecraft:behavior.avoid_mob_type"], 3), goalType: "goal", javaExpr: `new AvoidEntityGoal<>(this, Player.class, 6.0F, ${spd(comps["minecraft:behavior.avoid_mob_type"], 1.0).toFixed(2)}D, 1.2D)` });
    if ("minecraft:behavior.random_stroll" in comps) goals.push({ priority: prio(comps["minecraft:behavior.random_stroll"], 6), goalType: "goal", javaExpr: `new WaterAvoidingRandomStrollGoal(this, ${spd(comps["minecraft:behavior.random_stroll"], 1.0).toFixed(2)}D)` });
    if ("minecraft:behavior.look_at_player" in comps) goals.push({ priority: prio(comps["minecraft:behavior.look_at_player"], 7), goalType: "goal", javaExpr: `new LookAtPlayerGoal(this, Player.class, ${(Number(comps["minecraft:behavior.look_at_player"]?.look_distance) || 8.0).toFixed(1)}F)` });
    if ("minecraft:behavior.random_look_around" in comps) goals.push({ priority: prio(comps["minecraft:behavior.random_look_around"], 8), goalType: "goal", javaExpr: "new RandomLookAroundGoal(this)" });
    if ("minecraft:behavior.hurt_by_target" in comps) goals.push({ priority: prio(comps["minecraft:behavior.hurt_by_target"], 1), goalType: "target", javaExpr: "new HurtByTargetGoal(this)" });
    if ("minecraft:behavior.nearest_attackable_target" in comps) goals.push({ priority: prio(comps["minecraft:behavior.nearest_attackable_target"], 2), goalType: "target", javaExpr: "new NearestAttackableTargetGoal<>(this, Player.class, true)" });
    if (!goals.some((g) => g.goalType === "goal")) {
      goals.push(
        { priority: 0, goalType: "goal", javaExpr: "new FloatGoal(this)" },
        { priority: 5, goalType: "goal", javaExpr: "new WaterAvoidingRandomStrollGoal(this, 1.0D)" },
        { priority: 6, goalType: "goal", javaExpr: "new LookAtPlayerGoal(this, Player.class, 8.0F)" },
        { priority: 7, goalType: "goal", javaExpr: "new RandomLookAroundGoal(this)" },
      );
    }
    goals.sort((a, b) => a.goalType.localeCompare(b.goalType) || a.priority - b.priority);

    const ceDesc = clientMap[rawId] || {};
    let geometry = null;
    if (ceDesc.geometry && typeof ceDesc.geometry === "object") {
      const gid = ceDesc.geometry.default || Object.values(ceDesc.geometry)[0];
      geometry = modIr.geometries[gid] || null;
      if (geometry) {
        modIr.geckolibFiles[`geo/${entPath}.geo.json`] = { format_version: "1.12.0", "minecraft:geometry": [geometry.raw] };
      }
    }
    let texRelPath = `textures/entity/${entPath}.png`;
    if (ceDesc.textures && typeof ceDesc.textures === "object") {
      let dt = String(ceDesc.textures.default || Object.values(ceDesc.textures)[0]).replace(/\\/g, "/");
      if (!dt.endsWith(".png")) dt += ".png";
      texRelPath = dt.toLowerCase();
    }
    const linkedAnims = Object.values(ceDesc.animations || {}).map((id) => animById[id]).filter(Boolean);

    let supportLevel = "supported";
    const unsupportedComponents = [];
    for (const cname of Object.keys(comps).sort()) {
      if (SUPPORTED_ENTITY_COMPONENTS.has(cname)) continue;
      unsupportedComponents.push(cname);
      supportLevel = "partial";
      modIr.issues.push({
        category: "Entities", featureId: rawId, severity: "warning", bedrockComponent: cname,
        message: `Entity '${rawId}' component '${cname}' is partially converted or unsupported.`,
        suggestion: PARTIAL_ENTITY_COMPONENTS[cname] || "Implement manually in the entity Java class.", aiSnippet: "",
      });
    }

    const pascal = toPascalCase(entPath);
    const isRideable = "minecraft:rideable" in comps;
    let colorHash = 0;
    for (let idx = 0; idx < entPath.length; idx++) {
      colorHash += (idx + 1) * entPath.charCodeAt(idx);
    }
    const palette = [
      [0x3B82F6, 0xDBEAFE], [0xEF4444, 0xFEE2E2], [0x10B981, 0xD1FAE5],
      [0xF59E0B, 0xFEF3C7], [0x8B5CF6, 0xEDE9FE], [0xEC4899, 0xFCE7F3],
      [0x06B6D4, 0xCFFAFE], [0x84CC16, 0xECFCCB],
    ];
    const [eggPrimaryColor, eggSecondaryColor] = palette[colorHash % palette.length];
    const eggLangKey = `item.${modIr.modId}.${entPath}_spawn_egg`;
    modIr.langEntries[eggLangKey] = modIr.langEntries[eggLangKey] || `${displayName} Spawn Egg`;

    modIr.entities.push({
      id: entPath,
      className: `${pascal}Entity`,
      modelClassName: `${pascal}Model`,
      rendererClassName: `${pascal}Renderer`,
      displayName,
      baseClass,
      mobCategory,
      width: Math.max(0.2, Number(col.width) || 0.6),
      height: Math.max(0.2, Number(col.height) || 1.8),
      maxHealth: Math.max(1, Number(comps["minecraft:health"]?.max ?? comps["minecraft:health"]?.value) || 20),
      movementSpeed: Math.max(0.05, Number(comps["minecraft:movement"]?.value) || 0.25),
      attackDamage: Math.max(0, Number(comps["minecraft:attack"]?.damage) || 2),
      followRange: Math.max(4, Number(comps["minecraft:follow_range"]?.value) || 16),
      knockbackResistance: Math.max(0, Math.min(1, Number(comps["minecraft:knockback_resistance"]?.value) || 0)),
      scale: Math.max(0.1, Number(comps["minecraft:scale"]?.value) || 1),
      navigation,
      isRideable,
      eggPrimaryColor,
      eggSecondaryColor,
      goals,
      geometry,
      textureRelPath: texRelPath,
      animations: linkedAnims,
      spawnRule: spawnMap[rawId] || null,
      supportLevel,
      unsupportedComponents,
    });
  }

  // Validate & auto-link placement items after all entities are registered
  const entityIds = new Set(modIr.entities.map((e) => e.id));
  const blockIds = new Set(modIr.blocks.map((b) => b.id));
  for (const item of modIr.items) {
    if (item.placesEntityId && !entityIds.has(item.placesEntityId)) item.placesEntityId = null;
    if (item.placesBlockId && !blockIds.has(item.placesBlockId)) item.placesBlockId = null;
    if (!item.placesEntityId && !item.placesBlockId && item.itemKind === "basic" && entityIds.has(item.id)) {
      item.placesEntityId = item.id;
    }
    if (item.placesEntityId || item.placesBlockId) {
      item.requiresCustomClass = true;
    } else {
      item.requiresCustomClass = item.lore.length > 0 || item.hasCustomUse;
    }
  }
}

const SUPPORTED_EVENTS = new Set([
  "itemUse", "playerBreakBlock", "playerPlaceBlock",
  "entityHitEntity", "entityDie", "worldInitialize", "chatSend",
]);

function extractBalanced(text, startIdx) {
  let depth = 0;
  let end = startIdx;
  for (let i = startIdx; i < Math.min(text.length, startIdx + 2500); i++) {
    if (text[i] === "(") depth += 1;
    else if (text[i] === ")") {
      depth -= 1;
      if (depth === 0) { end = i + 1; break; }
    }
  }
  return text.slice(Math.max(0, startIdx - 40), end);
}

function extractActions(snippet) {
  const actions = [];
  let needsReview = false;
  for (const m of snippet.matchAll(/\.sendMessage\s*\(\s*["'`]([^"'`]+)["'`]\s*\)/g)) {
    actions.push({ actionType: "send_message", detail: m[1], params: {} });
  }
  for (const m of snippet.matchAll(/\.addEffect\s*\(\s*["']([^"']+)["']\s*,\s*(\d+)/g)) {
    actions.push({ actionType: "add_effect", detail: m[1].toLowerCase().replace("minecraft:", ""), params: { effect: m[1].toLowerCase().replace("minecraft:", ""), durationTicks: Number(m[2]) } });
  }
  for (const m of snippet.matchAll(/\.runCommand(?:Async)?\s*\(\s*["'`]([^"'`]+)["'`]\s*\)/g)) {
    actions.push({ actionType: "run_command", detail: m[1], params: {} });
  }
  if (/fetch\(|await |setDynamicProperty|getDynamicProperty|setBlockType|spawnEntity|applyDamage|FormData/.test(snippet) || actions.length === 0) {
    needsReview = true;
    actions.push({ actionType: "comment_todo", detail: "Review original JavaScript logic and implement remaining game behavior.", params: {} });
  }
  return [actions, needsReview];
}

export function convertScripts(addon, modIr) {
  let idx = 0;
  for (const sc of addon.scripts) {
    const content = sc.text || "";
    let matched = false;
    for (const m of content.matchAll(/world\.(afterEvents|beforeEvents)\.([a-zA-Z0-9_]+)\.subscribe\s*\(/g)) {
      matched = true;
      const timing = m[1] === "beforeEvents" ? "before" : "after";
      const eventName = m[2];
      const snippet = extractBalanced(content, m.index + m[0].length - 1);
      const [actions, needsReview] = extractActions(snippet);
      idx += 1;
      modIr.scriptHandlers.push({
        id: `handler_${idx}_${eventName}`,
        sourceFile: sc.relPath,
        eventName,
        timing,
        intervalTicks: 20,
        actions,
        originalSnippet: snippet.trim().slice(0, 800),
        requiresReview: needsReview || !SUPPORTED_EVENTS.has(eventName),
        reason: SUPPORTED_EVENTS.has(eventName)
          ? (needsReview ? `Translated ${eventName} hook; review complex JS body.` : `Translated ${eventName} hook deterministically.`)
          : `Bedrock event '${eventName}' has no direct automatic mapping.`,
      });
    }
    for (const m of content.matchAll(/system\.(runInterval|runTimeout)\s*\(/g)) {
      matched = true;
      const fn = m[1];
      const snippet = extractBalanced(content, m.index + m[0].length - 1);
      const tickMatch = snippet.match(/,\s*(\d+)\s*\)\s*;?\s*$/);
      const ticks = tickMatch ? Number(tickMatch[1]) : 20;
      const [actions] = extractActions(snippet);
      idx += 1;
      modIr.scriptHandlers.push({
        id: `handler_${idx}_${fn}`,
        sourceFile: sc.relPath,
        eventName: fn,
        timing: fn === "runInterval" ? "interval" : "timeout",
        intervalTicks: Math.max(1, ticks),
        actions,
        originalSnippet: snippet.trim().slice(0, 800),
        requiresReview: true,
        reason: `Timer ${fn} mapped to server tick counter (${ticks} ticks); review body logic.`,
      });
    }
    if (!matched) {
      idx += 1;
      modIr.scriptHandlers.push({
        id: `handler_${idx}_custom`,
        sourceFile: sc.relPath,
        eventName: "unknown",
        timing: "after",
        intervalTicks: 20,
        actions: [{ actionType: "comment_todo", detail: `Manual translation required for '${sc.relPath}'.`, params: {} }],
        originalSnippet: content.trim().slice(0, 800),
        requiresReview: true,
        reason: "No recognized @minecraft/server event subscriptions found.",
      });
    }
    modIr.issues.push({
      category: "Scripts", featureId: sc.relPath, severity: "warning", bedrockComponent: "@minecraft/server",
      message: `Script '${sc.relPath}' reconstructed as Java event stubs; review required.`,
      suggestion: "Inspect ModScriptEvents.java and verify translated actions.", aiSnippet: "",
    });
  }
}

const OFFLINE_TEMPLATES = {
  "minecraft:rideable": [
    "Extend AbstractHorse or implement PlayerRideableJumping with custom positionRider() offsets.",
    "public boolean isPushable() { return true; }\n@Override\npublic InteractionResult mobInteract(Player p, InteractionHand h) {\n    if (!this.level().isClientSide) { p.startRiding(this); }\n    return InteractionResult.sidedSuccess(this.level().isClientSide);\n}",
  ],
  "minecraft:tameable": [
    "Extend TamableAnimal and override isFood(ItemStack) and mobInteract().",
    "// Extend TamableAnimal instead of PathfinderMob",
  ],
  "minecraft:boss": [
    "Attach a ServerBossEvent field and update progress in customServerAiStep().",
    "private final ServerBossEvent bossEvent = new ServerBossEvent(this.getDisplayName(), BossEvent.BossBarColor.RED, BossEvent.BossBarOverlay.PROGRESS);",
  ],
  "bedrock_json_ui": [
    "Rebuild custom screens using Screen / AbstractContainerScreen and GuiGraphics.",
    "// Extend net.minecraft.client.gui.screens.Screen and override render(GuiGraphics g, int mx, int my, float pt).",
  ],
  "@minecraft/server": [
    "Verify generated event callbacks inside ModScriptEvents.java match your JS event filters.",
    "// Wire additional server events using Fabric API / NeoForge / Forge event buses.",
  ],
  "animation_controller": [
    "Wire animation state transitions using AnimationState fields or GeckoLib AnimationController.",
    "// Use GeckoLib AnimatableInstanceCache + exported .geo.json & .animation.json.",
  ],
};

function validateJavaSnippet(snippet) {
  if (!snippet || !snippet.trim()) return false;
  let braces = 0, parens = 0, inStr = false, esc = false;
  for (const ch of snippet) {
    if (inStr) {
      if (esc) esc = false;
      else if (ch === "\\") esc = true;
      else if (ch === '"') inStr = false;
      continue;
    }
    if (ch === '"') inStr = true;
    else if (ch === "{") braces += 1;
    else if (ch === "}") braces -= 1;
    else if (ch === "(") parens += 1;
    else if (ch === ")") parens -= 1;
    if (braces < 0 || parens < 0) return false;
  }
  return braces === 0 && parens === 0 && !inStr;
}

export function enrichWithOfflineAI(modIr) {
  let count = 0;
  for (const issue of modIr.issues) {
    const tpl = OFFLINE_TEMPLATES[issue.bedrockComponent];
    if (tpl) {
      if (!issue.suggestion) issue.suggestion = tpl[0];
      if (validateJavaSnippet(tpl[1])) {
        issue.aiSnippet = tpl[1];
        count += 1;
      }
    }
  }
  return count;
}
