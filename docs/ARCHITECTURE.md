# Architecture Overview

## Conversion Pipeline

```mermaid
flowchart LR
    A[".mcaddon / .mcpack / .zip / folder"] --> B["bedrock_parser"]
    B --> C["feature_detector (17 categories)"]
    B --> D["asset_converter"]
    B --> E["item / block / recipe converters"]
    B --> F["animation / entity / script converters"]
    D & E & F --> G["JavaModIR"]
    G --> H["ai_assistant (optional)"]
    H --> I["java_generator (fabric / neoforge / forge)"]
    I --> J["ProjectValidator (9 checks)"]
    J --> K["Gradle Builder (.jar)"]
    J & K --> L["Honest ConversionSummary"]
```

## Key Design Principles

1. **Loader-agnostic Intermediate Representation (`converter/models.py`)**
   All Bedrock parsers and converters populate `JavaModIR` without tying themselves to Fabric, NeoForge, or Forge APIs. This lets a single conversion pipeline emit projects for all three loaders cleanly.

2. **Modular Version Adapters (`converter/version_adapters.py`)**
   Minecraft API changes across releases (e.g., `recipe/` vs `recipes/`, `result.id` vs `result.item`, `ResourceLocation.fromNamespaceAndPath` vs `new ResourceLocation`, `useWithoutItem` vs `use`, `saturationModifier` vs `saturationMod`) are isolated inside `VersionAdapter` instances (`1.21.1`, `1.21.4`, `1.20.1`).

3. **Cross-Version Entity Models**
   Entity models extend `HierarchicalModel<T>` rather than raw `EntityModel<T>`, preserving `renderToBuffer` compatibility across Minecraft 1.20.1, 1.21.1, and 1.21.4 while keeping bone hierarchies and `setupAnim()` procedural/keyframe animation code readable and editable.

4. **Strict Validation Gate & Honest Reporting**
   - `ProjectValidator` checks JSON syntax, lowercase resource paths, mod metadata (`fabric.mod.json` / `neoforge.mods.toml` / `mods.toml`), build dependencies, texture references, entity/model/renderer registrations, recipe schema compliance, Java brace/class structure, and actual Gradle compilation status.
   - `ConversionSummary` marks a feature `"Converted"` only when every entry in that category is fully supported and validation succeeds. Items with partial translations or JS scripts are explicitly flagged `"Partially converted"` or `"Requires review"`.
   - `download-jar` refuses to serve any artifact unless Gradle exited `0` and produced a non-empty distributable `.jar`.

5. **Safe Extraction & Path Handling**
   `converter/bedrock_parser/extractor.py` enforces strict zip-slip protection on both top-level `.mcaddon`/`.zip` files and nested `.mcpack` archives (with bounded recursion depth).
