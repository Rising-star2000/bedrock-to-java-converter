"""Shared Mojang-mapped Java source, resource, model, and report generation helpers."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Dict, List

from PIL import Image

from converter.models import (
    BlockIR,
    EntityIR,
    GeometryBoneIR,
    ItemIR,
    JavaModIR,
)
from converter.version_adapters import VersionAdapter


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _escape_java_str(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "")
    )


def _safe_field(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", name).upper()


def _safe_var(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", name).lower()
    if cleaned in {
        "class", "public", "private", "static", "final", "void", "return", "new",
        "this", "super", "default", "switch", "case", "int", "float", "double",
        "boolean", "root", "modelroot", "mesh", "layer_location",
    }:
        cleaned = f"bone_{cleaned}"
    if cleaned and cleaned[0].isdigit():
        cleaned = f"b_{cleaned}"
    return cleaned or "bone"


def _make_placeholder_png(width: int = 16, height: int = 16, color: tuple[int, int, int, int] = (180, 90, 220, 255)) -> bytes:
    import io
    img = Image.new("RGBA", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_item_properties_expr(item: ItemIR, adapter: VersionAdapter) -> str:
    """Build Java Item.Properties expression for an ItemIR."""
    parts = ["new Item.Properties()"]
    if item.durability > 0:
        parts.append(f".durability({item.durability})")
    elif item.max_stack_size != 64:
        parts.append(f".stacksTo({max(1, min(64, item.max_stack_size))})")

    if item.rarity:
        parts.append(f".rarity(Rarity.{item.rarity})")

    if item.item_kind == "food" or item.food_nutrition > 0:
        always = ".alwaysEdible()" if item.always_edible else ""
        parts.append(
            f".food(new FoodProperties.Builder().nutrition({item.food_nutrition})"
            f".{adapter.food_saturation_method}({item.food_saturation:.2f}F){always}.build())"
        )
    return "".join(parts)


def generate_item_ctor_expr(
    item: ItemIR,
    package_name: str,
    adapter: VersionAdapter,
    ref_suffix: str = "",
) -> str:
    """Build Java constructor expression for registering an ItemIR."""
    props = generate_item_properties_expr(item, adapter)
    if item.requires_custom_class:
        extra_args = ""
        if item.places_entity_id:
            extra_args = f", () -> {item.places_entity_id.upper()}_ENTITY{ref_suffix}"
        elif item.places_block_id:
            extra_args = f", () -> {item.places_block_id.upper()}_BLOCK{ref_suffix}"
        return f"new {item.class_name}({props}{extra_args})"
    if item.item_kind == "sword":
        bonus = max(1, int(round(item.damage - 3))) if item.damage > 3 else 3
        if adapter.mc_version.startswith("1.21"):
            return f"new SwordItem(Tiers.IRON, {props}.attributes(SwordItem.createAttributes(Tiers.IRON, {bonus}, -2.4F)))"
        return f"new SwordItem(Tiers.IRON, {bonus}, -2.4F, {props})"
    if item.item_kind == "pickaxe":
        if adapter.mc_version.startswith("1.21"):
            return f"new PickaxeItem(Tiers.IRON, {props}.attributes(PickaxeItem.createAttributes(Tiers.IRON, 1.0F, -2.8F)))"
        return f"new PickaxeItem(Tiers.IRON, 1, -2.8F, {props})"
    if item.item_kind == "axe":
        if adapter.mc_version.startswith("1.21"):
            return f"new AxeItem(Tiers.IRON, {props}.attributes(AxeItem.createAttributes(Tiers.IRON, 6.0F, -3.1F)))"
        return f"new AxeItem(Tiers.IRON, 6.0F, -3.1F, {props})"
    if item.item_kind == "shovel":
        if adapter.mc_version.startswith("1.21"):
            return f"new ShovelItem(Tiers.IRON, {props}.attributes(ShovelItem.createAttributes(Tiers.IRON, 1.5F, -3.0F)))"
        return f"new ShovelItem(Tiers.IRON, 1.5F, -3.0F, {props})"
    if item.item_kind == "hoe":
        if adapter.mc_version.startswith("1.21"):
            return f"new HoeItem(Tiers.IRON, {props}.attributes(HoeItem.createAttributes(Tiers.IRON, -2.0F, -1.0F)))"
        return f"new HoeItem(Tiers.IRON, -2, -1.0F, {props})"
    if item.item_kind == "armor" and item.armor_slot:
        return f"new ArmorItem(ArmorMaterials.IRON, ArmorItem.Type.{item.armor_slot}, {props})"
    return f"new Item({props})"


def generate_block_properties_expr(block: BlockIR) -> str:
    """Build Java BlockBehaviour.Properties expression for a BlockIR."""
    parts = [
        "BlockBehaviour.Properties.of()",
        f".mapColor(MapColor.{block.map_color})",
        f".strength({block.hardness:.2f}F, {block.resistance:.2f}F)",
        f".sound(SoundType.{block.sound_type})",
    ]
    if block.light_level > 0:
        parts.append(f".lightLevel(state -> {block.light_level})")
    if not block.has_collision:
        parts.append(".noCollission()")
    if block.render_layer != "solid" or block.custom_model_json is not None or block.collision_box is not None:
        parts.append(".noOcclusion()")
    return "".join(parts)


def generate_custom_item_class(item: ItemIR, mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    pkg = f"{mod_ir.package_name}.item"
    imports = {
        "java.util.List",
        "net.minecraft.network.chat.Component",
        "net.minecraft.world.InteractionHand",
        "net.minecraft.world.InteractionResultHolder",
        "net.minecraft.world.entity.player.Player",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.item.TooltipFlag",
        "net.minecraft.world.level.Level",
    }
    fields: List[str] = []
    ctor_sig = "Properties properties"
    ctor_body = "        super(properties);"
    extra_methods = ""

    if item.places_entity_id:
        imports.update({
            "java.util.function.Supplier",
            "net.minecraft.core.BlockPos",
            "net.minecraft.server.level.ServerLevel",
            "net.minecraft.world.InteractionResult",
            "net.minecraft.world.entity.Entity",
            "net.minecraft.world.entity.EntityType",
            "net.minecraft.world.entity.Mob",
            "net.minecraft.world.item.context.UseOnContext",
        })
        fields.append("    private final Supplier<EntityType<? extends Mob>> entityTypeSupplier;")
        ctor_sig = "Properties properties, Supplier<EntityType<? extends Mob>> entityTypeSupplier"
        ctor_body = "        super(properties);\n        this.entityTypeSupplier = entityTypeSupplier;"
        extra_methods += (
            "\n    @Override\n"
            "    public InteractionResult useOn(UseOnContext context) {\n"
            "        Level level = context.getLevel();\n"
            "        if (!(level instanceof ServerLevel serverLevel)) {\n"
            "            return InteractionResult.SUCCESS;\n"
            "        }\n"
            "        BlockPos pos = context.getClickedPos();\n"
            "        BlockPos spawnPos = level.getBlockState(pos).canBeReplaced() ? pos : pos.relative(context.getClickedFace());\n"
            "        Entity entity = this.entityTypeSupplier.get().create(serverLevel);\n"
            "        if (entity != null) {\n"
            "            Player player = context.getPlayer();\n"
            "            float yaw = player != null ? player.getYRot() + 180.0F : 0.0F;\n"
            "            entity.moveTo(spawnPos.getX() + 0.5D, spawnPos.getY(), spawnPos.getZ() + 0.5D, yaw, 0.0F);\n"
            "            serverLevel.addFreshEntity(entity);\n"
            "            if (player == null || !player.getAbilities().instabuild) {\n"
            "                context.getItemInHand().shrink(1);\n"
            "            }\n"
            "        }\n"
            "        return InteractionResult.CONSUME;\n"
            "    }\n"
        )
    elif item.places_block_id:
        imports.update({
            "java.util.function.Supplier",
            "net.minecraft.core.BlockPos",
            "net.minecraft.world.InteractionResult",
            "net.minecraft.world.item.context.UseOnContext",
            "net.minecraft.world.level.block.Block",
        })
        fields.append("    private final Supplier<Block> blockSupplier;")
        ctor_sig = "Properties properties, Supplier<Block> blockSupplier"
        ctor_body = "        super(properties);\n        this.blockSupplier = blockSupplier;"
        extra_methods += (
            "\n    @Override\n"
            "    public InteractionResult useOn(UseOnContext context) {\n"
            "        Level level = context.getLevel();\n"
            "        BlockPos pos = context.getClickedPos();\n"
            "        BlockPos targetPos = level.getBlockState(pos).canBeReplaced() ? pos : pos.relative(context.getClickedFace());\n"
            "        if (!level.getBlockState(targetPos).canBeReplaced()) {\n"
            "            return InteractionResult.PASS;\n"
            "        }\n"
            "        if (!level.isClientSide()) {\n"
            "            level.setBlock(targetPos, this.blockSupplier.get().defaultBlockState(), 3);\n"
            "            Player player = context.getPlayer();\n"
            "            if (player == null || !player.getAbilities().instabuild) {\n"
            "                context.getItemInHand().shrink(1);\n"
            "            }\n"
            "        }\n"
            "        return InteractionResult.sidedSuccess(level.isClientSide());\n"
            "    }\n"
        )

    lore_lines = "\n".join(
        f'        tooltipComponents.add(Component.literal("{_escape_java_str(line)}"));'
        for line in item.lore
    )
    if adapter.mc_version.startswith("1.21"):
        tooltip_method = (
            "    @Override\n"
            "    public void appendHoverText(ItemStack stack, Item.TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {\n"
            f"{lore_lines}\n"
            "        super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);\n"
            "    }\n"
        ) if item.lore else ""
    else:
        tooltip_method = (
            "    @Override\n"
            "    public void appendHoverText(ItemStack stack, Level level, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {\n"
            f"{lore_lines}\n"
            "        super.appendHoverText(stack, level, tooltipComponents, tooltipFlag);\n"
            "    }\n"
        ) if item.lore else ""

    use_method = ""
    if item.has_custom_use:
        use_method = (
            "\n    @Override\n"
            "    public InteractionResultHolder<ItemStack> use(Level level, Player player, InteractionHand usedHand) {\n"
            "        // TODO: Reconstructed from Bedrock minecraft:on_use / custom_components.\n"
            "        // Review original addon script/event logic and implement custom behavior here.\n"
            "        return InteractionResultHolder.sidedSuccess(player.getItemInHand(usedHand), level.isClientSide());\n"
            "    }\n"
        )

    imports_block = "\n".join(f"import {i};" for i in sorted(imports))
    fields_block = ("\n".join(fields) + "\n\n") if fields else ""

    return f"""package {pkg};

{imports_block}

/**
 * Converted from Bedrock item: {mod_ir.mod_id}:{item.id}
 */
public class {item.class_name} extends Item {{
{fields_block}    public {item.class_name}({ctor_sig}) {{
{ctor_body}
    }}

{extra_methods}{tooltip_method}{use_method}}}
"""


def generate_custom_block_class(block: BlockIR, mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    pkg = f"{mod_ir.package_name}.block"
    imports = {
        "net.minecraft.core.BlockPos",
        "net.minecraft.world.level.block.Block",
        "net.minecraft.world.level.block.state.BlockState",
    }
    fields: List[str] = []
    ctor_lines: List[str] = []
    methods: List[str] = []

    if block.collision_box:
        x1, y1, z1, x2, y2, z2 = block.collision_box
        imports.update({
            "net.minecraft.world.level.BlockGetter",
            "net.minecraft.world.phys.shapes.CollisionContext",
            "net.minecraft.world.phys.shapes.VoxelShape",
        })
        fields.append(
            f"    private static final VoxelShape SHAPE = Block.box({x1:.2f}D, {y1:.2f}D, {z1:.2f}D, {x2:.2f}D, {y2:.2f}D, {z2:.2f}D);"
        )
        methods.append(
            "    @Override\n"
            "    protected VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext context) {\n"
            "        return SHAPE;\n"
            "    }"
            if adapter.mc_version.startswith("1.21") else
            "    @Override\n"
            "    public VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext context) {\n"
            "        return SHAPE;\n"
            "    }"
        )

    if block.state_properties:
        imports.update({
            "net.minecraft.world.level.block.state.StateDefinition",
        })
        prop_names: List[str] = []
        default_chain = "this.stateDefinition.any()"
        for prop in block.state_properties:
            pname = _safe_field(prop.name)
            prop_names.append(pname)
            if prop.prop_type == "boolean":
                imports.add("net.minecraft.world.level.block.state.properties.BooleanProperty")
                fields.append(f'    public static final BooleanProperty {pname} = BooleanProperty.create("{prop.name}");')
                default_chain += f".setValue({pname}, {str(bool(prop.default_value)).lower()})"
            elif prop.prop_type == "integer":
                imports.add("net.minecraft.world.level.block.state.properties.IntegerProperty")
                mn, mx = int(prop.values[0]), max(int(prop.values[0]) + 1, int(prop.values[1]))
                dv = max(mn, min(mx, int(prop.default_value)))
                fields.append(f'    public static final IntegerProperty {pname} = IntegerProperty.create("{prop.name}", {mn}, {mx});')
                default_chain += f".setValue({pname}, {dv})"
        if prop_names:
            ctor_lines.append(f"        this.registerDefaultState({default_chain});")
            methods.append(
                "    @Override\n"
                "    protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {\n"
                f"        builder.add({', '.join(prop_names)});\n"
                "    }"
            )

    if block.has_interaction:
        imports.update({
            "net.minecraft.world.InteractionResult",
            "net.minecraft.world.entity.player.Player",
            "net.minecraft.world.level.Level",
            "net.minecraft.world.phys.BlockHitResult",
        })
        if adapter.mc_version.startswith("1.21"):
            methods.append(
                "    @Override\n"
                "    protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hitResult) {\n"
                "        // TODO: Reconstructed from Bedrock minecraft:on_interact / custom_components.\n"
                "        return InteractionResult.sidedSuccess(level.isClientSide);\n"
                "    }"
            )
        else:
            imports.add("net.minecraft.world.InteractionHand")
            methods.append(
                "    @Override\n"
                "    public InteractionResult use(BlockState state, Level level, BlockPos pos, Player player, InteractionHand hand, BlockHitResult hitResult) {\n"
                "        // TODO: Reconstructed from Bedrock minecraft:on_interact / custom_components.\n"
                "        return InteractionResult.sidedSuccess(level.isClientSide);\n"
                "    }"
            )

    imports_block = "\n".join(f"import {i};" for i in sorted(imports))
    fields_block = "\n".join(fields)
    ctor_body = "\n".join(ctor_lines)
    methods_block = "\n\n".join(methods)

    return f"""package {pkg};

{imports_block}

/**
 * Converted from Bedrock block: {mod_ir.mod_id}:{block.id}
 */
public class {block.class_name} extends Block {{
{fields_block}

    public {block.class_name}(Properties properties) {{
        super(properties);
{ctor_body}
    }}

{methods_block}
}}
"""


def generate_entity_class(entity: EntityIR, mod_ir: JavaModIR) -> str:
    pkg = f"{mod_ir.package_name}.entity"
    base_import = (
        "net.minecraft.world.entity.monster.Monster"
        if entity.base_class == "Monster"
        else "net.minecraft.world.entity.PathfinderMob"
    )
    goal_lines = [
        f"        this.goalSelector.addGoal({g.priority}, {g.java_expr});"
        for g in entity.goals if g.goal_type == "goal"
    ]
    target_lines = [
        f"        this.targetSelector.addGoal({g.priority}, {g.java_expr});"
        for g in entity.goals if g.goal_type == "target"
    ]
    goals_body = "\n".join(goal_lines + target_lines)

    nav_line = ""
    nav_import = ""
    if entity.navigation == "fly":
        nav_import = "import net.minecraft.world.entity.ai.navigation.FlyingPathNavigation;\nimport net.minecraft.world.entity.ai.navigation.PathNavigation;\n"
        nav_line = (
            "\n    @Override\n"
            "    protected PathNavigation createNavigation(Level level) {\n"
            "        return new FlyingPathNavigation(this, level);\n"
            "    }\n"
        )
    elif entity.navigation == "swim":
        nav_import = "import net.minecraft.world.entity.ai.navigation.WaterBoundPathNavigation;\nimport net.minecraft.world.entity.ai.navigation.PathNavigation;\n"
        nav_line = (
            "\n    @Override\n"
            "    protected PathNavigation createNavigation(Level level) {\n"
            "        return new WaterBoundPathNavigation(this, level);\n"
            "    }\n"
        )

    attr_method = (
        "Monster.createMonsterAttributes()"
        if entity.base_class == "Monster"
        else "Mob.createMobAttributes()"
    )
    attack_attr = (
        f"            .add(Attributes.ATTACK_DAMAGE, {entity.attack_damage:.2f}D)\n"
        if entity.attack_damage > 0 or entity.base_class == "Monster"
        else ""
    )

    equip_note = ""
    if entity.equipment_items:
        equip_note = f"\n    // Bedrock equipment table reference: {', '.join(entity.equipment_items)}\n"

    unsupported_note = ""
    if entity.unsupported_components:
        unsupported_note = (
            "\n    // Partially converted / unsupported Bedrock components (review manually):\n"
            + "\n".join(f"    // - {c}" for c in entity.unsupported_components)
            + "\n"
        )

    ride_import = ""
    ride_method = ""
    if entity.is_rideable:
        ride_import = "import net.minecraft.world.InteractionHand;\nimport net.minecraft.world.InteractionResult;\n"
        ride_method = (
            "\n    @Override\n"
            "    protected InteractionResult mobInteract(Player player, InteractionHand hand) {\n"
            "        if (!this.level().isClientSide() && !player.isSecondaryUseActive()) {\n"
            "            player.startRiding(this);\n"
            "        }\n"
            "        return InteractionResult.sidedSuccess(this.level().isClientSide());\n"
            "    }\n"
        )

    return f"""package {pkg};

import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.goal.AvoidEntityGoal;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.ai.goal.LeapAtTargetGoal;
import net.minecraft.world.entity.ai.goal.LookAtPlayerGoal;
import net.minecraft.world.entity.ai.goal.MeleeAttackGoal;
import net.minecraft.world.entity.ai.goal.PanicGoal;
import net.minecraft.world.entity.ai.goal.RandomLookAroundGoal;
import net.minecraft.world.entity.ai.goal.TemptGoal;
import net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal;
import net.minecraft.world.entity.ai.goal.target.HurtByTargetGoal;
import net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal;
{nav_import}{ride_import}import {base_import};
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.Level;

/**
 * Converted from Bedrock entity: {mod_ir.mod_id}:{entity.id}
 */
public class {entity.class_name} extends {entity.base_class} {{
{equip_note}{unsupported_note}    public {entity.class_name}(EntityType<? extends {entity.base_class}> entityType, Level level) {{
        super(entityType, level);
    }}

    @Override
    protected void registerGoals() {{
{goals_body}
    }}
{nav_line}{ride_method}
    public static AttributeSupplier.Builder createAttributes() {{
        return {attr_method}
            .add(Attributes.MAX_HEALTH, {entity.max_health:.2f}D)
            .add(Attributes.MOVEMENT_SPEED, {entity.movement_speed:.3f}D)
{attack_attr}            .add(Attributes.FOLLOW_RANGE, {entity.follow_range:.2f}D)
            .add(Attributes.KNOCKBACK_RESISTANCE, {entity.knockback_resistance:.2f}D);
    }}
}}
"""


def generate_entity_model_class(entity: EntityIR, mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    """Generate a HierarchicalModel<E> from Bedrock geometry + animation IR."""
    pkg = f"{mod_ir.package_name}.client.model"
    entity_fqn = f"{mod_ir.package_name}.entity.{entity.class_name}"
    rl_call = adapter.rl(mod_ir.mod_id, entity.id)

    bone_fields: List[str] = []
    bone_getters: List[str] = []
    build_lines: List[str] = []
    anim_lines: List[str] = []

    if entity.geometry and entity.geometry.bones:
        tex_w = max(1, entity.geometry.texture_width)
        tex_h = max(1, entity.geometry.texture_height)
        seen_names: Dict[str, str] = {}
        parent_map: Dict[str, List[GeometryBoneIR]] = {}

        for bone in entity.geometry.bones:
            vname = _safe_var(bone.name)
            while vname in seen_names.values():
                vname += "_2"
            seen_names[bone.name] = vname
            bone_fields.append(f"    private final ModelPart {vname};")
            parent_key = bone.parent or "__root__"
            parent_map.setdefault(parent_key, []).append(bone)

        # Emit hierarchy in BFS order from root
        emitted: set[str] = set()
        queue: List[GeometryBoneIR] = list(parent_map.get("__root__", []))
        while queue:
            bone = queue.pop(0)
            if bone.name in emitted:
                continue
            emitted.add(bone.name)
            vname = seen_names[bone.name]
            parent_var = f"root" if not bone.parent or bone.parent not in seen_names else f"part_{seen_names[bone.parent]}"
            if bone.parent and bone.parent in seen_names:
                bone_getters.append(f'        this.{vname} = this.root.getChild("{bone.parent}").getChild("{bone.name}");' if False else "")
            px, py, pz = bone.pivot
            rx, ry, rz = bone.rotation
            cube_expr = "CubeListBuilder.create()"
            for cube in bone.cubes:
                ox, oy, oz = cube.origin
                sx, sy, sz = cube.size
                u, v = int(cube.uv[0]), int(cube.uv[1])
                inf = f", new CubeDeformation({cube.inflate:.2f}F)" if abs(cube.inflate) > 0.001 else ""
                mirror = ".mirror()" if cube.mirror else ""
                cube_expr += f"{mirror}.texOffs({u}, {v}).addBox({ox:.2f}F, {-oy - sy:.2f}F, {oz:.2f}F, {sx:.2f}F, {sy:.2f}F, {sz:.2f}F{inf})"
            build_lines.append(
                f'        PartDefinition part_{vname} = {parent_var}.addOrReplaceChild("{bone.name}", {cube_expr}, '
                f'PartPose.offsetAndRotation({px:.2f}F, {24.0 - py:.2f}F, {pz:.2f}F, '
                f'{rx:.4f}F * ((float) Math.PI / 180.0F), '
                f'{ry:.4f}F * ((float) Math.PI / 180.0F), '
                f'{rz:.4f}F * ((float) Math.PI / 180.0F)));'
            )
            for child in parent_map.get(bone.name, []):
                queue.append(child)

        # Build nested getChild chains safely
        bone_getters = []
        bone_by_name = {b.name: b for b in entity.geometry.bones}
        for bone in entity.geometry.bones:
            chain: List[str] = []
            cur: GeometryBoneIR | None = bone
            guard = 0
            while cur is not None and guard < 16:
                chain.append(cur.name)
                cur = bone_by_name.get(cur.parent) if cur.parent else None
                guard += 1
            chain.reverse()
            getter = "this.modelRoot" + "".join(f'.getChild("{n}")' for n in chain)
            bone_getters.append(f"        this.{seen_names[bone.name]} = {getter};")

        # Animation translation preview lines in setupAnim
        for anim in entity.animations:
            anim_lines.append(f"        // Bedrock animation: {anim.identifier} (loop={str(anim.loop).lower()}, length={anim.length}s)")
            for ch in anim.bone_channels:
                if ch.bone_name not in seen_names:
                    continue
                bv = seen_names[ch.bone_name]
                if ch.channel == "rotation" and ch.java_expr and ch.is_fully_translated:
                    ex, ey, ez = ch.java_expr
                    anim_lines.append(f"        this.{bv}.xRot += ({ex}) * ((float) Math.PI / 180.0F);")
                    anim_lines.append(f"        this.{bv}.yRot += ({ey}) * ((float) Math.PI / 180.0F);")
                    anim_lines.append(f"        this.{bv}.zRot += ({ez}) * ((float) Math.PI / 180.0F);")
                elif not ch.is_fully_translated:
                    anim_lines.append(f"        // TODO manual animation review for bone '{ch.bone_name}' channel '{ch.channel}': {ch.molang_expr}")

        if not anim_lines:
            anim_lines.append("        // Procedural walk/idle motion fallback")
            for bname, bv in seen_names.items():
                if "leg" in bname.lower():
                    sign = "" if "left" in bname.lower() or "1" in bname else "-"
                    anim_lines.append(f"        this.{bv}.xRot = {sign}Mth.cos(limbSwing * 0.6662F) * 1.4F * limbSwingAmount;")
    else:
        tex_w, tex_h = 64, 32
        bone_fields.append("    private final ModelPart body;")
        bone_getters.append('        this.body = this.modelRoot.getChild("body");')
        build_lines.append(
            '        root.addOrReplaceChild("body", CubeListBuilder.create().texOffs(0, 0).addBox(-4.0F, -8.0F, -4.0F, 8.0F, 8.0F, 8.0F), PartPose.offset(0.0F, 24.0F, 0.0F));'
        )
        anim_lines.append("        this.body.yRot = netHeadYaw * ((float) Math.PI / 180.0F) * 0.25F;")

    fields_str = "\n".join(bone_fields)
    getters_str = "\n".join(bone_getters)
    build_str = "\n".join(build_lines)
    anim_str = "\n".join(anim_lines)

    return f"""package {pkg};

import {entity_fqn};
import net.minecraft.client.model.HierarchicalModel;
import net.minecraft.client.model.geom.ModelLayerLocation;
import net.minecraft.client.model.geom.ModelPart;
import net.minecraft.client.model.geom.PartPose;
import net.minecraft.client.model.geom.builders.CubeDeformation;
import net.minecraft.client.model.geom.builders.CubeListBuilder;
import net.minecraft.client.model.geom.builders.LayerDefinition;
import net.minecraft.client.model.geom.builders.MeshDefinition;
import net.minecraft.client.model.geom.builders.PartDefinition;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.util.Mth;

/**
 * Generated entity model for {mod_ir.mod_id}:{entity.id}
 * Extends HierarchicalModel for cross-version renderToBuffer compatibility.
 */
public class {entity.model_class_name} extends HierarchicalModel<{entity.class_name}> {{
    public static final ModelLayerLocation LAYER_LOCATION = new ModelLayerLocation({rl_call}, "main");

    private final ModelPart modelRoot;
{fields_str}

    public {entity.model_class_name}(ModelPart modelRoot) {{
        this.modelRoot = modelRoot;
{getters_str}
    }}

    public static LayerDefinition createBodyLayer() {{
        MeshDefinition mesh = new MeshDefinition();
        PartDefinition root = mesh.getRoot();
{build_str}
        return LayerDefinition.create(mesh, {tex_w}, {tex_h});
    }}

    @Override
    public ModelPart root() {{
        return this.modelRoot;
    }}

    @Override
    public void setupAnim({entity.class_name} entity, float limbSwing, float limbSwingAmount, float ageInTicks, float netHeadYaw, float headPitch) {{
        this.root().getAllParts().forEach(ModelPart::resetPose);
        float animTime = ageInTicks * 0.05F;
{anim_str}
    }}
}}
"""


def generate_entity_renderer_class(entity: EntityIR, mod_ir: JavaModIR, adapter: VersionAdapter) -> str:
    pkg = f"{mod_ir.package_name}.client.renderer"
    entity_fqn = f"{mod_ir.package_name}.entity.{entity.class_name}"
    model_fqn = f"{mod_ir.package_name}.client.model.{entity.model_class_name}"
    rl_call = adapter.rl(mod_ir.mod_id, entity.texture_rel_path)

    scale_override = ""
    if abs(entity.scale - 1.0) > 0.01:
        scale_override = (
            "\n    @Override\n"
            f"    protected void scale({entity.class_name} entity, PoseStack poseStack, float partialTick) {{\n"
            f"        poseStack.scale({entity.scale:.2f}F, {entity.scale:.2f}F, {entity.scale:.2f}F);\n"
            "    }\n"
        )

    return f"""package {pkg};

import com.mojang.blaze3d.vertex.PoseStack;
import {model_fqn};
import {entity_fqn};
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.MobRenderer;
import net.minecraft.resources.ResourceLocation;

/**
 * Generated entity renderer for {mod_ir.mod_id}:{entity.id}
 */
public class {entity.renderer_class_name} extends MobRenderer<{entity.class_name}, {entity.model_class_name}> {{
    private static final ResourceLocation TEXTURE = {rl_call};

    public {entity.renderer_class_name}(EntityRendererProvider.Context context) {{
        super(context, new {entity.model_class_name}(context.bakeLayer({entity.model_class_name}.LAYER_LOCATION)), {max(0.2, entity.width * 0.6):.2f}F);
    }}

    @Override
    public ResourceLocation getTextureLocation({entity.class_name} entity) {{
        return TEXTURE;
    }}
{scale_override}}}
"""


def generate_script_events_class(mod_ir: JavaModIR) -> str:
    """Generate a compilable Java class documenting & implementing translated script hooks."""
    pkg = mod_ir.package_name
    methods: List[str] = []
    for h in mod_ir.script_handlers:
        mname = _safe_var(h.id)
        action_lines: List[str] = []
        for a in h.actions:
            if a.action_type == "send_message":
                msg = _escape_java_str(a.detail)
                action_lines.append(
                    f'        if (player != null) {{ player.displayClientMessage(Component.literal("{msg}"), false); }}'
                )
            elif a.action_type == "add_effect":
                eff = a.params.get("effect", "speed").upper()
                dur = int(a.params.get("duration_ticks", 100))
                if eff in {"SPEED", "SLOWNESS", "STRENGTH", "REGENERATION", "POISON", "NIGHT_VISION", "HASTE", "JUMP_BOOST"}:
                    eff_field = "MOVEMENT_SPEED" if eff == "SPEED" else ("MOVEMENT_SLOWDOWN" if eff == "SLOWNESS" else ("DAMAGE_BOOST" if eff == "STRENGTH" else ("DIG_SPEED" if eff == "HASTE" else ("JUMP" if eff == "JUMP_BOOST" else eff))))
                    action_lines.append(
                        f'        if (player != null) {{ player.addEffect(new MobEffectInstance(MobEffects.{eff_field}, {dur})); }}'
                    )
                else:
                    action_lines.append(f"        // TODO: Map Bedrock effect '{eff}' (duration={dur} ticks)")
            elif a.action_type == "run_command":
                cmd = _escape_java_str(a.detail)
                action_lines.append(
                    f'        if (server != null) {{ server.getCommands().performPrefixedCommand(server.createCommandSourceStack(), "{cmd}"); }}'
                )
            elif a.action_type == "play_sound":
                action_lines.append(f"        // TODO: Play sound '{_escape_java_str(a.detail)}' via Level.playSound(...) or SoundEvent")
            else:
                action_lines.append(f"        // TODO: {_escape_java_str(a.detail)}")

        snippet_comment = "\n".join(
            f"        // JS: {line}" for line in h.original_snippet.splitlines()[:10]
        )
        body = "\n".join(action_lines) or "        // No deterministic actions extracted."
        methods.append(
            f"""    /**
     * Source: {h.source_file} | Event: {h.event_name} ({h.timing})
     * Status: {"REQUIRES REVIEW" if h.requires_review else "TRANSLATED"} - {h.reason}
     */
    public static void {mname}(MinecraftServer server, Player player) {{
{snippet_comment}
{body}
    }}"""
        )

    methods_str = "\n\n".join(methods) if methods else "    // No Bedrock scripts detected."

    return f"""package {pkg};

import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.player.Player;

/**
 * Reconstructed event handlers from Bedrock @minecraft/server scripts.
 * Review all TODO comments before releasing your converted mod.
 */
public final class ModScriptEvents {{
    private ModScriptEvents() {{}}

{methods_str}
}}
"""


def write_conversion_report(mod_ir: JavaModIR, project_dir: Path) -> None:
    lines = [
        f"# Conversion Report: {mod_ir.display_name} (`{mod_ir.mod_id}`)",
        "",
        f"- **Target Loader**: `{mod_ir.loader}`",
        f"- **Target Minecraft Version**: `{mod_ir.mc_version}`",
        f"- **Blocks Converted**: {len(mod_ir.blocks)}",
        f"- **Items Converted**: {len(mod_ir.items)}",
        f"- **Entities Converted**: {len(mod_ir.entities)}",
        f"- **Recipes Converted**: {len(mod_ir.recipes)} (+ {len(mod_ir.brewing_recipes)} brewing recipes)",
        f"- **Loot Tables Converted**: {len(mod_ir.loot_tables)}",
        f"- **Animations Exported**: {len(mod_ir.animations)} ({len(mod_ir.animation_controllers)} controller(s))",
        f"- **Script Handlers Reconstructed**: {len(mod_ir.script_handlers)}",
        f"- **Textures Converted**: {mod_ir.textures_converted}/{mod_ir.textures_total}",
        f"- **Sound Files Converted**: {mod_ir.sound_files_converted}/{mod_ir.sound_files_total}",
        "",
    ]
    if mod_ir.issues:
        lines.append("## Warnings, Manual Review Items & AI Suggestions")
        lines.append("")
        for issue in mod_ir.issues:
            lines.append(f"### [{issue.severity.upper()}] {issue.category} — `{issue.feature_id}`")
            lines.append(issue.message)
            if issue.suggestion:
                lines.append(f"- **Suggestion**: {issue.suggestion}")
            if issue.ai_snippet:
                lines.append("```java")
                lines.append(issue.ai_snippet)
                lines.append("```")
            lines.append("")
    else:
        lines.append("No warnings or unsupported components detected.")
    write_text(project_dir / "CONVERSION_REPORT.md", "\n".join(lines))


def write_common_sources_and_resources(
    mod_ir: JavaModIR,
    project_dir: Path,
    adapter: VersionAdapter,
) -> None:
    """Write all loader-agnostic Java classes and Minecraft asset/data resources."""
    java_root = project_dir / "src" / "main" / "java" / Path(*mod_ir.package_name.split("."))
    res_root = project_dir / "src" / "main" / "resources"
    assets_root = res_root / "assets" / mod_ir.mod_id
    data_root = res_root / "data" / mod_ir.mod_id

    # 1. Copy original verified assets and write converted PNGs
    for src, rel_dest in mod_ir.asset_copies:
        dest = res_root / rel_dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)

    for rel_dest, data_bytes in mod_ir.generated_pngs:
        dest = res_root / rel_dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data_bytes)

    # Ensure mod icon exists
    icon_dest = assets_root / "icon.png"
    icon_dest.parent.mkdir(parents=True, exist_ok=True)
    if mod_ir.pack_icon_path and mod_ir.pack_icon_path.is_file():
        try:
            with Image.open(mod_ir.pack_icon_path) as img:
                img.convert("RGBA").resize((128, 128)).save(icon_dest, format="PNG")
        except Exception:
            icon_dest.write_bytes(_make_placeholder_png(64, 64))
    else:
        icon_dest.write_bytes(_make_placeholder_png(64, 64))

    # 2. Custom Java Item, Block, Entity, Model, Renderer classes
    for item in mod_ir.items:
        if item.requires_custom_class:
            write_text(
                java_root / "item" / f"{item.class_name}.java",
                generate_custom_item_class(item, mod_ir, adapter),
            )

    for block in mod_ir.blocks:
        if block.requires_custom_class:
            write_text(
                java_root / "block" / f"{block.class_name}.java",
                generate_custom_block_class(block, mod_ir, adapter),
            )

    for entity in mod_ir.entities:
        write_text(
            java_root / "entity" / f"{entity.class_name}.java",
            generate_entity_class(entity, mod_ir),
        )
        write_text(
            java_root / "client" / "model" / f"{entity.model_class_name}.java",
            generate_entity_model_class(entity, mod_ir, adapter),
        )
        write_text(
            java_root / "client" / "renderer" / f"{entity.renderer_class_name}.java",
            generate_entity_renderer_class(entity, mod_ir, adapter),
        )

    if mod_ir.script_handlers:
        write_text(java_root / "ModScriptEvents.java", generate_script_events_class(mod_ir))

    # 3. Blockstates, Block Models, BlockItem Models
    for block in mod_ir.blocks:
        # Blockstate JSON
        write_json(
            assets_root / "blockstates" / f"{block.id}.json",
            {"variants": {"": {"model": f"{mod_ir.mod_id}:block/{block.id}"}}},
        )
        # Block model JSON
        if block.custom_model_json:
            write_json(assets_root / "models" / "block" / f"{block.id}.json", block.custom_model_json)
        else:
            tex_all = block.textures.get("*") or f"{mod_ir.mod_id}:block/{block.id}"
            write_json(
                assets_root / "models" / "block" / f"{block.id}.json",
                {"parent": "minecraft:block/cube_all", "textures": {"all": tex_all}},
            )
        # BlockItem model JSON
        write_json(
            assets_root / "models" / "item" / f"{block.id}.json",
            {"parent": f"{mod_ir.mod_id}:block/{block.id}"},
        )
        # Default self-drop loot table if none explicitly provided
        loot_target = data_root / adapter.loot_table_dir / "blocks" / f"{block.id}.json"
        if not any(lt.rel_path == f"blocks/{block.id}.json" for lt in mod_ir.loot_tables):
            write_json(
                loot_target,
                {
                    "type": "minecraft:block",
                    "pools": [
                        {
                            "rolls": 1,
                            "entries": [{"type": "minecraft:item", "name": f"{mod_ir.mod_id}:{block.id}"}],
                            "conditions": [{"condition": "minecraft:survives_explosion"}],
                        }
                    ],
                },
            )

    # 4. Item Models & Spawn Egg Models
    for item in mod_ir.items:
        parent = "minecraft:item/handheld" if item.handheld else "minecraft:item/generated"
        write_json(
            assets_root / "models" / "item" / f"{item.id}.json",
            {"parent": parent, "textures": {"layer0": item.texture_path}},
        )
    for entity in mod_ir.entities:
        write_json(
            assets_root / "models" / "item" / f"{entity.id}_spawn_egg.json",
            {"parent": "minecraft:item/template_spawn_egg"},
        )

    # 5. Recipes & Loot Tables
    for rec in mod_ir.recipes:
        write_json(data_root / adapter.recipe_dir / f"{rec.id}.json", rec.json_data)

    for lt in mod_ir.loot_tables:
        write_json(data_root / adapter.loot_table_dir / lt.rel_path, lt.json_data)

    # 6. Lang file
    write_json(assets_root / "lang" / "en_us.json", mod_ir.lang_entries)

    # 7. Sounds JSON
    if mod_ir.sounds:
        sounds_json = {
            s.event_name: {"category": s.category, "sounds": s.sounds}
            for s in mod_ir.sounds
        }
        write_json(assets_root / "sounds.json", sounds_json)

    # 8. Particles JSON
    for p_path, p_data in mod_ir.particle_jsons.items():
        write_json(assets_root / "particles" / f"{p_path}.json", p_data)

    # 9. GeckoLib optional geo & animation JSON exports
    for gk_rel, gk_data in mod_ir.geckolib_files.items():
        if gk_rel.startswith("geo/"):
            write_json(assets_root / gk_rel, gk_data)
        else:
            write_json(assets_root / "animations" / gk_rel, gk_data)

    # 10. Conversion report
    write_conversion_report(mod_ir, project_dir)

    # 11. GitHub Actions workflow so users on any device can compile a .jar automatically
    build_wf = f"""name: Build Mod JAR

on:
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: "{adapter.java_version}"
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: "8.8"
      - name: Compile mod JAR
        run: gradle build --no-daemon
      - name: Upload built mod JAR
        uses: actions/upload-artifact@v4
        with:
          name: {mod_ir.mod_id}-{mod_ir.loader}-{mod_ir.mc_version}-jar
          path: |
            build/libs/*.jar
            !build/libs/*-sources.jar
            !build/libs/*-dev.jar
"""
    write_text(project_dir / ".github" / "workflows" / "build-mod.yml", build_wf)
