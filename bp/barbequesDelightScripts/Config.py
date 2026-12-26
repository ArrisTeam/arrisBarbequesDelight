# -*- coding: utf-8 -*-

MOD_NAMESPACE = "barbequesdelight"
SERVER_SYSTEM_NAME = "BarbequesDelightServer"
CLIENT_SYSTEM_NAME = "BarbequesDelightClient"


class GrillingRecipe(object):
    """保存一条从 Java 原版 grilling 配方提取出的确定性映射。"""

    def __init__(self, input_name, output_name, duration):
        self.input_name = input_name
        self.output_name = output_name
        self.duration = duration


class SkeweringRecipe(object):
    """描述配料盆读取木棍、左侧主料和右侧配料时所需的三份材料。"""

    def __init__(self, output_name, ingredient_names, ingredient_count,
                 side_names=None, side_count=0):
        self.output_name = output_name
        self.ingredient_names = frozenset(ingredient_names)
        self.ingredient_count = ingredient_count
        self.side_names = frozenset(side_names or ())
        self.side_count = side_count

    def matches(self, tool_name, ingredient_name, ingredient_count,
                side_name, side_count):
        if tool_name != "minecraft:stick":
            return False
        if ingredient_name not in self.ingredient_names:
            return False
        if ingredient_count < self.ingredient_count:
            return False
        if self.side_count == 0:
            return not side_name
        return side_name in self.side_names and side_count >= self.side_count


GRILL = "barbequesdelight:grill"
GRILL_LIT = "barbequesdelight:grill_lit"
BASIN = "barbequesdelight:basin"
TRAY = "barbequesdelight:tray"
TRAY_SUPPORT = "barbequesdelight:tray_support"

GRILL_BLOCKS = frozenset((GRILL, GRILL_LIT))
STORAGE_BLOCKS = frozenset((BASIN, TRAY, TRAY_SUPPORT))
FUNCTION_BLOCKS = GRILL_BLOCKS | STORAGE_BLOCKS
TRAY_BLOCKS = frozenset((TRAY, TRAY_SUPPORT))


def _grilling(input_id, duration):
    return GrillingRecipe(
        "barbequesdelight:raw_%s_skewer" % input_id,
        "barbequesdelight:grilled_%s_skewer" % input_id,
        duration
    )


# 单位为游戏刻，数值逐条来自 Java 1.0.6 的 grilling 配方。
GRILLING_RECIPES = (
    _grilling("cod", 240),
    _grilling("salmon", 240),
    _grilling("chicken", 280),
    _grilling("mushroom", 240),
    _grilling("beef", 320),
    _grilling("lamb", 320),
    _grilling("rabbit", 280),
    _grilling("pork_sausage", 360),
    _grilling("potato", 280),
    _grilling("vegetable", 160),
)
GRILLING_BY_INPUT = dict((recipe.input_name, recipe) for recipe in GRILLING_RECIPES)

ALL_SKEWERS = frozenset(
    tuple(recipe.input_name for recipe in GRILLING_RECIPES) +
    tuple(recipe.output_name for recipe in GRILLING_RECIPES)
)

# 主包物品标识与 Farmer's Delight 的 Forge 标签逐项对应。
CABBAGE = ("arris:cabbage_leaf",)
ONION = ("arris:onion",)
TOMATO = ("arris:tomato",)
BACON = ("arris:bacon",)
RAW_BEEF = ("minecraft:beef", "arris:minced_beef")
RAW_CHICKEN = ("minecraft:chicken", "arris:chicken_cuts")
RAW_MUTTON = ("minecraft:mutton", "arris:mutton_chops")
RAW_PORK = ("minecraft:porkchop", "arris:bacon", "arris:ham")
VEGETABLES = (
    "minecraft:potato",
    "minecraft:carrot",
    "minecraft:brown_mushroom",
    "minecraft:red_mushroom",
    "arris:tomato",
    "arris:onion",
)
FRUITS = (
    "minecraft:apple",
    "minecraft:melon_slice",
    "minecraft:sweet_berries",
    "minecraft:glow_berries",
)

SKEWERING_RECIPES = (
    SkeweringRecipe("barbequesdelight:raw_beef_skewer", RAW_BEEF, 2, CABBAGE, 2),
    SkeweringRecipe("barbequesdelight:raw_chicken_skewer", RAW_CHICKEN, 2, ONION, 2),
    SkeweringRecipe("barbequesdelight:raw_cod_skewer", ("minecraft:cod",), 2, TOMATO, 2),
    SkeweringRecipe("barbequesdelight:raw_salmon_skewer", ("minecraft:salmon",), 2, TOMATO, 2),
    SkeweringRecipe("barbequesdelight:raw_rabbit_skewer", ("minecraft:rabbit",), 2, CABBAGE, 2),
    SkeweringRecipe("barbequesdelight:raw_potato_skewer", ("minecraft:potato",), 2, BACON, 2),
    SkeweringRecipe("barbequesdelight:raw_lamb_skewer", RAW_MUTTON, 4),
    SkeweringRecipe("barbequesdelight:raw_mushroom_skewer", ("minecraft:brown_mushroom",), 4),
    SkeweringRecipe("barbequesdelight:raw_pork_sausage_skewer", RAW_PORK, 4),
    SkeweringRecipe("barbequesdelight:raw_vegetable_skewer", VEGETABLES, 2, FRUITS, 2),
)

# Java 原版粉末耐久为 64，酱汁耐久为 16；值同时用作 NBT 调味标识。
SEASONINGS = {
    "barbequesdelight:cumin_powder": "CUMIN",
    "barbequesdelight:pepper_powder": "PEPPER",
    "barbequesdelight:chili_powder": "CHILI",
    "barbequesdelight:honey_mustard_sauce": "HONEY_MUSTARD",
    "barbequesdelight:buffalo_sauce": "BUFFALO",
    "barbequesdelight:barbeque_sauce": "BARBEQUE",
}

# 这些方块没有可承担刚性支撑的顶面；托盘放在其上时应立即掉落。
NON_RIGID_SUPPORT_BLOCKS = frozenset((
    "minecraft:air",
    "minecraft:water",
    "minecraft:flowing_water",
    "minecraft:lava",
    "minecraft:flowing_lava",
    "minecraft:fire",
    "minecraft:soul_fire",
    "minecraft:tallgrass",
    "minecraft:double_plant",
    "minecraft:snow_layer",
    "minecraft:torch",
    "minecraft:redstone_torch",
))
