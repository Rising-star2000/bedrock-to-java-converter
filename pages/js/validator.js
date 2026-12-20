/**
 * Client-side 8-check ProjectValidator and honest ConversionSummary calculator.
 */

import { getVersionAdapter } from "./converters.js";

const VALID_MOD_ID = /^[a-z][a-z0-9_]{1,63}$/;
const VALID_RES_PATH = /^[a-z0-9_./-]+$/;

function stripCommentsAndStrings(code) {
  let out = "", inStr = false, inChar = false, esc = false;
  for (let i = 0; i < code.length; i++) {
    const ch = code[i], nxt = code[i + 1] || "";
    if (inStr) { if (esc) esc = false; else if (ch === "\\") esc = true; else if (ch === '"') inStr = false; }
    else if (inChar) { if (esc) esc = false; else if (ch === "\\") esc = true; else if (ch === "'") inChar = false; }
    else if (ch === "/" && nxt === "/") { while (i < code.length && code[i] !== "\n") i++; }
    else if (ch === "/" && nxt === "*") { i += 2; while (i + 1 < code.length && !(code[i] === "*" && code[i + 1] === "/")) i++; i++; }
    else if (ch === '"') inStr = true;
    else if (ch === "'") inChar = true;
    else out += ch;
  }
  return out;
}

export function validateProject(files, modId, loader, mcVersion) {
  const adapter = getVersionAdapter(mcVersion);
  const checks = [];

  // 1. JSON files
  const jsonErrors = [];
  for (const [path, val] of files.entries()) {
    if (path.startsWith("src/main/resources/") && path.endsWith(".json") && typeof val === "string") {
      try { JSON.parse(val); } catch (err) { jsonErrors.push(`${path}: ${err.message}`); }
    }
  }
  checks.push({ name: "JSON files", passed: jsonErrors.length === 0, errors: jsonErrors, warnings: [] });

  // 2. Resource paths
  const pathErrors = [];
  for (const path of files.keys()) {
    if (!path.startsWith("src/main/resources/")) continue;
    const rel = path.slice("src/main/resources/".length);
    if (rel.startsWith("META-INF/")) continue;
    if (rel.startsWith("assets/") || rel.startsWith("data/")) {
      if (rel !== rel.toLowerCase() || !VALID_RES_PATH.test(rel)) {
        pathErrors.push(`Invalid resource path: ${rel}`);
      }
    }
  }
  checks.push({ name: "Resource paths", passed: pathErrors.length === 0, errors: pathErrors, warnings: [] });

  // 3. Mod metadata
  const metaErrors = [];
  if (!VALID_MOD_ID.test(modId)) metaErrors.push(`Invalid modId '${modId}'`);
  if (loader === "fabric") {
    const fmj = files.get("src/main/resources/fabric.mod.json");
    if (!fmj) metaErrors.push("Missing fabric.mod.json");
    else {
      try {
        const d = JSON.parse(fmj);
        if (d.id !== modId) metaErrors.push(`fabric.mod.json id mismatch: ${d.id}`);
      } catch { metaErrors.push("Invalid fabric.mod.json JSON"); }
    }
  } else if (loader === "neoforge") {
    const t = files.get("src/main/resources/META-INF/neoforge.mods.toml");
    if (!t || !t.includes(`modId="${modId}"`)) metaErrors.push("Missing/invalid neoforge.mods.toml");
  } else if (loader === "forge") {
    const t = files.get("src/main/resources/META-INF/mods.toml");
    if (!t || !t.includes(`modId="${modId}"`)) metaErrors.push("Missing/invalid mods.toml");
  }
  checks.push({ name: "Mod metadata", passed: metaErrors.length === 0, errors: metaErrors, warnings: [] });

  // 4. Dependencies & MC compatibility
  const depErrors = [];
  const bg = files.get("build.gradle") || "";
  if (!bg) depErrors.push("Missing build.gradle");
  else if (loader === "fabric" && !bg.includes("fabric-loom")) depErrors.push("Missing fabric-loom plugin");
  else if (loader === "neoforge" && !bg.includes("net.neoforged.moddev")) depErrors.push("Missing moddev plugin");
  else if (loader === "forge" && !bg.includes("net.minecraftforge.gradle")) depErrors.push("Missing ForgeGradle plugin");
  checks.push({ name: "Dependencies & MC compatibility", passed: depErrors.length === 0, errors: depErrors, warnings: [] });

  // 5. Texture references
  const texWarnings = [];
  for (const [path, val] of files.entries()) {
    if (!path.startsWith(`src/main/resources/assets/${modId}/models/`) || !path.endsWith(".json") || typeof val !== "string") continue;
    try {
      const m = JSON.parse(val);
      for (const ref of Object.values(m.textures || {})) {
        if (typeof ref !== "string" || ref.startsWith("#") || ref.startsWith("minecraft:")) continue;
        const [ns, tp] = ref.split(":");
        if (ns === modId) {
          const expected = `src/main/resources/assets/${modId}/textures/${tp}.png`;
          if (!files.has(expected)) texWarnings.push(`${path} references missing texture ${tp}.png`);
        }
      }
    } catch { /* reported above */ }
  }
  checks.push({ name: "Texture references", passed: true, errors: [], warnings: texWarnings });

  // 6. Entity registrations
  const entErrors = [];
  const allJava = [...files.entries()].filter(([p]) => p.endsWith(".java")).map(([, v]) => v).join("\n");
  for (const p of files.keys()) {
    if (p.endsWith("Entity.java")) {
      const cls = p.split("/").pop().replace(".java", "");
      const base = cls.slice(0, -"Entity".length);
      if (!allJava.includes("createAttributes") || !allJava.includes(cls)) entErrors.push(`${cls} missing registration`);
      if (![...files.keys()].some((k) => k.endsWith(`/${base}Model.java`))) entErrors.push(`${cls} missing Model`);
      if (![...files.keys()].some((k) => k.endsWith(`/${base}Renderer.java`))) entErrors.push(`${cls} missing Renderer`);
    }
  }
  checks.push({ name: "Entity registrations", passed: entErrors.length === 0, errors: entErrors, warnings: [] });

  // 7. Recipe definitions
  const recErrors = [];
  const recPrefix = `src/main/resources/data/${modId}/${adapter.recipeDir}/`;
  for (const [p, v] of files.entries()) {
    if (!p.startsWith(recPrefix) || !p.endsWith(".json") || typeof v !== "string") continue;
    try {
      const r = JSON.parse(v);
      if (!r.type || !("result" in r)) recErrors.push(`${p}: missing type or result`);
    } catch { /* reported above */ }
  }
  checks.push({ name: "Recipe definitions", passed: recErrors.length === 0, errors: recErrors, warnings: [] });

  // 8. Java source structure
  const javaErrors = [];
  for (const [p, v] of files.entries()) {
    if (!p.endsWith(".java") || typeof v !== "string") continue;
    const st = stripCommentsAndStrings(v);
    if ((st.match(/\{/g) || []).length !== (st.match(/\}/g) || []).length) javaErrors.push(`${p}: unbalanced braces`);
    if ((st.match(/\(/g) || []).length !== (st.match(/\)/g) || []).length) javaErrors.push(`${p}: unbalanced parens`);
    const seenMp = new Set();
    for (const m of st.matchAll(/\bprivate\s+final\s+ModelPart\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*;/g)) {
      if (seenMp.has(m[1])) javaErrors.push(`${p}: duplicate ModelPart field '${m[1]}'`);
      seenMp.add(m[1]);
    }
  }
  checks.push({ name: "Java source structure", passed: javaErrors.length === 0, errors: javaErrors, warnings: [] });

  const passed = checks.every((c) => c.passed);
  return {
    passed,
    errorCount: checks.reduce((a, c) => a + c.errors.length, 0),
    warningCount: checks.reduce((a, c) => a + c.warnings.length, 0),
    checks,
  };
}

export function computeSummary(modIr, validation) {
  const rows = [];
  const valFailed = !validation.passed;

  rows.push(
    modIr.texturesTotal === 0
      ? { feature: "Textures", status: "Not present", details: "No texture files found" }
      : (modIr.texturesFailed > 0
        ? { feature: "Textures", status: modIr.texturesConverted ? "Partially converted" : "Failed validation", details: `${modIr.texturesConverted}/${modIr.texturesTotal} PNG copied, ${modIr.texturesFailed} need PNG conversion` }
        : { feature: "Textures", status: "Converted", details: `${modIr.texturesConverted}/${modIr.texturesTotal} PNG textures preserved` })
  );

  const itemPar = modIr.items.filter((i) => i.supportLevel !== "supported").length;
  rows.push(!modIr.items.length
    ? { feature: "Items", status: "Not present", details: "No custom items defined" }
    : { feature: "Items", status: valFailed ? "Failed validation" : (itemPar ? "Partially converted" : "Converted"), details: `${modIr.items.length - itemPar} full, ${itemPar} partial` });

  const blkPar = modIr.blocks.filter((b) => b.supportLevel !== "supported").length;
  rows.push(!modIr.blocks.length
    ? { feature: "Blocks", status: "Not present", details: "No custom blocks defined" }
    : { feature: "Blocks", status: valFailed ? "Failed validation" : (blkPar ? "Partially converted" : "Converted"), details: `${modIr.blocks.length - blkPar} full, ${blkPar} partial` });

  const entPar = modIr.entities.filter((e) => e.supportLevel !== "supported").length;
  rows.push(!modIr.entities.length
    ? { feature: "Entities", status: "Not present", details: "No custom entities defined" }
    : { feature: "Entities", status: valFailed ? "Failed validation" : (entPar ? "Partially converted" : "Converted"), details: `${modIr.entities.length - entPar} full, ${entPar} partial` });

  const totalRec = modIr.recipes.length + modIr.brewingRecipes.length;
  rows.push(!totalRec
    ? { feature: "Recipes", status: "Not present", details: "No recipes defined" }
    : { feature: "Recipes", status: valFailed ? "Failed validation" : "Converted", details: `${modIr.recipes.length} JSON + ${modIr.brewingRecipes.length} brewing` });

  const totalAnim = modIr.animations.length + modIr.animationControllers.length;
  const animReview = modIr.animations.some((a) => a.requiresReview) || modIr.animationControllers.length > 0;
  rows.push(!totalAnim
    ? { feature: "Animations", status: "Not present", details: "No animations found" }
    : { feature: "Animations", status: animReview ? "Partially converted" : "Converted", details: `${modIr.animations.length} animation(s), ${modIr.animationControllers.length} controller(s)` });

  rows.push((modIr.soundFilesTotal === 0 && !modIr.sounds.length)
    ? { feature: "Sounds", status: "Not present", details: "No audio files found" }
    : { feature: "Sounds", status: modIr.soundFilesUnsupported ? "Partially converted" : "Converted", details: `${modIr.soundFilesConverted} OGG copied, ${modIr.soundFilesUnsupported} need transcode` });

  const scrReview = modIr.scriptHandlers.filter((h) => h.requiresReview).length;
  rows.push(!modIr.scriptHandlers.length
    ? { feature: "Scripts", status: "Not present", details: "No JS/TS scripts found" }
    : { feature: "Scripts", status: scrReview ? "Requires review" : "Converted", details: `${modIr.scriptHandlers.length} handler(s), ${scrReview} require review` });

  if (modIr.particlesTotal > 0) rows.push({ feature: "Particles", status: "Partially converted", details: "Metadata exported; custom ParticleProvider required" });
  if (modIr.uiDefinitionsTotal > 0) rows.push({ feature: "UI definitions", status: "Requires review", details: "Bedrock JSON UI needs Java Screen implementation" });

  return rows;
}
