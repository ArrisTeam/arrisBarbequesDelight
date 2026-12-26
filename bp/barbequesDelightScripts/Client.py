# -*- coding: utf-8 -*-
import math
import random

import mod.client.extraClientApi as clientApi

from .Config import (
    BASIN, GRILL_BLOCKS, TRAY_BLOCKS, MOD_NAMESPACE, SERVER_SYSTEM_NAME,
)

ClientSystem = clientApi.GetClientSystemCls()
compFactory = clientApi.GetEngineCompFactory()
levelId = clientApi.GetLevelId()

print("[BD_ITEM_TEST] client module loaded")


def PlayBarbequesDelightSound(args):
    if args.get("dimensionId") != compFactory.CreateGame(levelId).GetCurrentDimension():
        return
    audio = compFactory.CreateCustomAudio(levelId)
    pos = tuple(args["pos"])
    name = args["soundName"]
    # 农夫乐事 1.0.7 的滋滋声采样自带 20 倍音量。
    sizzle = name == "ambient.skillet.sizzle"
    result = audio.PlayCustomMusic(name, pos, 0.05 if sizzle else 1.0, 1.0, False, None)
    if sizzle and result in ("-4", -4):
        # 仅在音效播放失败时补一声原版营火，距离过远等正常跳过不重播。
        audio.PlayCustomMusic("block.campfire.crackle", pos, 0.7, 1.0, False, None)


class GrillDisplayPose(object):
    """抵消主包展示骨骼的倾斜和位移，再绕烤串长轴补成水平平躺姿态。"""

    ENTITY_TYPE = "barbequesdelight:item_display"
    ANIMATION_KEY = "barbequesdelight_grill_item_flat"
    ANIMATION_NAME = "animation.barbequesdelight.grill_item.flat"
    ANIMATION_CONDITION = "query.variant == 0.0"
    DISPLAY_HEIGHT = 0.96
    HEIGHT_TOLERANCE = 0.12

    @staticmethod
    def _block_name_at(block_pos):
        """兼容主包不同版本的方块查询返回结构，只向姿态识别层暴露方块名。"""
        block = compFactory.CreateBlockInfo(levelId).GetBlock(block_pos)
        if isinstance(block, (tuple, list)) and block:
            return block[0]
        if isinstance(block, dict):
            return block.get("name")
        return None

    @classmethod
    def apply(cls, entity_id):
        """向单个展示实体叠加骨骼补偿，并立即重建该实体渲染器。"""
        if not entity_id:
            return False
        render = compFactory.CreateActorRender(entity_id)
        if render is None:
            return False
        animation_added = render.AddAnimationToOneActor(
            entity_id,
            cls.ANIMATION_KEY,
            cls.ANIMATION_NAME
        )
        animate_added = render.AddScriptAnimateToOneActor(
            entity_id,
            cls.ANIMATION_KEY,
            cls.ANIMATION_CONDITION,
            True
        )
        rebuilt = render.RebuildRenderForOneActor()
        return bool(animation_added and animate_added and rebuilt)

    @classmethod
    def is_grill_item(cls, args):
        """用实体类型、生成高度和脚下方块识别烤串，避免影响主包其他展示物。"""
        if args.get("engineTypeStr") != cls.ENTITY_TYPE:
            return False
        x = float(args.get("posX", 0.0))
        y = float(args.get("posY", 0.0))
        z = float(args.get("posZ", 0.0))
        block_y = int(math.floor(y))
        if abs((y - block_y) - cls.DISPLAY_HEIGHT) > cls.HEIGHT_TOLERANCE:
            return False
        block_pos = (
            int(math.floor(x)),
            block_y,
            int(math.floor(z)),
        )
        return cls._block_name_at(block_pos) in GRILL_BLOCKS

    @classmethod
    def apply_from_event(cls, args):
        """实体重新进入视野时恢复 OneActor 姿态；该设置不会由引擎自动保留。"""
        if cls.is_grill_item(args):
            cls.apply(args.get("id"))


class LayeredStorageDisplayPose(GrillDisplayPose):
    """为多槽存储方块选择逐层姿态，并在实体重进视野时按坐标恢复层号。"""

    DISPLAY_HEIGHT = 0.2
    HEIGHT_TOLERANCE = 0.08
    # 必须与服务端的基岩锚点深度一致，否则重进视野时会恢复到错误层号。
    BASE_DEPTH = 0.35
    DEPTH_STEP = 0.05
    LAYER_COUNT = 12
    BLOCK_NAMES = frozenset()

    @classmethod
    def normalized_layer(cls, layer_index):
        """把网络参数和坐标反算结果限制在 Java 原版的十二层范围内。"""
        try:
            value = int(layer_index)
        except (TypeError, ValueError):
            value = 0
        return max(0, min(cls.LAYER_COUNT - 1, value))

    @classmethod
    def apply(cls, entity_id, layer_index=0):
        """选择该层专属动画；具体轴向补偿由托盘或配料盆资源分别定义。"""
        if not entity_id:
            return False
        render = compFactory.CreateActorRender(entity_id)
        if render is None:
            return False
        layer_index = cls.normalized_layer(layer_index)
        animation_added = render.AddAnimationToOneActor(
            entity_id,
            cls.ANIMATION_KEY,
            cls.ANIMATION_NAME % layer_index
        )
        animate_added = render.AddScriptAnimateToOneActor(
            entity_id,
            cls.ANIMATION_KEY,
            "query.variant == 0.0",
            True
        )
        rebuilt = render.RebuildRenderForOneActor()
        return bool(animation_added and animate_added and rebuilt)

    @classmethod
    def layer_from_position(cls, pos, block_pos, aux):
        """按方块朝向把世界坐标还原为 Java 局部深度，再反算实体所属层。"""
        relative_x = float(pos[0]) - (block_pos[0] + 0.5)
        relative_z = float(pos[2]) - (block_pos[2] + 0.5)
        try:
            aux = int(aux)
        except (TypeError, ValueError):
            aux = 0
        if aux == 0:
            depth = relative_z
        elif aux == 2:
            depth = -relative_z
        elif aux == 1:
            depth = -relative_x
        else:
            depth = relative_x
        layer_index = int(math.floor(
            (cls.BASE_DEPTH - depth) / cls.DEPTH_STEP + 0.5
        ))
        return cls.normalized_layer(layer_index)

    @classmethod
    def _context_from_event(cls, args):
        """读取存储方块名与朝向；返回值仅供识别和视野重入时恢复层动画。"""
        if args.get("engineTypeStr") != cls.ENTITY_TYPE:
            return None
        pos = (
            float(args.get("posX", 0.0)),
            float(args.get("posY", 0.0)),
            float(args.get("posZ", 0.0)),
        )
        block_y = int(math.floor(pos[1]))
        if abs((pos[1] - block_y) - cls.DISPLAY_HEIGHT) > cls.HEIGHT_TOLERANCE:
            return None
        block_pos = (
            int(math.floor(pos[0])),
            block_y,
            int(math.floor(pos[2])),
        )
        block = compFactory.CreateBlockInfo(levelId).GetBlock(block_pos)
        if isinstance(block, (tuple, list)) and block:
            block_name = block[0]
            aux = block[1] if len(block) > 1 else 0
        elif isinstance(block, dict):
            block_name = block.get("name")
            aux = block.get("aux", 0)
        else:
            return None
        if block_name not in cls.BLOCK_NAMES:
            return None
        return pos, block_pos, aux

    @classmethod
    def apply_from_event(cls, args):
        """展示实体重新进入视野时，根据其深度恢复正确的层动画。"""
        context = cls._context_from_event(args)
        if context is None:
            return
        pos, block_pos, aux = context
        cls.apply(
            args.get("id"),
            cls.layer_from_position(pos, block_pos, aux)
        )


class TrayDisplayPose(LayeredStorageDisplayPose):
    """把 Java 托盘 FIXED 倾角映射为基岩 CARRIED 物品绕 Z 轴平躺。"""

    ANIMATION_KEY = "barbequesdelight_tray_item_layer"
    ANIMATION_NAME = "animation.barbequesdelight.tray_item.layer_%s"
    BLOCK_NAMES = TRAY_BLOCKS

    @classmethod
    def is_tray_item(cls, args):
        """通过托盘方块名和生成高度隔离姿态，避免影响配料盆与主包展示物。"""
        return cls._context_from_event(args) is not None


class BasinDisplayPose(LayeredStorageDisplayPose):
    """保留 CARRIED 高度、增加 Z 轴补偿，并逐层恢复 Java FIXED 角度。"""

    ANIMATION_KEY = "barbequesdelight_basin_item_layer"
    ANIMATION_NAME = "animation.barbequesdelight.basin_item.layer_%s"
    BLOCK_NAMES = frozenset((BASIN,))

    @classmethod
    def is_basin_item(cls, args):
        """通过配料盆方块名和生成高度隔离姿态，避免影响托盘及主包其他展示物。"""
        return cls._context_from_event(args) is not None


class GrillParticlePlayer(object):
    """架面和有串的槽位各发一缕烟，等翻面、烤熟或烤焦的槽位单独加浓。"""

    VIEW_DISTANCE_SQUARED = 2304
    NORMAL_SMOKE_BURSTS = 1
    THICK_SMOKE_BURSTS = 6

    @staticmethod
    def _steam_position(center):
        """Java 原版在烤架中心正负 0.2 方块内均匀生成蒸汽。"""
        return (
            center[0] + random.uniform(-0.2, 0.2),
            center[1],
            center[2] + random.uniform(-0.2, 0.2),
        )

    @staticmethod
    def _smoke_position(center):
        """两次随机数相加形成中央更密的分布，对应 Java 原版槽位烟雾偏移。"""
        return (
            center[0] + (random.random() + random.random() - 1.0) * 0.1,
            center[1],
            center[2] + (random.random() + random.random() - 1.0) * 0.1,
        )

    @classmethod
    def play(cls, data):
        player_id = clientApi.GetLocalPlayerId()
        if compFactory.CreateGame(levelId).GetCurrentDimension() != data["dimension"]:
            return
        player_pos = compFactory.CreatePos(player_id).GetPos()
        particle_pos = data["pos"]
        if not player_pos:
            return
        dx = player_pos[0] - particle_pos[0]
        dy = player_pos[1] - particle_pos[1]
        dz = player_pos[2] - particle_pos[2]
        if dx * dx + dy * dy + dz * dz > cls.VIEW_DISTANCE_SQUARED:
            return

        particles = compFactory.CreateParticleSystem(None)
        particles.Create("barbequesdelight:grill_steam", cls._steam_position(particle_pos))

        # 每个发射器在一秒内分散发烟，两个槽的浓淡由各自的烤制进度决定。
        for smoke_slot in data.get("smoke_slots", ()):
            thick = bool(smoke_slot[3])
            bursts = (
                cls.THICK_SMOKE_BURSTS
                if thick else
                cls.NORMAL_SMOKE_BURSTS
            )
            for unused in range(bursts):
                particles.Create(
                    "barbequesdelight:grill_steam",
                    cls._smoke_position(smoke_slot)
                )


class SeasoningParticlePlayer(object):
    """在点击点附近生成 Java 原版数量一致的八粒有色调料粉尘。"""

    PARTICLE_COUNT = 8
    VIEW_DISTANCE_SQUARED = 2304
    PARTICLES = frozenset((
        "barbequesdelight:seasoning_dust_yellow",
        "barbequesdelight:seasoning_dust_gray",
        "barbequesdelight:seasoning_dust_red",
        "barbequesdelight:seasoning_dust_gold",
    ))

    @classmethod
    def play(cls, data):
        particle_name = data.get("particle")
        if particle_name not in cls.PARTICLES:
            return
        if compFactory.CreateGame(levelId).GetCurrentDimension() != data.get("dimension"):
            return
        player_id = clientApi.GetLocalPlayerId()
        player_pos = compFactory.CreatePos(player_id).GetPos()
        center = data.get("pos")
        if not player_pos or not center:
            return
        dx = player_pos[0] - center[0]
        dy = player_pos[1] - center[1]
        dz = player_pos[2] - center[2]
        if dx * dx + dy * dy + dz * dz > cls.VIEW_DISTANCE_SQUARED:
            return
        particle_comp = compFactory.CreateParticleSystem(None)
        for unused in range(cls.PARTICLE_COUNT):
            particle_comp.Create(particle_name, (
                center[0] + random.uniform(-0.22, 0.22),
                center[1] + random.uniform(0.04, 0.24),
                center[2] + random.uniform(-0.22, 0.22),
            ))


class BarbequesDelightClientSystem(ClientSystem):
    """监听本附属的服务端事件和展示实体进入视野事件。"""

    SERVER_EVENTS = (
        ("PlayBarbequesDelightSound", "on_sound"),
        ("PlayBarbequesDelightGrillParticle", "on_grill_particle"),
        ("PlayBarbequesDelightSeasoningParticle", "on_seasoning_particle"),
        ("ApplyBarbequesDelightGrillItemPose", "on_grill_pose"),
        ("ApplyBarbequesDelightTrayItemPose", "on_tray_pose"),
        ("ApplyBarbequesDelightBasinItemPose", "on_basin_pose"),
    )

    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        self._listeners = [
            (clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(),
             "AddEntityClientEvent", self.on_display_added),
        ]
        for event_name, method_name in self.SERVER_EVENTS:
            self._listeners.append((
                MOD_NAMESPACE, SERVER_SYSTEM_NAME,
                event_name, getattr(self, method_name)
            ))
        for source_namespace, source_system, event_name, callback in self._listeners:
            self.ListenForEvent(
                source_namespace, source_system, event_name, self, callback
            )

    def on_sound(self, data):
        PlayBarbequesDelightSound(data)

    def on_grill_particle(self, data):
        GrillParticlePlayer.play(data)

    def on_seasoning_particle(self, data):
        SeasoningParticlePlayer.play(data)

    def on_grill_pose(self, data):
        GrillDisplayPose.apply(data["entityId"])

    def on_tray_pose(self, data):
        TrayDisplayPose.apply(data["entityId"], data["layerIndex"])

    def on_basin_pose(self, data):
        BasinDisplayPose.apply(data["entityId"], data["layerIndex"])

    def on_display_added(self, args):
        """展示实体重进视野时恢复单实体动画。"""
        GrillDisplayPose.apply_from_event(args)
        TrayDisplayPose.apply_from_event(args)
        BasinDisplayPose.apply_from_event(args)

    def Destroy(self):
        for source_namespace, source_system, event_name, callback in self._listeners:
            self.UnListenForEvent(
                source_namespace, source_system, event_name, self, callback
            )
        self._listeners = []
