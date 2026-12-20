/**
 * 17-category Bedrock addon feature detector (parity with Python detector.py).
 */

export const SUPPORTED_ITEM_COMPONENTS = new Set([
  "minecraft:icon", "minecraft:display_name", "minecraft:lore",
  "minecraft:max_stack_size", "minecraft:durability", "minecraft:food",
  "minecraft:damage", "minecraft:digger", "minecraft:wearable",
  "minecraft:armor", "minecraft:hand_equipped", "minecraft:foil", "minecraft:glint",
  "minecraft:rarity", "minecraft:entity_placer", "minecraft:block_placer",
]);

export const PARTIAL_ITEM_COMPONENTS = {
  "minecraft:on_use": "Generates custom Item subclass use() stub for review",
  "minecraft:custom_components": "Custom JS component requires manual Java logic",
  "minecraft:use_modifiers": "Mapped partially to use duration metadata",
  "minecraft:cooldown": "Logged with ItemCooldowns implementation hint",
  "minecraft:enchantable": "Mapped via standard tool/armor class defaults",
};

export const SUPPORTED_BLOCK_COMPONENTS = new Set([
  "minecraft:destructible_by_mining", "minecraft:destructible_by_explosion",
  "minecraft:collision_box", "minecraft:selection_box",
  "minecraft:light_emission", "minecraft:light_dampening",
  "minecraft:material_instances", "minecraft:geometry",
  "minecraft:loot", "minecraft:map_color", "minecraft:unit_cube",
]);

export const PARTIAL_BLOCK_COMPONENTS = {
  "minecraft:on_interact": "Generates custom Block subclass with useWithoutItem/use override",
  "minecraft:custom_components": "Custom JS block component requires manual Java logic",
  "minecraft:transformation": "Rotation/translation noted in conversion report",
  "minecraft:placement_filter": "Generates review note for canSurvive override",
  "minecraft:flammable": "Logged with flammability note",
};

export const SUPPORTED_ENTITY_COMPONENTS = new Set([
  "minecraft:health", "minecraft:movement", "minecraft:attack",
  "minecraft:follow_range", "minecraft:knockback_resistance",
  "minecraft:collision_box", "minecraft:scale", "minecraft:type_family",
  "minecraft:navigation.walk", "minecraft:navigation.fly", "minecraft:navigation.swim",
  "minecraft:loot", "minecraft:equipment",
  "minecraft:behavior.float", "minecraft:behavior.melee_attack",
  "minecraft:behavior.random_stroll", "minecraft:behavior.look_at_player",
  "minecraft:behavior.random_look_around", "minecraft:behavior.panic",
  "minecraft:behavior.tempt", "minecraft:behavior.nearest_attackable_target",
  "minecraft:behavior.hurt_by_target", "minecraft:behavior.leap_at_target",
  "minecraft:behavior.avoid_mob_type", "minecraft:behavior.breed",
  "minecraft:behavior.follow_parent", "minecraft:physics",
  "minecraft:pushable", "minecraft:movement.basic", "minecraft:jump.static",
]);

export const PARTIAL_ENTITY_COMPONENTS = {
  "minecraft:rideable": "Right-click riding/sitting enabled via mobInteract(); custom seat offsets need review",
  "minecraft:tameable": "Requires TamableAnimal subclass review",
  "minecraft:spell_effects": "Custom effect application noted in report",
  "minecraft:shooter": "RangedAttackGoal template note emitted",
  "minecraft:behavior.ranged_attack": "Requires RangedAttackMob interface implementation",
  "minecraft:boss": "Requires ServerBossEvent setup",
  "minecraft:variant": "Variant SynchedEntityData template note emitted",
  "minecraft:mark_variant": "Variant SynchedEntityData template note emitted",
};

function classifyComponents(comps, supportedSet, partialMap) {
  const findings = [];
  let level = "supported";
  for (const name of Object.keys(comps || {}).sort()) {
    if (supportedSet.has(name)) {
      findings.push({ name, status: "supported", note: "Supported" });
    } else if (partialMap[name]) {
      findings.push({ name, status: "partial", note: partialMap[name] });
      level = "partial";
    } else {
      findings.push({ name, status: "unsupported", note: `No automatic Java equivalent for '${name}'` });
      level = "partial";
    }
  }
  return [level, findings];
}

function tally(category, entries) {
  return {
    category,
    count: entries.length,
    supported: entries.filter((e) => e.supportLevel === "supported").length,
    partial: entries.filter((e) => e.supportLevel === "partial").length,
    unsupported: entries.filter((e) => e.supportLevel === "unsupported").length,
    entries,
  };
}

function stem(rel) {
  const b = rel.split("/").pop() || rel;
  const i = b.lastIndexOf(".");
  return i > 0 ? b.slice(0, i) : b;
}

export function detectFeatures(addon) {
  const categories = [];

  categories.push(tally("Behavior Packs", addon.behaviorPacks.map((p) => ({ identifier: p.name, sourcePath: p.manifestPath, supportLevel: "supported", components: [] }))));
  categories.push(tally("Resource Packs", addon.resourcePacks.map((p) => ({ identifier: p.name, sourcePath: p.manifestPath, supportLevel: "supported", components: [] }))));

  categories.push(tally("Entity definitions", addon.bpEntities.map((a) => {
    const ent = a.data?.["minecraft:entity"] || {};
    const id = ent.description?.identifier || stem(a.relPath);
    const [lvl, comps] = classifyComponents(ent.components, SUPPORTED_ENTITY_COMPONENTS, PARTIAL_ENTITY_COMPONENTS);
    return { identifier: id, sourcePath: a.relPath, supportLevel: lvl, components: comps };
  })));

  categories.push(tally("Block definitions", addon.bpBlocks.map((a) => {
    const blk = a.data?.["minecraft:block"] || {};
    const id = blk.description?.identifier || stem(a.relPath);
    const [lvl, comps] = classifyComponents(blk.components, SUPPORTED_BLOCK_COMPONENTS, PARTIAL_BLOCK_COMPONENTS);
    return { identifier: id, sourcePath: a.relPath, supportLevel: lvl, components: comps };
  })));

  categories.push(tally("Item definitions", addon.bpItems.map((a) => {
    const itm = a.data?.["minecraft:item"] || {};
    const id = itm.description?.identifier || stem(a.relPath);
    const [lvl, comps] = classifyComponents(itm.components, SUPPORTED_ITEM_COMPONENTS, PARTIAL_ITEM_COMPONENTS);
    return { identifier: id, sourcePath: a.relPath, supportLevel: lvl, components: comps };
  })));

  const supRecipes = new Set([
    "minecraft:recipe_shaped", "minecraft:recipe_shapeless",
    "minecraft:recipe_furnace", "minecraft:recipe_smithing_transform",
    "minecraft:recipe_brewing_mix",
  ]);
  categories.push(tally("Recipes", addon.recipes.map((a) => {
    const key = Object.keys(a.data || {}).find((k) => k.startsWith("minecraft:recipe_")) || "unknown";
    const id = a.data?.[key]?.description?.identifier || stem(a.relPath);
    const lvl = supRecipes.has(key) ? "supported" : "unsupported";
    return { identifier: id, sourcePath: a.relPath, supportLevel: lvl, components: [{ name: key, status: lvl, note: key }] };
  })));

  categories.push(tally("Loot tables", addon.lootTables.map((a) => ({ identifier: a.relPath, sourcePath: a.relPath, supportLevel: "supported", components: [] }))));
  categories.push(tally("Spawn rules", addon.spawnRules.map((a) => ({ identifier: a.data?.["minecraft:spawn_rules"]?.description?.identifier || stem(a.relPath), sourcePath: a.relPath, supportLevel: "supported", components: [] }))));
  categories.push(tally("Functions", addon.functions.map((a) => ({ identifier: stem(a.relPath), sourcePath: a.relPath, supportLevel: "partial", components: [] }))));

  const acEntries = [];
  for (const a of addon.animationControllers) {
    for (const id of Object.keys(a.data?.animation_controllers || {})) {
      acEntries.push({ identifier: id, sourcePath: a.relPath, supportLevel: "partial", components: [] });
    }
  }
  categories.push(tally("Animation controllers", acEntries));

  const animEntries = [];
  for (const a of addon.animations) {
    for (const id of Object.keys(a.data?.animations || {})) {
      animEntries.push({ identifier: id, sourcePath: a.relPath, supportLevel: "partial", components: [] });
    }
  }
  categories.push(tally("Entity animations", animEntries));

  categories.push(tally("Textures", addon.textures.map((t) => ({ identifier: t.relPath, sourcePath: t.relPath, supportLevel: t.relPath.toLowerCase().endsWith(".png") ? "supported" : "partial", components: [] }))));

  const modelEntries = [];
  for (const a of addon.models) {
    if (Array.isArray(a.data?.["minecraft:geometry"])) {
      for (const g of a.data["minecraft:geometry"]) {
        modelEntries.push({ identifier: g?.description?.identifier || stem(a.relPath), sourcePath: a.relPath, supportLevel: "supported", components: [] });
      }
    } else if (a.data && typeof a.data === "object") {
      for (const k of Object.keys(a.data).filter((k) => k.startsWith("geometry."))) {
        modelEntries.push({ identifier: k, sourcePath: a.relPath, supportLevel: "supported", components: [] });
      }
    }
  }
  categories.push(tally("Models", modelEntries));

  categories.push(tally("Sounds", addon.soundFiles.map((s) => ({ identifier: s.relPath, sourcePath: s.relPath, supportLevel: s.relPath.toLowerCase().endsWith(".ogg") ? "supported" : "partial", components: [] }))));
  categories.push(tally("Particles", addon.particles.map((a) => ({ identifier: a.data?.particle_effect?.description?.identifier || stem(a.relPath), sourcePath: a.relPath, supportLevel: "partial", components: [] }))));
  categories.push(tally("UI definitions", addon.uiDefinitions.map((a) => ({ identifier: stem(a.relPath), sourcePath: a.relPath, supportLevel: "unsupported", components: [] }))));
  categories.push(tally("Scripts", addon.scripts.map((a) => ({ identifier: a.relPath.split("/").pop(), sourcePath: a.relPath, supportLevel: "partial", components: [] }))));

  return {
    modId: addon.modId,
    displayName: addon.displayName,
    version: addon.version,
    description: addon.description,
    authors: addon.authors,
    totalAssets: categories.reduce((acc, c) => acc + c.count, 0),
    categories,
    parseErrors: addon.parseErrors,
  };
}
