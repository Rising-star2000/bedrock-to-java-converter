"""Fabric mod project generator (Gradle 8.8 compatible fabric-loom + Official Mojang Mappings)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import List

from converter.java_generator.common import (
    generate_block_properties_expr,
    generate_item_ctor_expr,
    write_common_sources_and_resources,
    write_json,
    write_text,
)
from converter.models import JavaModIR
from converter.version_adapters import VersionAdapter


_POTION_FIELD_MAP = {
    "minecraft:water": "Potions.WATER",
    "minecraft:awkward": "Potions.AWKWARD",
    "minecraft:mundane": "Potions.MUNDANE",
    "minecraft:thick": "Potions.THICK",
    "minecraft:swiftness": "Potions.SWIFTNESS",
    "minecraft:healing": "Potions.HEALING",
    "minecraft:strength": "Potions.STRENGTH",
    "minecraft:regeneration": "Potions.REGENERATION",
    "minecraft:poison": "Potions.POISON",
    "minecraft:night_vision": "Potions.NIGHT_VISION",
}


def _gen_build_gradle(mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    return f"""plugins {{
    id 'fabric-loom' version '{adapter.fabric_loom_version}'
    id 'maven-publish'
}}

version = project.mod_version
group = project.maven_group

base {{
    archivesName = project.archives_base_name
}}

repositories {{
    mavenCentral()
}}

dependencies {{
    minecraft "com.mojang:minecraft:${{project.minecraft_version}}"
    mappings loom.officialMojangMappings()
    modImplementation "net.fabricmc:fabric-loader:${{project.loader_version}}"
    modImplementation "net.fabricmc.fabric-api:fabric-api:${{project.fabric_version}}"
}}

processResources {{
    inputs.property "version", project.version
    filesMatching("fabric.mod.json") {{
        expand "version": project.version
    }}
}}

tasks.withType(JavaCompile).configureEach {{
    it.options.release = {adapter.java_version}
    it.options.encoding = 'UTF-8'
}}

java {{
    withSourcesJar()
    sourceCompatibility = JavaVersion.VERSION_{adapter.java_version}
    targetCompatibility = JavaVersion.VERSION_{adapter.java_version}
}}
"""


def _gen_settings_gradle(mod_ir: JavaModIR) -> str:
    return f"""pluginManagement {{
    repositories {{
        maven {{
            name = 'Fabric'
            url = 'https://maven.fabricmc.net/'
        }}
        mavenCentral()
        gradlePluginPortal()
    }}
}}

rootProject.name = '{mod_ir.mod_id}'
"""


def _gen_gradle_properties(mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    return f"""org.gradle.jvmargs=-Xmx2G
org.gradle.parallel=true

minecraft_version={adapter.mc_version}
loader_version={adapter.fabric_loader_version}
fabric_version={adapter.fabric_api_version}

mod_version={mod_ir.version}
maven_group={mod_ir.package_name}
archives_base_name={mod_ir.mod_id}
"""


def _gen_fabric_mod_json(mod_ir: JavaModIR, adapter: VersionAdapter) -> dict:
    return {
        "schemaVersion": 1,
        "id": mod_ir.mod_id,
        "version": "${version}",
        "name": mod_ir.display_name,
        "description": mod_ir.description,
        "authors": mod_ir.authors,
        "license": mod_ir.license,
        "icon": f"assets/{mod_ir.mod_id}/icon.png",
        "environment": "*",
        "entrypoints": {
            "main": [f"{mod_ir.package_name}.{mod_ir.main_class_name}"],
            "client": [f"{mod_ir.package_name}.client.{mod_ir.main_class_name}Client"],
        },
        "depends": {
            "fabricloader": f">={adapter.fabric_loader_version}",
            "minecraft": adapter.minecraft_dep_range_fabric,
            "java": f">={adapter.java_version}",
            "fabric-api": "*",
        },
    }


def _gen_main_class(mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    pkg = mod_ir.package_name
    imports = {
        "net.fabricmc.api.ModInitializer",
        "net.minecraft.core.Registry",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.network.chat.Component",
        "net.minecraft.resources.ResourceLocation",
        "net.minecraft.world.item.BlockItem",
        "net.minecraft.world.item.CreativeModeTab",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.item.Items",
        "net.minecraft.world.level.block.Block",
        "net.minecraft.world.level.block.SoundType",
        "net.minecraft.world.level.block.state.BlockBehaviour",
        "net.minecraft.world.level.material.MapColor",
        "org.slf4j.Logger",
        "org.slf4j.LoggerFactory",
    }

    block_fields: List[str] = []
    block_item_fields: List[str] = []
    item_fields: List[str] = []
    entity_fields: List[str] = []
    spawn_egg_fields: List[str] = []
    tab_entries: List[str] = []
    init_lines: List[str] = []

    for b in mod_ir.blocks:
        const = b.id.upper()
        props = generate_block_properties_expr(b)
        if b.requires_custom_class:
            imports.add(f"{pkg}.block.{b.class_name}")
            ctor = f"new {b.class_name}({props})"
        else:
            ctor = f"new Block({props})"
        block_fields.append(
            f'    public static final Block {const}_BLOCK = Registry.register(BuiltInRegistries.BLOCK, id("{b.id}"), {ctor});'
        )
        block_item_fields.append(
            f'    public static final Item {const}_ITEM = Registry.register(BuiltInRegistries.ITEM, id("{b.id}"), new BlockItem({const}_BLOCK, new Item.Properties()));'
        )
        tab_entries.append(f"            output.accept({const}_ITEM);")

    for i in mod_ir.items:
        const = i.id.upper()
        if i.requires_custom_class:
            imports.add(f"{pkg}.item.{i.class_name}")
        if i.item_kind in {"sword", "pickaxe", "axe", "shovel", "hoe"}:
            imports.update({
                "net.minecraft.world.item.Tiers",
                f"net.minecraft.world.item.{i.item_kind.capitalize()}Item",
            })
        if i.item_kind == "armor":
            imports.update({
                "net.minecraft.world.item.ArmorItem",
                "net.minecraft.world.item.ArmorMaterials",
            })
        if i.item_kind == "food" or i.food_nutrition > 0:
            imports.add("net.minecraft.world.food.FoodProperties")
        if i.rarity:
            imports.add("net.minecraft.world.item.Rarity")
        ctor = generate_item_ctor_expr(i, pkg, adapter)
        item_fields.append(
            f'    public static final Item {const} = Registry.register(BuiltInRegistries.ITEM, id("{i.id}"), {ctor});'
        )
        tab_entries.append(f"            output.accept({const});")

    if mod_ir.entities:
        imports.update({
            "net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry",
            "net.minecraft.world.entity.EntityType",
            "net.minecraft.world.entity.MobCategory",
            "net.minecraft.world.item.SpawnEggItem",
        })
        for e in mod_ir.entities:
            const = e.id.upper()
            imports.add(f"{pkg}.entity.{e.class_name}")
            entity_fields.append(
                f'    public static final EntityType<{e.class_name}> {const}_ENTITY = Registry.register(\n'
                f'        BuiltInRegistries.ENTITY_TYPE, id("{e.id}"),\n'
                f'        EntityType.Builder.of({e.class_name}::new, MobCategory.{e.mob_category})\n'
                f'            .sized({e.width:.2f}F, {e.height:.2f}F)\n'
                f'            .build("{e.id}")\n'
                f'    );'
            )
            spawn_egg_fields.append(
                f'    public static final Item {const}_SPAWN_EGG = Registry.register(\n'
                f'        BuiltInRegistries.ITEM, id("{e.id}_spawn_egg"),\n'
                f'        new SpawnEggItem({const}_ENTITY, 0x{e.egg_primary_color:06X}, 0x{e.egg_secondary_color:06X}, new Item.Properties())\n'
                f'    );'
            )
            tab_entries.append(f"            output.accept({const}_SPAWN_EGG);")
            init_lines.append(
                f"        FabricDefaultAttributeRegistry.register({const}_ENTITY, {e.class_name}.createAttributes());"
            )
            if e.spawn_rule:
                imports.update({
                    "net.fabricmc.fabric.api.biome.v1.BiomeModifications",
                    "net.fabricmc.fabric.api.biome.v1.BiomeSelectors",
                    "net.minecraft.tags.TagKey",
                })
                bns, bpath = e.spawn_rule.biome_tag.split(":", 1)
                init_lines.append(
                    f"        BiomeModifications.addSpawn(\n"
                    f'            BiomeSelectors.tag(TagKey.create(Registries.BIOME, {adapter.rl(bns, bpath)})),\n'
                    f"            MobCategory.{e.mob_category},\n"
                    f"            {const}_ENTITY,\n"
                    f"            {e.spawn_rule.weight}, {e.spawn_rule.min_group_size}, {e.spawn_rule.max_group_size}\n"
                    f"        );"
                )

    if mod_ir.brewing_recipes and adapter.mc_version.startswith("1.21"):
        imports.update({
            "net.fabricmc.fabric.api.registry.FabricBrewingRecipeRegistryBuilder",
            "net.minecraft.world.item.alchemy.Potions",
            "net.minecraft.world.item.crafting.Ingredient",
        })
        brew_lines: List[str] = []
        for br in mod_ir.brewing_recipes:
            inp_p = _POTION_FIELD_MAP.get(br.input_potion, "Potions.AWKWARD")
            out_p = _POTION_FIELD_MAP.get(br.output_potion, "Potions.SWIFTNESS")
            ing_item = br.ingredient_item.split(":", 1)[-1].upper()
            if br.ingredient_item.startswith(f"{mod_ir.mod_id}:") and any(it.id.upper() == ing_item for it in mod_ir.items):
                ing_expr = ing_item
            else:
                ing_expr = f"BuiltInRegistries.ITEM.get({adapter.rl(*br.ingredient_item.split(':', 1))})" if ":" in br.ingredient_item else "Items.SUGAR"
            brew_lines.append(
                f"            builder.registerPotionRecipe({inp_p}, Ingredient.of({ing_expr}), {out_p});"
            )
        init_lines.append(
            "        FabricBrewingRecipeRegistryBuilder.BUILD.register(builder -> {\n"
            + "\n".join(brew_lines)
            + "\n        });"
        )

    # Wire script event handlers via Fabric API callbacks
    if mod_ir.script_handlers:
        has_use = any(h.event_name == "itemUse" for h in mod_ir.script_handlers)
        has_break = any(h.event_name == "playerBreakBlock" for h in mod_ir.script_handlers)
        has_tick = any(h.timing in ("interval", "timeout") for h in mod_ir.script_handlers)
        if has_use:
            imports.update({
                "net.fabricmc.fabric.api.event.player.UseItemCallback",
                "net.minecraft.world.InteractionResultHolder",
            })
            for h in mod_ir.script_handlers:
                if h.event_name == "itemUse":
                    mname = "".join(c if c.isalnum() or c == "_" else "_" for c in h.id).lower()
                    init_lines.append(
                        "        UseItemCallback.EVENT.register((player, world, hand) -> {\n"
                        "            if (!world.isClientSide() && world.getServer() != null) {\n"
                        f"                ModScriptEvents.{mname}(world.getServer(), player);\n"
                        "            }\n"
                        "            return InteractionResultHolder.pass(player.getItemInHand(hand));\n"
                        "        });"
                    )
        if has_break:
            imports.add("net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents")
            for h in mod_ir.script_handlers:
                if h.event_name == "playerBreakBlock":
                    mname = "".join(c if c.isalnum() or c == "_" else "_" for c in h.id).lower()
                    init_lines.append(
                        "        PlayerBlockBreakEvents.AFTER.register((world, player, pos, state, blockEntity) -> {\n"
                        "            if (!world.isClientSide() && world.getServer() != null) {\n"
                        f"                ModScriptEvents.{mname}(world.getServer(), player);\n"
                        "            }\n"
                        "        });"
                    )
        if has_tick:
            imports.add("net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents")
            init_lines.append("        final int[] tickCounter = {0};")
            for h in mod_ir.script_handlers:
                if h.timing == "interval":
                    mname = "".join(c if c.isalnum() or c == "_" else "_" for c in h.id).lower()
                    init_lines.append(
                        "        ServerTickEvents.END_SERVER_TICK.register(server -> {\n"
                        f"            if (++tickCounter[0] % {h.interval_ticks} == 0) {{\n"
                        f"                ModScriptEvents.{mname}(server, null);\n"
                        "            }\n"
                        "        });"
                    )

    icon_expr = (
        f"new ItemStack({mod_ir.items[0].id.upper()})"
        if mod_ir.items
        else (f"new ItemStack({mod_ir.blocks[0].id.upper()}_ITEM)" if mod_ir.blocks else "new ItemStack(Items.GRASS_BLOCK)")
    )

    tab_block = f"""    public static final CreativeModeTab MOD_TAB = Registry.register(
        BuiltInRegistries.CREATIVE_MODE_TAB,
        id("main_tab"),
        CreativeModeTab.builder(CreativeModeTab.Row.TOP, 0)
            .title(Component.translatable("itemGroup.{mod_ir.mod_id}"))
            .icon(() -> {icon_expr})
            .displayItems((parameters, output) -> {{
{chr(10).join(tab_entries)}
            }})
            .build()
    );"""

    rl_body = adapter.rl_expr("MOD_ID", "path")
    imports_str = "\n".join(f"import {i};" for i in sorted(imports))
    fields_sections = "\n\n".join(
        section for section in (
            "\n".join(block_fields + block_item_fields),
            "\n".join(entity_fields),
            "\n".join(item_fields),
            "\n".join(spawn_egg_fields),
            tab_block,
        ) if section.strip()
    )
    init_body = "\n".join(init_lines)

    return f"""package {pkg};

{imports_str}

public class {mod_ir.main_class_name} implements ModInitializer {{
    public static final String MOD_ID = "{mod_ir.mod_id}";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

{fields_sections}

    @Override
    public void onInitialize() {{
{init_body}
        LOGGER.info("Loaded converted Bedrock addon: {{}} ({{}})", "{mod_ir.display_name}", MOD_ID);
    }}

    public static ResourceLocation id(String path) {{
        return {rl_body};
    }}
}}
"""


def _gen_client_class(mod_ir: JavaModIR) -> str:
    pkg = mod_ir.package_name
    imports = {
        "net.fabricmc.api.ClientModInitializer",
    }
    body_lines: List[str] = []

    non_solid_blocks = [b for b in mod_ir.blocks if b.render_layer != "solid"]
    if non_solid_blocks:
        imports.update({
            "net.fabricmc.fabric.api.blockrenderlayer.v1.BlockRenderLayerMap",
            "net.minecraft.client.renderer.RenderType",
            f"{pkg}.{mod_ir.main_class_name}",
        })
        for b in non_solid_blocks:
            rt = "RenderType.cutout()" if b.render_layer == "cutout" else "RenderType.translucent()"
            body_lines.append(
                f"        BlockRenderLayerMap.INSTANCE.putBlock({mod_ir.main_class_name}.{b.id.upper()}_BLOCK, {rt});"
            )

    if mod_ir.entities:
        imports.update({
            "net.fabricmc.fabric.api.client.rendering.v1.EntityModelLayerRegistry",
            "net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry",
            f"{pkg}.{mod_ir.main_class_name}",
        })
        for e in mod_ir.entities:
            imports.add(f"{pkg}.client.model.{e.model_class_name}")
            imports.add(f"{pkg}.client.renderer.{e.renderer_class_name}")
            body_lines.append(
                f"        EntityModelLayerRegistry.registerModelLayer({e.model_class_name}.LAYER_LOCATION, {e.model_class_name}::createBodyLayer);"
            )
            body_lines.append(
                f"        EntityRendererRegistry.register({mod_ir.main_class_name}.{e.id.upper()}_ENTITY, {e.renderer_class_name}::new);"
            )

    imports_str = "\n".join(f"import {i};" for i in sorted(imports))
    body_str = "\n".join(body_lines) or "        // No custom client renderers required."

    return f"""package {pkg}.client;

{imports_str}

public class {mod_ir.main_class_name}Client implements ClientModInitializer {{
    @Override
    public void onInitializeClient() {{
{body_str}
    }}
}}
"""


def generate_fabric_project(mod_ir: JavaModIR, output_dir: Path, adapter: VersionAdapter) -> Path:
    """Generate a complete, compilable Fabric Gradle project."""
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    write_text(output_dir / "build.gradle", _gen_build_gradle(mod_ir, adapter))
    write_text(output_dir / "settings.gradle", _gen_settings_gradle(mod_ir))
    write_text(output_dir / "gradle.properties", _gen_gradle_properties(mod_ir, adapter))
    write_json(output_dir / "src" / "main" / "resources" / "fabric.mod.json", _gen_fabric_mod_json(mod_ir, adapter))

    java_root = output_dir / "src" / "main" / "java" / Path(*mod_ir.package_name.split("."))
    write_text(java_root / f"{mod_ir.main_class_name}.java", _gen_main_class(mod_ir, adapter))
    write_text(java_root / "client" / f"{mod_ir.main_class_name}Client.java", _gen_client_class(mod_ir))

    write_common_sources_and_resources(mod_ir, output_dir, adapter)
    return output_dir
