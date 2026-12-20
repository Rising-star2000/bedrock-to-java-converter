# Third-Party Dependencies & Licenses

## Python Runtime Dependencies

| Package | License | Purpose |
|---------|---------|---------|
| `fastapi` | MIT | Web conversion interface REST backend |
| `uvicorn` | BSD-3-Clause | ASGI server for the Web UI |
| `pydantic` | MIT | Request/response schema validation |
| `pillow` | HPND (MIT-CMU) | PNG validation, TGA/JPG → PNG conversion, icon resizing |
| `python-multipart` | Apache-2.0 | File upload parsing for `.mcaddon`/`.mcpack`/`.zip` |

## Python Development Dependencies

| Package | License | Purpose |
|---------|---------|---------|
| `pytest` | MIT | Automated test suite & compatibility tests |
| `httpx` | BSD-3-Clause | FastAPI `TestClient` transport |

## Browser Web App Dependencies (GitHub Pages PWA)

| Package | License | Purpose |
|---------|---------|---------|
| `jszip` `3.10.1` (vendored in `pages/vendor/jszip.min.js`) | MIT / GPL-3.0 dual (used under MIT) | Client-side `.mcaddon` / `.mcpack` / `.zip` extraction and Java project ZIP export |

## Minecraft Modding Ecosystem References (Used via Official APIs / Generated Build Scripts)

| Project | License | How Used |
|---------|---------|----------|
| Fabric Loader & Fabric API | Apache-2.0 | Referenced in generated Fabric `build.gradle` & `fabric.mod.json` |
| Fabric Example Mod | CC0-1.0 | Structural reference for Fabric project metadata |
| Fabric Loom | MIT | Referenced as Gradle plugin in generated Fabric projects |
| NeoForge & ModDevGradle | LGPL-2.1 / Apache-2.0 | Referenced in generated NeoForge `build.gradle` & `neoforge.mods.toml` |
| Minecraft Forge & ForgeGradle | LGPL-2.1 | Referenced in generated Forge `build.gradle` & `mods.toml` |
| GeckoLib | MIT | Optional animation/geometry JSON format target for complex animations |
| MCreator | GPL-3.0 | Conceptual research only; **no source code copied** |
| Official Mojang Mappings | Mojang License | Applied via Loom / ModDevGradle / ForgeGradle when users compile generated mods |
