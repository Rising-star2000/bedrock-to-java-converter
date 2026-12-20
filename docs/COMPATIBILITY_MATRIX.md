# Bedrock-to-Java Compatibility Matrix

| Bedrock Feature / Component | Status | Java Edition Mapping | Notes |
|-----------------------------|--------|----------------------|-------|
| `.mcaddon`, `.mcpack`, `.zip`, folders | Supported | Safe extracted workspace | Nested `.mcpack` unpacked with zip-slip protection |
| JSONC comments & trailing commas | Supported | Clean JSON/IR | URLs inside strings preserved |
| Textures (`.png`) | Supported | `assets/<modid>/textures/{block,item,entity,particle}/*.png` | Original PNG bytes preserved |
| Textures (`.tga`, `.jpg`) | Supported | Converted to `.png` via Pillow | Logged as info |
| Translations (`.lang`) | Supported | `assets/<modid>/lang/en_us.json` | Remaps `tile.`, `item.`, `entity.` keys |
| Sounds (`.ogg` + `sound_definitions.json`) | Supported | `assets/<modid>/sounds.json` + `.ogg` | Non-OGG (`.wav`, `.fsb`) flagged for transcoding |
| Block hardness/resistance/light | Supported | `BlockBehaviour.Properties` | Maps mining/explosion/light emission |
| Block collision boxes | Supported | `VoxelShape` (`Block.box(...)`) / `.noCollission()` | Bedrock center space → Java `[0,16]` space |
| Block render layers | Supported | `solid` / `cutout` / `translucent` | Wired via `BlockRenderLayerMap` on Fabric |
| Block states (`boolean`, `integer`) | Supported | `BooleanProperty` / `IntegerProperty` | Custom `Block` subclass emitted |
| Custom block geometry JSON | Supported | Java block model `elements` | Warns if bounds exceed `[-16,32]` or multi-axis rotations |
| Block `on_interact` / `custom_components` | Partial | `useWithoutItem()` / `use()` override | Stub requires manual logic review |
| Item basic / stack / durability / lore | Supported | `Item` / custom subclass tooltip | Enforces durability vs stack size exclusivity |
| Item food | Supported | `FoodProperties.Builder()` | Nutrition, saturation, always edible |
| Item sword / tools / armor | Supported | `SwordItem`, `PickaxeItem`, `AxeItem`, `ShovelItem`, `HoeItem`, `ArmorItem` | 1.21 attribute components handled |
| Item `on_use` / `custom_components` | Partial | Custom `Item.use()` override | Review stub |
| Shaped / shapeless / furnace / smithing recipes | Supported | Java recipe JSONs | Version-adapted `recipe/` vs `recipes/`, `id` vs `item` |
| Brewing mix recipes | Supported (Fabric 1.21+) | `FabricBrewingRecipeRegistryBuilder` | Vanilla potion IDs mapped directly |
| Loot tables | Supported | `data/<modid>/loot_table/` | Handles pools, weights, `set_count` |
| Entity attributes & collision | Supported | `AttributeSupplier` & `EntityType.Builder.sized()` | Health, speed, attack, follow, KB resistance |
| Entity AI goals | Supported | `goalSelector` / `targetSelector` | Float, melee, stroll, look, panic, tempt, target, leap, avoid |
| Entity navigation | Supported | Walk / Fly / Swim `PathNavigation` | |
| Entity spawn rules | Supported | Fabric `BiomeModifications` / NeoForge & Forge biome modifiers | Biome filter tag mapping |
| Entity geometry JSON | Supported | `HierarchicalModel<T>` + GeckoLib `.geo.json` | Supports 1.12+ and legacy 1.8.0 formats |
| Entity animations (simple Molang) | Partial | Java `setupAnim()` + GeckoLib `.animation.json` | Complex Molang/controllers flagged for review |
| Animation controllers | Partial | GeckoLib export + review template | State transition predicates require review |
| `@minecraft/server` scripts | Requires review | `ModScriptEvents.java` + loader event callbacks | Translates common event hooks & actions; flags complex JS |
| Particles | Partial | `assets/<modid>/particles/*.json` | Emitters/curves require custom `ParticleProvider` |
| Functions (`.mcfunction`) | Partial | `data/<modid>/function/*.mcfunction` | Copied for manual command syntax review |
| Bedrock JSON UI | Unsupported | Manual `Screen` / `AbstractContainerScreen` | Always reported as `"Requires review"` |
