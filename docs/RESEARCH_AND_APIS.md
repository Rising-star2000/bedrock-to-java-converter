# Research & Modding API Findings

Before implementing the generators and converters, upstream open-source repositories and official API specifications were inspected:

## Upstream Repositories Reviewed

| Project | Repository | Default / Inspected Branches | License | Key Findings Used |
|---------|------------|------------------------------|---------|-------------------|
| **Fabric Example Mod** | `FabricMC/fabric-example-mod` | `1.21.1`, `1.21.4`, `1.20.1`, `26.4.1` | CC0-1.0 | `fabric.mod.json` schema v1, `ModInitializer` / `ClientModInitializer`, `ResourceLocation.fromNamespaceAndPath`, `FoodProperties.Builder.saturationModifier()` |
| **Fabric API** | `FabricMC/fabric-api` | Maven `0.116.19+1.21.1` | Apache-2.0 | `FabricDefaultAttributeRegistry`, `BiomeModifications.addSpawn`, `FabricBrewingRecipeRegistryBuilder`, `EntityModelLayerRegistry`, `EntityRendererRegistry`, `BlockRenderLayerMap`, `UseItemCallback`, `PlayerBlockBreakEvents`, `ServerTickEvents` |
| **NeoForge MDK** | `neoforged/MDK` | `archive/1.21-mdg` | LGPL-2.1 (NeoForge) | ModDevGradle plugin `net.neoforged.moddev` (`2.0.91`), `DeferredRegister.Blocks/Items`, `META-INF/neoforge.mods.toml`, `EntityAttributeCreationEvent`, `@EventBusSubscriber(Dist.CLIENT)`, `neoforge:add_spawns` biome modifier JSON |
| **MinecraftForge** | `MinecraftForge/MinecraftForge` | `1.21.1` (`52.1.22`), `1.20.1` (`47.4.32`) | LGPL-2.1 | ForgeGradle 6 (`[6.0.24,6.2)`), `FMLJavaModLoadingContext context` constructor signature, `DeferredRegister` + `ForgeRegistries`, `META-INF/mods.toml`, `forge:add_spawns` biome modifier JSON |
| **MCreator** | `MCreator/MCreator` | `master` | GPL-3.0 | Conceptual architecture reference for separating mod element IR from loader-specific code generators (no code copied due to GPL-3.0 vs MIT licensing) |
| **GeckoLib** | `bernie-g/geckolib` | `main` | MIT | Bedrock-compatible `.geo.json` (`format_version: 1.12.0`) and `.animation.json` (`format_version: 1.8.0`) export layout so complex animations can run natively if users add GeckoLib |

## Important Tooling Findings

- **Gradle 8.8 Compatibility**: Latest `fabric-example-mod` branches use `net.fabricmc.fabric-loom-remap` / Loom `1.20-SNAPSHOT` targeting Gradle 9.x, and Loom `1.8.x` requires Gradle 8.10+. For reliable Gradle 8.8 compatibility on Java 21, this converter generates Fabric 1.21.1 projects with `id 'fabric-loom' version '1.7.4'` and `mappings loom.officialMojangMappings()`.
- **Official Mojang Mappings Everywhere**: Using Official Mojang Mappings across Fabric, NeoForge, and Forge lets all three generators share the exact same entity, block, item, model, renderer, and script event classes.
- **Minecraft 1.21 Data Pack Changes**:
  - `data/<modid>/recipe/` (singular) instead of `recipes/`
  - `data/<modid>/loot_table/` (singular) instead of `loot_tables/`
  - Recipe `result` uses `"id"` instead of `"item"`
  - `FoodProperties.Builder.saturationModifier(...)` instead of `saturationMod(...)`
  - `SwordItem` / tool attributes supplied via `Item.Properties().attributes(SwordItem.createAttributes(...))`
  - `Block.useWithoutItem(...)` instead of `Block.use(...)`
