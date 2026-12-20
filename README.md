# Bedrock2Java Converter

An open-source tool that analyzes **Minecraft Bedrock Edition** addons (`.mcaddon`, `.mcpack`, `.zip`, or extracted folders) and reconstructs their features as **native Minecraft Java Edition mods** targeting **Fabric**, **NeoForge**, and **Forge** using **Official Mojang Mappings**.

> **Not a file renamer**: Bedrock2Java translates entities, AI goals, geometry, animations, custom blocks, block states, items, weapons, armor, food, recipes (including brewing & smithing), loot tables, textures, sounds, and `@minecraft/server` scripts into editable, compilable Java Gradle projects and distributable `.jar` files.

## Live Web App (Works on Phones, Tablets & Desktops)

**[Open Bedrock2Java Converter Web App](https://rising-star2000.github.io/bedrock-to-java-converter/)**

- Runs **100% in your browser** via GitHub Pages — free, zero server maintenance, and addon files never leave your device.
- **Installable PWA**: Tap *"Add to Home Screen"* on Android/iOS for quick offline use.
- **Mobile `.jar` builds**: Upload your single exported `.zip` (or raw `.mcaddon`/`.mcpack`) to [`build-queue/`](https://github.com/Rising-star2000/bedrock-to-java-converter/upload/main/build-queue) and GitHub Actions (`build-from-upload.yml`) compiles and gives you a downloadable `compiled-mod-jar` artifact — no PC or folder uploads needed!

---

## Features

- **Input formats**: `.mcaddon` (nested `.mcpack`/`.zip` unpacked safely with zip-slip protection), `.mcpack`, `.zip`, and extracted addon directories.
- **JSONC parser**: Handles Bedrock comments (`//`, `/* */`), UTF-8 BOMs, and trailing commas while preserving strings/URLs.
- **17-category feature detector**: Reports Behavior Packs, Resource Packs, entities, blocks, items, recipes, loot tables, spawn rules, functions, animation controllers, entity animations, textures, models, sounds, particles, UI definitions, and scripts.
- **Modular translators**:
  - **Entities**: Health, speed, attack, follow range, knockback resistance, scale, collision boxes, navigation (`walk`/`fly`/`swim`), AI goals, spawn rules, loot tables, companion `HierarchicalModel` & `MobRenderer`.
  - **Blocks**: Hardness, explosion resistance, light emission, collision boxes (`VoxelShape`), render layers (`solid`/`cutout`/`translucent`), custom block states, custom Bedrock geometry → Java block model JSON, interaction overrides.
  - **Items**: Display names, lore tooltips, stack sizes/durability, food properties, swords/tools, armor, custom `use()` hooks.
  - **Recipes & Loot Tables**: Shaped, shapeless, furnace (smelting, blasting, smoking, campfire), smithing transform, brewing mix (loader Java code), and Bedrock-to-Java item/tag normalization.
  - **Animations**: Deterministic Molang → Java `setupAnim()` translation + GeckoLib-compatible `.geo.json` & `.animation.json` exports + manual review notes for complex controllers.
  - **Scripts**: Static analysis of `@minecraft/server` JS/TS event hooks & timers reconstructed as compilable Java `ModScriptEvents` callbacks.
  - **Assets**: PNG preservation & TGA/JPG → PNG conversion, `terrain_texture.json`/`item_texture.json` resolution, `.lang` → `en_us.json`, `sound_definitions.json` → `sounds.json`, particle metadata.
- **Optional AI-assisted suggestions**: Offline heuristic template library + optional `OPENAI_API_KEY` / `GEMINI_API_KEY` REST integration gated by structural Java syntax validation.
- **9-check validation system**: JSON validity, lowercase resource paths, mod metadata, MC version compatibility, texture references, entity registrations, recipe schema, Java syntax structure, and real Gradle compilation.
- **Honest Conversion Summary**: Never marks a feature `"Converted"` unless it passes all deterministic conversion and validation checks.
- **CLI + Web UI**: Run headless conversions or use the interactive web dashboard to upload, analyze, inspect generated Java code, export `.zip`, compile via Gradle, and download `.jar`.

---

## Quick Start

### Prerequisites
- Python 3.11+ (`fastapi`, `uvicorn`, `pydantic`, `pillow`, `python-multipart`)
- Java 21 (for compiling Minecraft 1.21.x mods) or Java 17 (for Minecraft 1.20.1)
- Gradle 8.8+ (on `PATH`)

### Install
```bash
pip install -e ".[dev]"
```

### CLI Usage
```bash
# Analyze a Bedrock addon
bedrock2java analyze tests/fixtures/sample_adventure.mcaddon

# Convert to Fabric 1.21.1 and compile distributable .jar
bedrock2java convert tests/fixtures/sample_adventure.mcaddon --loader fabric --mc-version 1.21.1 --out output/fabric --compile

# Convert to NeoForge or Forge
bedrock2java convert tests/fixtures/sample_adventure.mcaddon --loader neoforge --mc-version 1.21.1 --out output/neoforge
bedrock2java convert tests/fixtures/sample_adventure.mcaddon --loader forge --mc-version 1.21.1 --out output/forge

# Validate a generated project
bedrock2java validate output/fabric/ruby_adventure --loader fabric --mc-version 1.21.1

# Launch the Web UI
bedrock2java serve --host 127.0.0.1 --port 8000
```

---

## Architecture

```text
bedrock-to-java-converter/
├── converter/
│   ├── bedrock_parser/      # JSONC, safe zip/.mcaddon extractor, manifest, pack loader
│   ├── feature_detector/    # 17-category analyzer & component support classifier
│   ├── asset_converter/     # Textures, geometry JSON, lang, sounds, particles
│   ├── item_converter/      # Custom items, tools, weapons, food, armor
│   ├── block_converter/     # Blocks, VoxelShape, states, render layers, geometry
│   ├── recipe_converter/    # Shaped, shapeless, smelting, smithing, brewing, loot tables
│   ├── animation_converter/ # Molang math translator & GeckoLib JSON exporter
│   ├── entity_converter/    # Entities, AI goals, navigation, spawn rules
│   ├── script_converter/    # @minecraft/server static JS/TS event analyzer
│   ├── ai_assistant/        # Offline templates + optional LLM helper + syntax gate
│   ├── java_generator/      # Fabric, NeoForge, Forge Gradle project emitters
│   ├── validation/          # 9-check ProjectValidator & Gradle builder
│   ├── models.py            # Loader-agnostic IR models
│   ├── version_adapters.py  # Modular MC 1.20.1 / 1.21.1 / 1.21.4 adapters
│   └── pipeline.py          # End-to-end orchestrator & honest summary calculator
├── cli/                     # bedrock2java CLI
├── web/                     # FastAPI backend + responsive dark-mode Web UI
├── tests/                   # Unit, generator matrix, validator, API & Gradle tests
├── docs/                    # Research, architecture, compatibility matrix, licenses
└── .github/workflows/       # Automated CI & Release workflows
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/RESEARCH_AND_APIS.md](docs/RESEARCH_AND_APIS.md), [docs/COMPATIBILITY_MATRIX.md](docs/COMPATIBILITY_MATRIX.md), and [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).

---

## Running Tests

```bash
# Fast unit, generator matrix, validator, and Web API tests
pytest -v -m "not gradle"

# Full real Gradle mod compilation compatibility test (Fabric 1.21.1)
pytest -v -m gradle
```

---

## Contributing & Development Workflow

1. Branch off `main` using feature branches (`feat/...`, `fix/...`).
2. Run `pytest -v -m "not gradle"` before opening a pull request.
3. Keep generated projects editable and avoid adding unnecessary runtime dependencies.
4. Never silently discard unsupported Bedrock components — always emit a `ConversionIssue` and reflect partial/review status in the summary table.

## License

Released under the [MIT License](LICENSE). Third-party references and ecosystem licenses are documented in [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).
