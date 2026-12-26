# -*- coding: utf-8 -*-
import copy
import random

import mod.server.extraServerApi as serverApi

ServerSystem = serverApi.GetServerSystemCls()
compFactory = serverApi.GetEngineCompFactory()
levelId = serverApi.GetLevelId()
System = serverApi.GetSystem("Minecraft", "game")
from . import ImmersiveCraft
from .serverUtils import (
    DetectionExperimentalHoliday,
    BarbequesDelightItemTestLog,
    BroadcastClientEvent,
    FromAngleGetBlockAux,
    GetDisplayEntityCarriedItemType,
    SafeSetOneTipMessage,
    SetPlayerUsedCD,
    ToAllPlayerPlaySound,
    entityFace,
)

from .Config import (
    BASIN,
    FUNCTION_BLOCKS,
    GRILL,
    GRILL_BLOCKS,
    GRILLING_BY_INPUT,
    GRILL_LIT,
    NON_RIGID_SUPPORT_BLOCKS,
    SKEWERING_RECIPES,
    STORAGE_BLOCKS,
    TRAY,
    TRAY_BLOCKS,
    TRAY_SUPPORT,
)
from .Seasoning import (
    CANONICAL_BY_VARIANT,
    COMPOSITE_RECIPES,
    DATA_VERSION,
    DATA_VERSION_KEY,
    FOOD_VALUES,
    GRILLED_SKEWERS,
    SEASONING_BY_ITEM,
    SEASONING_KEY,
    SKEWERS_KEY,
    SeasoningLogic,
    SkewerSnapshot,
    item_name_of,
    serialize_snapshots,
    unwrap_nbt_value,
)

BarbequesDelightItemTestLog("server module loaded")


class ItemStack(object):
    """把网易物品字典收束在一个小对象内，业务层只处理明确的物品语义。"""

    # 引擎从背包读出的物品带旧版别名、显示属性和空字段。砧板与合成返还物
    # 通常没有这些字段。只忽略已知的差异，保留自定义数据和放置、破坏限制。
    NON_TAG_KEYS = frozenset((
        "count", "newItemName", "newAuxValue", "itemName", "auxValue",
        "itemId", "showInHand", "isDiggerItem",
    ))
    OPTIONAL_KEYS = frozenset((
        "userData", "enchantData", "modEnchantData", "customTips", "extraId",
        "canPlaceOn", "canDestroy", "modId", "modItemId", "durability",
    ))

    def __init__(self, item_dict=None):
        self.raw = item_dict if item_dict else None

    @property
    def name(self):
        return item_name_of(self.raw)

    @property
    def aux(self):
        return self.raw.get("newAuxValue", self.raw.get("auxValue", 0)) if self.raw else 0

    @property
    def count(self):
        return int(self.raw.get("count", 0)) if self.raw else 0

    @count.setter
    def count(self, value):
        if self.raw:
            self.raw["count"] = int(value)

    def is_empty(self):
        return self.name in ("", "minecraft:air") or self.count <= 0

    def clone(self, count=None):
        if self.is_empty():
            return ItemStack()
        value = copy.deepcopy(self.raw)
        if count is not None:
            value["count"] = int(count)
        return ItemStack(value)

    def _stack_tags(self):
        tags = {}
        for key, value in self.raw.items():
            if key in self.NON_TAG_KEYS or (key in self.OPTIONAL_KEYS and not value):
                continue
            if key in ("enchantData", "modEnchantData") and isinstance(value, (list, tuple)):
                # 砧板存列表，背包读出来是元组，附魔顺序不影响叠放。
                value = sorted((tuple(entry) if isinstance(entry, list) else entry
                                for entry in value), key=repr)
            elif key == "userData" and isinstance(value, dict):
                # 只在比较时解开本附属的类型包装，其他 NBT 连同类型一起保留。
                value = dict(value)
                for field in (SEASONING_KEY, SKEWERS_KEY, DATA_VERSION_KEY):
                    if field in value:
                        value[field] = unwrap_nbt_value(value[field])
            tags[key] = value
        return tags

    def same_item_and_tags(self, other):
        return (not self.is_empty() and not other.is_empty() and
                self.name == other.name and self.aux == other.aux and
                self._stack_tags() == other._stack_tags())

    def take(self, amount):
        """从当前堆叠取走指定数量，并返回一份独立物品字典。"""
        if self.is_empty() or amount <= 0:
            return ItemStack()
        taken = min(self.count, int(amount))
        result = self.clone(taken)
        self.count = self.count - taken
        return result

    def replace_name(self, item_name):
        if self.raw:
            self.raw["newItemName"] = item_name
            self.raw["newAuxValue"] = 0
            if "itemName" in self.raw:
                self.raw["itemName"] = item_name
            if "auxValue" in self.raw:
                self.raw["auxValue"] = 0

    def seasoning(self):
        if self.is_empty():
            return None
        user_data = self.raw.get("userData") or {}
        if not isinstance(user_data, dict):
            user_data = {}
        return SeasoningLogic.seasoning_code(self.name, user_data)

    def set_seasoning(self, seasoning):
        if self.is_empty():
            return
        user_data = self.raw.get("userData") or {}
        if not isinstance(user_data, dict):
            user_data = {}
        user_data[SEASONING_KEY] = seasoning
        user_data[DATA_VERSION_KEY] = DATA_VERSION
        self.raw["userData"] = user_data

    def data_version(self):
        if self.is_empty():
            return 0
        user_data = self.raw.get("userData") or {}
        if not isinstance(user_data, dict):
            return 0
        value = unwrap_nbt_value(user_data.get(DATA_VERSION_KEY, 0))
        try:
            return int(value)
        except (TypeError, ValueError):
            # 损坏或未知格式的旧值按未迁移处理，避免背包事件持续抛错。
            return 0

    def mark_data_version(self):
        if self.is_empty():
            return
        user_data = self.raw.get("userData") or {}
        if not isinstance(user_data, dict):
            user_data = {}
        user_data[DATA_VERSION_KEY] = DATA_VERSION
        self.raw["userData"] = user_data

    def skewer_snapshots(self):
        if self.is_empty():
            return []
        user_data = self.raw.get("userData") or {}
        if not isinstance(user_data, dict):
            return []
        recipe = COMPOSITE_RECIPES.get(SeasoningLogic.canonical_item(self.name))
        return SeasoningLogic.deserialize_snapshots(
            user_data.get(SKEWERS_KEY), recipe.skewer_count if recipe else None)

    def set_skewer_snapshots(self, snapshots):
        if self.is_empty():
            return
        user_data = self.raw.get("userData") or {}
        if not isinstance(user_data, dict):
            user_data = {}
        user_data[SKEWERS_KEY] = serialize_snapshots(snapshots)
        user_data[DATA_VERSION_KEY] = DATA_VERSION
        self.raw["userData"] = user_data


class PlayerSlotTransaction(object):
    """Plan explicit slot replacements; undo outputs before restoring inputs."""

    def __init__(self, player_id, item_comp):
        self.player_id = player_id
        self.item_comp = item_comp
        self.inventory_pos = serverApi.GetMinecraftEnum().ItemPosType.INVENTORY
        self.changes = []
        self.applied = []

    def read(self, kind, slot):
        if kind == "ui":
            value = self.item_comp.GetPlayerUIItem(self.player_id, slot, True)
        else:
            value = self.item_comp.GetPlayerItem(self.inventory_pos, slot, True)
        return ItemStack(value).clone().raw

    def write(self, kind, slot, value):
        value = copy.deepcopy(value)
        if kind == "ui":
            return bool(self.item_comp.SetPlayerUIItem(self.player_id, slot, value, False))
        if ItemStack(value).is_empty():
            return bool(self.item_comp.SetInvItemNum(slot, 0))
        key = (self.inventory_pos, slot)
        result = self.item_comp.SetPlayerAllItems({key: value})
        return isinstance(result, dict) and result.get(key) is True

    def add(self, kind, slot, before, after):
        self.changes.append((kind, slot, copy.deepcopy(before), copy.deepcopy(after)))

    @staticmethod
    def same(first, second):
        left, right = ItemStack(first), ItemStack(second)
        if left.is_empty() or right.is_empty():
            return left.is_empty() and right.is_empty()
        return left.count == right.count and left.same_item_and_tags(right)

    def reserve_outputs(self, outputs):
        originals = dict((slot, self.read("inventory", slot)) for slot in range(36))
        planned = copy.deepcopy(originals)
        for output in outputs:
            remaining = output.count
            # All outputs of the three known recipes have a stack limit of 64.
            for empty_pass in (False, True):
                for slot in range(36):
                    stored = ItemStack(planned[slot])
                    if stored.is_empty() != empty_pass:
                        continue
                    if not stored.is_empty() and not stored.same_item_and_tags(output):
                        continue
                    amount = min(64 - stored.count, remaining)
                    if amount <= 0:
                        continue
                    if stored.is_empty():
                        planned[slot] = output.clone(amount).raw
                    else:
                        stored.count += amount
                    remaining -= amount
                    if not remaining:
                        break
                if not remaining:
                    break
            if remaining:
                return False
        for slot in range(36):
            if not self.same(originals[slot], planned[slot]):
                self.add("inventory", slot, originals[slot], planned[slot])
        return True

    def rollback(self):
        while self.applied:
            kind, slot, before, after = self.applied[-1]
            try:
                if not self.write(kind, slot, before):
                    return False
            except Exception:
                return False
            self.applied.pop()
        return True

    def recover(self):
        """Retry a failed rollback only while its remaining slots still match."""
        for kind, slot, before, after in self.applied:
            current = self.read(kind, slot)
            if not self.same(current, before) and not self.same(current, after):
                return False
        return self.rollback()

    def commit(self):
        for kind, slot, before, after in self.changes:
            if not self.same(self.read(kind, slot), before):
                return False
        for change in self.changes:
            # Include the attempted write: native failures can still alter a slot.
            self.applied.append(change)
            kind, slot, before, after = change
            try:
                success = self.write(kind, slot, after)
            except Exception:
                success = False
            if not success:
                self.rollback()
                return False
        self.applied = []
        return True


class PlayerInventory(object):
    """统一主手、副手、背包和创造模式的物品读写契约。"""

    def __init__(self, player_id):
        self.player_id = player_id
        self.item_comp = compFactory.CreateItem(player_id)
        enum = serverApi.GetMinecraftEnum().ItemPosType
        self.carried_pos = enum.CARRIED
        self.offhand_pos = enum.OFFHAND

    def carried(self):
        return ItemStack(self.item_comp.GetPlayerItem(self.carried_pos, 0, True)).clone()

    def offhand(self):
        return ItemStack(self.item_comp.GetPlayerItem(self.offhand_pos, 0, True))

    def set_carried(self, stack):
        result = self.item_comp.SetEntityItem(
            self.carried_pos,
            None if stack.is_empty() else stack.raw,
            0
        )
        if result is False:
            raise RuntimeError("BarbequesDelight carried-item write failed")

    def set_offhand(self, stack):
        self.item_comp.SetEntityItem(
            self.offhand_pos,
            None if stack.is_empty() else stack.raw,
            0
        )

    def is_creative(self):
        return compFactory.CreateGame(levelId).GetPlayerGameType(self.player_id) == 1

    def consume_carried(self, amount, respect_creative=False):
        stack = self.carried()
        if stack.is_empty() or (respect_creative and self.is_creative()):
            return stack
        stack.count = stack.count - amount
        self.set_carried(stack)
        return stack

    def consume_offhand(self, amount):
        stack = self.offhand()
        if stack.is_empty():
            return stack
        stack.count = stack.count - amount
        self.set_offhand(stack)
        return stack

    def give(self, stack):
        if stack.is_empty():
            return
        hand = self.carried()
        if hand.is_empty():
            self.set_carried(stack)
        else:
            result = self.item_comp.SpawnItemToPlayerInv(stack.raw, self.player_id)
            # Function-block outputs are single items; a failed bulk spawn can
            # partially insert, so do not treat bulk failures as atomic.
            if result is False and stack.count == 1:
                raise RuntimeError("BarbequesDelight inventory delivery failed")


class BlockEntityDataAccess(object):
    """隔离网易 BlockEntityData 与普通字典的接口差异。"""

    @staticmethod
    def read(block_entity_data, key, default=None):
        # 网易对象只承诺下标读写，不提供 dict.get、items 或迭代协议。
        try:
            value = block_entity_data[key]
        except (KeyError, IndexError, TypeError):
            return default
        return default if value is None else value


class StorageState(object):
    """管理配料盆和托盘的持久化槽位以及对应展示实体。"""

    LEGACY_KEY = "barbequesdelight_storage_v1"
    SLOT_KEY = "barbequesdelight_storage_slot_%s"
    DISPLAY_KEY = "barbequesdelight_storage_display_%s"
    DISPLAY_LAYOUT_KEY = "barbequesdelight_storage_display_layout"

    def __init__(self, block_entity_data, size):
        self.block_entity_data = block_entity_data
        self.size = size
        slots = [
            BlockEntityDataAccess.read(block_entity_data, self.slot_key(index))
            for index in range(size)
        ]
        displays = [
            BlockEntityDataAccess.read(block_entity_data, self.display_key(index))
            for index in range(size)
        ]
        legacy = BlockEntityDataAccess.read(block_entity_data, self.LEGACY_KEY)
        if (
                not any(value is not None for value in slots + displays) and
                isinstance(legacy, dict) and
                len(legacy.get("slots", ())) == size and
                len(legacy.get("displays", ())) == size):
            # 兼容修复前已经驻留在内存中的数据；下一次保存会转成独立顶层键。
            slots = legacy["slots"]
            displays = legacy["displays"]
        self.raw = {
            "slots": slots,
            "displays": displays,
        }
        try:
            self.display_layout_version = int(BlockEntityDataAccess.read(
                block_entity_data,
                self.DISPLAY_LAYOUT_KEY,
                0
            ))
        except (TypeError, ValueError):
            self.display_layout_version = 0

    @classmethod
    def slot_key(cls, index):
        return cls.SLOT_KEY % index

    @classmethod
    def display_key(cls, index):
        return cls.DISPLAY_KEY % index

    @classmethod
    def persistent_keys(cls):
        """返回换块时需要保留的全部键；三格覆盖托盘和两格配料盆。"""
        keys = [cls.LEGACY_KEY, cls.DISPLAY_LAYOUT_KEY]
        for index in range(3):
            keys.append(cls.slot_key(index))
            keys.append(cls.display_key(index))
        return tuple(keys)

    def stack(self, index):
        return ItemStack(self.raw["slots"][index])

    def set_stack(self, index, stack):
        self.raw["slots"][index] = None if stack.is_empty() else stack.raw

    def display(self, index):
        return self.raw["displays"][index]

    def set_display(self, index, entity_id):
        self.raw["displays"][index] = entity_id

    def save(self):
        # NBT 列表不能混存物品字典与 None，因此各槽位必须独立写入顶层键。
        for index in range(self.size):
            self.block_entity_data[self.slot_key(index)] = self.raw["slots"][index]
            self.block_entity_data[self.display_key(index)] = self.raw["displays"][index]
        self.block_entity_data[self.DISPLAY_LAYOUT_KEY] = self.display_layout_version
        self.block_entity_data[self.LEGACY_KEY] = None


class GrillEntry(object):
    """复刻 Java ItemEntry 的时间、翻面、烧焦和物品转换状态机。"""

    TICK_NONE = 0
    TICK_DISPLAY_CHANGED = 1
    TICK_FLIP_READY = 2

    def __init__(self, raw):
        self.raw = raw

    @property
    def stack(self):
        return ItemStack(self.raw.get("item"))

    @stack.setter
    def stack(self, value):
        self.raw["item"] = None if value.is_empty() else value.raw

    @property
    def time(self):
        return int(self.raw.get("time", 0))

    @time.setter
    def time(self, value):
        self.raw["time"] = max(0, int(value))

    @property
    def duration(self):
        return int(self.raw.get("duration", 0))

    @duration.setter
    def duration(self, value):
        self.raw["duration"] = int(value)

    @property
    def flipped(self):
        return bool(self.raw.get("flipped", False))

    @flipped.setter
    def flipped(self, value):
        self.raw["flipped"] = bool(value)

    @property
    def burnt(self):
        return bool(self.raw.get("burnt", False))

    @burnt.setter
    def burnt(self, value):
        self.raw["burnt"] = bool(value)

    @property
    def display(self):
        return self.raw.get("display")

    @display.setter
    def display(self, value):
        self.raw["display"] = value

    @property
    def player_id(self):
        return self.raw.get("player_id")

    @player_id.setter
    def player_id(self, value):
        self.raw["player_id"] = value

    @property
    def flip_notified(self):
        return bool(self.raw.get("flip_notified", False))

    @flip_notified.setter
    def flip_notified(self, value):
        self.raw["flip_notified"] = bool(value)

    def is_empty(self):
        return self.stack.is_empty()

    def can_flip(self):
        return (
            not self.is_empty() and
            not self.flipped and
            not self.burnt and
            self.time >= self.duration // 2
        )

    def flip(self):
        if not self.can_flip():
            return False
        self.flipped = True
        self.time = self.duration // 2
        return True

    def smoking(self):
        return (
            self.burnt or
            self.can_flip() or
            (self.flipped and self.time >= self.duration)
        )

    def tick(self, heated):
        """运行一个原版游戏刻，并用位标记返回重绘与翻面提示事件。"""
        stack = self.stack
        if stack.is_empty():
            return self.TICK_NONE
        if not heated:
            if self.time > 0:
                self.time = self.time - 2
            return self.TICK_NONE
        self.time = self.time + 1
        if self.duration <= 0:
            return self.TICK_NONE
        if self.time >= self.duration * 2 and not self.burnt:
            self.burnt = True
            self.stack = ItemStack({
                "newItemName": "barbequesdelight:burnt_skewer",
                "newAuxValue": 0,
                "count": 1,
                "enchantData": [],
            })
            return self.TICK_DISPLAY_CHANGED
        if self.flipped and self.time == self.duration and not self.burnt:
            recipe = GRILLING_BY_INPUT.get(stack.name)
            if recipe:
                stack.replace_name(SeasoningLogic.seasoned_variant(
                    recipe.output_name,
                    stack.seasoning(),
                ))
                self.stack = stack
                return self.TICK_DISPLAY_CHANGED
        if self.can_flip() and not self.flip_notified:
            # Java 原版通过 Jade 持续显示“该翻面了”，基岩版在首次到达半程时提示一次。
            self.flip_notified = True
            return self.TICK_FLIP_READY
        return self.TICK_NONE

    def progress_tip(self):
        if self.burnt:
            return "§c已经烤焦"
        if not self.flipped:
            if self.time < self.duration // 2:
                seconds = (self.duration // 2 - self.time + 19) // 20
                return "§e距离翻面还有 %s 秒" % seconds
            return "§6现在需要翻面"
        if self.time < self.duration:
            seconds = (self.duration - self.time + 19) // 20
            return "§e距离烤熟还有 %s 秒" % seconds
        return "§a已经烤熟"


class GrillState(object):
    """管理一个烤架的两个 Java 原版槽位。"""

    KEY = "barbequesdelight_grill_v1"
    DISPLAY_LAYOUT_KEY = "display_layout_version"
    CAMPFIRE_VISUAL_VERSION_KEY = "campfire_visual_version"
    FEEDBACK_INTERVAL = 20

    def __init__(self, block_entity_data):
        self.block_entity_data = block_entity_data
        raw = BlockEntityDataAccess.read(block_entity_data, self.KEY)
        if not isinstance(raw, dict) or len(raw.get("entries", ())) != 2:
            raw = {
                "entries": [self._empty_entry(), self._empty_entry()],
                "campfire_display": None,
            }
        elif "campfire_display" not in raw:
            raw["campfire_display"] = None
        self.raw = raw

    @staticmethod
    def _empty_entry():
        return {
            "item": None,
            "time": 0,
            "duration": 0,
            "flipped": False,
            "burnt": False,
            "display": None,
            "player_id": None,
            "flip_notified": False,
        }

    def entry(self, index):
        return GrillEntry(self.raw["entries"][index])

    def feedback_due(self, heated):
        """两槽共用一个节拍，开始加热立即播放。固定白天、改时间都不影响烤架。"""
        if not heated:
            self.reset_feedback()
            return False
        elapsed = self.raw.get("feedback_ticks", 0)
        self.raw["feedback_ticks"] = (elapsed + 1) % self.FEEDBACK_INTERVAL
        return elapsed == 0

    def reset_feedback(self):
        return self.raw.pop("feedback_ticks", None) is not None

    @property
    def campfire_display(self):
        return self.raw.get("campfire_display")

    @campfire_display.setter
    def campfire_display(self, value):
        self.raw["campfire_display"] = value

    @property
    def display_layout_version(self):
        return int(self.raw.get(self.DISPLAY_LAYOUT_KEY, 0))

    @display_layout_version.setter
    def display_layout_version(self, value):
        self.raw[self.DISPLAY_LAYOUT_KEY] = int(value)

    @property
    def campfire_visual_version(self):
        return int(self.raw.get(self.CAMPFIRE_VISUAL_VERSION_KEY, 0))

    @campfire_visual_version.setter
    def campfire_visual_version(self, value):
        self.raw[self.CAMPFIRE_VISUAL_VERSION_KEY] = int(value)

    def save(self):
        self.block_entity_data[self.KEY] = self.raw


class DisplayService(object):
    """使用本附属的 item_display，分别还原烤架与储物方块的展示规则。"""

    # Java 原版先把 FIXED 物品绕 X 轴旋转 90 度，再按 0.4 倍缩放。
    # 网易 CARRIED 烤串的长轴沿 Z 轴，等效平铺必须绕 Z 轴旋转，绕 X 轴会把整根烤串立起来。
    GRILL_ITEM_SCALE = 0.4
    GRILL_ITEM_PITCH = 0
    GRILL_ITEM_YAW_OFFSET = 0
    GRILL_LAYOUT_VERSION = 7

    # Java StorageTileRenderer 会随堆叠数量绘制 1～12 份 FIXED 模型。
    # 基岩版没有方块实体物品渲染回调，因此每一份模型对应一个主包展示实体。
    TRAY_ITEM_SCALE = 0.375
    TRAY_ITEM_HEIGHT = 0.2
    TRAY_BASE_DEPTH = 0.35
    TRAY_DEPTH_STEP = 0.05
    TRAY_BASE_TILT = 20
    TRAY_TILT_STEP = 4
    TRAY_JITTER = 0.03
    TRAY_COUNT_THRESHOLDS = (0, 1, 2, 4, 6, 8, 12, 16, 24, 32, 40, 56, 64)
    # 第二版把 Java FIXED 的 X 倾角映射到 CARRIED 物品骨骼 Z 轴，旧实体需一次性重建。
    TRAY_LAYOUT_VERSION = 2

    # 配料盆与托盘共用 Java StorageTileRenderer，因此恢复相同的 0.375 外层缩放。
    # 客户端由 rightarm 承担逐层倾角和 Z=-3 水平居中；rightitem 抵消主包旋转与 Y=2 抬升。
    # 水平补偿随实体朝向旋转，不改变 Java 原版 0.375 尺寸、现有显示高度或十二层服务端锚点。
    BASIN_ITEM_SCALE = 0.375
    BASIN_ITEM_HEIGHT = 0.2
    # 恢复 Java StorageTileRenderer 的 0.35 初始深度，避免用锚点内缩掩盖穿模。
    BASIN_BASE_DEPTH = 0.35
    BASIN_DEPTH_STEP = 0.05
    BASIN_BASE_PITCH = 20
    BASIN_PITCH_STEP = 4
    BASIN_JITTER = 0.03
    BASIN_LAYOUT_VERSION = 8
    DISPLAY_ID_SEPARATOR = ","

    def __init__(self):
        self._aux_map = None

    def normalized_aux(self, aux):
        if self._aux_map is None:
            self._aux_map = DetectionExperimentalHoliday()
        return self._aux_map.get(aux, aux)

    @staticmethod
    def _slot_offset(aux, offset):
        if aux == 0:
            return offset, 0.0
        if aux == 2:
            return -offset, 0.0
        if aux == 1:
            return 0.0, offset
        return 0.0, -offset

    @classmethod
    def _grill_slot_offset(cls, aux, offset):
        """把主包通用槽位轴转九十度，使两根烤串沿自身短轴并排。"""
        dx, dz = cls._slot_offset(aux, offset)
        return -dz, dx

    def _spawn(
            self, item, dimension, pos, aux, pitch, flipped=False,
            scale=None, yaw_offset=0):
        if item.is_empty():
            return None
        aux = self.normalized_aux(aux)
        yaw = entityFace.get(aux, (0, 0))[1] + yaw_offset
        if flipped:
            yaw += 180
        display = item.clone(1)
        BarbequesDelightItemTestLog(
            "display_spawn request item={} count={} dim={} pos={} aux={} pitch={} scale={}".format(
                display.name,
                display.count,
                dimension,
                pos,
                aux,
                pitch,
                scale,
            )
        )
        entity_id = System.CreateEngineEntityByTypeStr(
            "barbequesdelight:item_display",
            pos,
            (pitch, yaw),
            dimension
        )
        if not entity_id:
            BarbequesDelightItemTestLog(
                "display_spawn failed item={} dim={} pos={}".format(
                    display.name,
                    dimension,
                    pos,
                )
            )
            return None
        compFactory.CreateEntityEvent(entity_id).TriggerCustomEvent(entity_id, "barbequesdelight:set_small")
        if scale is not None:
            # 先触发主包的小型展示事件，再覆盖实体比例，避免事件中的 0.55 抹掉原版 0.4 缩放。
            compFactory.CreateScale(entity_id).SetEntityScale(entity_id, float(scale))
        carried = serverApi.GetMinecraftEnum().ItemPosType.CARRIED
        compFactory.CreateItem(entity_id).SetEntityItem(carried, display.raw, 0)
        item_type = GetDisplayEntityCarriedItemType(display.raw)
        compFactory.CreateEntityDefinitions(entity_id).SetVariant(int(item_type))
        BarbequesDelightItemTestLog(
            "display_spawn ok entity={} item={} variant={}".format(
                entity_id,
                display.name,
                item_type,
            )
        )
        return entity_id

    def grill_slot_position(self, index, block_pos, aux, height):
        """按 Java 正负 0.2 间距计算并排烤串及对应槽位烟雾坐标。"""
        offset = 0.2 if index == 0 else -0.2
        dx, dz = self._grill_slot_offset(self.normalized_aux(aux), offset)
        return (
            block_pos[0] + 0.5 + dx,
            block_pos[1] + height,
            block_pos[2] + 0.5 + dz,
        )

    @classmethod
    def tray_model_count(cls, stack_count):
        """复刻 Java REV 数组：数量越多，托盘中可见的叠放模型越多，最多十二份。"""
        count = max(0, int(stack_count))
        if count <= 0:
            return 0
        for model_count in range(1, len(cls.TRAY_COUNT_THRESHOLDS)):
            if count <= cls.TRAY_COUNT_THRESHOLDS[model_count]:
                return model_count
        return len(cls.TRAY_COUNT_THRESHOLDS) - 1

    @staticmethod
    def _stable_tray_seed(stack, index):
        """用稳定物品名代替 Java Item.hashCode，保留每格固定而非逐帧跳动的轻微错位。"""
        value = stack.name or ""
        seed = stack.count + index * 64
        for char_index, char in enumerate(value):
            seed = (seed + (char_index + 1) * ord(char)) & 0x7fffffff
        return seed

    def tray_item_specs(self, stack, index, block_pos, aux):
        """计算 Java 托盘的三槽多层坐标，并把层号交给客户端选择骨骼动画。"""
        size = 3
        slot_offset = -(((index + 0.5) / float(size)) - 0.5) * 0.8
        aux = self.normalized_aux(aux)
        random_source = random.Random(self._stable_tray_seed(stack, index))
        specs = []
        for model_index in range(self.tray_model_count(stack.count)):
            jitter = (random_source.random() * 2.0 - 1.0) * self.TRAY_JITTER
            lateral_x, lateral_z = self._slot_offset(aux, slot_offset + jitter)
            depth = self.TRAY_BASE_DEPTH - model_index * self.TRAY_DEPTH_STEP
            depth_x, depth_z = self._grill_slot_offset(aux, depth)
            specs.append((
                (
                    block_pos[0] + 0.5 + lateral_x + depth_x,
                    block_pos[1] + self.TRAY_ITEM_HEIGHT,
                    block_pos[2] + 0.5 + lateral_z + depth_z,
                ),
                model_index,
            ))
        return specs

    def basin_item_specs(self, stack, index, block_pos, aux):
        """按 Java 配料盆双槽公式计算世界坐标，并把层号交给客户端骨骼旋转。"""
        size = 2
        slot_offset = -(((index + 0.5) / float(size)) - 0.5) * 0.8
        aux = self.normalized_aux(aux)
        random_source = random.Random(self._stable_tray_seed(stack, index))
        specs = []
        for model_index in range(self.tray_model_count(stack.count)):
            jitter = (random_source.random() * 2.0 - 1.0) * self.BASIN_JITTER
            lateral_x, lateral_z = self._slot_offset(aux, slot_offset + jitter)
            depth = self.BASIN_BASE_DEPTH - model_index * self.BASIN_DEPTH_STEP
            depth_x, depth_z = self._grill_slot_offset(aux, depth)
            specs.append((
                (
                    block_pos[0] + 0.5 + lateral_x + depth_x,
                    block_pos[1] + self.BASIN_ITEM_HEIGHT,
                    block_pos[2] + 0.5 + lateral_z + depth_z,
                ),
                model_index,
            ))
        return specs

    @classmethod
    def display_ids(cls, serialized):
        """兼容旧版单实体编号，并解析新版以字符串保存的托盘实体组。"""
        if not serialized:
            return ()
        if isinstance(serialized, (tuple, list)):
            return tuple(entity_id for entity_id in serialized if entity_id)
        return tuple(
            entity_id
            for entity_id in str(serialized).split(cls.DISPLAY_ID_SEPARATOR)
            if entity_id
        )

    @classmethod
    def serialize_display_ids(cls, entity_ids):
        """网易方块实体数据不混存列表类型，多个编号压成单一字符串持久化。"""
        values = [str(entity_id) for entity_id in entity_ids if entity_id]
        if not values:
            return None
        return cls.DISPLAY_ID_SEPARATOR.join(values)

    @classmethod
    def destroy(cls, serialized):
        for entity_id in cls.display_ids(serialized):
            System.DestroyEntity(entity_id)

    def sync_grill(self, state, index, dimension, block_pos, aux):
        entry = state.entry(index)
        self.destroy(entry.display)
        entry.display = self._spawn(
            entry.stack,
            dimension,
            self.grill_slot_position(index, block_pos, aux, 0.96),
            aux,
            self.GRILL_ITEM_PITCH,
            entry.flipped,
            scale=self.GRILL_ITEM_SCALE,
            yaw_offset=self.GRILL_ITEM_YAW_OFFSET
        )
        if entry.display:
            # 生成参数不能旋转 rightitem；通知各客户端只重建这个烤串实体的动画。
            BroadcastClientEvent("ApplyBarbequesDelightGrillItemPose", {
                "entityId": entry.display,
            })
        state.save()

    def sync_storage(self, state, index, dimension, block_pos, aux, block_name):
        self.destroy(state.display(index))
        stack = state.stack(index)
        if block_name == BASIN:
            entity_ids = []
            for pos, model_index in self.basin_item_specs(stack, index, block_pos, aux):
                entity_id = self._spawn(
                    stack,
                    dimension,
                    pos,
                    aux,
                    0,
                    False,
                    scale=self.BASIN_ITEM_SCALE
                )
                if entity_id:
                    entity_ids.append(entity_id)
                    # 实体出生 pitch 不会转动 rightitem，层号必须由客户端选择对应骨骼姿态。
                    BroadcastClientEvent("ApplyBarbequesDelightBasinItemPose", {
                        "entityId": entity_id,
                        "layerIndex": model_index,
                    })
            state.set_display(index, self.serialize_display_ids(entity_ids))
            state.save()
            return

        if block_name in TRAY_BLOCKS:
            entity_ids = []
            for pos, model_index in self.tray_item_specs(stack, index, block_pos, aux):
                entity_id = self._spawn(
                    stack,
                    dimension,
                    pos,
                    aux,
                    0,
                    False,
                    scale=self.TRAY_ITEM_SCALE
                )
                if entity_id:
                    entity_ids.append(entity_id)
                    # 实体根节点保持水平，Java 的逐层倾角由客户端映射到物品骨骼 Z 轴。
                    BroadcastClientEvent("ApplyBarbequesDelightTrayItemPose", {
                        "entityId": entity_id,
                        "layerIndex": model_index,
                    })
            state.set_display(index, self.serialize_display_ids(entity_ids))
            state.save()
            return

        size = state.size
        offset = -(((index + 0.5) / float(size)) - 0.5) * 0.8
        dx, dz = self._slot_offset(self.normalized_aux(aux), offset)
        entity_id = self._spawn(
            stack,
            dimension,
            (block_pos[0] + 0.5 + dx, block_pos[1] + 0.24, block_pos[2] + 0.5 + dz),
            aux,
            20,
            False
        )
        state.set_display(index, entity_id)
        state.save()

class HeatSourceProvider(object):
    """按农夫乐事的实时热源、方块状态和导热规则判断烤架下方。"""

    VANILLA_HEAT_SOURCES = frozenset((
        "minecraft:fire", "minecraft:soul_fire", "minecraft:campfire",
        "minecraft:soul_campfire", "minecraft:lava", "minecraft:flowing_lava",
        "minecraft:magma",
    ))

    def __init__(self):
        self.query = None

    def is_heated(self, dimension, pos, block_name):
        if block_name == GRILL_LIT:
            return True
        if self.query is not None:
            return self.query(pos, dimension)
        # 没装农夫乐事时，烤架仍可在原版热源上工作。
        below_pos = (pos[0], pos[1] - 1, pos[2])
        below = compFactory.CreateBlockInfo(levelId).GetBlockNew(below_pos, dimension)
        name = below.get("name") if below else None
        if name in ("minecraft:campfire", "minecraft:soul_campfire"):
            states = compFactory.CreateBlockState(levelId).GetBlockStates(below_pos, dimension)
            return self.campfire_state_allows_embedding(states)
        return name in self.VANILLA_HEAT_SOURCES

    @staticmethod
    def campfire_state_allows_embedding(states):
        """拒绝引擎明确标记为熄灭或含水的营火；缺失状态时沿用主包方块名语义。"""
        states = states or {}
        if states.get("extinguished") or states.get("extinguished_bit"):
            return False
        if "lit" in states and not states.get("lit"):
            return False
        if states.get("waterlogged") or states.get("waterlogged_bit"):
            return False
        return True


class BlockVariantTransition(object):
    """保存一次换块事务的源状态、目标状态、重试次数和完成回调。"""

    MAX_RESTORE_ATTEMPTS = 6
    RETRY_DELAY = 0.05

    def __init__(
            self,
            transition_key,
            dimension,
            pos,
            source_name,
            target_name,
            saved_data,
            source_states,
            target_direction,
            on_complete):
        self.key = transition_key
        self.dimension = dimension
        self.pos = pos
        self.source_name = source_name
        self.target_name = target_name
        self.saved_data = saved_data
        self.source_states = source_states
        self.target_direction = target_direction
        self.on_complete = on_complete
        self.restore_attempts = 0
        self.rolling_back = False

    @property
    def expected_name(self):
        return self.source_name if self.rolling_back else self.target_name


class VariantService(object):
    """以可回滚事务切换状态方块，并在方块实体就绪后恢复持久数据。"""

    def __init__(self):
        self._transitions = {}

    @staticmethod
    def key(dimension, pos):
        return dimension, pos[0], pos[1], pos[2]

    def is_swapping(self, dimension, pos):
        return self.key(dimension, pos) in self._transitions

    def swap(
            self,
            dimension,
            pos,
            block_name,
            on_complete=None,
            direction_override=None,
            expected_source=None):
        transition_key = self.key(dimension, pos)
        if transition_key in self._transitions:
            return False
        current = compFactory.CreateBlockInfo(levelId).GetBlockNew(pos, dimension)
        current_name = current.get("name") if current else None
        if (
                not current_name or
                current_name == block_name or
                expected_source is not None and current_name != expected_source):
            return False
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        saved_data = {}
        if data is not None:
            data_keys = (GrillState.KEY,) + StorageState.persistent_keys()
            for data_key in data_keys:
                value = BlockEntityDataAccess.read(data, data_key)
                if value is not None:
                    saved_data[data_key] = copy.deepcopy(value)
        states = compFactory.CreateBlockState(levelId).GetBlockStates(pos, dimension) or {}
        target_direction = direction_override
        if target_direction is None:
            target_direction = states.get("direction")
        transition = BlockVariantTransition(
            transition_key,
            dimension,
            pos,
            current_name,
            block_name,
            saved_data,
            copy.deepcopy(states),
            target_direction,
            on_complete
        )
        self._transitions[transition_key] = transition
        compFactory.CreateBlockInfo(levelId).SetBlockNew(
            pos,
            {"name": block_name},
            0,
            dimension
        )
        self._apply_target_direction(transition)
        self._schedule_restore(transition)
        return True

    def _schedule_restore(self, transition):
        compFactory.CreateGame(levelId).AddTimer(
            transition.RETRY_DELAY,
            self._restore,
            transition.key
        )

    def _restore(self, transition_key):
        transition = self._transitions.get(transition_key)
        if transition is None:
            return
        current = compFactory.CreateBlockInfo(levelId).GetBlockNew(
            transition.pos,
            transition.dimension
        ) or {}
        if current.get("name") != transition.expected_name:
            if transition.rolling_back:
                self._finish(transition, False)
            else:
                self._begin_rollback(transition)
            return

        if transition.rolling_back:
            self._apply_compatible_states(transition, transition.source_states)
        else:
            self._apply_target_direction(transition)

        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(
            transition.dimension,
            transition.pos
        )
        needs_data = bool(transition.saved_data) or not transition.rolling_back
        if data is not None:
            for key, value in transition.saved_data.items():
                data[key] = copy.deepcopy(value)
            if self._data_restored(data, transition.saved_data):
                self._finish(transition, not transition.rolling_back)
                return
        elif not needs_data:
            self._finish(transition, False)
            return

        transition.restore_attempts += 1
        if transition.restore_attempts < transition.MAX_RESTORE_ATTEMPTS:
            self._schedule_restore(transition)
        elif transition.rolling_back:
            self._finish(transition, False)
        else:
            self._begin_rollback(transition)

    @staticmethod
    def _data_restored(data, saved_data):
        for key, value in saved_data.items():
            if BlockEntityDataAccess.read(data, key) != value:
                return False
        return True

    def _begin_rollback(self, transition):
        transition.rolling_back = True
        transition.restore_attempts = 0
        compFactory.CreateBlockInfo(levelId).SetBlockNew(
            transition.pos,
            {"name": transition.source_name},
            0,
            transition.dimension
        )
        self._apply_compatible_states(transition, transition.source_states)
        self._schedule_restore(transition)

    @staticmethod
    def _apply_compatible_states(transition, desired_states):
        state_comp = compFactory.CreateBlockState(levelId)
        current_states = state_comp.GetBlockStates(
            transition.pos,
            transition.dimension
        ) or {}
        changed = False
        for key, value in desired_states.items():
            if key in current_states and current_states.get(key) != value:
                current_states[key] = value
                changed = True
        if changed:
            state_comp.SetBlockStates(
                transition.pos,
                current_states,
                transition.dimension
            )

    def _apply_target_direction(self, transition):
        if transition.target_direction is None:
            return
        self._apply_compatible_states(
            transition,
            {"direction": transition.target_direction}
        )

    def _finish(self, transition, success):
        self._transitions.pop(transition.key, None)
        if transition.on_complete:
            transition.on_complete(bool(success))


class BasinSkeweringService(object):
    """把配料盆两个可见槽固定为左主料、右配料，并负责原子穿串。"""

    HANDLED = "handled"
    CRAFTED = "crafted"
    MAIN_SLOT = 0
    SIDE_SLOT = 1

    def __init__(self):
        self._active_basins = set()
        main_names = []
        side_names = []
        for recipe in SKEWERING_RECIPES:
            main_names.extend(recipe.ingredient_names)
            side_names.extend(recipe.side_names)
        self._main_names = frozenset(main_names)
        self._side_names = frozenset(side_names)

    @staticmethod
    def _tip(player_id, message):
        SafeSetOneTipMessage(player_id, message)

    @staticmethod
    def _localized_item_name(item_name, aux=0):
        """读取资源包中的本地化物品名；接口异常或未翻译时不泄露内部标识。"""
        try:
            info = compFactory.CreateItem(levelId).GetItemBasicInfo(
                item_name,
                aux,
            ) or {}
        except Exception:
            return None
        display_name = info.get("itemName")
        if not display_name or display_name == item_name:
            return None
        return display_name

    @classmethod
    def _crafted_tip(cls, player_id, item_name):
        """优先显示中文资源名称，查询失败时仍保持整条提示为中文。"""
        if player_id is None:
            return
        display_name = cls._localized_item_name(item_name) or "烤串"
        cls._tip(player_id, "穿串完成：%s" % display_name)

    @staticmethod
    def _side_recipe(main_name, side_name):
        for recipe in SKEWERING_RECIPES:
            if (
                    recipe.side_count > 0 and
                    main_name in recipe.ingredient_names and
                    side_name in recipe.side_names):
                return recipe
        return None

    @staticmethod
    def _side_free_recipe(main_name):
        for recipe in SKEWERING_RECIPES:
            if (
                    recipe.side_count == 0 and
                    main_name in recipe.ingredient_names):
                return recipe
        return None

    @staticmethod
    def _recipes_for_main(main_name):
        return tuple(
            recipe for recipe in SKEWERING_RECIPES
            if main_name in recipe.ingredient_names
        )

    def interact(
            self,
            player_id,
            inventory,
            storage_state,
            slot,
            sneaking,
            dimension,
            pos):
        """先拦截木棍和错误槽位；合法放入、空手取回仍复用通用存储流程。"""
        hand = inventory.carried()
        if hand.name == "minecraft:stick":
            return self._craft(
                player_id,
                inventory,
                storage_state,
                dimension,
                pos,
            )
        if hand.is_empty():
            return None

        if slot == self.MAIN_SLOT and hand.name not in self._main_names:
            self._tip(player_id, "左侧只能放入穿串主料")
            return self.HANDLED
        if slot == self.SIDE_SLOT and hand.name not in self._side_names:
            self._tip(player_id, "右侧只能放入穿串配料")
            return self.HANDLED

        stored = storage_state.stack(slot)
        if not stored.is_empty() and not stored.same_item_and_tags(hand):
            self._tip(player_id, "该槽已有其他物品，请先空手取回")
            return self.HANDLED
        return None

    def fallback_slot(self, inventory, storage_state):
        """命中点缺失时按固定角色选槽，重叠材料优先补全当前配方。"""
        hand = inventory.carried()
        if hand.name == "minecraft:stick":
            return self.MAIN_SLOT
        if hand.is_empty():
            return None

        main = storage_state.stack(self.MAIN_SLOT)
        side = storage_state.stack(self.SIDE_SLOT)
        if (
                hand.name in self._side_names and
                self._side_recipe(main.name, hand.name) and
                (side.is_empty() or side.same_item_and_tags(hand))):
            return self.SIDE_SLOT
        if (
                hand.name in self._main_names and
                (main.is_empty() or main.same_item_and_tags(hand))):
            return self.MAIN_SLOT
        if hand.name in self._side_names:
            return self.SIDE_SLOT
        if hand.name in self._main_names:
            return self.MAIN_SLOT
        return None

    def _craft(self, player_id, inventory, storage_state, dimension, pos):
        # 测试传入 None 时使用纯逻辑状态；实机提交前确认目标仍是原配料盆。
        if player_id is not None:
            block = compFactory.CreateBlockInfo(levelId).GetBlockNew(
                pos,
                dimension,
            ) or {}
            if block.get("name") != BASIN:
                self._tip(player_id, "配料盆状态已变化，请重新操作")
                return self.HANDLED

        lock_key = (dimension, pos[0], pos[1], pos[2])
        if lock_key in self._active_basins:
            self._tip(player_id, "该配料盆正在处理，请稍后再试")
            return self.HANDLED
        self._active_basins.add(lock_key)
        try:
            return self._craft_locked(player_id, inventory, storage_state)
        finally:
            self._active_basins.discard(lock_key)

    def _craft_locked(self, player_id, inventory, storage_state):
        tool = inventory.carried()
        main = storage_state.stack(self.MAIN_SLOT)
        side = storage_state.stack(self.SIDE_SLOT)
        if main.is_empty():
            self._tip(player_id, "请先把主料放入左侧")
            return self.HANDLED

        if side.is_empty():
            recipe = self._side_free_recipe(main.name)
        else:
            recipe = self._side_recipe(main.name, side.name)

        if recipe is None:
            recipes = self._recipes_for_main(main.name)
            if not recipes:
                self._tip(player_id, "左侧主料没有可用的穿串配方")
            elif not side.is_empty():
                self._tip(player_id, "左右材料不能组成烤串")
            else:
                self._tip(player_id, "该主料需要在右侧放入匹配配料")
            return self.HANDLED
        if main.count < recipe.ingredient_count:
            self._tip(
                player_id,
                "左侧主料数量不足：需要 ×%s" % recipe.ingredient_count,
            )
            return self.HANDLED
        if side.count < recipe.side_count:
            self._tip(
                player_id,
                "右侧配料数量不足：需要 ×%s" % recipe.side_count,
            )
            return self.HANDLED

        original_tool = tool.clone()
        original_main = main.clone()
        original_side = side.clone()
        tool_after = tool.clone()
        main_after = main.clone()
        side_after = side.clone()
        tool_after.count = tool_after.count - 1
        main_after.count = main_after.count - recipe.ingredient_count
        side_after.count = side_after.count - recipe.side_count
        result = ItemStack({
            "newItemName": recipe.output_name,
            "newAuxValue": 0,
            "count": 1,
            "enchantData": [],
        })

        try:
            inventory.set_carried(tool_after)
            storage_state.set_stack(self.MAIN_SLOT, main_after)
            storage_state.set_stack(self.SIDE_SLOT, side_after)
            storage_state.save()
            inventory.give(result)
        except Exception:
            inventory.set_carried(original_tool)
            storage_state.set_stack(self.MAIN_SLOT, original_main)
            storage_state.set_stack(self.SIDE_SLOT, original_side)
            storage_state.save()
            self._tip(player_id, "穿串失败，材料已恢复")
            return self.HANDLED

        self._crafted_tip(player_id, recipe.output_name)
        return self.CRAFTED


class StorageRuntime(object):
    """实现配料盆固定左右槽与托盘三槽的插入、取回和穿串顺序。"""

    def __init__(self, display_service):
        self.display_service = display_service
        self.skewering = BasinSkeweringService()

    @staticmethod
    def size_for(block_name):
        return 2 if block_name == BASIN else 3

    @staticmethod
    def _max_stack(stack):
        info = compFactory.CreateItem(levelId).GetItemBasicInfo(stack.name, stack.aux) or {}
        return int(info.get("maxStackSize", 64))

    def _ensure_tray_layout(self, state, dimension, pos, aux, block_name):
        """玩家首次操作旧托盘时一次性重建三格，使已有存档也切换到多模型布局。"""
        if (
                block_name not in TRAY_BLOCKS or
                state.display_layout_version == self.display_service.TRAY_LAYOUT_VERSION):
            return
        for index in range(state.size):
            self.display_service.sync_storage(
                state,
                index,
                dimension,
                pos,
                aux,
                block_name
            )
        state.display_layout_version = self.display_service.TRAY_LAYOUT_VERSION
        state.save()

    def _ensure_basin_layout(self, state, dimension, pos, aux, block_name):
        """玩家首次操作旧配料盆时重建两格，兼容此前每格只保存一个实体编号的存档。"""
        if (
                block_name != BASIN or
                state.display_layout_version == self.display_service.BASIN_LAYOUT_VERSION):
            return
        for index in range(state.size):
            self.display_service.sync_storage(
                state,
                index,
                dimension,
                pos,
                aux,
                block_name
            )
        state.display_layout_version = self.display_service.BASIN_LAYOUT_VERSION
        state.save()

    def interact(self, player_id, dimension, pos, aux, block_name, slot):
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        if data is None:
            BarbequesDelightItemTestLog(
                "storage_interact no_block_entity block={} dim={} pos={}".format(
                    block_name,
                    dimension,
                    pos,
                )
            )
            return
        state = StorageState(data, self.size_for(block_name))
        self._ensure_basin_layout(state, dimension, pos, aux, block_name)
        self._ensure_tray_layout(state, dimension, pos, aux, block_name)
        inventory = PlayerInventory(player_id)
        hand = inventory.carried()
        stored = state.stack(slot).clone()
        sneaking = bool(serverApi.GetEngineCompFactory().CreatePlayer(player_id).isSneaking())
        BarbequesDelightItemTestLog(
            "storage_interact block={} slot={} hand={}x{} stored={}x{} sneaking={}".format(
                block_name,
                slot,
                hand.name,
                hand.count,
                stored.name,
                stored.count,
                sneaking,
            )
        )

        if block_name == BASIN:
            result = self.skewering.interact(
                player_id,
                inventory,
                state,
                slot,
                sneaking,
                dimension,
                pos,
            )
            if result:
                if result == self.skewering.CRAFTED:
                    # 一次穿串会同时消耗左右两格，必须同步两侧可见堆叠。
                    for index in range(state.size):
                        self.display_service.sync_storage(
                            state,
                            index,
                            dimension,
                            pos,
                            aux,
                            block_name,
                        )
                    ToAllPlayerPlaySound(dimension, pos, "bundle.insert")
                return

        if not hand.is_empty() and (stored.is_empty() or stored.same_item_and_tags(hand)):
            capacity = self._max_stack(hand) - stored.count
            insert_count = min(capacity, hand.count if not sneaking else 1)
            if insert_count > 0:
                inserted = hand.take(insert_count)
                if stored.is_empty():
                    stored = inserted
                else:
                    stored.count = stored.count + insert_count
                inventory.set_carried(hand)
                state.set_stack(slot, stored)
                state.save()
                self.display_service.sync_storage(state, slot, dimension, pos, aux, block_name)
                ToAllPlayerPlaySound(dimension, pos, "dig.wood")
                BarbequesDelightItemTestLog(
                    "storage_insert block={} slot={} item={} inserted={} remaining_hand={}".format(
                        block_name,
                        slot,
                        stored.name,
                        insert_count,
                        hand.count,
                    )
                )
                return

        hand = inventory.carried()
        stored = state.stack(slot).clone()
        if hand.is_empty() and not stored.is_empty():
            removed = stored.take(1 if sneaking else stored.count)
            inventory.give(removed)
            state.set_stack(slot, stored)
            state.save()
            self.display_service.sync_storage(state, slot, dimension, pos, aux, block_name)
            ToAllPlayerPlaySound(dimension, pos, "dig.wood")
            BarbequesDelightItemTestLog(
                "storage_take block={} slot={} item={} count={}".format(
                    block_name,
                    slot,
                    removed.name,
                    removed.count,
                )
            )

class SeasoningService(object):
    """管理调味写入、动态名称、提示、粒子以及附魔兼容的耐久消耗。"""

    UNBREAKING_ID = 17
    MAX_DURABILITY = {
        "barbequesdelight:cumin_powder": 64,
        "barbequesdelight:pepper_powder": 64,
        "barbequesdelight:chili_powder": 64,
        "barbequesdelight:honey_mustard_sauce": 16,
        "barbequesdelight:buffalo_sauce": 16,
        "barbequesdelight:barbeque_sauce": 16,
    }

    @staticmethod
    def enable_event_user_data():
        """初始化阶段声明需要 NBT 的事件，确保旧版网易引擎也会附带 userData。"""
        item_comp = compFactory.CreateItem(levelId)
        for event_name in (
                "ServerItemUseOnEvent",
                "PlayerEatFoodServerEvent",
                "CraftItemOutputChangeServerEvent",
                "InventoryItemChangedServerEvent"):
            item_comp.GetUserDataInEvent(event_name)

    @staticmethod
    def _enchantment_level(stack, enchantment_id):
        if stack.is_empty():
            return 0
        for value in stack.raw.get("enchantData") or ():
            if not isinstance(value, (tuple, list)) or len(value) < 2:
                continue
            try:
                if int(value[0]) == int(enchantment_id):
                    return max(0, int(value[1]))
            except (TypeError, ValueError):
                continue
        return 0

    @classmethod
    def _should_take_damage(cls, stack):
        """复刻非盔甲物品的耐久魔咒概率：每次仅有 1/(等级+1) 消耗耐久。"""
        level = cls._enchantment_level(stack, cls.UNBREAKING_ID)
        return random.randint(0, level) == 0

    @staticmethod
    def _set_custom_name(player_id, stack, name):
        """名称写入物品 NBT；调用者随后保存同一个物品字典即可持久化。"""
        if not player_id or stack.is_empty():
            return
        compFactory.CreateItem(player_id).SetCustomName(stack.raw, name)

    @staticmethod
    def _set_custom_tips(stack, tips):
        """动态提示必须保留名称占位符，否则网易界面会用首行提示覆盖物品名。"""
        if tips:
            stack.raw["customTips"] = "%name%\n" + "\n".join(tips)
            return
        # 清掉旧版本遗留的“某某味”提示，让无额外效果的烤串只显示彩色原名。
        stack.raw.pop("customTips", None)

    def composite_product(self, player_id, output, snapshots):
        """普通合成和沉浸式站点共用同一份调味、变体和提示生成逻辑。"""
        result = ItemStack(output).clone()
        result.set_skewer_snapshots(snapshots)
        self.decorate(player_id, result)
        return result.raw

    def decorate(self, player_id, stack):
        """把领域数据映射到基岩隐藏变体、物品名和动态提示。"""
        if stack.is_empty():
            return False
        original_name = stack.name
        original_version = stack.data_version()
        if SeasoningLogic.is_skewer(stack.name):
            seasoning = stack.seasoning()
            expected_name = SeasoningLogic.seasoned_variant(stack.name, seasoning)
            stack.replace_name(expected_name)
            if seasoning:
                stack.set_seasoning(seasoning)
                self._set_custom_name(
                    player_id,
                    stack,
                    SeasoningLogic.display_name(stack.name, seasoning),
                )
            tips = SeasoningLogic.skewer_tips(stack.name, seasoning)
            self._set_custom_tips(stack, tips)
            stack.mark_data_version()
            return original_name != stack.name or original_version < DATA_VERSION

        if SeasoningLogic.is_composite_food(stack.name):
            snapshots = stack.skewer_snapshots()
            fast, always_eat = SeasoningLogic.composite_flags(snapshots)
            stack.replace_name(SeasoningLogic.composite_variant(
                stack.name,
                fast,
                always_eat,
            ))
            if snapshots:
                stack.set_skewer_snapshots(snapshots)
            tips = SeasoningLogic.composite_tips(stack.name, snapshots)
            self._set_custom_tips(stack, tips)
            stack.mark_data_version()
            return original_name != stack.name or original_version < DATA_VERSION
        return False

    def apply(self, player_id, inventory, hand, target, dimension, pos, particle_pos,
              save_target=None):
        """烤架一次一串，砧板整叠调味。耐久不足时不改动任何物品。"""
        profile = SEASONING_BY_ITEM.get(hand.name)
        if (profile is None or target.is_empty() or target.count > 64 or
                not SeasoningLogic.is_skewer(target.name) or target.seasoning()):
            return False
        damage = 0
        if not inventory.is_creative():
            # 0 耐久的旧物品仍能用最后一次。先校验整叠，再逐件掷耐久附魔，
            # 避免不足时连续点击反复重掷，直到能给整叠调味。
            durability = max(1, int(hand.raw.get("durability", self.MAX_DURABILITY[hand.name])))
            if target.count > durability:
                SafeSetOneTipMessage(player_id, "调料耐久不足，请减少砧板上的烤串数量")
                return False
            damage = sum(1 for _ in range(target.count) if self._should_take_damage(hand))

        target.set_seasoning(profile.code)
        self.decorate(player_id, target)
        if save_target is not None:
            save_target(target.raw)
        if damage:
            hand.raw["durability"] = durability - damage
            try:
                inventory.set_carried(hand if durability > damage else ItemStack())
            except Exception:
                if save_target is not None:
                    save_target(None)
                raise
            if damage == durability:
                ToAllPlayerPlaySound(dimension, pos, "random.break")
        ToAllPlayerPlaySound(dimension, pos, "dig.sand")
        SafeSetOneTipMessage(
            player_id,
            "%s已完成调味" % profile.color_code,
        )
        BroadcastClientEvent("PlayBarbequesDelightSeasoningParticle", {
            "dimension": dimension,
            "pos": particle_pos,
            "particle": profile.particle_name,
        })
        return True


class SeasonedFoodService(object):
    """在玩家吃完食物后按 Java 原版顺序结算效果和每根烤串的回调。"""

    @staticmethod
    def _apply_effects(player_id, effects):
        effect_comp = compFactory.CreateEffect(player_id)
        for effect in effects:
            if random.random() >= effect.chance:
                continue
            effect_comp.AddEffectToEntity(
                effect.name,
                effect.duration,
                effect.amplifier,
                True,
            )

    @staticmethod
    def _heal(player_id, amount):
        attr_type = serverApi.GetMinecraftEnum().AttrType.HEALTH
        attr_comp = compFactory.CreateAttr(player_id)
        current = attr_comp.GetAttrValue(attr_type)
        maximum = attr_comp.GetAttrMaxValue(attr_type)
        if current < 0 or maximum < 0:
            return
        attr_comp.SetAttrValue(attr_type, min(maximum, current + amount))

    @staticmethod
    def _hurt_with_fire(player_id, amount):
        cause = serverApi.GetMinecraftEnum().ActorDamageCause.Fire
        compFactory.CreateHurt(player_id).Hurt(
            amount,
            cause,
            None,
            None,
            False,
        )

    def _apply_finish_actions(self, player_id, actions):
        for action in actions:
            if action == "heal":
                self._heal(player_id, 2)
            elif action == "fire":
                self._hurt_with_fire(player_id, 2)

    def on_eat(self, args):
        player_id = args.get("playerId")
        stack = ItemStack(args.get("itemDict"))
        if not player_id or stack.is_empty():
            return
        values = FOOD_VALUES.get(SeasoningLogic.canonical_item(stack.name))
        if values is not None:
            args["hunger"], args["nutrition"] = values
        if SeasoningLogic.is_grilled_skewer(stack.name):
            seasoning = stack.seasoning()
            self._apply_finish_actions(
                player_id,
                SeasoningLogic.finish_actions(seasoning),
            )
            self._apply_effects(
                player_id,
                SeasoningLogic.effects_for_skewer(stack.name, seasoning),
            )
            return
        if SeasoningLogic.is_composite_food(stack.name):
            snapshots = stack.skewer_snapshots()
            self._apply_finish_actions(
                player_id,
                SeasoningLogic.finish_actions(None, snapshots),
            )
            self._apply_effects(
                player_id,
                SeasoningLogic.composite_effects(stack.name, snapshots),
            )


class SeasoningMigrationService(object):
    """在背包槽更新后延迟迁移旧调味数据，避免与引擎尚未提交的槽位变化竞争。"""

    def __init__(self, seasoning_service):
        self.seasoning_service = seasoning_service

    def on_inventory_changed(self, args):
        player_id = args.get("playerId")
        slot = args.get("slot")
        preview = ItemStack(args.get("newItemDict"))
        if (
                not player_id or
                slot is None or
                not (
                    SeasoningLogic.is_skewer(preview.name) or
                    SeasoningLogic.is_composite_food(preview.name)
                )):
            return
        compFactory.CreateGame(levelId).AddTimer(
            0.0,
            self._migrate_slot,
            player_id,
            int(slot),
        )

    def _migrate_slot(self, player_id, slot):
        item_comp = compFactory.CreateItem(player_id)
        inventory_pos = serverApi.GetMinecraftEnum().ItemPosType.INVENTORY
        stack = ItemStack(item_comp.GetPlayerItem(inventory_pos, slot, True))
        if self.seasoning_service.decorate(player_id, stack):
            item_comp.SetEntityItem(inventory_pos, stack.raw, slot)


class CuttingBoardSeasoningAdapter(object):
    """砧板的放取和展示由农夫乐事负责。只对板上未调味的烤串写入调味数据。"""

    BLOCK_NAME = "arris:cutting_board"
    ITEM_KEY = "cuttingDict"

    def __init__(self, seasoning_service):
        self.seasoning_service = seasoning_service
        self.view = None

    def interact(self, player_id, dimension, pos, hit, used_item=None):
        if self.view is None or player_id is None or dimension is None or None in pos:
            return
        hand = PlayerInventory(player_id).carried()
        if hand.name not in SEASONING_BY_ITEM or (used_item and used_item != hand.name):
            return
        board = self.view(pos, dimension)
        if not board or board.get("block") != self.BLOCK_NAME or board.get("carved"):
            return
        target = ItemStack(board.get("item"))
        if (target.is_empty() or not SeasoningLogic.is_skewer(target.name) or
                target.seasoning() or SetPlayerUsedCD(player_id)):
            return
        # 等主包处理完同一次右键再扣耐久，否则调料耗尽时会被主包当作空手取回。
        click = hit[2] if hit else (0.5, 0.9, 0.5)
        particle_pos = tuple(pos[i] + float(click[i]) for i in range(3))
        compFactory.CreateGame(levelId).AddTimer(
            0.0, self._finish, player_id, dimension, pos, hand, target.raw, particle_pos)

    def _finish(self, player_id, dimension, pos, hand, expected, particle_pos):
        if self.view is None or compFactory.CreateDimension(player_id).GetEntityDimensionId() != dimension:
            return
        inventory = PlayerInventory(player_id)
        current = inventory.carried()
        if current.raw != hand.raw:
            return
        board = self.view(pos, dimension)
        if (not board or board.get("block") != self.BLOCK_NAME or board.get("carved") or
                board.get("item") != expected):
            return
        # 1.0.7 的设备接口只能查、放、取、切，不能原地改 NBT。这里只改原存储中的
        # 烤串副本，保留附魔等字段的列表格式；调味变体共用原贴图，无需旧展示实体。
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        original = BlockEntityDataAccess.read(data, self.ITEM_KEY)
        if (not isinstance(original, dict) or original.get("newItemName") != expected["newItemName"] or
                original.get("count") != expected["count"]):
            return

        def save_target(value):
            data[self.ITEM_KEY] = original if value is None else value

        self.seasoning_service.apply(
            player_id, inventory, current, ItemStack(original).clone(), dimension, pos,
            particle_pos, save_target)


class CompositeCraftingService(object):
    """以可回滚事务保存组合食物中的烤串顺序，并返还 Java 原版木棍余留物。"""

    def __init__(self, seasoning_service):
        self.seasoning_service = seasoning_service
        self._active_players = set()
        self._pending_restores = {}

    @staticmethod
    def _crafting_slots(screen_container_type):
        enums = serverApi.GetMinecraftEnum()
        player_slots = enums.PlayerUISlot
        if screen_container_type == enums.ContainerType.WORKBENCH:
            return tuple(
                getattr(player_slots, "Crafting3x3Input%s" % index)
                for index in range(1, 10)
            )
        if screen_container_type == enums.ContainerType.INVENTORY:
            return tuple(
                getattr(player_slots, "Crafting2x2Input%s" % index)
                for index in range(1, 5)
            )
        return ()

    @staticmethod
    def _decremented(stack, amount):
        if not stack:
            return None
        value = copy.deepcopy(stack)
        value["count"] = int(value.get("count", 0)) - amount
        return value if value["count"] > 0 else None

    def on_output(self, args):
        if args.get("cancel"):
            return
        player_id = args.get("playerId")
        output = ItemStack(args.get("itemDict"))
        canonical_output = SeasoningLogic.canonical_item(output.name)
        recipe = COMPOSITE_RECIPES.get(canonical_output)
        if not player_id or recipe is None:
            return
        slots = self._crafting_slots(args.get("screenContainerType"))
        if not slots:
            return
        if player_id in self._active_players:
            args["cancel"] = True
            return
        if player_id in self._pending_restores:
            # Do not run a second recipe over unresolved partial writes.
            args["cancel"] = True
            if self._pending_restores[player_id].recover():
                del self._pending_restores[player_id]
                SafeSetOneTipMessage(player_id, "上次合成的槽位已恢复，请重新合成")
            else:
                SafeSetOneTipMessage(player_id, "合成恢复未完成，请保留当前物品并检查服务端日志")
            return
        item_comp = compFactory.CreateItem(player_id)
        stacks = []
        for slot in slots:
            stack = item_comp.GetPlayerUIItem(player_id, slot, True)
            stacks.append(stack)
        snapshots = recipe.match(stacks)
        if snapshots is None:
            # The same event is also used by the creative inventory picker.
            creative_pick = (
                args.get("screenContainerType") ==
                serverApi.GetMinecraftEnum().ContainerType.INVENTORY and
                compFactory.CreateGame(levelId).GetPlayerGameType(player_id) == 1)
            if not creative_pick:
                args["cancel"] = True
            return

        # A failed dynamic recipe must never fall back to a metadata-free output.
        args["cancel"] = True
        amount = output.count
        if amount < 1 or amount > 64 or any(
                0 < ItemStack(stack).count < amount for stack in stacks):
            return
        self._active_players.add(player_id)
        try:
            result = ItemStack(self.seasoning_service.composite_product(
                player_id, output.raw, snapshots))
            outputs = [result, ItemStack({
                "newItemName": "minecraft:stick", "newAuxValue": 0,
                "count": len(snapshots) * amount,
            })]
            # Farmer's Delight cooked rice is a bowlFoodItem (craftRemainder BOWL).
            if canonical_output == "barbequesdelight:bibimbap":
                outputs.append(ItemStack({
                    "newItemName": "minecraft:bowl", "newAuxValue": 0,
                    "count": amount,
                }))
            transaction = PlayerSlotTransaction(player_id, item_comp)
            for slot, stack in zip(slots, stacks):
                if not ItemStack(stack).is_empty():
                    transaction.add("ui", slot, stack, self._decremented(stack, amount))
            if not transaction.reserve_outputs(outputs):
                SafeSetOneTipMessage(player_id, "背包空间不足，请为料理和返还物品留出空间")
                return
            if not transaction.commit():
                if transaction.applied:
                    self._pending_restores[player_id] = transaction
                    print("[BD_CRAFT] slot rollback incomplete; preserve the player's inventories")
                    SafeSetOneTipMessage(player_id, "部分槽位未能恢复，已暂停料理合成，请保留当前物品")
                else:
                    SafeSetOneTipMessage(player_id, "合成失败，材料和背包槽位已恢复")
        finally:
            self._active_players.discard(player_id)


class GrillRuntime(object):
    """实现烤架双槽、热源、翻面、调味、成熟和烧焦的完整状态机。"""

    CAMPFIRE_VISUAL_VERSION = 1

    def __init__(
            self,
            display_service,
            variant_service,
            heat_sources,
            seasoning_service):
        self.display_service = display_service
        self.variant_service = variant_service
        self.heat_sources = heat_sources
        self.seasoning_service = seasoning_service

    def interact(self, player_id, dimension, pos, aux, block_name, slot, face):
        inventory = PlayerInventory(player_id)
        hand = inventory.carried()
        BarbequesDelightItemTestLog(
            "grill_interact block={} slot={} face={} hand={}x{}".format(
                block_name,
                slot,
                face,
                hand.name,
                hand.count,
            )
        )
        if (
                block_name == GRILL and
                hand.name == "minecraft:campfire" and
                face in (2, 3, 4, 5)):
            reserved_item = hand.clone(1)
            should_refund = not inventory.is_creative()
            started = self.variant_service.swap(
                dimension,
                pos,
                GRILL_LIT,
                lambda success: self._finish_reserved_swap(
                    success,
                    player_id,
                    dimension,
                    pos,
                    reserved_item,
                    should_refund
                ),
                expected_source=GRILL
            )
            if started:
                inventory.consume_carried(1, True)
            return

        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        if data is None:
            BarbequesDelightItemTestLog(
                "grill_interact no_block_entity block={} dim={} pos={}".format(
                    block_name,
                    dimension,
                    pos,
                )
            )
            return
        state = GrillState(data)
        entry = state.entry(slot)
        if entry.is_empty():
            recipe = GRILLING_BY_INPUT.get(hand.name)
            if not recipe:
                if not hand.is_empty():
                    BarbequesDelightItemTestLog(
                        "grill_reject item={} slot={}".format(hand.name, slot)
                    )
                    SafeSetOneTipMessage(player_id, "这个物品不能放在烤架上")
                return
            placed = hand.take(1)
            inventory.set_carried(hand)
            entry.stack = placed
            entry.time = 0
            entry.duration = recipe.duration
            entry.flipped = False
            entry.burnt = False
            entry.player_id = player_id
            entry.flip_notified = False
            state.save()
            self.display_service.sync_grill(state, slot, dimension, pos, aux)
            ToAllPlayerPlaySound(dimension, pos, "block.lantern.place")
            BarbequesDelightItemTestLog(
                "grill_place item={} slot={} duration={}".format(
                    placed.name,
                    slot,
                    recipe.duration,
                )
            )
            return

        sneaking = bool(serverApi.GetEngineCompFactory().CreatePlayer(player_id).isSneaking())
        if sneaking:
            if entry.flip():
                state.save()
                self.display_service.sync_grill(state, slot, dimension, pos, aux)
                ToAllPlayerPlaySound(dimension, pos, "ambient.skillet.addfood")
            else:
                SafeSetOneTipMessage(player_id, entry.progress_tip())
            return

        stored = entry.stack.clone()
        particle_pos = self.display_service.grill_slot_position(
            slot,
            pos,
            aux,
            1.0,
        )
        if self.seasoning_service.apply(
                player_id,
                inventory,
                hand,
                stored,
                dimension,
                pos,
                particle_pos):
            entry.stack = stored
            state.save()
            self.display_service.sync_grill(state, slot, dimension, pos, aux)
            return

        removed = stored.take(1)
        self.seasoning_service.decorate(player_id, removed)
        inventory.give(removed)
        entry.stack = stored
        state.save()
        self.display_service.sync_grill(state, slot, dimension, pos, aux)
        ToAllPlayerPlaySound(dimension, pos, "armor.equip_leather")

    def tick(self, dimension, pos, block_name, aux):
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        if data is None:
            return
        state = GrillState(data)
        refresh_campfire = (
            state.campfire_visual_version != self.CAMPFIRE_VISUAL_VERSION or
            state.campfire_display is not None)
        self._remove_legacy_campfire_display(state)
        # 旧存档中的展示实体仍保留旧缩放和角度；版本变化时只重建一次，避免持续刷新实体。
        refresh_layout = (
            state.display_layout_version !=
            self.display_service.GRILL_LAYOUT_VERSION
        )
        if all(state.entry(index).is_empty() for index in range(2)):
            if state.reset_feedback() or refresh_layout or refresh_campfire:
                state.display_layout_version = self.display_service.GRILL_LAYOUT_VERSION
                state.save()
            return
        heated = self.heat_sources.is_heated(dimension, pos, block_name)
        feedback = state.feedback_due(heated)
        smoke_slots = []
        for index in range(2):
            entry = state.entry(index)
            if entry.is_empty():
                continue
            if entry.display is None or refresh_layout:
                self.display_service.sync_grill(state, index, dimension, pos, aux)
            tick_result = entry.tick(heated)
            if tick_result & GrillEntry.TICK_DISPLAY_CHANGED:
                cooked = entry.stack
                self.seasoning_service.decorate(entry.player_id, cooked)
                entry.stack = cooked
                self.display_service.sync_grill(state, index, dimension, pos, aux)
            if tick_result & GrillEntry.TICK_FLIP_READY:
                self._show_flip_tip(entry.player_id)
            if feedback:
                slot_pos = self.display_service.grill_slot_position(index, pos, aux, 1.0)
                smoke_slots.append(slot_pos + (entry.smoking(),))
        if refresh_layout:
            state.display_layout_version = self.display_service.GRILL_LAYOUT_VERSION
        state.save()
        if smoke_slots:
            center = (pos[0] + 0.5, pos[1] + 1.0, pos[2] + 0.5)
            ToAllPlayerPlaySound(dimension, center, "ambient.skillet.sizzle")
            BroadcastClientEvent("PlayBarbequesDelightGrillParticle", {
                "dimension": dimension,
                "pos": center,
                "smoke_slots": smoke_slots,
            })

    @staticmethod
    def _show_flip_tip(player_id):
        """只提示放入当前烤串的玩家，避免多人游戏中无关玩家收到提示。"""
        if not player_id:
            return
        SafeSetOneTipMessage(
            player_id,
            "§6该翻面了！ §f潜行右键烤串进行翻面"
        )

    def _remove_legacy_campfire_display(self, state):
        """旧存档首次逐刻时销毁缩小的营火展示实体，之后仅使用组合方块模型。"""
        if (
                state.campfire_visual_version == self.CAMPFIRE_VISUAL_VERSION and
                state.campfire_display is None):
            return
        self.display_service.destroy(state.campfire_display)
        state.campfire_display = None
        state.campfire_visual_version = self.CAMPFIRE_VISUAL_VERSION

    @staticmethod
    def _finish_reserved_swap(
            success,
            player_id,
            dimension,
            pos,
            reserved_item,
            should_refund):
        """换块成功后播放反馈；失败则把非创造模式预扣物品完整返还。"""
        if success:
            ToAllPlayerPlaySound(dimension, pos, "block.lantern.place")
        elif should_refund:
            PlayerInventory(player_id).give(reserved_item)


class BarbequesDelightBlockService(object):
    """集中编排三个功能方块的事件生命周期，框架入口只做参数适配。"""

    STOVES = frozenset(("arris:stove", "arris:stove_extinguish"))

    def __init__(self):
        self.displays = DisplayService()
        self.variants = VariantService()
        self.heat_sources = HeatSourceProvider()
        self.seasonings = SeasoningService()
        self.food = SeasonedFoodService()
        self.migration = SeasoningMigrationService(self.seasonings)
        self.cutting_board = CuttingBoardSeasoningAdapter(self.seasonings)
        self.extension = None
        self.detach_crafting = None
        self.composite_crafting = CompositeCraftingService(self.seasonings)
        self.storage = StorageRuntime(self.displays)
        self.grill = GrillRuntime(
            self.displays,
            self.variants,
            self.heat_sources,
            self.seasonings,
        )

    def on_farmers_delight_ready(self, args):
        ext = args.get("extension")
        if ext is None or ext is self.extension:
            return
        self.heat_sources.query = ext.devices.isHeated if ext.hasCapability("heat_query") else None
        self.cutting_board.view = ext.devices.view if ext.hasCapability("device_state_query") else None
        if ext.hasCapability("remainders"):
            # 农夫乐事管厨锅、摆盘和沉浸式工作台。本附属的原版无序合成仍由
            # CompositeCraftingService 一次性结算料理、木棍和米饭的碗。
            names = set(GRILLED_SKEWERS)
            names.update(name for name in CANONICAL_BY_VARIANT if SeasoningLogic.is_grilled_skewer(name))
            names.add("barbequesdelight:burnt_skewer")
            for name in sorted(names):
                result = ext.registerRemainder(name, "minecraft:stick")
                if not result.get("ok"):
                    print("[barbequesdelight] 木棍返还登记失败 %s %s" % (name, result))
        self.extension = ext
        self.attach_crafting()

    def on_client_loaded(self, args):
        # 晚加载可能错过一次性的 ready 广播。玩家进服时主包已完成初始化，
        # 此时才使用它的公开兜底入口，正常加载和每刻更新都不需要主动导入。
        if self.extension is not None:
            return
        try:
            package = serverApi.ImportModule("arrisFarmersDelightScripts.Api.ExtensionApi")
            ext = package.getExtensionApi("server") if package else None
        except Exception:
            return
        self.on_farmers_delight_ready({"extension": ext})

    def attach_crafting(self):
        if self.detach_crafting is None:
            self.detach_crafting = ImmersiveCraft.install(serverApi, self.seasonings)

    def start(self):
        # Own block interactions must not depend on the optional main-pack hook.
        whitelist = compFactory.CreateBlockUseEventWhiteList(levelId)
        for block_name in sorted(FUNCTION_BLOCKS):
            result = whitelist.AddBlockItemListenForUseEvent(block_name + ":*")
            BarbequesDelightItemTestLog(
                "use_whitelist block={} result={}".format(block_name, result)
            )
        self.seasonings.enable_event_user_data()
        self.attach_crafting()
        BarbequesDelightItemTestLog("functional blocks ready build=interaction-v2")

    def on_item_use_on(self, args):
        block_name = args.get("blockName")
        if block_name in self.STOVES:
            self._use_stove(args, args.get("entityId"), "ret")
            return
        item_dict = args.get("itemDict") or {}
        item_name = item_name_of(item_dict)
        player_id = args.get("entityId")
        dimension = args.get("dimensionId")
        pos = (args.get("x"), args.get("y"), args.get("z"))
        if block_name not in FUNCTION_BLOCKS and block_name not in (
                self.cutting_board.BLOCK_NAME, "minecraft:campfire"):
            return
        BarbequesDelightItemTestLog(
            "item_use_on block={} item={} player={} dim={} pos={} face={} click=({},{},{})".format(
                block_name,
                item_name,
                player_id,
                dimension,
                pos,
                args.get("face"),
                args.get("clickX"),
                args.get("clickY"),
                args.get("clickZ"),
            )
        )

        if (
                block_name == self.cutting_board.BLOCK_NAME and
                item_name in SEASONING_BY_ITEM):
            args["ret"] = True
            # 潜行时只有物品使用事件。两条入口共用调味冷却和延迟复核。
            self.cutting_board.interact(player_id, dimension, pos, self._event_hit(args), item_name)
            return

        if (
                block_name == "minecraft:campfire" and
                item_name == GRILL and
                self._campfire_allows_direct_placement(dimension, pos)):
            args["ret"] = True
            if SetPlayerUsedCD(player_id):
                return
            self._place_grill_on_campfire(player_id, dimension, pos)
            return

        if block_name not in FUNCTION_BLOCKS:
            return
        args["ret"] = True
        BarbequesDelightItemTestLog(
            "item_use_on captured block={} item={}".format(block_name, item_name)
        )
        self._use_function_block(
            player_id, dimension, pos, block_name,
            args.get("blockAuxValue", 0), self._event_hit(args),
            args.get("face"), "item_use_on"
        )

    def on_block_use(self, args):
        block_name = args.get("blockName")
        if block_name in self.STOVES:
            self._use_stove(args, args.get("playerId"), "cancel")
            return
        if block_name not in FUNCTION_BLOCKS and block_name != self.cutting_board.BLOCK_NAME:
            return
        BarbequesDelightItemTestLog(
            "block_use block={} player={} dim={} pos=({}, {}, {}) aux={} face={}".format(
                block_name,
                args.get("playerId"),
                args.get("dimensionId"),
                args.get("x"),
                args.get("y"),
                args.get("z"),
                args.get("aux"),
                args.get("face"),
            )
        )
        if block_name == self.cutting_board.BLOCK_NAME:
            player_id = args["playerId"]
            dimension = args["dimensionId"]
            pos = (args["x"], args["y"], args["z"])
            self.cutting_board.interact(player_id, dimension, pos, self._event_hit(args))
            return
        if block_name not in FUNCTION_BLOCKS:
            return
        args["cancel"] = True
        self._use_function_block(
            args["playerId"], args["dimensionId"],
            (args["x"], args["y"], args["z"]), block_name,
            args.get("aux", 0), self._event_hit(args),
            args.get("face"), "block_use"
        )

    @staticmethod
    def _event_hit(args):
        # Empty-hand BlockUse events carry their own coordinates too.
        try:
            click = tuple(float(args[key]) for key in ("clickX", "clickY", "clickZ"))
        except (KeyError, TypeError, ValueError):
            return None
        return (
            args.get("dimensionId"),
            (args.get("x"), args.get("y"), args.get("z")),
            click, args.get("face"),
        )

    def _use_function_block(self, player_id, dimension, pos, block_name, aux, hit, face, source):
        if player_id is None or dimension is None or None in pos:
            BarbequesDelightItemTestLog("use rejected incomplete_event source={}".format(source))
            return
        if SetPlayerUsedCD(player_id):
            BarbequesDelightItemTestLog(
                "block_use skipped_by_cd block={} player={}".format(
                    block_name,
                    player_id,
                )
            )
            return
        if self.variants.is_swapping(dimension, pos):
            BarbequesDelightItemTestLog(
                "block_use skipped_swapping block={} dim={} pos={}".format(
                    block_name,
                    dimension,
                    pos,
                )
            )
            return
        BarbequesDelightItemTestLog("use_dispatch source={} block={}".format(source, block_name))
        if block_name in GRILL_BLOCKS:
            slot = self._grill_slot_for_hit(hit, aux)
            if slot is None:
                slot = self._fallback_grill_slot(dimension, pos, PlayerInventory(player_id))
            BarbequesDelightItemTestLog(
                "block_use route=grill block={} slot={} hit={}".format(
                    block_name,
                    slot,
                    hit,
                )
            )
            self.grill.interact(player_id, dimension, pos, aux, block_name, slot, face)
        else:
            size = self.storage.size_for(block_name)
            if block_name == BASIN:
                slot = self._basin_slot_for_hit(hit, aux)
            else:
                slot = self._slot_for_hit(hit, aux, size)
                if slot is not None:
                    slot = size - 1 - slot
            if slot is None:
                slot = self._fallback_storage_slot(dimension, pos, block_name, PlayerInventory(player_id))
            BarbequesDelightItemTestLog(
                "block_use route=storage block={} slot={} hit={}".format(
                    block_name,
                    slot,
                    hit,
                )
            )
            self.storage.interact(player_id, dimension, pos, aux, block_name, slot)

    def on_place(self, args):
        block_name = args.get("blockName")
        if block_name not in FUNCTION_BLOCKS:
            return
        dimension = args["dimension"]
        pos = (args["posX"], args["posY"], args["posZ"])
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        if data is None:
            return
        if block_name in GRILL_BLOCKS:
            state = GrillState(data)
            state.campfire_visual_version = self.grill.CAMPFIRE_VISUAL_VERSION
            state.save()
        else:
            state = StorageState(data, self.storage.size_for(block_name))
            if block_name == BASIN:
                state.display_layout_version = self.displays.BASIN_LAYOUT_VERSION
            elif block_name in TRAY_BLOCKS:
                # 新托盘直接记录当前布局；只有旧存档才需要在首次操作时重建展示实体。
                state.display_layout_version = self.displays.TRAY_LAYOUT_VERSION
            state.save()
        if block_name in TRAY_BLOCKS:
            self._update_tray_support(dimension, pos, block_name)

    def on_tick(self, args):
        # 其他模组的方块实体也会触发，忽略农夫乐事厨锅等无关的逐刻事件。
        if args.get("blockName") and args["blockName"] not in GRILL_BLOCKS:
            return
        dimension = args["dimension"]
        pos = (args["posX"], args["posY"], args["posZ"])
        if self.variants.is_swapping(dimension, pos):
            return
        block = compFactory.CreateBlockInfo(levelId).GetBlockNew(pos, dimension) or {}
        block_name = block.get("name")
        if block_name not in GRILL_BLOCKS:
            return
        self.grill.tick(dimension, pos, block_name, block.get("aux", 0))

    def on_neighbor_changed(self, args):
        block_name = args.get("blockName")
        if block_name not in TRAY_BLOCKS:
            return
        pos = (args["posX"], args["posY"], args["posZ"])
        neighbor_pos = (args["neighborPosX"], args["neighborPosY"], args["neighborPosZ"])
        if neighbor_pos != (pos[0], pos[1] - 1, pos[2]):
            return
        self._update_tray_support(args["dimensionId"], pos, block_name)

    def on_remove(self, args):
        block_name = args.get("fullName")
        if block_name not in FUNCTION_BLOCKS:
            return
        dimension = args["dimension"]
        pos = (args["x"], args["y"], args["z"])
        if self.variants.is_swapping(dimension, pos):
            return
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        if data is None:
            return
        if block_name in GRILL_BLOCKS:
            state = GrillState(data)
            self.displays.destroy(state.campfire_display)
            for index in range(2):
                entry = state.entry(index)
                self.displays.destroy(entry.display)
                self._drop(entry.stack, dimension, pos)
        else:
            state = StorageState(data, self.storage.size_for(block_name))
            for index in range(state.size):
                self.displays.destroy(state.display(index))
                self._drop(state.stack(index), dimension, pos)

    def on_eat(self, args):
        """进食事件的 itemDict 已在初始化阶段请求携带 userData。"""
        self.food.on_eat(args)

    def on_craft_output(self, args):
        """只有三种 Java 组合食物会进入附属事务，其余合成完全交还引擎。"""
        self.composite_crafting.on_output(args)

    def on_inventory_changed(self, args):
        self.migration.on_inventory_changed(args)

    def _use_stove(self, args, player_id, cancel_key):
        """潜行时可能只有物品事件。两条入口只接管普通架点炉灶顶面。"""
        if args.get(cancel_key) or args.get("face") != 1:
            return
        item_name = item_name_of(args.get("itemDict"))
        if item_name and item_name != GRILL:
            return
        dimension = args.get("dimensionId")
        pos = (args.get("x"), args.get("y"), args.get("z"))
        if player_id is None or dimension is None or None in pos:
            return
        inventory = PlayerInventory(player_id)
        held = inventory.carried()
        if held.name != GRILL or held.is_empty():
            # 另一条事件可能已经用完了最后一个架子。
            if item_name == GRILL:
                args[cancel_key] = True
            return
        args[cancel_key] = True
        if SetPlayerUsedCD(player_id):
            return
        result = self._place_grill_above_stove(inventory, held, dimension, pos, args["blockName"])
        event = "item_use_on" if cancel_key == "ret" else "block_use"
        BarbequesDelightItemTestLog(
            "stove_grill event={} dim={} pos={} result={}".format(event, dimension, pos, result))

    def _place_grill_above_stove(self, inventory, held, dimension, pos, stove):
        player_id = inventory.player_id
        mode = compFactory.CreateGame(levelId).GetPlayerGameType(player_id)
        if mode not in (0, 1) or compFactory.CreateDimension(player_id).GetEntityDimensionId() != dimension:
            return "invalid_player"
        target = (pos[0], pos[1] + 1, pos[2])
        info = compFactory.CreateBlockInfo(levelId)
        if (info.GetBlockNew(pos, dimension) or {}).get("name") != stove:
            return "stove_changed"
        if (info.GetBlockNew(target, dimension) or {}).get("name") != "minecraft:air":
            return "occupied"
        if not info.MayPlace(GRILL, target, 1, dimension):
            return "cannot_place"

        # 朝向玩家。假日实验玩法下 direction 0..3 对应的 aux 是 0/4/8/12。
        rot = compFactory.CreateRot(player_id).GetRot()
        if not rot:
            return "no_rotation"
        direction = (int((rot[1] + 45) // 90) + 2) % 4
        aux = next(raw for raw, facing in DetectionExperimentalHoliday().items() if facing == direction)
        # keep 模式只填空气。炉灶和它的方块实体始终由前置管理。
        if not info.SetBlockNew(target, {"name": GRILL, "aux": aux}, 2, dimension):
            return "write_failed"
        if (info.GetBlockNew(target, dimension) or {}).get("name") != GRILL:
            return "grill_missing"
        if mode == 0 and not self._spend_grill(inventory, held):
            # 扣物失败时只撤回刚放的空架，不产生掉落，也不覆盖后来换上的方块。
            if (info.GetBlockNew(target, dimension) or {}).get("name") == GRILL:
                if not info.SetBlockNew(target, {"name": "minecraft:air"}, 0, dimension):
                    return "rollback_failed"
            return "hand_changed"
        ToAllPlayerPlaySound(dimension, target, "block.lantern.place")
        return "placed"

    @staticmethod
    def _spend_grill(inventory, held):
        if not PlayerSlotTransaction.same(inventory.carried().raw, held.raw):
            return False
        remaining = held.clone(held.count - 1)
        try:
            inventory.set_carried(remaining)
        except Exception as error:
            # 引擎写入报错也可能已经改了槽位，以回读的数量为准。
            BarbequesDelightItemTestLog("stove_grill hand_write_error={!r}".format(error))
        current = inventory.carried()
        if remaining.is_empty():
            return current.is_empty()
        return current.name == GRILL and current.count == remaining.count

    def _place_grill_on_campfire(self, player_id, dimension, pos):
        player_pos = compFactory.CreatePos(player_id).GetPos()
        aux_value = FromAngleGetBlockAux(pos[0], pos[2], player_pos[0], player_pos[2])
        aux = self.displays.normalized_aux(aux_value)
        inventory = PlayerInventory(player_id)
        held = inventory.carried()
        if held.name != GRILL:
            return
        reserved_item = held.clone(1)
        should_refund = not inventory.is_creative()
        started = self.variants.swap(
            dimension,
            pos,
            GRILL_LIT,
            lambda success: self.grill._finish_reserved_swap(
                success,
                player_id,
                dimension,
                pos,
                reserved_item,
                should_refund
            ),
            aux,
            "minecraft:campfire"
        )
        if started:
            inventory.consume_carried(1, True)

    @staticmethod
    def _campfire_allows_direct_placement(dimension, pos):
        states = compFactory.CreateBlockState(levelId).GetBlockStates(pos, dimension) or {}
        return HeatSourceProvider.campfire_state_allows_embedding(states)

    def _slot_for_hit(self, hit, aux, size):
        if not hit:
            return None
        click_x, unused_y, click_z = hit[2]
        aux = self.displays.normalized_aux(aux)
        if aux == 0:
            ratio = click_x
        elif aux == 2:
            ratio = 1.0 - click_x
        elif aux == 1:
            ratio = click_z
        else:
            ratio = 1.0 - click_z
        return max(0, min(size - 1, int(ratio * size)))

    def _basin_slot_for_hit(self, hit, aux):
        """配料盆展示公式的槽序与通用命中轴相反，在此映射为可见的左零右一。"""
        slot = self._slot_for_hit(hit, aux, 2)
        if slot is None:
            return None
        return 1 - slot

    def _grill_slot_for_hit(self, hit, aux):
        """让点击分槽与旋转后的两根烤串位置保持一致。"""
        if not hit:
            return None
        click_x, unused_y, click_z = hit[2]
        aux = self.displays.normalized_aux(aux)
        if aux == 0:
            ratio = 1.0 - click_z
        elif aux == 2:
            ratio = click_z
        elif aux == 1:
            ratio = click_x
        else:
            ratio = 1.0 - click_x
        return max(0, min(1, int(ratio * 2)))

    @staticmethod
    def _fallback_grill_slot(dimension, pos, inventory):
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        if data is None:
            return 0
        state = GrillState(data)
        hand = inventory.carried()
        if hand.name in GRILLING_BY_INPUT:
            for index in range(2):
                if state.entry(index).is_empty():
                    return index
        if serverApi.GetEngineCompFactory().CreatePlayer(inventory.player_id).isSneaking():
            for index in range(2):
                if state.entry(index).can_flip():
                    return index
        for index in range(2):
            if not state.entry(index).is_empty():
                return index
        return 0

    def _fallback_storage_slot(self, dimension, pos, block_name, inventory):
        data = compFactory.CreateBlockEntityData(levelId).GetBlockEntityData(dimension, pos)
        if data is None:
            return 0
        state = StorageState(data, self.storage.size_for(block_name))
        hand = inventory.carried()
        if block_name == BASIN:
            selected = self.storage.skewering.fallback_slot(
                inventory,
                state,
            )
            if selected is not None:
                return selected
        if not hand.is_empty():
            for index in range(state.size):
                stored = state.stack(index)
                if stored.is_empty() or stored.same_item_and_tags(hand):
                    return index
        for index in range(state.size):
            if not state.stack(index).is_empty():
                return index
        return 0

    def _update_tray_support(self, dimension, pos, block_name):
        below = compFactory.CreateBlockInfo(levelId).GetBlockNew(
            (pos[0], pos[1] - 1, pos[2]),
            dimension
        ) or {}
        below_name = below.get("name", "minecraft:air")
        if below_name in TRAY_BLOCKS:
            if block_name != TRAY_SUPPORT:
                self.variants.swap(dimension, pos, TRAY_SUPPORT)
            return
        if below_name not in NON_RIGID_SUPPORT_BLOCKS:
            if block_name != TRAY:
                self.variants.swap(dimension, pos, TRAY)
            return
        compFactory.CreateBlockInfo(levelId).SetBlockNew(
            pos,
            {"name": "minecraft:air"},
            1,
            dimension
        )

    @staticmethod
    def _drop(stack, dimension, pos):
        if stack.is_empty():
            return
        System.CreateEngineItemEntity(
            stack.raw,
            dimension,
            (pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5)
        )


class BarbequesDelightServerSystem(ServerSystem):
    """网易原生事件入口；每次创建系统时建立独立的业务状态。"""

    READY = ("arrisFarmersDelight", "ExtensionApi", "ServerExtensionApiReady")

    GAMEPLAY_EVENTS = (
        ("ClientLoadAddonsFinishServerEvent", "on_client_loaded"),
        ("ServerItemUseOnEvent", "on_item_use_on"),
        ("ServerBlockUseEvent", "on_block_use"),
        ("ServerPlaceBlockEntityEvent", "on_place"),
        ("ServerBlockEntityTickEvent", "on_tick"),
        ("BlockNeighborChangedServerEvent", "on_neighbor_changed"),
        ("BlockRemoveServerEvent", "on_remove"),
        ("PlayerEatFoodServerEvent", "on_eat"),
        ("CraftItemOutputChangeServerEvent", "on_craft_output"),
        ("InventoryItemChangedServerEvent", "on_inventory_changed"),
    )

    def __init__(self, namespace, systemName):
        ServerSystem.__init__(self, namespace, systemName)
        self.service = BarbequesDelightBlockService()
        self._started = False
        self._destroyed = False
        engine = (serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName())
        # 原生系统初始化就监听，避免在 LoadServerAddonScriptsAfter 中错过广播。
        self._listeners = [self.READY + (self.service.on_farmers_delight_ready,)]
        for event_name, method_name in self.GAMEPLAY_EVENTS:
            self._listeners.append(engine + (event_name, getattr(self.service, method_name)))
        for namespace, system, event_name, callback in self._listeners:
            self.ListenForEvent(namespace, system, event_name, self.service, callback)
        BarbequesDelightItemTestLog("native server event listeners registered")

    def Update(self):
        if self._destroyed:
            return
        if not self._started:
            self.service.start()
            self._started = True

    def Destroy(self):
        self._destroyed = True
        self.service.cutting_board.view = None
        if self.service.detach_crafting is not None:
            self.service.detach_crafting()
            self.service.detach_crafting = None
        for namespace, system, event_name, callback in self._listeners:
            self.UnListenForEvent(namespace, system, event_name, self.service, callback)
        self._listeners = []
