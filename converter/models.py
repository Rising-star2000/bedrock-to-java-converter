"""Intermediate Representation (IR) data models for Bedrock-to-Java conversion."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional


Severity = Literal["info", "warning", "error"]
SupportLevel = Literal["supported", "partial", "unsupported"]
SummaryStatus = Literal[
    "Converted",
    "Partially converted",
    "Requires review",
    "Failed validation",
    "Not present",
]


@dataclass
class ConversionIssue:
    """Tracks warnings, unsupported components, errors, or manual review notes."""

    category: str
    feature_id: str
    severity: Severity
    message: str
    bedrock_component: str = ""
    suggestion: str = ""
    ai_snippet: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "feature_id": self.feature_id,
            "severity": self.severity,
            "message": self.message,
            "bedrock_component": self.bedrock_component,
            "suggestion": self.suggestion,
            "ai_snippet": self.ai_snippet,
        }


@dataclass
class FeatureConversionStatus:
    """Honest status entry for the Conversion Summary table."""

    feature: str
    status: SummaryStatus
    total: int = 0
    converted: int = 0
    partial: int = 0
    unsupported: int = 0
    details: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "feature": self.feature,
            "status": self.status,
            "total": self.total,
            "converted": self.converted,
            "partial": self.partial,
            "unsupported": self.unsupported,
            "details": self.details,
        }


@dataclass
class GeometryCubeIR:
    origin: tuple[float, float, float]
    size: tuple[float, float, float]
    uv: tuple[float, float] = (0.0, 0.0)
    inflate: float = 0.0
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    pivot: tuple[float, float, float] | None = None
    mirror: bool = False


@dataclass
class GeometryBoneIR:
    name: str
    parent: str | None = None
    pivot: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    cubes: List[GeometryCubeIR] = field(default_factory=list)


@dataclass
class GeometryIR:
    identifier: str
    texture_width: int = 64
    texture_height: int = 64
    bones: List[GeometryBoneIR] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AnimationBoneChannelIR:
    bone_name: str
    channel: Literal["rotation", "position", "scale"]
    keyframes: List[tuple[float, list[Any]]] = field(default_factory=list)
    molang_expr: str | None = None
    java_expr: tuple[str, str, str] | None = None
    is_fully_translated: bool = True


@dataclass
class AnimationIR:
    identifier: str
    short_name: str
    loop: bool = False
    hold_on_last_frame: bool = False
    length: float = 1.0
    bone_channels: List[AnimationBoneChannelIR] = field(default_factory=list)
    requires_review: bool = False
    notes: List[str] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AnimationControllerIR:
    identifier: str
    initial_state: str = "default"
    states: Dict[str, Any] = field(default_factory=dict)
    requires_review: bool = True
    notes: List[str] = field(default_factory=list)


@dataclass
class BlockStatePropIR:
    name: str
    prop_type: Literal["boolean", "integer", "enum"]
    default_value: Any
    values: List[Any] = field(default_factory=list)


@dataclass
class BlockIR:
    id: str
    class_name: str
    display_name: str
    hardness: float = 1.5
    resistance: float = 6.0
    light_level: int = 0
    has_collision: bool = True
    collision_box: tuple[float, float, float, float, float, float] | None = None  # minx,miny,minz,maxx,maxy,maxz
    render_layer: Literal["solid", "cutout", "translucent"] = "solid"
    textures: Dict[str, str] = field(default_factory=dict)  # face -> texture name (modid:block/...)
    geometry_id: str | None = None
    custom_model_json: Dict[str, Any] | None = None
    state_properties: List[BlockStatePropIR] = field(default_factory=list)
    has_interaction: bool = False
    requires_custom_class: bool = False
    loot_table_path: str | None = None
    sound_type: str = "STONE"
    map_color: str = "STONE"
    support_level: SupportLevel = "supported"
    unsupported_components: List[str] = field(default_factory=list)


@dataclass
class ItemIR:
    id: str
    class_name: str
    display_name: str
    item_kind: Literal["basic", "food", "sword", "pickaxe", "axe", "shovel", "hoe", "armor", "custom"] = "basic"
    max_stack_size: int = 64
    durability: int = 0
    damage: float = 0.0
    attack_speed: float = -2.4
    mining_speed: float = 6.0
    food_nutrition: int = 0
    food_saturation: float = 0.6
    always_edible: bool = False
    armor_slot: Literal["HELMET", "CHESTPLATE", "LEGGINGS", "BOOTS"] | None = None
    armor_defense: int = 0
    texture_path: str = ""  # modid:item/<name>
    lore: List[str] = field(default_factory=list)
    has_custom_use: bool = False
    requires_custom_class: bool = False
    handheld: bool = False
    rarity: str = ""
    places_entity_id: str | None = None
    places_block_id: str | None = None
    support_level: SupportLevel = "supported"
    unsupported_components: List[str] = field(default_factory=list)


@dataclass
class EntityGoalIR:
    priority: int
    goal_type: Literal["goal", "target"]
    bedrock_name: str
    java_expr: str


@dataclass
class EntitySpawnRuleIR:
    weight: int = 10
    min_group_size: int = 1
    max_group_size: int = 4
    biome_tag: str = "minecraft:is_overworld"
    category: str = "CREATURE"


@dataclass
class EntityIR:
    id: str
    class_name: str
    model_class_name: str
    renderer_class_name: str
    display_name: str
    base_class: Literal["PathfinderMob", "Monster", "Animal"] = "PathfinderMob"
    mob_category: Literal["CREATURE", "MONSTER", "AMBIENT", "WATER_CREATURE"] = "CREATURE"
    width: float = 0.6
    height: float = 1.8
    max_health: float = 20.0
    movement_speed: float = 0.25
    attack_damage: float = 2.0
    follow_range: float = 16.0
    knockback_resistance: float = 0.0
    scale: float = 1.0
    navigation: Literal["walk", "fly", "swim"] = "walk"
    is_hostile: bool = False
    is_rideable: bool = False
    egg_primary_color: int = 0x3B82F6
    egg_secondary_color: int = 0xE2E8F0
    goals: List[EntityGoalIR] = field(default_factory=list)
    geometry: GeometryIR | None = None
    texture_rel_path: str = ""  # textures/entity/<name>.png
    animations: List[AnimationIR] = field(default_factory=list)
    animation_controllers: List[AnimationControllerIR] = field(default_factory=list)
    spawn_rule: EntitySpawnRuleIR | None = None
    loot_table_path: str | None = None
    equipment_items: List[str] = field(default_factory=list)
    support_level: SupportLevel = "supported"
    unsupported_components: List[str] = field(default_factory=list)


@dataclass
class RecipeIR:
    id: str
    recipe_type: str
    json_data: Dict[str, Any]
    support_level: SupportLevel = "supported"


@dataclass
class BrewingRecipeIR:
    id: str
    input_potion: str  # e.g. "minecraft:awkward"
    ingredient_item: str  # e.g. "modid:ruby_gem"
    output_potion: str  # e.g. "minecraft:swiftness"


@dataclass
class LootTableIR:
    rel_path: str  # e.g. "blocks/ruby_ore.json" or "entities/ruby_golem.json"
    json_data: Dict[str, Any]


@dataclass
class SoundIR:
    event_name: str
    sounds: List[str] = field(default_factory=list)
    category: str = "neutral"


@dataclass
class ScriptActionIR:
    action_type: Literal["send_message", "add_effect", "run_command", "play_sound", "comment_todo"]
    detail: str = ""
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ScriptHandlerIR:
    id: str
    source_file: str
    event_name: str  # itemUse, playerBreakBlock, playerPlaceBlock, entityHitEntity, entityDie, runInterval, runTimeout, worldInitialize, unknown
    timing: Literal["before", "after", "interval", "timeout", "init"] = "after"
    interval_ticks: int = 20
    actions: List[ScriptActionIR] = field(default_factory=list)
    original_snippet: str = ""
    requires_review: bool = False
    reason: str = ""


@dataclass
class JavaModIR:
    """Complete Loader-agnostic Intermediate Representation for a converted Java mod."""

    mod_id: str
    display_name: str
    version: str
    description: str
    authors: List[str]
    package_name: str
    main_class_name: str
    mc_version: str
    loader: Literal["fabric", "neoforge", "forge"]
    license: str = "MIT"

    blocks: List[BlockIR] = field(default_factory=list)
    items: List[ItemIR] = field(default_factory=list)
    entities: List[EntityIR] = field(default_factory=list)
    recipes: List[RecipeIR] = field(default_factory=list)
    brewing_recipes: List[BrewingRecipeIR] = field(default_factory=list)
    loot_tables: List[LootTableIR] = field(default_factory=list)
    animations: List[AnimationIR] = field(default_factory=list)
    animation_controllers: List[AnimationControllerIR] = field(default_factory=list)
    geometries: Dict[str, GeometryIR] = field(default_factory=dict)
    sounds: List[SoundIR] = field(default_factory=list)
    script_handlers: List[ScriptHandlerIR] = field(default_factory=list)
    lang_entries: Dict[str, str] = field(default_factory=dict)

    # Asset copy mappings: (src_path, relative_dest_under_src_main_resources)
    asset_copies: List[tuple[Path, str]] = field(default_factory=list)
    # Generated textures (PNG bytes written directly, e.g. converted TGA/JPG)
    generated_pngs: List[tuple[str, bytes]] = field(default_factory=list)
    particle_jsons: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    pack_icon_path: Path | None = None

    # Tracking counts for assets & non-code features
    textures_total: int = 0
    textures_converted: int = 0
    textures_failed: int = 0
    sound_files_total: int = 0
    sound_files_converted: int = 0
    sound_files_unsupported: int = 0
    particles_total: int = 0
    particles_converted: int = 0
    ui_definitions_total: int = 0
    functions_total: int = 0

    issues: List[ConversionIssue] = field(default_factory=list)
    geckolib_files: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class ValidationCheck:
    name: str
    passed: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "errors": self.errors,
            "warnings": self.warnings,
        }


@dataclass
class ValidationReport:
    passed: bool
    checks: List[ValidationCheck] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(len(c.errors) for c in self.checks)

    @property
    def warning_count(self) -> int:
        return sum(len(c.warnings) for c in self.checks)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "checks": [c.to_dict() for c in self.checks],
        }


@dataclass
class ConversionResult:
    """Top-level result returned by the conversion pipeline."""

    mod_id: str
    display_name: str
    loader: str
    mc_version: str
    output_dir: Path
    summary: List[FeatureConversionStatus] = field(default_factory=list)
    issues: List[ConversionIssue] = field(default_factory=list)
    validation: Optional[ValidationReport] = None
    compiled: bool = False
    jar_path: Optional[Path] = None
    build_log: str = ""
    logs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mod_id": self.mod_id,
            "display_name": self.display_name,
            "loader": self.loader,
            "mc_version": self.mc_version,
            "output_dir": str(self.output_dir),
            "summary": [s.to_dict() for s in self.summary],
            "issues": [i.to_dict() for i in self.issues],
            "validation": self.validation.to_dict() if self.validation else None,
            "compiled": self.compiled,
            "jar_path": str(self.jar_path) if self.jar_path else None,
            "build_log": self.build_log,
            "logs": self.logs,
        }
