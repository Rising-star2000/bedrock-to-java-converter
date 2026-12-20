/**
 * Client-side Java mod project generator for Fabric, NeoForge, and Forge.
 * Produces an in-memory Map<relativePath, string | Uint8Array> with Gradle
 * config, Mojang-mapped Java classes, resources, report, and build-mod.yml.
 */

const POTION_FIELD_MAP = {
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
};

function escJava(s) {
  return String(s || "").replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\n/g, "\\n").replace(/\r/g, "");
}

function safeField(n) {
  return n.replace(/[^a-zA-Z0-9_]/g, "_").toUpperCase();
}

function safeVar(n) {
  let c = n.replace(/[^a-zA-Z0-9_]/g, "_").toLowerCase();
  const reserved = new Set([
    "class", "public", "private", "static", "final", "void", "return", "new",
    "this", "super", "default", "switch", "case", "int", "float", "double",
    "boolean", "root", "modelroot", "mesh", "layer_location",
  ]);
  if (reserved.has(c)) c = `bone_${c}`;
  if (c && /^\d/.test(c)) c = `b_${c}`;
  return c || "bone";
}

function jsonStr(obj) {
  return JSON.stringify(obj, null, 2) + "\n";
}

function itemPropsExpr(item, adapter) {
  const parts = ["new Item.Properties()"];
  if (item.durability > 0) parts.push(`.durability(${item.durability})`);
  else if (item.maxStackSize !== 64) parts.push(`.stacksTo(${Math.max(1, Math.min(64, item.maxStackSize))})`);
  if (item.rarity) parts.push(`.rarity(Rarity.${item.rarity})`);
  if (item.itemKind === "food" || item.foodNutrition > 0) {
    const always = item.alwaysEdible ? ".alwaysEdible()" : "";
    parts.push(`.food(new FoodProperties.Builder().nutrition(${item.foodNutrition}).${adapter.foodSaturationMethod}(${item.foodSaturation.toFixed(2)}F)${always}.build())`);
  }
  return parts.join("");
}

function itemCtorExpr(item, adapter, refSuffix = "") {
  const props = itemPropsExpr(item, adapter);
  if (item.requiresCustomClass) {
    let extraArgs = "";
    if (item.placesEntityId) extraArgs = `, () -> ${item.placesEntityId.toUpperCase()}_ENTITY${refSuffix}`;
    else if (item.placesBlockId) extraArgs = `, () -> ${item.placesBlockId.toUpperCase()}_BLOCK${refSuffix}`;
    return `new ${item.className}(${props}${extraArgs})`;
  }
  const is121 = adapter.mcVersion.startsWith("1.21");
  if (item.itemKind === "sword") {
    const bonus = item.damage > 3 ? Math.max(1, Math.round(item.damage - 3)) : 3;
    return is121
      ? `new SwordItem(Tiers.IRON, ${props}.attributes(SwordItem.createAttributes(Tiers.IRON, ${bonus}, -2.4F)))`
      : `new SwordItem(Tiers.IRON, ${bonus}, -2.4F, ${props})`;
  }
  if (item.itemKind === "pickaxe") return is121 ? `new PickaxeItem(Tiers.IRON, ${props}.attributes(PickaxeItem.createAttributes(Tiers.IRON, 1.0F, -2.8F)))` : `new PickaxeItem(Tiers.IRON, 1, -2.8F, ${props})`;
  if (item.itemKind === "axe") return is121 ? `new AxeItem(Tiers.IRON, ${props}.attributes(AxeItem.createAttributes(Tiers.IRON, 6.0F, -3.1F)))` : `new AxeItem(Tiers.IRON, 6.0F, -3.1F, ${props})`;
  if (item.itemKind === "shovel") return is121 ? `new ShovelItem(Tiers.IRON, ${props}.attributes(ShovelItem.createAttributes(Tiers.IRON, 1.5F, -3.0F)))` : `new ShovelItem(Tiers.IRON, 1.5F, -3.0F, ${props})`;
  if (item.itemKind === "hoe") return is121 ? `new HoeItem(Tiers.IRON, ${props}.attributes(HoeItem.createAttributes(Tiers.IRON, -2.0F, -1.0F)))` : `new HoeItem(Tiers.IRON, -2, -1.0F, ${props})`;
  if (item.itemKind === "armor" && item.armorSlot) return `new ArmorItem(ArmorMaterials.IRON, ArmorItem.Type.${item.armorSlot}, ${props})`;
  return `new Item(${props})`;
}

function blockPropsExpr(block) {
  const parts = [
    "BlockBehaviour.Properties.of()",
    `.mapColor(MapColor.${block.mapColor})`,
    `.strength(${block.hardness.toFixed(2)}F, ${block.resistance.toFixed(2)}F)`,
    `.sound(SoundType.${block.soundType})`,
  ];
  if (block.lightLevel > 0) parts.push(`.lightLevel(state -> ${block.lightLevel})`);
  if (!block.hasCollision) parts.push(".noCollission()");
  if (block.renderLayer !== "solid" || block.customModelJson || block.collisionBox) parts.push(".noOcclusion()");
  return parts.join("");
}

function genCustomItemClass(item, modIr, adapter) {
  const imports = new Set([
    "java.util.List",
    "net.minecraft.network.chat.Component",
    "net.minecraft.world.InteractionHand",
    "net.minecraft.world.InteractionResultHolder",
    "net.minecraft.world.entity.player.Player",
    "net.minecraft.world.item.Item",
    "net.minecraft.world.item.ItemStack",
    "net.minecraft.world.item.TooltipFlag",
    "net.minecraft.world.level.Level",
  ]);
  const fields = [];
  let ctorSig = "Properties properties";
  let ctorBody = "        super(properties);";
  let extraMethods = "";

  if (item.placesEntityId) {
    [
      "java.util.function.Supplier",
      "net.minecraft.core.BlockPos",
      "net.minecraft.server.level.ServerLevel",
      "net.minecraft.world.InteractionResult",
      "net.minecraft.world.entity.Entity",
      "net.minecraft.world.entity.EntityType",
      "net.minecraft.world.entity.Mob",
      "net.minecraft.world.item.context.UseOnContext",
    ].forEach((i) => imports.add(i));
    fields.push("    private final Supplier<EntityType<? extends Mob>> entityTypeSupplier;");
    ctorSig = "Properties properties, Supplier<EntityType<? extends Mob>> entityTypeSupplier";
    ctorBody = "        super(properties);\n        this.entityTypeSupplier = entityTypeSupplier;";
    extraMethods += `
    @Override
    public InteractionResult useOn(UseOnContext context) {
        Level level = context.getLevel();
        if (!(level instanceof ServerLevel serverLevel)) {
            return InteractionResult.SUCCESS;
        }
        BlockPos pos = context.getClickedPos();
        BlockPos spawnPos = level.getBlockState(pos).canBeReplaced() ? pos : pos.relative(context.getClickedFace());
        Entity entity = this.entityTypeSupplier.get().create(serverLevel);
        if (entity != null) {
            Player player = context.getPlayer();
            float yaw = player != null ? player.getYRot() + 180.0F : 0.0F;
            entity.moveTo(spawnPos.getX() + 0.5D, spawnPos.getY(), spawnPos.getZ() + 0.5D, yaw, 0.0F);
            serverLevel.addFreshEntity(entity);
            if (player == null || !player.getAbilities().instabuild) {
                context.getItemInHand().shrink(1);
            }
        }
        return InteractionResult.CONSUME;
    }
`;
  } else if (item.placesBlockId) {
    [
      "java.util.function.Supplier",
      "net.minecraft.core.BlockPos",
      "net.minecraft.world.InteractionResult",
      "net.minecraft.world.item.context.UseOnContext",
      "net.minecraft.world.level.block.Block",
    ].forEach((i) => imports.add(i));
    fields.push("    private final Supplier<Block> blockSupplier;");
    ctorSig = "Properties properties, Supplier<Block> blockSupplier";
    ctorBody = "        super(properties);\n        this.blockSupplier = blockSupplier;";
    extraMethods += `
    @Override
    public InteractionResult useOn(UseOnContext context) {
        Level level = context.getLevel();
        BlockPos pos = context.getClickedPos();
        BlockPos targetPos = level.getBlockState(pos).canBeReplaced() ? pos : pos.relative(context.getClickedFace());
        if (!level.getBlockState(targetPos).canBeReplaced()) {
            return InteractionResult.PASS;
        }
        if (!level.isClientSide()) {
            level.setBlock(targetPos, this.blockSupplier.get().defaultBlockState(), 3);
            Player player = context.getPlayer();
            if (player == null || !player.getAbilities().instabuild) {
                context.getItemInHand().shrink(1);
            }
        }
        return InteractionResult.sidedSuccess(level.isClientSide());
    }
`;
  }

  const loreLines = item.lore.map((l) => `        tooltipComponents.add(Component.literal("${escJava(l)}"));`).join("\n");
  const tooltip = item.lore.length
    ? (adapter.mcVersion.startsWith("1.21")
      ? `    @Override\n    public void appendHoverText(ItemStack stack, Item.TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {\n${loreLines}\n        super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);\n    }\n`
      : `    @Override\n    public void appendHoverText(ItemStack stack, Level level, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {\n${loreLines}\n        super.appendHoverText(stack, level, tooltipComponents, tooltipFlag);\n    }\n`)
    : "";
  const useMethod = item.hasCustomUse
    ? `\n    @Override\n    public InteractionResultHolder<ItemStack> use(Level level, Player player, InteractionHand usedHand) {\n        // TODO: Reconstructed from Bedrock minecraft:on_use / custom_components.\n        return InteractionResultHolder.sidedSuccess(player.getItemInHand(usedHand), level.isClientSide());\n    }\n`
    : "";
  const importsBlock = [...imports].sort().map((i) => `import ${i};`).join("\n");
  const fieldsBlock = fields.length ? `${fields.join("\n")}\n\n` : "";
  return `package ${modIr.packageName}.item;\n\n${importsBlock}\n\npublic class ${item.className} extends Item {\n${fieldsBlock}    public ${item.className}(${ctorSig}) {\n${ctorBody}\n    }\n\n${extraMethods}${tooltip}${useMethod}}\n`;
}

function genCustomBlockClass(block, modIr, adapter) {
  const imports = new Set([
    "net.minecraft.core.BlockPos",
    "net.minecraft.world.level.block.Block",
    "net.minecraft.world.level.block.state.BlockState",
  ]);
  const fields = [], ctor = [], methods = [];
  if (block.collisionBox) {
    const [x1, y1, z1, x2, y2, z2] = block.collisionBox;
    imports.add("net.minecraft.world.level.BlockGetter");
    imports.add("net.minecraft.world.phys.shapes.CollisionContext");
    imports.add("net.minecraft.world.phys.shapes.VoxelShape");
    fields.push(`    private static final VoxelShape SHAPE = Block.box(${x1.toFixed(2)}D, ${y1.toFixed(2)}D, ${z1.toFixed(2)}D, ${x2.toFixed(2)}D, ${y2.toFixed(2)}D, ${z2.toFixed(2)}D);`);
    methods.push(`    @Override\n    ${adapter.mcVersion.startsWith("1.21") ? "protected" : "public"} VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext context) {\n        return SHAPE;\n    }`);
  }
  if (block.stateProperties.length) {
    imports.add("net.minecraft.world.level.block.state.StateDefinition");
    const names = [];
    let chain = "this.stateDefinition.any()";
    for (const p of block.stateProperties) {
      const fn = safeField(p.name);
      names.push(fn);
      if (p.propType === "boolean") {
        imports.add("net.minecraft.world.level.block.state.properties.BooleanProperty");
        fields.push(`    public static final BooleanProperty ${fn} = BooleanProperty.create("${p.name}");`);
        chain += `.setValue(${fn}, ${Boolean(p.defaultValue)})`;
      } else {
        imports.add("net.minecraft.world.level.block.state.properties.IntegerProperty");
        const mn = p.values[0], mx = Math.max(mn + 1, p.values[1]);
        const dv = Math.max(mn, Math.min(mx, p.defaultValue));
        fields.push(`    public static final IntegerProperty ${fn} = IntegerProperty.create("${p.name}", ${mn}, ${mx});`);
        chain += `.setValue(${fn}, ${dv})`;
      }
    }
    ctor.push(`        this.registerDefaultState(${chain});`);
    methods.push(`    @Override\n    protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {\n        builder.add(${names.join(", ")});\n    }`);
  }
  if (block.hasInteraction) {
    imports.add("net.minecraft.world.InteractionResult");
    imports.add("net.minecraft.world.entity.player.Player");
    imports.add("net.minecraft.world.level.Level");
    imports.add("net.minecraft.world.phys.BlockHitResult");
    if (adapter.mcVersion.startsWith("1.21")) {
      methods.push(`    @Override\n    protected InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hitResult) {\n        // TODO: Reconstructed from Bedrock minecraft:on_interact / custom_components.\n        return InteractionResult.sidedSuccess(level.isClientSide);\n    }`);
    } else {
      imports.add("net.minecraft.world.InteractionHand");
      methods.push(`    @Override\n    public InteractionResult use(BlockState state, Level level, BlockPos pos, Player player, InteractionHand hand, BlockHitResult hitResult) {\n        // TODO: Reconstructed from Bedrock minecraft:on_interact / custom_components.\n        return InteractionResult.sidedSuccess(level.isClientSide);\n    }`);
    }
  }
  const imp = [...imports].sort().map((i) => `import ${i};`).join("\n");
  return `package ${modIr.packageName}.block;\n\n${imp}\n\npublic class ${block.className} extends Block {\n${fields.join("\n")}\n\n    public ${block.className}(Properties properties) {\n        super(properties);\n${ctor.join("\n")}\n    }\n\n${methods.join("\n\n")}\n}\n`;
}

function genEntityClass(e, modIr) {
  const baseImp = e.baseClass === "Monster" ? "net.minecraft.world.entity.monster.Monster" : "net.minecraft.world.entity.PathfinderMob";
  const goals = e.goals.filter((g) => g.goalType === "goal").map((g) => `        this.goalSelector.addGoal(${g.priority}, ${g.javaExpr});`);
  const targets = e.goals.filter((g) => g.goalType === "target").map((g) => `        this.targetSelector.addGoal(${g.priority}, ${g.javaExpr});`);
  const navImp = e.navigation === "fly"
    ? "import net.minecraft.world.entity.ai.navigation.FlyingPathNavigation;\nimport net.minecraft.world.entity.ai.navigation.PathNavigation;\n"
    : (e.navigation === "swim" ? "import net.minecraft.world.entity.ai.navigation.WaterBoundPathNavigation;\nimport net.minecraft.world.entity.ai.navigation.PathNavigation;\n" : "");
  const navMethod = e.navigation === "fly"
    ? "\n    @Override\n    protected PathNavigation createNavigation(Level level) { return new FlyingPathNavigation(this, level); }\n"
    : (e.navigation === "swim" ? "\n    @Override\n    protected PathNavigation createNavigation(Level level) { return new WaterBoundPathNavigation(this, level); }\n" : "");
  const rideImp = e.isRideable
    ? "import net.minecraft.world.InteractionHand;\nimport net.minecraft.world.InteractionResult;\n"
    : "";
  const rideMethod = e.isRideable
    ? `\n    @Override\n    protected InteractionResult mobInteract(Player player, InteractionHand hand) {\n        if (!this.level().isClientSide() && !player.isSecondaryUseActive()) {\n            player.startRiding(this);\n        }\n        return InteractionResult.sidedSuccess(this.level().isClientSide());\n    }\n`
    : "";
  const attrBase = e.baseClass === "Monster" ? "Monster.createMonsterAttributes()" : "Mob.createMobAttributes()";
  const atk = (e.attackDamage > 0 || e.baseClass === "Monster") ? `            .add(Attributes.ATTACK_DAMAGE, ${e.attackDamage.toFixed(2)}D)\n` : "";

  return `package ${modIr.packageName}.entity;\n\nimport net.minecraft.world.entity.EntityType;\nimport net.minecraft.world.entity.Mob;\nimport net.minecraft.world.entity.ai.attributes.AttributeSupplier;\nimport net.minecraft.world.entity.ai.attributes.Attributes;\nimport net.minecraft.world.entity.ai.goal.AvoidEntityGoal;\nimport net.minecraft.world.entity.ai.goal.FloatGoal;\nimport net.minecraft.world.entity.ai.goal.LeapAtTargetGoal;\nimport net.minecraft.world.entity.ai.goal.LookAtPlayerGoal;\nimport net.minecraft.world.entity.ai.goal.MeleeAttackGoal;\nimport net.minecraft.world.entity.ai.goal.PanicGoal;\nimport net.minecraft.world.entity.ai.goal.RandomLookAroundGoal;\nimport net.minecraft.world.entity.ai.goal.TemptGoal;\nimport net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal;\nimport net.minecraft.world.entity.ai.goal.target.HurtByTargetGoal;\nimport net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal;\n${navImp}${rideImp}import ${baseImp};\nimport net.minecraft.world.entity.player.Player;\nimport net.minecraft.world.item.Items;\nimport net.minecraft.world.level.Level;\n\npublic class ${e.className} extends ${e.baseClass} {\n    public ${e.className}(EntityType<? extends ${e.baseClass}> entityType, Level level) {\n        super(entityType, level);\n    }\n\n    @Override\n    protected void registerGoals() {\n${[...goals, ...targets].join("\n")}\n    }\n${navMethod}${rideMethod}\n    public static AttributeSupplier.Builder createAttributes() {\n        return ${attrBase}\n            .add(Attributes.MAX_HEALTH, ${e.maxHealth.toFixed(2)}D)\n            .add(Attributes.MOVEMENT_SPEED, ${e.movementSpeed.toFixed(3)}D)\n${atk}            .add(Attributes.FOLLOW_RANGE, ${e.followRange.toFixed(2)}D)\n            .add(Attributes.KNOCKBACK_RESISTANCE, ${e.knockbackResistance.toFixed(2)}D);\n    }\n}\n`;
}

function genEntityModelClass(e, modIr, adapter) {
  const fields = [], getters = [], builds = [], anims = [];
  let texW = 64, texH = 32;
  if (e.geometry?.bones?.length) {
    texW = Math.max(1, e.geometry.textureWidth);
    texH = Math.max(1, e.geometry.textureHeight);
    const seen = {};
    const parentMap = {};
    for (const b of e.geometry.bones) {
      let vn = safeVar(b.name);
      while (Object.values(seen).includes(vn)) vn += "_2";
      seen[b.name] = vn;
      fields.push(`    private final ModelPart ${vn};`);
      const pk = b.parent || "__root__";
      if (!parentMap[pk]) parentMap[pk] = [];
      parentMap[pk].push(b);
    }
    const queue = [...(parentMap.__root__ || [])];
    const emitted = new Set();
    while (queue.length) {
      const b = queue.shift();
      if (emitted.has(b.name)) continue;
      emitted.add(b.name);
      const vn = seen[b.name];
      const pvar = b.parent && seen[b.parent] ? `part_${seen[b.parent]}` : "root";
      let cubes = "CubeListBuilder.create()";
      for (const c of b.cubes) {
        const [ox, oy, oz] = c.origin, [sx, sy, sz] = c.size;
        const inf = Math.abs(c.inflate) > 0.001 ? `, new CubeDeformation(${c.inflate.toFixed(2)}F)` : "";
        cubes += `${c.mirror ? ".mirror()" : ""}.texOffs(${Math.round(c.uv[0])}, ${Math.round(c.uv[1])}).addBox(${ox.toFixed(2)}F, ${(-oy - sy).toFixed(2)}F, ${oz.toFixed(2)}F, ${sx.toFixed(2)}F, ${sy.toFixed(2)}F, ${sz.toFixed(2)}F${inf})`;
      }
      const [px, py, pz] = b.pivot, [rx, ry, rz] = b.rotation;
      builds.push(`        PartDefinition part_${vn} = ${pvar}.addOrReplaceChild("${b.name}", ${cubes}, PartPose.offsetAndRotation(${px.toFixed(2)}F, ${(24 - py).toFixed(2)}F, ${pz.toFixed(2)}F, ${rx.toFixed(4)}F * ((float) Math.PI / 180.0F), ${ry.toFixed(4)}F * ((float) Math.PI / 180.0F), ${rz.toFixed(4)}F * ((float) Math.PI / 180.0F)));`);
      for (const ch of parentMap[b.name] || []) queue.push(ch);
    }
    const byName = Object.fromEntries(e.geometry.bones.map((b) => [b.name, b]));
    for (const b of e.geometry.bones) {
      const chain = [];
      let cur = b, guard = 0;
      while (cur && guard < 16) { chain.push(cur.name); cur = cur.parent ? byName[cur.parent] : null; guard += 1; }
      chain.reverse();
      getters.push(`        this.${seen[b.name]} = this.modelRoot${chain.map((n) => `.getChild("${n}")`).join("")};`);
    }
    for (const a of e.animations || []) {
      anims.push(`        // Bedrock animation: ${a.identifier}`);
      for (const ch of a.boneChannels) {
        if (!seen[ch.boneName]) continue;
        if (ch.channel === "rotation" && ch.javaExpr && ch.isFullyTranslated) {
          anims.push(`        this.${seen[ch.boneName]}.xRot += (${ch.javaExpr[0]}) * ((float) Math.PI / 180.0F);`);
          anims.push(`        this.${seen[ch.boneName]}.yRot += (${ch.javaExpr[1]}) * ((float) Math.PI / 180.0F);`);
          anims.push(`        this.${seen[ch.boneName]}.zRot += (${ch.javaExpr[2]}) * ((float) Math.PI / 180.0F);`);
        } else {
          anims.push(`        // TODO manual animation review for '${ch.boneName}'.'${ch.channel}'`);
        }
      }
    }
    if (!anims.length) {
      for (const [bn, vn] of Object.entries(seen)) {
        if (bn.toLowerCase().includes("leg")) {
          const sign = bn.toLowerCase().includes("left") ? "" : "-";
          anims.push(`        this.${vn}.xRot = ${sign}Mth.cos(limbSwing * 0.6662F) * 1.4F * limbSwingAmount;`);
        }
      }
    }
  } else {
    fields.push("    private final ModelPart body;");
    getters.push('        this.body = this.modelRoot.getChild("body");');
    builds.push('        root.addOrReplaceChild("body", CubeListBuilder.create().texOffs(0, 0).addBox(-4.0F, -8.0F, -4.0F, 8.0F, 8.0F, 8.0F), PartPose.offset(0.0F, 24.0F, 0.0F));');
    anims.push("        this.body.yRot = netHeadYaw * ((float) Math.PI / 180.0F) * 0.25F;");
  }

  return `package ${modIr.packageName}.client.model;\n\nimport ${modIr.packageName}.entity.${e.className};\nimport net.minecraft.client.model.HierarchicalModel;\nimport net.minecraft.client.model.geom.ModelLayerLocation;\nimport net.minecraft.client.model.geom.ModelPart;\nimport net.minecraft.client.model.geom.PartPose;\nimport net.minecraft.client.model.geom.builders.CubeDeformation;\nimport net.minecraft.client.model.geom.builders.CubeListBuilder;\nimport net.minecraft.client.model.geom.builders.LayerDefinition;\nimport net.minecraft.client.model.geom.builders.MeshDefinition;\nimport net.minecraft.client.model.geom.builders.PartDefinition;\nimport net.minecraft.resources.ResourceLocation;\nimport net.minecraft.util.Mth;\n\npublic class ${e.modelClassName} extends HierarchicalModel<${e.className}> {\n    public static final ModelLayerLocation LAYER_LOCATION = new ModelLayerLocation(${adapter.rl(modIr.modId, e.id)}, "main");\n\n    private final ModelPart modelRoot;\n${fields.join("\n")}\n\n    public ${e.modelClassName}(ModelPart modelRoot) {\n        this.modelRoot = modelRoot;\n${getters.join("\n")}\n    }\n\n    public static LayerDefinition createBodyLayer() {\n        MeshDefinition mesh = new MeshDefinition();\n        PartDefinition root = mesh.getRoot();\n${builds.join("\n")}\n        return LayerDefinition.create(mesh, ${texW}, ${texH});\n    }\n\n    @Override\n    public ModelPart root() { return this.modelRoot; }\n\n    @Override\n    public void setupAnim(${e.className} entity, float limbSwing, float limbSwingAmount, float ageInTicks, float netHeadYaw, float headPitch) {\n        this.root().getAllParts().forEach(ModelPart::resetPose);\n        float animTime = ageInTicks * 0.05F;\n${anims.join("\n")}\n    }\n}\n`;
}

function genEntityRendererClass(e, modIr, adapter) {
  const sc = Math.abs(e.scale - 1) > 0.01
    ? `\n    @Override\n    protected void scale(${e.className} entity, PoseStack poseStack, float partialTick) {\n        poseStack.scale(${e.scale.toFixed(2)}F, ${e.scale.toFixed(2)}F, ${e.scale.toFixed(2)}F);\n    }\n`
    : "";
  return `package ${modIr.packageName}.client.renderer;\n\nimport com.mojang.blaze3d.vertex.PoseStack;\nimport ${modIr.packageName}.client.model.${e.modelClassName};\nimport ${modIr.packageName}.entity.${e.className};\nimport net.minecraft.client.renderer.entity.EntityRendererProvider;\nimport net.minecraft.client.renderer.entity.MobRenderer;\nimport net.minecraft.resources.ResourceLocation;\n\npublic class ${e.rendererClassName} extends MobRenderer<${e.className}, ${e.modelClassName}> {\n    private static final ResourceLocation TEXTURE = ${adapter.rl(modIr.modId, e.textureRelPath)};\n\n    public ${e.rendererClassName}(EntityRendererProvider.Context context) {\n        super(context, new ${e.modelClassName}(context.bakeLayer(${e.modelClassName}.LAYER_LOCATION)), ${Math.max(0.2, e.width * 0.6).toFixed(2)}F);\n    }\n\n    @Override\n    public ResourceLocation getTextureLocation(${e.className} entity) { return TEXTURE; }\n${sc}}\n`;
}

function genScriptEventsClass(modIr) {
  const methods = modIr.scriptHandlers.map((h) => {
    const mname = safeVar(h.id);
    const lines = h.actions.map((a) => {
      if (a.actionType === "send_message") return `        if (player != null) { player.displayClientMessage(Component.literal("${escJava(a.detail)}"), false); }`;
      if (a.actionType === "add_effect") {
        const eff = String(a.params.effect || "speed").toUpperCase();
        const map = { SPEED: "MOVEMENT_SPEED", SLOWNESS: "MOVEMENT_SLOWDOWN", STRENGTH: "DAMAGE_BOOST", HASTE: "DIG_SPEED", JUMP_BOOST: "JUMP", REGENERATION: "REGENERATION", POISON: "POISON", NIGHT_VISION: "NIGHT_VISION" };
        return map[eff]
          ? `        if (player != null) { player.addEffect(new MobEffectInstance(MobEffects.${map[eff]}, ${Number(a.params.durationTicks) || 100})); }`
          : `        // TODO: Map Bedrock effect '${eff}'`;
      }
      if (a.actionType === "run_command") return `        if (server != null) { server.getCommands().performPrefixedCommand(server.createCommandSourceStack(), "${escJava(a.detail)}"); }`;
      return `        // TODO: ${escJava(a.detail)}`;
    }).join("\n");
    const jsComments = h.originalSnippet.split(/\r?\n/).slice(0, 8).map((l) => `        // JS: ${l}`).join("\n");
    return `    public static void ${mname}(MinecraftServer server, Player player) {\n${jsComments}\n${lines}\n    }`;
  }).join("\n\n");
  return `package ${modIr.packageName};\n\nimport net.minecraft.network.chat.Component;\nimport net.minecraft.server.MinecraftServer;\nimport net.minecraft.world.effect.MobEffectInstance;\nimport net.minecraft.world.effect.MobEffects;\nimport net.minecraft.world.entity.player.Player;\n\npublic final class ModScriptEvents {\n    private ModScriptEvents() {}\n\n${methods}\n}\n`;
}

function genCommonFiles(files, modIr, adapter) {
  const pkgPath = modIr.packageName.replace(/\./g, "/");
  const javaRoot = `src/main/java/${pkgPath}`;
  const resRoot = "src/main/resources";
  const assetsRoot = `${resRoot}/assets/${modIr.modId}`;
  const dataRoot = `${resRoot}/data/${modIr.modId}`;

  for (const [rel, bytes] of modIr.binaryAssets) files.set(`${resRoot}/${rel}`, bytes);
  for (const [rel, text] of modIr.textAssets) files.set(`${resRoot}/${rel}`, text);
  if (modIr.packIconBytes) files.set(`${assetsRoot}/icon.png`, modIr.packIconBytes);

  for (const item of modIr.items) {
    if (item.requiresCustomClass) files.set(`${javaRoot}/item/${item.className}.java`, genCustomItemClass(item, modIr, adapter));
    files.set(`${assetsRoot}/models/item/${item.id}.json`, jsonStr({ parent: item.handheld ? "minecraft:item/handheld" : "minecraft:item/generated", textures: { layer0: item.texturePath } }));
  }

  for (const block of modIr.blocks) {
    if (block.requiresCustomClass) files.set(`${javaRoot}/block/${block.className}.java`, genCustomBlockClass(block, modIr, adapter));
    files.set(`${assetsRoot}/blockstates/${block.id}.json`, jsonStr({ variants: { "": { model: `${modIr.modId}:block/${block.id}` } } }));
    files.set(`${assetsRoot}/models/block/${block.id}.json`, jsonStr(block.customModelJson || { parent: "minecraft:block/cube_all", textures: { all: block.textures["*"] || `${modIr.modId}:block/${block.id}` } }));
    files.set(`${assetsRoot}/models/item/${block.id}.json`, jsonStr({ parent: `${modIr.modId}:block/${block.id}` }));
    if (!modIr.lootTables.some((lt) => lt.relPath === `blocks/${block.id}.json`)) {
      files.set(`${dataRoot}/${adapter.lootTableDir}/blocks/${block.id}.json`, jsonStr({
        type: "minecraft:block",
        pools: [{ rolls: 1, entries: [{ type: "minecraft:item", name: `${modIr.modId}:${block.id}` }], conditions: [{ condition: "minecraft:survives_explosion" }] }],
      }));
    }
  }

  for (const e of modIr.entities) {
    files.set(`${javaRoot}/entity/${e.className}.java`, genEntityClass(e, modIr));
    files.set(`${javaRoot}/client/model/${e.modelClassName}.java`, genEntityModelClass(e, modIr, adapter));
    files.set(`${javaRoot}/client/renderer/${e.rendererClassName}.java`, genEntityRendererClass(e, modIr, adapter));
    files.set(`${assetsRoot}/models/item/${e.id}_spawn_egg.json`, jsonStr({ parent: "minecraft:item/template_spawn_egg" }));
  }

  if (modIr.scriptHandlers.length) files.set(`${javaRoot}/ModScriptEvents.java`, genScriptEventsClass(modIr));
  for (const r of modIr.recipes) files.set(`${dataRoot}/${adapter.recipeDir}/${r.id}.json`, jsonStr(r.jsonData));
  for (const lt of modIr.lootTables) files.set(`${dataRoot}/${adapter.lootTableDir}/${lt.relPath}`, jsonStr(lt.jsonData));
  files.set(`${assetsRoot}/lang/en_us.json`, jsonStr(modIr.langEntries));

  if (modIr.sounds.length) {
    const sObj = {};
    for (const s of modIr.sounds) sObj[s.eventName] = { category: s.category, sounds: s.sounds };
    files.set(`${assetsRoot}/sounds.json`, jsonStr(sObj));
  }
  for (const [pPath, pData] of Object.entries(modIr.particleJsons)) {
    files.set(`${assetsRoot}/particles/${pPath}.json`, jsonStr(pData));
  }
  for (const [gkKey, gkData] of Object.entries(modIr.geckolibFiles)) {
    files.set(gkKey.startsWith("geo/") ? `${assetsRoot}/${gkKey}` : `${assetsRoot}/animations/${gkKey}`, jsonStr(gkData));
  }

  // CONVERSION_REPORT.md
  const reportLines = [
    `# Conversion Report: ${modIr.displayName} (\`${modIr.modId}\`)`,
    "",
    `- **Target Loader**: \`${modIr.loader}\``,
    `- **Target Minecraft Version**: \`${modIr.mcVersion}\``,
    `- **Blocks**: ${modIr.blocks.length} | **Items**: ${modIr.items.length} | **Entities**: ${modIr.entities.length}`,
    `- **Recipes**: ${modIr.recipes.length} (+${modIr.brewingRecipes.length} brewing) | **Loot Tables**: ${modIr.lootTables.length}`,
    `- **Animations**: ${modIr.animations.length} | **Scripts**: ${modIr.scriptHandlers.length}`,
    "",
    "## Warnings & Manual Review Notes",
    "",
  ];
  for (const iss of modIr.issues) {
    reportLines.push(`### [${iss.severity.toUpperCase()}] ${iss.category} - \`${iss.featureId}\``, iss.message);
    if (iss.suggestion) reportLines.push(`- **Suggestion**: ${iss.suggestion}`);
    if (iss.aiSnippet) reportLines.push("```java", iss.aiSnippet, "```");
    reportLines.push("");
  }
  files.set("CONVERSION_REPORT.md", reportLines.join("\n"));

  // GitHub Actions workflow so mobile/tablet users can compile .jar directly on GitHub!
  files.set(".github/workflows/build-mod.yml", `name: Build Mod JAR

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
          java-version: "${adapter.javaVersion}"
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: "8.8"
      - name: Compile mod JAR
        run: gradle build --no-daemon
      - name: Upload built mod JAR
        uses: actions/upload-artifact@v4
        with:
          name: ${modIr.modId}-${modIr.loader}-${modIr.mcVersion}-jar
          path: |
            build/libs/*.jar
            !build/libs/*-sources.jar
            !build/libs/*-dev.jar
`);
}

function addItemImports(item, pkg, imports) {
  if (item.requiresCustomClass) imports.add(`${pkg}.item.${item.className}`);
  if (["sword", "pickaxe", "axe", "shovel", "hoe"].includes(item.itemKind)) {
    imports.add("net.minecraft.world.item.Tiers");
    imports.add(`net.minecraft.world.item.${item.itemKind[0].toUpperCase() + item.itemKind.slice(1)}Item`);
  }
  if (item.itemKind === "armor") { imports.add("net.minecraft.world.item.ArmorItem"); imports.add("net.minecraft.world.item.ArmorMaterials"); }
  if (item.itemKind === "food" || item.foodNutrition > 0) imports.add("net.minecraft.world.food.FoodProperties");
  if (item.rarity) imports.add("net.minecraft.world.item.Rarity");
}

function generateFabricFiles(files, modIr, adapter) {
  const pkg = modIr.packageName;
  const javaRoot = `src/main/java/${pkg.replace(/\./g, "/")}`;
  files.set("build.gradle", `plugins {\n    id 'fabric-loom' version '${adapter.fabricLoomVersion}'\n    id 'maven-publish'\n}\n\nversion = project.mod_version\ngroup = project.maven_group\n\nbase { archivesName = project.archives_base_name }\nrepositories { mavenCentral() }\n\ndependencies {\n    minecraft "com.mojang:minecraft:\${project.minecraft_version}"\n    mappings loom.officialMojangMappings()\n    modImplementation "net.fabricmc:fabric-loader:\${project.loader_version}"\n    modImplementation "net.fabricmc.fabric-api:fabric-api:\${project.fabric_version}"\n}\n\nprocessResources {\n    inputs.property "version", project.version\n    filesMatching("fabric.mod.json") { expand "version": project.version }\n}\n\ntasks.withType(JavaCompile).configureEach {\n    it.options.release = ${adapter.javaVersion}\n    it.options.encoding = 'UTF-8'\n}\n\njava {\n    withSourcesJar()\n    sourceCompatibility = JavaVersion.VERSION_${adapter.javaVersion}\n    targetCompatibility = JavaVersion.VERSION_${adapter.javaVersion}\n}\n`);
  files.set("settings.gradle", `pluginManagement {\n    repositories {\n        maven { name = 'Fabric'; url = 'https://maven.fabricmc.net/' }\n        mavenCentral()\n        gradlePluginPortal()\n    }\n}\nrootProject.name = '${modIr.modId}'\n`);
  files.set("gradle.properties", `org.gradle.jvmargs=-Xmx2G\norg.gradle.parallel=true\n\nminecraft_version=${adapter.mcVersion}\nloader_version=${adapter.fabricLoaderVersion}\nfabric_version=${adapter.fabricApiVersion}\n\nmod_version=${modIr.version}\nmaven_group=${pkg}\narchives_base_name=${modIr.modId}\n`);
  files.set("src/main/resources/fabric.mod.json", jsonStr({
    schemaVersion: 1, id: modIr.modId, version: "${version}", name: modIr.displayName, description: modIr.description,
    authors: modIr.authors, license: "MIT", icon: `assets/${modIr.modId}/icon.png`, environment: "*",
    entrypoints: { main: [`${pkg}.${modIr.mainClassName}`], client: [`${pkg}.client.${modIr.mainClassName}Client`] },
    depends: { fabricloader: `>=${adapter.fabricLoaderVersion}`, minecraft: adapter.mcRangeFabric, java: `>=${adapter.javaVersion}`, "fabric-api": "*" },
  }));

  const imports = new Set([
    "net.fabricmc.api.ModInitializer", "net.minecraft.core.Registry", "net.minecraft.core.registries.BuiltInRegistries",
    "net.minecraft.core.registries.Registries", "net.minecraft.network.chat.Component", "net.minecraft.resources.ResourceLocation",
    "net.minecraft.world.item.BlockItem", "net.minecraft.world.item.CreativeModeTab", "net.minecraft.world.item.Item",
    "net.minecraft.world.item.ItemStack", "net.minecraft.world.item.Items", "net.minecraft.world.level.block.Block",
    "net.minecraft.world.level.block.SoundType", "net.minecraft.world.level.block.state.BlockBehaviour",
    "net.minecraft.world.level.material.MapColor", "org.slf4j.Logger", "org.slf4j.LoggerFactory",
  ]);
  const bFields = [], iFields = [], eFields = [], eggFields = [], tab = [], init = [];
  for (const b of modIr.blocks) {
    const c = b.id.toUpperCase();
    if (b.requiresCustomClass) imports.add(`${pkg}.block.${b.className}`);
    bFields.push(`    public static final Block ${c}_BLOCK = Registry.register(BuiltInRegistries.BLOCK, id("${b.id}"), ${b.requiresCustomClass ? `new ${b.className}(${blockPropsExpr(b)})` : `new Block(${blockPropsExpr(b)})`});`);
    bFields.push(`    public static final Item ${c}_ITEM = Registry.register(BuiltInRegistries.ITEM, id("${b.id}"), new BlockItem(${c}_BLOCK, new Item.Properties()));`);
    tab.push(`            output.accept(${c}_ITEM);`);
  }
  for (const i of modIr.items) {
    addItemImports(i, pkg, imports);
    iFields.push(`    public static final Item ${i.id.toUpperCase()} = Registry.register(BuiltInRegistries.ITEM, id("${i.id}"), ${itemCtorExpr(i, adapter)});`);
    tab.push(`            output.accept(${i.id.toUpperCase()});`);
  }
  if (modIr.entities.length) {
    imports.add("net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry");
    imports.add("net.minecraft.world.entity.EntityType");
    imports.add("net.minecraft.world.entity.MobCategory");
    imports.add("net.minecraft.world.item.SpawnEggItem");
    for (const e of modIr.entities) {
      const c = e.id.toUpperCase();
      const pCol = (e.eggPrimaryColor ?? 0x3B82F6).toString(16).padStart(6, "0").toUpperCase();
      const sCol = (e.eggSecondaryColor ?? 0xE2E8F0).toString(16).padStart(6, "0").toUpperCase();
      imports.add(`${pkg}.entity.${e.className}`);
      eFields.push(`    public static final EntityType<${e.className}> ${c}_ENTITY = Registry.register(BuiltInRegistries.ENTITY_TYPE, id("${e.id}"), EntityType.Builder.of(${e.className}::new, MobCategory.${e.mobCategory}).sized(${e.width.toFixed(2)}F, ${e.height.toFixed(2)}F).build("${e.id}"));`);
      eggFields.push(`    public static final Item ${c}_SPAWN_EGG = Registry.register(BuiltInRegistries.ITEM, id("${e.id}_spawn_egg"), new SpawnEggItem(${c}_ENTITY, 0x${pCol}, 0x${sCol}, new Item.Properties()));`);
      tab.push(`            output.accept(${c}_SPAWN_EGG);`);
      init.push(`        FabricDefaultAttributeRegistry.register(${c}_ENTITY, ${e.className}.createAttributes());`);
      if (e.spawnRule) {
        imports.add("net.fabricmc.fabric.api.biome.v1.BiomeModifications");
        imports.add("net.fabricmc.fabric.api.biome.v1.BiomeSelectors");
        imports.add("net.minecraft.tags.TagKey");
        const [bns, bp] = e.spawnRule.biomeTag.split(":");
        init.push(`        BiomeModifications.addSpawn(BiomeSelectors.tag(TagKey.create(Registries.BIOME, ${adapter.rl(bns, bp)})), MobCategory.${e.mobCategory}, ${c}_ENTITY, ${e.spawnRule.weight}, ${e.spawnRule.minGroupSize}, ${e.spawnRule.maxGroupSize});`);
      }
    }
  }
  if (modIr.brewingRecipes.length && adapter.mcVersion.startsWith("1.21")) {
    imports.add("net.fabricmc.fabric.api.registry.FabricBrewingRecipeRegistryBuilder");
    imports.add("net.minecraft.world.item.alchemy.Potions");
    imports.add("net.minecraft.world.item.crafting.Ingredient");
    const lines = modIr.brewingRecipes.map((br) => {
      const inp = POTION_FIELD_MAP[br.inputPotion] || "Potions.AWKWARD";
      const out = POTION_FIELD_MAP[br.outputPotion] || "Potions.SWIFTNESS";
      const itemConst = br.ingredientItem.split(":").pop().toUpperCase();
      const expr = br.ingredientItem.startsWith(`${modIr.modId}:`) && modIr.items.some((it) => it.id.toUpperCase() === itemConst)
        ? itemConst
        : (br.ingredientItem.includes(":") ? `BuiltInRegistries.ITEM.get(${adapter.rl(...br.ingredientItem.split(":"))})` : "Items.SUGAR");
      return `            builder.registerPotionRecipe(${inp}, Ingredient.of(${expr}), ${out});`;
    });
    init.push(`        FabricBrewingRecipeRegistryBuilder.BUILD.register(builder -> {\n${lines.join("\n")}\n        });`);
  }
  if (modIr.scriptHandlers.length) {
    if (modIr.scriptHandlers.some((h) => h.eventName === "itemUse")) {
      imports.add("net.fabricmc.fabric.api.event.player.UseItemCallback");
      imports.add("net.minecraft.world.InteractionResultHolder");
      for (const h of modIr.scriptHandlers.filter((x) => x.eventName === "itemUse")) {
        init.push(`        UseItemCallback.EVENT.register((player, world, hand) -> {\n            if (!world.isClientSide() && world.getServer() != null) { ModScriptEvents.${safeVar(h.id)}(world.getServer(), player); }\n            return InteractionResultHolder.pass(player.getItemInHand(hand));\n        });`);
      }
    }
    if (modIr.scriptHandlers.some((h) => h.eventName === "playerBreakBlock")) {
      imports.add("net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents");
      for (const h of modIr.scriptHandlers.filter((x) => x.eventName === "playerBreakBlock")) {
        init.push(`        PlayerBlockBreakEvents.AFTER.register((world, player, pos, state, be) -> {\n            if (!world.isClientSide() && world.getServer() != null) { ModScriptEvents.${safeVar(h.id)}(world.getServer(), player); }\n        });`);
      }
    }
    if (modIr.scriptHandlers.some((h) => h.timing === "interval")) {
      imports.add("net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents");
      init.push("        final int[] tickCounter = {0};");
      for (const h of modIr.scriptHandlers.filter((x) => x.timing === "interval")) {
        init.push(`        ServerTickEvents.END_SERVER_TICK.register(server -> {\n            if (++tickCounter[0] % ${h.intervalTicks} == 0) { ModScriptEvents.${safeVar(h.id)}(server, null); }\n        });`);
      }
    }
  }
  const icon = modIr.items.length ? `new ItemStack(${modIr.items[0].id.toUpperCase()})` : (modIr.blocks.length ? `new ItemStack(${modIr.blocks[0].id.toUpperCase()}_ITEM)` : "new ItemStack(Items.GRASS_BLOCK)");
  files.set(`${javaRoot}/${modIr.mainClassName}.java`, `package ${pkg};\n\n${[...imports].sort().map((i) => `import ${i};`).join("\n")}\n\npublic class ${modIr.mainClassName} implements ModInitializer {\n    public static final String MOD_ID = "${modIr.modId}";\n    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);\n\n${bFields.join("\n")}\n${eFields.join("\n")}\n${iFields.join("\n")}\n${eggFields.join("\n")}\n    public static final CreativeModeTab MOD_TAB = Registry.register(BuiltInRegistries.CREATIVE_MODE_TAB, id("main_tab"), CreativeModeTab.builder(CreativeModeTab.Row.TOP, 0).title(Component.translatable("itemGroup.${modIr.modId}")).icon(() -> ${icon}).displayItems((parameters, output) -> {\n${tab.join("\n")}\n    }).build());\n\n    @Override\n    public void onInitialize() {\n${init.join("\n")}\n        LOGGER.info("Loaded converted Bedrock addon: {} ({})", "${escJava(modIr.displayName)}", MOD_ID);\n    }\n\n    public static ResourceLocation id(String path) { return ${adapter.rlExpr("MOD_ID", "path")}; }\n}\n`);

  const cImp = new Set(["net.fabricmc.api.ClientModInitializer"]);
  const cBody = [];
  for (const b of modIr.blocks.filter((x) => x.renderLayer !== "solid")) {
    cImp.add("net.fabricmc.fabric.api.blockrenderlayer.v1.BlockRenderLayerMap");
    cImp.add("net.minecraft.client.renderer.RenderType");
    cImp.add(`${pkg}.${modIr.mainClassName}`);
    cBody.push(`        BlockRenderLayerMap.INSTANCE.putBlock(${modIr.mainClassName}.${b.id.toUpperCase()}_BLOCK, RenderType.${b.renderLayer === "cutout" ? "cutout()" : "translucent()"});`);
  }
  if (modIr.entities.length) {
    cImp.add("net.fabricmc.fabric.api.client.rendering.v1.EntityModelLayerRegistry");
    cImp.add("net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry");
    cImp.add(`${pkg}.${modIr.mainClassName}`);
    for (const e of modIr.entities) {
      cImp.add(`${pkg}.client.model.${e.modelClassName}`);
      cImp.add(`${pkg}.client.renderer.${e.rendererClassName}`);
      cBody.push(`        EntityModelLayerRegistry.registerModelLayer(${e.modelClassName}.LAYER_LOCATION, ${e.modelClassName}::createBodyLayer);`);
      cBody.push(`        EntityRendererRegistry.register(${modIr.mainClassName}.${e.id.toUpperCase()}_ENTITY, ${e.rendererClassName}::new);`);
    }
  }
  files.set(`${javaRoot}/client/${modIr.mainClassName}Client.java`, `package ${pkg}.client;\n\n${[...cImp].sort().map((i) => `import ${i};`).join("\n")}\n\npublic class ${modIr.mainClassName}Client implements ClientModInitializer {\n    @Override\n    public void onInitializeClient() {\n${cBody.join("\n")}\n    }\n}\n`);
}

function generateNeoforgeFiles(files, modIr, adapter) {
  const pkg = modIr.packageName;
  const javaRoot = `src/main/java/${pkg.replace(/\./g, "/")}`;
  files.set("build.gradle", `plugins {\n    id 'java-library'\n    id 'net.neoforged.moddev' version '${adapter.neoforgePluginVersion}'\n}\nversion = '${modIr.version}'\ngroup = '${pkg}'\nbase { archivesName = '${modIr.modId}' }\njava.toolchain.languageVersion = JavaLanguageVersion.of(${adapter.javaVersion})\nneoForge {\n    version = '${adapter.neoforgeVersion}'\n    mods { "${modIr.modId}" { sourceSet(sourceSets.main) } }\n}\ntasks.withType(JavaCompile).configureEach { options.encoding = 'UTF-8' }\n`);
  files.set("settings.gradle", `pluginManagement { repositories { gradlePluginPortal(); maven { url = 'https://maven.neoforged.net/releases' } } }\nrootProject.name = '${modIr.modId}'\n`);
  files.set("gradle.properties", "org.gradle.jvmargs=-Xmx2G\norg.gradle.parallel=true\n");
  files.set("src/main/resources/META-INF/neoforge.mods.toml", `modLoader="javafml"\nloaderVersion="${adapter.neoforgeLoaderRange}"\nlicense="MIT"\n\n[[mods]]\nmodId="${modIr.modId}"\nversion="${modIr.version}"\ndisplayName="${modIr.displayName}"\nauthors="${modIr.authors.join(", ")}"\ndescription='''${modIr.description.replace(/'''/g, "'")}'''\n\n[[dependencies.${modIr.modId}]]\n    modId="neoforge"\n    type="required"\n    versionRange="${adapter.neoforgeVersionRange}"\n    ordering="NONE"\n    side="BOTH"\n\n[[dependencies.${modIr.modId}]]\n    modId="minecraft"\n    type="required"\n    versionRange="${adapter.mcRangeNeoforge}"\n    ordering="NONE"\n    side="BOTH"\n`);

  const imports = new Set([
    "com.mojang.logging.LogUtils", "net.minecraft.core.registries.Registries", "net.minecraft.network.chat.Component",
    "net.minecraft.resources.ResourceLocation", "net.minecraft.world.item.BlockItem", "net.minecraft.world.item.CreativeModeTab",
    "net.minecraft.world.item.Item", "net.minecraft.world.item.Items", "net.minecraft.world.level.block.Block",
    "net.minecraft.world.level.block.SoundType", "net.minecraft.world.level.block.state.BlockBehaviour",
    "net.minecraft.world.level.material.MapColor", "net.neoforged.bus.api.IEventBus", "net.neoforged.fml.common.Mod",
    "net.neoforged.neoforge.registries.DeferredBlock", "net.neoforged.neoforge.registries.DeferredHolder",
    "net.neoforged.neoforge.registries.DeferredItem", "net.neoforged.neoforge.registries.DeferredRegister", "org.slf4j.Logger",
  ]);
  const bFields = [], iFields = [], eFields = [], eggFields = [], tab = [], modBus = [], attr = [], gameMethods = [];
  for (const b of modIr.blocks) {
    const c = b.id.toUpperCase();
    if (b.requiresCustomClass) { imports.add(`${pkg}.block.${b.className}`); bFields.push(`    public static final DeferredBlock<Block> ${c}_BLOCK = BLOCKS.register("${b.id}", () -> new ${b.className}(${blockPropsExpr(b)}));`); }
    else bFields.push(`    public static final DeferredBlock<Block> ${c}_BLOCK = BLOCKS.registerSimpleBlock("${b.id}", ${blockPropsExpr(b)});`);
    iFields.push(`    public static final DeferredItem<BlockItem> ${c}_ITEM = ITEMS.registerSimpleBlockItem("${b.id}", ${c}_BLOCK);`);
    tab.push(`                output.accept(${c}_ITEM.get());`);
  }
  for (const i of modIr.items) {
    addItemImports(i, pkg, imports);
    iFields.push(`    public static final DeferredItem<Item> ${i.id.toUpperCase()} = ITEMS.register("${i.id}", () -> ${itemCtorExpr(i, adapter, ".get()")});`);
    tab.push(`                output.accept(${i.id.toUpperCase()}.get());`);
  }
  if (modIr.entities.length) {
    imports.add("net.minecraft.world.entity.EntityType"); imports.add("net.minecraft.world.entity.MobCategory");
    imports.add("net.neoforged.neoforge.common.DeferredSpawnEggItem");
    imports.add("net.neoforged.neoforge.event.entity.EntityAttributeCreationEvent");
    eFields.push("    public static final DeferredRegister<EntityType<?>> ENTITIES = DeferredRegister.create(Registries.ENTITY_TYPE, MOD_ID);");
    for (const e of modIr.entities) {
      const c = e.id.toUpperCase();
      const pCol = (e.eggPrimaryColor ?? 0x3B82F6).toString(16).padStart(6, "0").toUpperCase();
      const sCol = (e.eggSecondaryColor ?? 0xE2E8F0).toString(16).padStart(6, "0").toUpperCase();
      imports.add(`${pkg}.entity.${e.className}`);
      eFields.push(`    public static final DeferredHolder<EntityType<?>, EntityType<${e.className}>> ${c}_ENTITY = ENTITIES.register("${e.id}", () -> EntityType.Builder.of(${e.className}::new, MobCategory.${e.mobCategory}).sized(${e.width.toFixed(2)}F, ${e.height.toFixed(2)}F).build("${e.id}"));`);
      eggFields.push(`    public static final DeferredItem<Item> ${c}_SPAWN_EGG = ITEMS.register("${e.id}_spawn_egg", () -> new DeferredSpawnEggItem(${c}_ENTITY, 0x${pCol}, 0x${sCol}, new Item.Properties()));`);
      tab.push(`                output.accept(${c}_SPAWN_EGG.get());`);
      attr.push(`        event.put(${c}_ENTITY.get(), ${e.className}.createAttributes().build());`);
      if (e.spawnRule) {
        files.set(`src/main/resources/data/${modIr.modId}/neoforge/biome_modifier/${e.id}_spawn.json`, jsonStr({
          type: "neoforge:add_spawns", biomes: `#${e.spawnRule.biomeTag}`,
          spawners: { type: `${modIr.modId}:${e.id}`, weight: e.spawnRule.weight, minCount: e.spawnRule.minGroupSize, maxCount: e.spawnRule.maxGroupSize },
        }));
      }
    }
    modBus.push("        ENTITIES.register(modEventBus);", "        modEventBus.addListener(this::registerAttributes);");
  }
  if (modIr.scriptHandlers.length) {
    imports.add("net.neoforged.neoforge.common.NeoForge"); imports.add("net.neoforged.bus.api.SubscribeEvent");
    modBus.push("        NeoForge.EVENT_BUS.register(this);");
    if (modIr.scriptHandlers.some((h) => h.eventName === "itemUse")) {
      imports.add("net.neoforged.neoforge.event.entity.player.PlayerInteractEvent");
      gameMethods.push(`    @SubscribeEvent\n    public void onScriptItemUse(PlayerInteractEvent.RightClickItem event) {\n        if (!event.getLevel().isClientSide() && event.getEntity().getServer() != null) {\n${modIr.scriptHandlers.filter((h) => h.eventName === "itemUse").map((h) => `            ModScriptEvents.${safeVar(h.id)}(event.getEntity().getServer(), event.getEntity());`).join("\n")}\n        }\n    }`);
    }
  }
  const icon = modIr.items.length ? `${modIr.items[0].id.toUpperCase()}.get().getDefaultInstance()` : "Items.GRASS_BLOCK.getDefaultInstance()";
  files.set(`${javaRoot}/${modIr.mainClassName}.java`, `package ${pkg};\n\n${[...imports].sort().map((i) => `import ${i};`).join("\n")}\n\n@Mod(${modIr.mainClassName}.MOD_ID)\npublic class ${modIr.mainClassName} {\n    public static final String MOD_ID = "${modIr.modId}";\n    public static final Logger LOGGER = LogUtils.getLogger();\n    public static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(MOD_ID);\n    public static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(MOD_ID);\n    public static final DeferredRegister<CreativeModeTab> CREATIVE_MODE_TABS = DeferredRegister.create(Registries.CREATIVE_MODE_TAB, MOD_ID);\n${bFields.join("\n")}\n${eFields.join("\n")}\n${iFields.join("\n")}\n${eggFields.join("\n")}\n    public static final DeferredHolder<CreativeModeTab, CreativeModeTab> MOD_TAB = CREATIVE_MODE_TABS.register("main_tab", () -> CreativeModeTab.builder().title(Component.translatable("itemGroup.${modIr.modId}")).icon(() -> ${icon}).displayItems((p, output) -> {\n${tab.join("\n")}\n    }).build());\n    public ${modIr.mainClassName}(IEventBus modEventBus) {\n        BLOCKS.register(modEventBus); ITEMS.register(modEventBus); CREATIVE_MODE_TABS.register(modEventBus);\n${modBus.join("\n")}\n    }\n${attr.length ? `    private void registerAttributes(EntityAttributeCreationEvent event) {\n${attr.join("\n")}\n    }\n` : ""}${gameMethods.join("\n\n")}\n    public static ResourceLocation id(String path) { return ${adapter.rlExpr("MOD_ID", "path")}; }\n}\n`);
  const cLayers = modIr.entities.map((e) => `        event.registerLayerDefinition(${e.modelClassName}.LAYER_LOCATION, ${e.modelClassName}::createBodyLayer);`).join("\n");
  const cRends = modIr.entities.map((e) => `        event.registerEntityRenderer(${modIr.mainClassName}.${e.id.toUpperCase()}_ENTITY.get(), ${e.rendererClassName}::new);`).join("\n");
  const cImports = modIr.entities.flatMap((e) => [`import ${pkg}.client.model.${e.modelClassName};`, `import ${pkg}.client.renderer.${e.rendererClassName};`]).join("\n");
  files.set(`${javaRoot}/client/${modIr.mainClassName}Client.java`, `package ${pkg}.client;\n\nimport ${pkg}.${modIr.mainClassName};\n${cImports}\nimport net.neoforged.api.distmarker.Dist;\nimport net.neoforged.bus.api.SubscribeEvent;\nimport net.neoforged.fml.common.EventBusSubscriber;\nimport net.neoforged.neoforge.client.event.EntityRenderersEvent;\n\n@EventBusSubscriber(modid = ${modIr.mainClassName}.MOD_ID, bus = EventBusSubscriber.Bus.MOD, value = Dist.CLIENT)\npublic class ${modIr.mainClassName}Client {\n    @SubscribeEvent public static void registerLayers(EntityRenderersEvent.RegisterLayerDefinitions event) {\n${cLayers}\n    }\n    @SubscribeEvent public static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {\n${cRends}\n    }\n}\n`);
}

function generateForgeFiles(files, modIr, adapter) {
  const pkg = modIr.packageName;
  const javaRoot = `src/main/java/${pkg.replace(/\./g, "/")}`;
  files.set("build.gradle", `plugins {\n    id 'java'\n    id 'net.minecraftforge.gradle' version '${adapter.forgeGradleRange}'\n}\nversion = '${modIr.version}'\ngroup = '${pkg}'\nbase { archivesName = '${modIr.modId}' }\njava.toolchain.languageVersion = JavaLanguageVersion.of(${adapter.javaVersion})\nminecraft { mappings channel: 'official', version: '${adapter.mcVersion}' }\nrepositories { mavenCentral() }\ndependencies { minecraft 'net.minecraftforge:forge:${adapter.mcVersion}-${adapter.forgeVersion}' }\ntasks.withType(JavaCompile).configureEach { options.encoding = 'UTF-8' }\n`);
  files.set("settings.gradle", `pluginManagement { repositories { gradlePluginPortal(); maven { name = 'MinecraftForge'; url = 'https://maven.minecraftforge.net/' } } }\nrootProject.name = '${modIr.modId}'\n`);
  files.set("gradle.properties", "org.gradle.jvmargs=-Xmx2G\norg.gradle.parallel=true\n");
  files.set("src/main/resources/META-INF/mods.toml", `modLoader="javafml"\nloaderVersion="${adapter.forgeLoaderRange}"\nlicense="MIT"\n\n[[mods]]\nmodId="${modIr.modId}"\nversion="${modIr.version}"\ndisplayName="${modIr.displayName}"\nauthors="${modIr.authors.join(", ")}"\ndescription='''${modIr.description.replace(/'''/g, "'")}'''\n\n[[dependencies.${modIr.modId}]]\n    modId="forge"\n    mandatory=true\n    versionRange="${adapter.forgeLoaderRange}"\n    ordering="NONE"\n    side="BOTH"\n\n[[dependencies.${modIr.modId}]]\n    modId="minecraft"\n    mandatory=true\n    versionRange="${adapter.mcRangeForge}"\n    ordering="NONE"\n    side="BOTH"\n`);

  const imports = new Set([
    "com.mojang.logging.LogUtils", "net.minecraft.core.registries.Registries", "net.minecraft.network.chat.Component",
    "net.minecraft.resources.ResourceLocation", "net.minecraft.world.item.BlockItem", "net.minecraft.world.item.CreativeModeTab",
    "net.minecraft.world.item.Item", "net.minecraft.world.item.Items", "net.minecraft.world.level.block.Block",
    "net.minecraft.world.level.block.SoundType", "net.minecraft.world.level.block.state.BlockBehaviour",
    "net.minecraft.world.level.material.MapColor", "net.minecraftforge.eventbus.api.IEventBus",
    "net.minecraftforge.fml.common.Mod", "net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext",
    "net.minecraftforge.registries.DeferredRegister", "net.minecraftforge.registries.ForgeRegistries",
    "net.minecraftforge.registries.RegistryObject", "org.slf4j.Logger",
  ]);
  const bFields = [], iFields = [], eFields = [], eggFields = [], tab = [], modBus = [], attr = [];
  for (const b of modIr.blocks) {
    const c = b.id.toUpperCase();
    if (b.requiresCustomClass) imports.add(`${pkg}.block.${b.className}`);
    bFields.push(`    public static final RegistryObject<Block> ${c}_BLOCK = BLOCKS.register("${b.id}", () -> ${b.requiresCustomClass ? `new ${b.className}(${blockPropsExpr(b)})` : `new Block(${blockPropsExpr(b)})`});`);
    iFields.push(`    public static final RegistryObject<Item> ${c}_ITEM = ITEMS.register("${b.id}", () -> new BlockItem(${c}_BLOCK.get(), new Item.Properties()));`);
    tab.push(`                output.accept(${c}_ITEM.get());`);
  }
  for (const i of modIr.items) {
    addItemImports(i, pkg, imports);
    iFields.push(`    public static final RegistryObject<Item> ${i.id.toUpperCase()} = ITEMS.register("${i.id}", () -> ${itemCtorExpr(i, adapter, ".get()")});`);
    tab.push(`                output.accept(${i.id.toUpperCase()}.get());`);
  }
  if (modIr.entities.length) {
    imports.add("net.minecraft.world.entity.EntityType"); imports.add("net.minecraft.world.entity.MobCategory");
    imports.add("net.minecraftforge.common.ForgeSpawnEggItem");
    imports.add("net.minecraftforge.event.entity.EntityAttributeCreationEvent");
    eFields.push("    public static final DeferredRegister<EntityType<?>> ENTITIES = DeferredRegister.create(ForgeRegistries.ENTITY_TYPES, MOD_ID);");
    for (const e of modIr.entities) {
      const c = e.id.toUpperCase();
      const pCol = (e.eggPrimaryColor ?? 0x3B82F6).toString(16).padStart(6, "0").toUpperCase();
      const sCol = (e.eggSecondaryColor ?? 0xE2E8F0).toString(16).padStart(6, "0").toUpperCase();
      imports.add(`${pkg}.entity.${e.className}`);
      eFields.push(`    public static final RegistryObject<EntityType<${e.className}>> ${c}_ENTITY = ENTITIES.register("${e.id}", () -> EntityType.Builder.of(${e.className}::new, MobCategory.${e.mobCategory}).sized(${e.width.toFixed(2)}F, ${e.height.toFixed(2)}F).build("${e.id}"));`);
      eggFields.push(`    public static final RegistryObject<Item> ${c}_SPAWN_EGG = ITEMS.register("${e.id}_spawn_egg", () -> new ForgeSpawnEggItem(${c}_ENTITY, 0x${pCol}, 0x${sCol}, new Item.Properties()));`);
      tab.push(`                output.accept(${c}_SPAWN_EGG.get());`);
      attr.push(`        event.put(${c}_ENTITY.get(), ${e.className}.createAttributes().build());`);
      if (e.spawnRule) {
        files.set(`src/main/resources/data/${modIr.modId}/forge/biome_modifier/${e.id}_spawn.json`, jsonStr({
          type: "forge:add_spawns", biomes: `#${e.spawnRule.biomeTag}`,
          spawners: { type: `${modIr.modId}:${e.id}`, weight: e.spawnRule.weight, minCount: e.spawnRule.minGroupSize, maxCount: e.spawnRule.maxGroupSize },
        }));
      }
    }
    modBus.push("        ENTITIES.register(modEventBus);", "        modEventBus.addListener(this::registerAttributes);");
  }
  const icon = modIr.items.length ? `${modIr.items[0].id.toUpperCase()}.get().getDefaultInstance()` : "Items.GRASS_BLOCK.getDefaultInstance()";
  files.set(`${javaRoot}/${modIr.mainClassName}.java`, `package ${pkg};\n\n${[...imports].sort().map((i) => `import ${i};`).join("\n")}\n\n@Mod(${modIr.mainClassName}.MOD_ID)\npublic class ${modIr.mainClassName} {\n    public static final String MOD_ID = "${modIr.modId}";\n    public static final Logger LOGGER = LogUtils.getLogger();\n    public static final DeferredRegister<Block> BLOCKS = DeferredRegister.create(ForgeRegistries.BLOCKS, MOD_ID);\n    public static final DeferredRegister<Item> ITEMS = DeferredRegister.create(ForgeRegistries.ITEMS, MOD_ID);\n    public static final DeferredRegister<CreativeModeTab> CREATIVE_MODE_TABS = DeferredRegister.create(Registries.CREATIVE_MODE_TAB, MOD_ID);\n${bFields.join("\n")}\n${eFields.join("\n")}\n${iFields.join("\n")}\n${eggFields.join("\n")}\n    public static final RegistryObject<CreativeModeTab> MOD_TAB = CREATIVE_MODE_TABS.register("main_tab", () -> CreativeModeTab.builder().title(Component.translatable("itemGroup.${modIr.modId}")).icon(() -> ${icon}).displayItems((p, output) -> {\n${tab.join("\n")}\n    }).build());\n    public ${modIr.mainClassName}(FMLJavaModLoadingContext context) {\n        IEventBus modEventBus = context.getModEventBus();\n        BLOCKS.register(modEventBus); ITEMS.register(modEventBus); CREATIVE_MODE_TABS.register(modEventBus);\n${modBus.join("\n")}\n    }\n${attr.length ? `    private void registerAttributes(EntityAttributeCreationEvent event) {\n${attr.join("\n")}\n    }\n` : ""}\n    public static ResourceLocation id(String path) { return ${adapter.rlExpr("MOD_ID", "path")}; }\n}\n`);
  const cLayers = modIr.entities.map((e) => `        event.registerLayerDefinition(${e.modelClassName}.LAYER_LOCATION, ${e.modelClassName}::createBodyLayer);`).join("\n");
  const cRends = modIr.entities.map((e) => `        event.registerEntityRenderer(${modIr.mainClassName}.${e.id.toUpperCase()}_ENTITY.get(), ${e.rendererClassName}::new);`).join("\n");
  const cImports = modIr.entities.flatMap((e) => [`import ${pkg}.client.model.${e.modelClassName};`, `import ${pkg}.client.renderer.${e.rendererClassName};`]).join("\n");
  files.set(`${javaRoot}/client/${modIr.mainClassName}Client.java`, `package ${pkg}.client;\n\nimport ${pkg}.${modIr.mainClassName};\n${cImports}\nimport net.minecraftforge.api.distmarker.Dist;\nimport net.minecraftforge.client.event.EntityRenderersEvent;\nimport net.minecraftforge.eventbus.api.SubscribeEvent;\nimport net.minecraftforge.fml.common.Mod;\n\n@Mod.EventBusSubscriber(modid = ${modIr.mainClassName}.MOD_ID, bus = Mod.EventBusSubscriber.Bus.MOD, value = Dist.CLIENT)\npublic class ${modIr.mainClassName}Client {\n    @SubscribeEvent public static void registerLayers(EntityRenderersEvent.RegisterLayerDefinitions event) {\n${cLayers}\n    }\n    @SubscribeEvent public static void registerRenderers(EntityRenderersEvent.RegisterRenderers event) {\n${cRends}\n    }\n}\n`);
}

export function generateProjectFiles(modIr, adapter) {
  const files = new Map();
  genCommonFiles(files, modIr, adapter);
  if (modIr.loader === "fabric") generateFabricFiles(files, modIr, adapter);
  else if (modIr.loader === "neoforge") generateNeoforgeFiles(files, modIr, adapter);
  else generateForgeFiles(files, modIr, adapter);
  return files;
}
