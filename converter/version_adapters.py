"""Modular Minecraft version adapters for cross-version Java generation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class VersionAdapter:
    """Encapsulates Minecraft & loader version differences so converters stay clean."""

    mc_version: str
    java_version: int
    pack_format: int
    recipe_dir: str
    loot_table_dir: str
    recipe_result_key: str
    food_saturation_method: str
    block_use_method: str
    resource_location_expr: str  # format string with {ns} and {path}
    uses_from_namespace_and_path: bool
    minecraft_dep_range_fabric: str
    minecraft_dep_range_neoforge: str
    minecraft_dep_range_forge: str

    # Fabric (Gradle 8.8 compatible Loom)
    fabric_loom_version: str
    fabric_loader_version: str
    fabric_api_version: str

    # NeoForge
    neoforge_plugin_version: str
    neoforge_version: str
    neoforge_version_range: str
    neoforge_loader_range: str

    # Forge
    forge_gradle_range: str
    forge_version: str
    forge_loader_range: str

    def rl(self, ns: str, path: str) -> str:
        """Emit a Java ResourceLocation expression for this Minecraft version."""
        return self.resource_location_expr.format(ns=f'"{ns}"', path=f'"{path}"')

    def rl_expr(self, ns_expr: str, path_expr: str) -> str:
        """Emit a Java ResourceLocation expression from Java expressions."""
        return self.resource_location_expr.format(ns=ns_expr, path=path_expr)


VERSION_ADAPTERS: Dict[str, VersionAdapter] = {
    "1.21.1": VersionAdapter(
        mc_version="1.21.1",
        java_version=21,
        pack_format=34,
        recipe_dir="recipe",
        loot_table_dir="loot_table",
        recipe_result_key="id",
        food_saturation_method="saturationModifier",
        block_use_method="useWithoutItem",
        resource_location_expr="ResourceLocation.fromNamespaceAndPath({ns}, {path})",
        uses_from_namespace_and_path=True,
        minecraft_dep_range_fabric="~1.21.1",
        minecraft_dep_range_neoforge="[1.21.1,1.22)",
        minecraft_dep_range_forge="[1.21.1,1.22)",
        fabric_loom_version="1.7.4",
        fabric_loader_version="0.16.10",
        fabric_api_version="0.116.19+1.21.1",
        neoforge_plugin_version="2.0.91",
        neoforge_version="21.1.176",
        neoforge_version_range="[21.1.0,)",
        neoforge_loader_range="[4,)",
        forge_gradle_range="[6.0.24,6.2)",
        forge_version="52.1.22",
        forge_loader_range="[52,)",
    ),
    "1.21.4": VersionAdapter(
        mc_version="1.21.4",
        java_version=21,
        pack_format=46,
        recipe_dir="recipe",
        loot_table_dir="loot_table",
        recipe_result_key="id",
        food_saturation_method="saturationModifier",
        block_use_method="useWithoutItem",
        resource_location_expr="ResourceLocation.fromNamespaceAndPath({ns}, {path})",
        uses_from_namespace_and_path=True,
        minecraft_dep_range_fabric="~1.21.4",
        minecraft_dep_range_neoforge="[1.21.4,1.22)",
        minecraft_dep_range_forge="[1.21.4,1.22)",
        fabric_loom_version="1.9.2",
        fabric_loader_version="0.16.10",
        fabric_api_version="0.119.4+1.21.4",
        neoforge_plugin_version="2.0.91",
        neoforge_version="21.4.124",
        neoforge_version_range="[21.4.0,)",
        neoforge_loader_range="[4,)",
        forge_gradle_range="[6.0.24,6.2)",
        forge_version="54.1.0",
        forge_loader_range="[54,)",
    ),
    "1.20.1": VersionAdapter(
        mc_version="1.20.1",
        java_version=17,
        pack_format=15,
        recipe_dir="recipes",
        loot_table_dir="loot_tables",
        recipe_result_key="item",
        food_saturation_method="saturationMod",
        block_use_method="use",
        resource_location_expr="new ResourceLocation({ns}, {path})",
        uses_from_namespace_and_path=False,
        minecraft_dep_range_fabric="~1.20.1",
        minecraft_dep_range_neoforge="[1.20.1,1.21)",
        minecraft_dep_range_forge="[1.20.1,1.21)",
        fabric_loom_version="1.7.4",
        fabric_loader_version="0.16.10",
        fabric_api_version="0.92.13+1.20.1",
        neoforge_plugin_version="2.0.91",
        neoforge_version="47.1.106",
        neoforge_version_range="[47.1,)",
        neoforge_loader_range="[47,)",
        forge_gradle_range="[6.0,6.2)",
        forge_version="47.4.32",
        forge_loader_range="[47,)",
    ),
}

DEFAULT_MC_VERSION = "1.21.1"
SUPPORTED_LOADERS = ("fabric", "neoforge", "forge")


def get_version_adapter(mc_version: str) -> VersionAdapter:
    """Return the VersionAdapter for the requested Minecraft version."""
    adapter = VERSION_ADAPTERS.get(mc_version)
    if adapter is None:
        supported = ", ".join(sorted(VERSION_ADAPTERS.keys()))
        raise ValueError(f"Unsupported Minecraft version '{mc_version}'. Supported: {supported}")
    return adapter


def list_supported_mc_versions() -> List[str]:
    return sorted(VERSION_ADAPTERS.keys(), reverse=True)
