# -*- coding: utf-8 -*-
import math

import mod.server.extraServerApi as serverApi
from .Config import MOD_NAMESPACE, SERVER_SYSTEM_NAME

compFactory = serverApi.GetEngineCompFactory()
levelId = serverApi.GetLevelId()


entityFace = {
    0: (0, -90),
    1: (0, 0),
    2: (0, 90),
    3: (0, 180),
}

BARBEQUESDELIGHT_DISPLAY_BLOCKS = frozenset((
    "barbequesdelight:grill",
    "barbequesdelight:grill_lit",
    "barbequesdelight:basin",
    "barbequesdelight:tray",
    "barbequesdelight:tray_support",
))

ITEM_TEST_LOG_ENABLED = True


def BarbequesDelightItemTestLog(message):
    if not ITEM_TEST_LOG_ENABLED:
        return
    try:
        print("[BD_ITEM_TEST] {}".format(message))
    except Exception:
        print("[BD_ITEM_TEST] <log message error>")


def PosHash(pos):
    x, y, z = int(pos[0]), int(pos[1]), int(pos[2])
    return (x * 73856093 ^ y * 19349663 ^ z * 83492791) & 0x7FFFFFFF


def FromAngleGetBlockAux(x1, y1, x2, y2):
    dx = x2 - x1
    dy = y2 - y1
    angle = math.degrees(math.atan2(dy, dx))
    if -45 < angle < 45:
        return 3
    if 45 < angle < 135:
        return 0
    if 135 < angle < 180 or -180 < angle < -135:
        return 1
    return 2


def BroadcastClientEvent(event_name, event_data):
    """通过本附属的网易服务端系统广播具名事件，参数使用原生字典。"""
    system = serverApi.GetSystem(MOD_NAMESPACE, SERVER_SYSTEM_NAME)
    system.BroadcastToAllClient(event_name, event_data)


def ToAllPlayerPlaySound(dimension_id, pos, sound_name):
    BroadcastClientEvent("PlayBarbequesDelightSound", {
        "soundName": sound_name,
        "pos": pos,
        "dimensionId": dimension_id,
    })


def ResetPlayerUsedCD(player_id):
    compFactory.CreateModAttr(player_id).SetAttr("barbequesDelightUsedCD", False)


def SetPlayerUsedCD(player_id):
    mod_attr = compFactory.CreateModAttr(player_id)
    if mod_attr.GetAttr("barbequesDelightUsedCD") is True:
        return True
    mod_attr.SetAttr("barbequesDelightUsedCD", True)
    compFactory.CreateGame(levelId).AddTimer(0.2, ResetPlayerUsedCD, player_id)
    return False


def GetDisplayEntityCarriedItemType(item_dict):
    if not item_dict:
        return 0
    item_name = item_dict.get("newItemName")
    if not item_name:
        return 0
    if item_name.startswith("barbequesdelight:"):
        item_type = 1 if item_name in BARBEQUESDELIGHT_DISPLAY_BLOCKS else 0
        BarbequesDelightItemTestLog(
            "display_type namespace_guard item={} variant={}".format(
                item_name,
                item_type,
            )
        )
        return item_type
    aux_value = item_dict.get("newAuxValue", 0)
    try:
        basic_info = compFactory.CreateItem(levelId).GetItemBasicInfo(item_name, aux_value) or {}
    except Exception:
        BarbequesDelightItemTestLog(
            "display_type basic_info_error item={} variant=0".format(item_name)
        )
        return 0
    item_type = basic_info.get("itemType")
    if not item_type or item_type == "food":
        BarbequesDelightItemTestLog(
            "display_type item={} engine_type={} variant=0".format(
                item_name,
                item_type,
            )
        )
        return 0
    if item_type == "block":
        BarbequesDelightItemTestLog(
            "display_type item={} engine_type=block variant=1".format(item_name)
        )
        return 1
    BarbequesDelightItemTestLog(
        "display_type item={} engine_type={} variant=2".format(
            item_name,
            item_type,
        )
    )
    return 2


def SafeSetOneTipMessage(player_id, message):
    if player_id is None:
        return
    try:
        unicode_type = unicode
    except NameError:
        unicode_type = None
    if unicode_type is not None and isinstance(message, unicode_type):
        message = message.encode("utf-8")
    elif not isinstance(message, str):
        message = "" if message is None else str(message)
    BarbequesDelightItemTestLog(
        "tip player={} type={} message={}".format(
            player_id,
            type(message).__name__,
            message,
        )
    )
    compFactory.CreateGame(player_id).SetOneTipMessage(player_id, message)


def DetectionExperimentalHoliday():
    game_rules = compFactory.CreateGame(levelId).GetGameRulesInfoServer()
    option_info = game_rules.get("option_info", {}) if game_rules else {}
    if option_info.get("experimental_holiday") is True:
        return {0: 0, 4: 1, 8: 2, 12: 3}
    return {0: 0, 1: 1, 2: 2, 3: 3}
