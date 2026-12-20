"""NeoForge mod project generator (ModDevGradle + Official Mojang Mappings)."""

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
    id 'java-library'
    id 'net.neoforged.moddev' version '{adapter.neoforge_plugin_version}'
}}

version = '{mod_ir.version}'
group = '{mod_ir.package_name}'

base {{
    archivesName = '{mod_ir.mod_id}'
}}

java.toolchain.languageVersion = JavaLanguageVersion.of({adapter.java_version})

neoForge {{
    version = '{adapter.neoforge_version}'
    mods {{
        "{mod_ir.mod_id}" {{
            sourceSet(sourceSets.main)
        }}
    }}
}}

tasks.withType(JavaCompile).configureEach {{
    options.encoding = 'UTF-8'
}}
"""


def _gen_settings_gradle(mod_ir: JavaModIR) -> str:
    return f"""pluginManagement {{
    repositories {{
        gradlePluginPortal()
        maven {{ url = 'https://maven.neoforged.net/releases' }}
    }}
}}

rootProject.name = '{mod_ir.mod_id}'
"""


def _gen_mods_toml(mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    authors = ", ".join(mod_ir.authors)
    desc = mod_ir.description.replace("'''", "'")
    return f'''modLoader="javafml"
loaderVersion="{adapter.neoforge_loader_range}"
license="{mod_ir.license}"

[[mods]]
modId="{mod_ir.mod_id}"
version="{mod_ir.version}"
displayName="{mod_ir.display_name}"
authors="{authors}"
description=\'\'\'{desc}\'\'\'

[[dependencies.{mod_ir.mod_id}]]
    modId="neoforge"
    type="required"
    versionRange="{adapter.neoforge_version_range}"
    ordering="NONE"
    side="BOTH"

[[dependencies.{mod_ir.mod_id}]]
    modId="minecraft"
    type="required"
    versionRange="{adapter.minecraft_dep_range_neoforge}"
    ordering="NONE"
    side="BOTH"
'''


def _gen_main_class(mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    pkg = mod_ir.package_name
    imports = {
        "com.mojang.logging.LogUtils",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.network.chat.Component",
        "net.minecraft.resources.ResourceLocation",
        "net.minecraft.world.item.BlockItem",
        "net.minecraft.world.item.CreativeModeTab",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.item.Items",
        "net.minecraft.world.level.block.Block",
        "net.minecraft.world.level.block.SoundType",
        "net.minecraft.world.level.block.state.BlockBehaviour",
        "net.minecraft.world.level.material.MapColor",
        "net.neoforged.bus.api.IEventBus",
        "net.neoforged.fml.common.Mod",
        "net.neoforged.neoforge.registries.DeferredBlock",
        "net.neoforged.neoforge.registries.DeferredHolder",
        "net.neoforged.neoforge.registries.DeferredItem",
        "net.neoforged.neoforge.registries.DeferredRegister",
        "org.slf4j.Logger",
    }

    block_fields: List[str] = []
    item_fields: List[str] = []
    entity_fields: List[str] = []
    spawn_egg_fields: List[str] = []
    tab_entries: List[str] = []
    mod_bus_lines: List[str] = []
    attr_lines: List[str] = []

    for b in mod_ir.blocks:
        const = b.id.upper()
        props = generate_block_properties_expr(b)
        if b.requires_custom_class:
            imports.add(f"{pkg}.block.{b.class_name}")
            block_fields.append(
                f'    public static final DeferredBlock<Block> {const}_BLOCK = BLOCKS.register("{b.id}", () -> new {b.class_name}({props}));'
            )
        else:
            block_fields.append(
                f'    public static final DeferredBlock<Block> {const}_BLOCK = BLOCKS.registerSimpleBlock("{b.id}", {props});'
            )
        item_fields.append(
            f'    public static final DeferredItem<BlockItem> {const}_ITEM = ITEMS.registerSimpleBlockItem("{b.id}", {const}_BLOCK);'
        )
        tab_entries.append(f"                output.accept({const}_ITEM.get());")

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
        ctor = generate_item_ctor_expr(i, pkg, adapter, ref_suffix=".get()")
        item_fields.append(
            f'    public static final DeferredItem<Item> {const} = ITEMS.register("{i.id}", () -> {ctor});'
        )
        tab_entries.append(f"                output.accept({const}.get());")

    if mod_ir.entities:
        imports.update({
            "net.minecraft.world.entity.EntityType",
            "net.minecraft.world.entity.MobCategory",
            "net.neoforged.neoforge.common.DeferredSpawnEggItem",
            "net.neoforged.neoforge.event.entity.EntityAttributeCreationEvent",
        })
        entity_reg = f'    public static final DeferredRegister<EntityType<?>> ENTITIES = DeferredRegister.create(Registries.ENTITY_TYPE, MOD_ID);'
        entity_fields.append(entity_reg)
        for e in mod_ir.entities:
            const = e.id.upper()
            imports.add(f"{pkg}.entity.{e.class_name}")
            entity_fields.append(
                f'    public static final DeferredHolder<EntityType<?>, EntityType<{e.class_name}>> {const}_ENTITY = ENTITIES.register("{e.id}",\n'
                f'        () -> EntityType.Builder.of({e.class_name}::new, MobCategory.{e.mob_category})\n'
                f'            .sized({e.width:.2f}F, {e.height:.2f}F).build("{e.id}"));'
            )
            spawn_egg_fields.append(
                f'    public static final DeferredItem<Item> {const}_SPAWN_EGG = ITEMS.register("{e.id}_spawn_egg",\n'
                f'        () -> new DeferredSpawnEggItem({const}_ENTITY, 0x{e.egg_primary_color:06X}, 0x{e.egg_secondary_color:06X}, new Item.Properties()));'
            )
            tab_entries.append(f"                output.accept({const}_SPAWN_EGG.get());")
            attr_lines.append(
                f"        event.put({const}_ENTITY.get(), {e.class_name}.createAttributes().build());"
            )
        mod_bus_lines.append("        ENTITIES.register(modEventBus);")
        mod_bus_lines.append("        modEventBus.addListener(this::registerAttributes);")

    game_bus_methods: List[str] = []
    game_bus_needed = False

    if mod_ir.brewing_recipes and adapter.mc_version.startswith("1.21"):
        game_bus_needed = True
        imports.update({
            "net.minecraft.core.registries.BuiltInRegistries",
            "net.minecraft.world.item.alchemy.Potions",
            "net.neoforged.bus.api.SubscribeEvent",
            "net.neoforged.neoforge.event.brewing.RegisterBrewingRecipesEvent",
        })
        brew_lines: List[str] = []
        for br in mod_ir.brewing_recipes:
            inp_p = _POTION_FIELD_MAP.get(br.input_potion, "Potions.AWKWARD")
            out_p = _POTION_FIELD_MAP.get(br.output_potion, "Potions.SWIFTNESS")
            ing_item = br.ingredient_item.split(":", 1)[-1].upper()
            if br.ingredient_item.startswith(f"{mod_ir.mod_id}:") and any(it.id.upper() == ing_item for it in mod_ir.items):
                ing_expr = f"{ing_item}.get()"
            else:
                ing_expr = (
                    f"BuiltInRegistries.ITEM.get({adapter.rl(*br.ingredient_item.split(':', 1))})"
                    if ":" in br.ingredient_item
                    else "Items.SUGAR"
                )
            brew_lines.append(f"        event.getBuilder().addMix({inp_p}, {ing_expr}, {out_p});")
        game_bus_methods.append(
            "    @SubscribeEvent\n"
            "    public void onRegisterBrewing(RegisterBrewingRecipesEvent event) {\n"
            + "\n".join(brew_lines)
            + "\n    }"
        )

    if mod_ir.script_handlers:
        has_use = any(h.event_name == "itemUse" for h in mod_ir.script_handlers)
        has_break = any(h.event_name == "playerBreakBlock" for h in mod_ir.script_handlers)
        has_interval = any(h.timing == "interval" for h in mod_ir.script_handlers)
        if has_use or has_break or has_interval:
            game_bus_needed = True
            imports.add("net.neoforged.bus.api.SubscribeEvent")
        if has_use:
            imports.add("net.neoforged.neoforge.event.entity.player.PlayerInteractEvent")
            calls = "\n".join(
                f"            ModScriptEvents.{''.join(c if c.isalnum() or c == '_' else '_' for c in h.id).lower()}(event.getEntity().getServer(), event.getEntity());"
                for h in mod_ir.script_handlers if h.event_name == "itemUse"
            )
            game_bus_methods.append(
                "    @SubscribeEvent\n"
                "    public void onScriptItemUse(PlayerInteractEvent.RightClickItem event) {\n"
                "        if (!event.getLevel().isClientSide() && event.getEntity().getServer() != null) {\n"
                f"{calls}\n"
                "        }\n"
                "    }"
            )
        if has_break:
            imports.update({
                "net.minecraft.world.entity.player.Player",
                "net.neoforged.neoforge.event.level.BlockEvent",
            })
            calls = "\n".join(
                f"            ModScriptEvents.{''.join(c if c.isalnum() or c == '_' else '_' for c in h.id).lower()}(player.getServer(), player);"
                for h in mod_ir.script_handlers if h.event_name == "playerBreakBlock"
            )
            game_bus_methods.append(
                "    @SubscribeEvent\n"
                "    public void onScriptBlockBreak(BlockEvent.BreakEvent event) {\n"
                "        Player player = event.getPlayer();\n"
                "        if (player != null && !player.level().isClientSide() && player.getServer() != null) {\n"
                f"{calls}\n"
                "        }\n"
                "    }"
            )
        if has_interval:
            imports.add("net.neoforged.neoforge.event.tick.ServerTickEvent")
            tick_field = "    private int scriptTickCounter = 0;\n"
            calls = "\n".join(
                f"        if (scriptTickCounter % {h.interval_ticks} == 0) {{ ModScriptEvents.{''.join(c if c.isalnum() or c == '_' else '_' for c in h.id).lower()}(event.getServer(), null); }}"
                for h in mod_ir.script_handlers if h.timing == "interval"
            )
            game_bus_methods.append(
                "    @SubscribeEvent\n"
                "    public void onScriptServerTick(ServerTickEvent.Post event) {\n"
                "        scriptTickCounter++;\n"
                f"{calls}\n"
                "    }"
            )
        else:
            tick_field = ""
    else:
        tick_field = ""

    if game_bus_needed:
        imports.add("net.neoforged.neoforge.common.NeoForge")
        mod_bus_lines.append("        NeoForge.EVENT_BUS.register(this);")

    icon_expr = (
        f"{mod_ir.items[0].id.upper()}.get().getDefaultInstance()"
        if mod_ir.items
        else (f"{mod_ir.blocks[0].id.upper()}_ITEM.get().getDefaultInstance()" if mod_ir.blocks else "Items.GRASS_BLOCK.getDefaultInstance()")
    )

    tab_block = f"""    public static final DeferredHolder<CreativeModeTab, CreativeModeTab> MOD_TAB = CREATIVE_MODE_TABS.register("main_tab", () -> CreativeModeTab.builder()
            .title(Component.translatable("itemGroup.{mod_ir.mod_id}"))
            .icon(() -> {icon_expr})
            .displayItems((parameters, output) -> {{
{chr(10).join(tab_entries)}
            }}).build());"""

    attr_method = ""
    if attr_lines:
        attr_method = (
            "\n    private void registerAttributes(EntityAttributeCreationEvent event) {\n"
            + "\n".join(attr_lines)
            + "\n    }\n"
        )

    game_bus_block = ("\n" + "\n\n".join(game_bus_methods) + "\n") if game_bus_methods else ""

    rl_body = adapter.rl_expr("MOD_ID", "path")
    imports_str = "\n".join(f"import {i};" for i in sorted(imports))

    return f"""package {pkg};

{imports_str}

@Mod({mod_ir.main_class_name}.MOD_ID)
public class {mod_ir.main_class_name} {{
    public static final String MOD_ID = "{mod_ir.mod_id}";
    public static final Logger LOGGER = LogUtils.getLogger();

    public static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(MOD_ID);
    public static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(MOD_ID);
    public static final DeferredRegister<CreativeModeTab> CREATIVE_MODE_TABS = DeferredRegister.create(Registries.CREATIVE_MODE_TAB, MOD_ID);

{tick_field}{chr(10).join(block_fields)}
{chr(10).join(entity_fields)}
{chr(10).join(item_fields)}
{chr(10).join(spawn_egg_fields)}
{tab_block}

    public {mod_ir.main_class_name}(IEventBus modEventBus) {{
        BLOCKS.register(modEventBus);
        ITEMS.register(modEventBus);
        CREATIVE_MODE_TABS.register(modEventBus);
{chr(10).join(mod_bus_lines)}
        LOGGER.info("Loaded converted Bedrock addon: {{}} ({{}})", "{mod_ir.display_name}", MOD_ID);
    }}
{attr_method}{game_bus_block}
    public static ResourceLocation id(String path) {{
        return {rl_body};
    }}
}}
"""


def _gen_client_class(mod_ir: JavaModIR) -> str:
    pkg = mod_ir.package_name
    imports = {
        f"{pkg}.{mod_ir.main_class_name}",
        "net.neoforged.api.distmarker.Dist",
        "net.neoforged.bus.api.SubscribeEvent",
        "net.neoforged.fml.common.EventBusSubscriber",
        "net.neoforged.neoforge.client.event.EntityRenderersEvent",
    }
    layer_lines: List[str] = []
    renderer_lines: List[str] = []
    for e in mod_ir.entities:
        imports.add(f"{pkg}.client.model.{e.model_class_name}")
        imports.add(f"{pkg}.client.renderer.{e.renderer_class_name}")
        layer_lines.append(
            f"        event.registerLayerDefinition({e.model_class_name}.LAYER_LOCATION, {e.model_class_name}::createBodyLayer);"
        )
        renderer_lines.append(
            f"        event.registerEntityRenderer({mod_ir.main_class_name}.{e.id.upper()}_ENTITY.get(), {e.renderer_class_name}::new);"
        )
    imports_str = "\n".join(f"import {i};" for i in sorted(imports))
    return f"""package {pkg}.client;

{imports_str}

@EventBusSubscriber(modid = {mod_ir.main_class_name}.MOD_ID, bus = EventBusSubscriber.Bus.MOD, value = Dist.CLIENT)
public class {mod_ir.main_class_name}Client {{
    @SubscribeEvent
    public static void registerLayers(EntityRenderersEvent.RegisterLayerDefinitions event) {{
{chr(10).join(layer_lines)}
    }}

    @SubscribeEvent
    public static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {{
{chr(10).join(renderer_lines)}
    }}
}}
"""


def generate_neoforge_project(mod_ir: JavaModIR, output_dir: Path, adapter: VersionAdapter) -> Path:
    """Generate a complete NeoForge Gradle project (ModDevGradle)."""
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    write_text(output_dir / "build.gradle", _gen_build_gradle(mod_ir, adapter))
    write_text(output_dir / "settings.gradle", _gen_settings_gradle(mod_ir))
    write_text(output_dir / "gradle.properties", "org.gradle.jvmargs=-Xmx2G\norg.gradle.parallel=true\n")
    write_text(
        output_dir / "src" / "main" / "resources" / "META-INF" / "neoforge.mods.toml",
        _gen_mods_toml(mod_ir, adapter),
    )

    # NeoForge biome modifier JSONs for entity spawn rules
    for e in mod_ir.entities:
        if e.spawn_rule:
            write_json(
                output_dir / "src" / "main" / "resources" / "data" / mod_ir.mod_id / "neoforge" / "biome_modifier" / f"{e.id}_spawn.json",
                {
                    "type": "neoforge:add_spawns",
                    "biomes": f"#{e.spawn_rule.biome_tag}",
                    "spawners": {
                        "type": f"{mod_ir.mod_id}:{e.id}",
                        "weight": e.spawn_rule.weight,
                        "minCount": e.spawn_rule.min_group_size,
                        "maxCount": e.spawn_rule.max_group_size,
                    },
                },
            )

    java_root = output_dir / "src" / "main" / "java" / Path(*mod_ir.package_name.split("."))
    write_text(java_root / f"{mod_ir.main_class_name}.java", _gen_main_class(mod_ir, adapter))
    write_text(java_root / "client" / f"{mod_ir.main_class_name}Client.java", _gen_client_class(mod_ir))

    write_common_sources_and_resources(mod_ir, output_dir, adapter)
    return output_dir
