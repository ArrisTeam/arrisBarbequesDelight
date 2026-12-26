# -*- coding: utf-8 -*-
"""烧烤乐事调料的纯领域模型，不依赖网易引擎，便于离线验证原版数值。"""


DATA_VERSION = 4
DATA_VERSION_KEY = "barbequesdelight_data_version"
SEASONING_KEY = "barbequesdelight_seasoning"
SKEWERS_KEY = "barbequesdelight_skewers"

try:
    STRING_TYPES = (basestring,)
except NameError:
    STRING_TYPES = (str,)


def item_name_of(stack):
    """工作台与背包可能同时返回新版物品名和旧版别名。"""
    if not stack:
        return ""
    return stack.get("newItemName") or stack.get("itemName") or ""


def unwrap_nbt_value(value):
    """只在附属自有字段的读取边界解开网易 NBT 类型包装。"""
    if isinstance(value, dict) and "__value__" in value:
        return unwrap_nbt_value(value["__value__"])
    if isinstance(value, list):
        return [unwrap_nbt_value(item) for item in value]
    if isinstance(value, dict):
        return dict(
            (key, unwrap_nbt_value(item))
            for key, item in value.items()
        )
    return value


class EffectSpec(object):
    """保存一项 Java 食物效果，并提供不修改原对象的数值变换。"""

    def __init__(self, name, duration, amplifier, chance):
        self.name = name
        self.duration = int(duration)
        self.amplifier = int(amplifier)
        self.chance = float(chance)

    def changed(self, duration=None, amplifier=None, chance=None):
        return EffectSpec(
            self.name,
            self.duration if duration is None else duration,
            self.amplifier if amplifier is None else amplifier,
            self.chance if chance is None else chance,
        )


class FoodProfile(object):
    """保存食物自身效果；FOOD_VALUES 校准引擎食用事件的营养数值。"""

    def __init__(self, item_name, effects=()):
        self.item_name = item_name
        self.effects = tuple(effects)


class SeasoningProfile(object):
    """描述一种调料对效果、食用标志、结算回调和视觉颜色的影响。"""

    def __init__(
            self, code, item_name, title, color_code, particle_name,
            fast=False, always_eat=False, finish_action=None):
        self.code = code
        self.item_name = item_name
        self.title = title
        self.color_code = color_code
        self.particle_name = particle_name
        self.fast = bool(fast)
        self.always_eat = bool(always_eat)
        self.finish_action = finish_action

    def transform_effect(self, effect):
        """逐项复刻 BBQSeasoning.appendEffect，不改变无关调料的数值。"""
        duration = effect.duration
        amplifier = effect.amplifier
        chance = effect.chance
        if self.code == "HONEY_MUSTARD":
            chance = chance * 2.0
            duration = duration // 2
        elif self.code == "BUFFALO":
            duration = duration // 2
            amplifier += 1
        elif self.code == "BARBEQUE":
            duration *= 2
        return effect.changed(
            duration=duration,
            amplifier=amplifier,
            chance=chance,
        )


class SkewerSnapshot(object):
    """组合食物只保存原版实际需要的烤串身份和调料，避免复制整份物品字典。"""

    def __init__(self, item_name, seasoning=None):
        self.item_name = item_name
        self.seasoning = seasoning

    def serialize(self):
        return {
            "item": self.item_name,
            "seasoning": self.seasoning,
        }


RAW_SKEWERS = (
    "barbequesdelight:raw_cod_skewer",
    "barbequesdelight:raw_salmon_skewer",
    "barbequesdelight:raw_chicken_skewer",
    "barbequesdelight:raw_mushroom_skewer",
    "barbequesdelight:raw_beef_skewer",
    "barbequesdelight:raw_lamb_skewer",
    "barbequesdelight:raw_rabbit_skewer",
    "barbequesdelight:raw_pork_sausage_skewer",
    "barbequesdelight:raw_potato_skewer",
    "barbequesdelight:raw_vegetable_skewer",
)

GRILLED_SKEWERS = (
    "barbequesdelight:grilled_cod_skewer",
    "barbequesdelight:grilled_salmon_skewer",
    "barbequesdelight:grilled_chicken_skewer",
    "barbequesdelight:grilled_mushroom_skewer",
    "barbequesdelight:grilled_beef_skewer",
    "barbequesdelight:grilled_lamb_skewer",
    "barbequesdelight:grilled_rabbit_skewer",
    "barbequesdelight:grilled_pork_sausage_skewer",
    "barbequesdelight:grilled_potato_skewer",
    "barbequesdelight:grilled_vegetable_skewer",
)

COMPOSITE_FOODS = (
    "barbequesdelight:kebab_wrap",
    "barbequesdelight:kebab_sandwich",
    "barbequesdelight:bibimbap",
)


ITEM_NAMES = {
    "barbequesdelight:raw_cod_skewer": "生鳕鱼肉串",
    "barbequesdelight:grilled_cod_skewer": "烤鳕鱼肉串",
    "barbequesdelight:raw_salmon_skewer": "生鲑鱼肉串",
    "barbequesdelight:grilled_salmon_skewer": "烤鲑鱼肉串",
    "barbequesdelight:raw_chicken_skewer": "生鸡肉串",
    "barbequesdelight:grilled_chicken_skewer": "烤鸡肉串",
    "barbequesdelight:raw_mushroom_skewer": "生蘑菇串",
    "barbequesdelight:grilled_mushroom_skewer": "烤蘑菇串",
    "barbequesdelight:raw_beef_skewer": "生牛肉串",
    "barbequesdelight:grilled_beef_skewer": "烤牛肉串",
    "barbequesdelight:raw_lamb_skewer": "生羊肉串",
    "barbequesdelight:grilled_lamb_skewer": "烤羊肉串",
    "barbequesdelight:raw_rabbit_skewer": "生兔肉串",
    "barbequesdelight:grilled_rabbit_skewer": "烤兔肉串",
    "barbequesdelight:raw_pork_sausage_skewer": "猪肉香肠串",
    "barbequesdelight:grilled_pork_sausage_skewer": "烤猪肉香肠",
    "barbequesdelight:raw_potato_skewer": "土豆串",
    "barbequesdelight:grilled_potato_skewer": "烤土豆串",
    "barbequesdelight:raw_vegetable_skewer": "生果蔬串",
    "barbequesdelight:grilled_vegetable_skewer": "烤果蔬串",
    "barbequesdelight:kebab_wrap": "烤肉卷",
    "barbequesdelight:kebab_sandwich": "烤肉三明治",
    "barbequesdelight:bibimbap": "石锅拌饭",
}


class CompositeRecipe(object):
    """保存组合食物的无序材料需求，并按合成格顺序提取烤串快照。"""

    def __init__(self, output_name, fixed_items, skewer_count):
        self.output_name = output_name
        self.fixed_items = tuple(fixed_items)
        self.skewer_count = int(skewer_count)

    def match(self, stacks):
        """完整匹配一次合成；任一多余材料都会使事务拒绝接管。"""
        remaining = list(self.fixed_items)
        snapshots = []
        for stack in stacks:
            item_name = item_name_of(stack)
            item_count = int(stack.get("count", 0)) if stack else 0
            if not item_name or item_name == "minecraft:air" or item_count <= 0:
                continue
            canonical = SeasoningLogic.canonical_item(item_name)
            if canonical in GRILLED_SKEWERS:
                if len(snapshots) >= self.skewer_count:
                    return None
                user_data = stack.get("userData") or {}
                snapshots.append(SkewerSnapshot(
                    canonical,
                    SeasoningLogic.seasoning_code(item_name, user_data),
                ))
                continue
            if canonical not in remaining:
                return None
            remaining.remove(canonical)
        if remaining or len(snapshots) != self.skewer_count:
            return None
        return snapshots


COMPOSITE_RECIPES = {
    "barbequesdelight:kebab_wrap": CompositeRecipe(
        "barbequesdelight:kebab_wrap",
        ("minecraft:bread", "arris:cabbage_leaf"),
        1,
    ),
    "barbequesdelight:kebab_sandwich": CompositeRecipe(
        "barbequesdelight:kebab_sandwich",
        ("minecraft:bread", "arris:cabbage_leaf", "arris:onion"),
        2,
    ),
    "barbequesdelight:bibimbap": CompositeRecipe(
        "barbequesdelight:bibimbap",
        ("arris:cooked_rice", "arris:onion", "minecraft:carrot"),
        3,
    ),
}


SEASONING_PROFILES = (
    SeasoningProfile(
        "CUMIN", "barbequesdelight:cumin_powder", "孜然味", "§e",
        "barbequesdelight:seasoning_dust_yellow", finish_action="heal"),
    SeasoningProfile(
        "PEPPER", "barbequesdelight:pepper_powder", "胡椒味", "§7",
        "barbequesdelight:seasoning_dust_gray", fast=True),
    SeasoningProfile(
        "CHILI", "barbequesdelight:chili_powder", "辣椒味", "§c",
        "barbequesdelight:seasoning_dust_red", always_eat=True,
        finish_action="fire"),
    SeasoningProfile(
        "HONEY_MUSTARD", "barbequesdelight:honey_mustard_sauce",
        "蜂蜜芥末味", "§e", "barbequesdelight:seasoning_dust_yellow"),
    SeasoningProfile(
        "BUFFALO", "barbequesdelight:buffalo_sauce", "布法罗味", "§6",
        "barbequesdelight:seasoning_dust_gold", finish_action="fire"),
    SeasoningProfile(
        "BARBEQUE", "barbequesdelight:barbeque_sauce", "烤肉酱味", "§6",
        "barbequesdelight:seasoning_dust_gold"),
)

SEASONING_BY_CODE = dict((profile.code, profile) for profile in SEASONING_PROFILES)
SEASONING_BY_ITEM = dict((profile.item_name, profile) for profile in SEASONING_PROFILES)


FOOD_PROFILES = {
    "barbequesdelight:grilled_cod_skewer": FoodProfile(
        "barbequesdelight:grilled_cod_skewer"),
    "barbequesdelight:grilled_salmon_skewer": FoodProfile(
        "barbequesdelight:grilled_salmon_skewer"),
    "barbequesdelight:grilled_chicken_skewer": FoodProfile(
        "barbequesdelight:grilled_chicken_skewer"),
    "barbequesdelight:grilled_mushroom_skewer": FoodProfile(
        "barbequesdelight:grilled_mushroom_skewer"),
    "barbequesdelight:grilled_beef_skewer": FoodProfile(
        "barbequesdelight:grilled_beef_skewer",
        (EffectSpec("strength", 90, 0, 0.5),)),
    "barbequesdelight:grilled_lamb_skewer": FoodProfile(
        "barbequesdelight:grilled_lamb_skewer",
        (EffectSpec("regeneration", 90, 0, 0.5),)),
    "barbequesdelight:grilled_rabbit_skewer": FoodProfile(
        "barbequesdelight:grilled_rabbit_skewer",
        (EffectSpec("jump_boost", 90, 0, 1.0),)),
    "barbequesdelight:grilled_pork_sausage_skewer": FoodProfile(
        "barbequesdelight:grilled_pork_sausage_skewer",
        (EffectSpec("resistance", 90, 0, 0.5),)),
    "barbequesdelight:grilled_potato_skewer": FoodProfile(
        "barbequesdelight:grilled_potato_skewer",
        (EffectSpec("arris:nourishment", 90, 0, 0.5),)),
    "barbequesdelight:grilled_vegetable_skewer": FoodProfile(
        "barbequesdelight:grilled_vegetable_skewer",
        (EffectSpec("regeneration", 60, 0, 0.25),)),
    "barbequesdelight:kebab_wrap": FoodProfile(
        "barbequesdelight:kebab_wrap",
        (EffectSpec("arris:nourishment", 60, 0, 0.5),)),
    "barbequesdelight:kebab_sandwich": FoodProfile(
        "barbequesdelight:kebab_sandwich"),
    "barbequesdelight:bibimbap": FoodProfile(
        "barbequesdelight:bibimbap",
        (EffectSpec("arris:comfort", 120, 0, 1.0),)),
}

# PlayerEatFoodServerEvent uses hunger points and a saturation coefficient.
# Keep exact Java values even on engines accepting only enum values in JSON.
FOOD_VALUES = dict(("barbequesdelight:" + name, values) for name, values in (
    ("grilled_cod_skewer", (7, 1.0)),
    ("grilled_salmon_skewer", (7, 1.0)),
    ("grilled_chicken_skewer", (7, 0.7)),
    ("grilled_mushroom_skewer", (6, 0.4)),
    ("grilled_beef_skewer", (8, 0.7)),
    ("grilled_lamb_skewer", (12, 0.8)),
    ("grilled_rabbit_skewer", (10, 0.8)),
    ("grilled_pork_sausage_skewer", (8, 0.7)),
    ("grilled_potato_skewer", (6, 0.6)),
    ("grilled_vegetable_skewer", (5, 0.5)),
    ("kebab_wrap", (8, 0.7)),
    ("kebab_sandwich", (14, 0.7)),
    ("bibimbap", (16, 0.7)),
    ("burnt_skewer", (4, 0.2)),
))


EFFECT_NAMES = {
    "strength": "力量",
    "regeneration": "生命恢复",
    "jump_boost": "跳跃提升",
    "resistance": "抗性提升",
    "arris:nourishment": "滋养",
    "arris:comfort": "舒适",
}


def _build_variant_maps():
    canonical_by_variant = {}
    seasoning_by_variant = {}
    for item_name in GRILLED_SKEWERS:
        for code, suffix in (("PEPPER", "pepper"), ("CHILI", "chili")):
            variant = item_name + "_" + suffix
            canonical_by_variant[variant] = item_name
            seasoning_by_variant[variant] = code
    for item_name in COMPOSITE_FOODS:
        canonical_by_variant[item_name + "_fast"] = item_name
        canonical_by_variant[item_name + "_always"] = item_name
        canonical_by_variant[item_name + "_fast_always"] = item_name
    return canonical_by_variant, seasoning_by_variant


CANONICAL_BY_VARIANT, SEASONING_BY_VARIANT = _build_variant_maps()


class SeasoningLogic(object):
    """提供调味、食用和组合食品都需要的确定性纯逻辑。"""

    @staticmethod
    def canonical_item(item_name):
        if not isinstance(item_name, STRING_TYPES):
            return ""
        return CANONICAL_BY_VARIANT.get(item_name, item_name)

    @classmethod
    def seasoning_code(cls, item_name, user_data=None):
        user_data = unwrap_nbt_value(user_data)
        if isinstance(user_data, dict):
            code = unwrap_nbt_value(user_data.get(SEASONING_KEY))
            if isinstance(code, STRING_TYPES) and code in SEASONING_BY_CODE:
                return code
        return SEASONING_BY_VARIANT.get(item_name)

    @classmethod
    def is_skewer(cls, item_name):
        canonical = cls.canonical_item(item_name)
        return canonical in RAW_SKEWERS or canonical in GRILLED_SKEWERS

    @classmethod
    def is_grilled_skewer(cls, item_name):
        return cls.canonical_item(item_name) in GRILLED_SKEWERS

    @classmethod
    def is_composite_food(cls, item_name):
        return cls.canonical_item(item_name) in COMPOSITE_FOODS

    @classmethod
    def seasoned_variant(cls, item_name, seasoning):
        canonical = cls.canonical_item(item_name)
        if canonical in GRILLED_SKEWERS and seasoning in ("PEPPER", "CHILI"):
            return canonical + "_" + seasoning.lower()
        return canonical

    @classmethod
    def composite_variant(cls, item_name, fast, always_eat):
        canonical = cls.canonical_item(item_name)
        if canonical not in COMPOSITE_FOODS:
            return canonical
        if fast and always_eat:
            return canonical + "_fast_always"
        if fast:
            return canonical + "_fast"
        if always_eat:
            return canonical + "_always"
        return canonical

    @staticmethod
    def profile(seasoning):
        if not isinstance(seasoning, STRING_TYPES):
            return None
        return SEASONING_BY_CODE.get(seasoning)

    @classmethod
    def effects_for_skewer(cls, item_name, seasoning=None):
        canonical = cls.canonical_item(item_name)
        food = FOOD_PROFILES.get(canonical)
        if food is None:
            return ()
        profile = cls.profile(seasoning)
        if profile is None:
            return food.effects
        return tuple(profile.transform_effect(effect) for effect in food.effects)

    @classmethod
    def deserialize_snapshots(cls, raw_snapshots, expected_count=None):
        raw_snapshots = unwrap_nbt_value(raw_snapshots)
        snapshots = []
        if not isinstance(raw_snapshots, list):
            return snapshots
        if expected_count is not None and len(raw_snapshots) != expected_count:
            return snapshots
        for value in raw_snapshots[:3]:
            if not isinstance(value, dict):
                continue
            item_name = cls.canonical_item(value.get("item", ""))
            seasoning = value.get("seasoning")
            if item_name not in GRILLED_SKEWERS:
                continue
            if not isinstance(seasoning, STRING_TYPES) or seasoning not in SEASONING_BY_CODE:
                seasoning = None
            snapshots.append(SkewerSnapshot(item_name, seasoning))
        if expected_count is not None and len(snapshots) != expected_count:
            return []
        return snapshots

    @classmethod
    def composite_flags(cls, snapshots):
        fast = False
        always_eat = False
        for snapshot in snapshots:
            profile = cls.profile(snapshot.seasoning)
            if profile is None:
                continue
            fast = fast or profile.fast
            always_eat = always_eat or profile.always_eat
        return fast, always_eat

    @classmethod
    def composite_effects(cls, item_name, snapshots):
        """原版先放组合食物自身效果，再按合成格顺序放烤串并按效果类型去重。"""
        canonical = cls.canonical_item(item_name)
        food = FOOD_PROFILES.get(canonical)
        candidates = list(food.effects if food else ())
        for snapshot in snapshots:
            candidates.extend(cls.effects_for_skewer(
                snapshot.item_name,
                snapshot.seasoning,
            ))
        effects = []
        effect_names = set()
        for effect in candidates:
            if effect.name in effect_names:
                continue
            effect_names.add(effect.name)
            effects.append(effect)
        return tuple(effects)

    @classmethod
    def finish_actions(cls, seasoning=None, snapshots=()):
        codes = [seasoning] if seasoning else []
        codes.extend(snapshot.seasoning for snapshot in snapshots)
        actions = []
        for code in codes:
            profile = cls.profile(code)
            if profile and profile.finish_action:
                actions.append(profile.finish_action)
        return tuple(actions)

    @classmethod
    def display_name(cls, item_name, seasoning):
        """网易版按用户约定只改变烤串原名颜色，不拼接 Java 版调料前缀。"""
        canonical = cls.canonical_item(item_name)
        base_name = ITEM_NAMES.get(canonical, canonical)
        profile = cls.profile(seasoning)
        if profile is None:
            return base_name
        return "%s%s§r" % (profile.color_code, base_name)

    @classmethod
    def skewer_tips(cls, item_name, seasoning):
        """调料种类已由名称颜色表达，提示区只列出实际食用效果。"""
        tips = list(cls.effect_tip(effect) for effect in cls.effects_for_skewer(
            item_name,
            seasoning,
        ))
        return tuple(tips)

    @classmethod
    def composite_tips(cls, item_name, snapshots):
        tips = [
            cls.display_name(snapshot.item_name, snapshot.seasoning)
            for snapshot in snapshots
        ]
        tips.extend(cls.effect_tip(effect) for effect in cls.composite_effects(
            item_name,
            snapshots,
        ))
        return tuple(tips)

    @staticmethod
    def effect_tip(effect):
        name = EFFECT_NAMES.get(effect.name, effect.name)
        potency = ("", " II", " III", " IV")
        if 0 <= effect.amplifier < len(potency):
            name += potency[effect.amplifier]
        elif effect.amplifier > 0:
            name += " %s" % (effect.amplifier + 1)
        minutes = effect.duration // 60
        seconds = effect.duration % 60
        result = "§9%s (%02d:%02d" % (name, minutes, seconds)
        if effect.chance != 1.0:
            result += "，%d%%概率" % int(round(effect.chance * 100.0))
        return result + ")§r"


def serialize_snapshots(snapshots):
    """网易 userData 边界只能保存基础字典，因此在最后一步统一序列化。"""
    return [snapshot.serialize() for snapshot in snapshots]
