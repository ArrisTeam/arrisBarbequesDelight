# -*- coding: utf-8 -*-
"""沉浸式交互前置 1.0.16 的工作台、背包合成适配（仅服务端）。

TableHooks 的公开回调拿到的是拷贝，只能否决或补还物品。站点的 product
同时用于预览、堆叠检查和实际交付。在这里按配方朝向读格子，不改匹配缓存，
扣料和放入背包仍走站点原有的事务。
"""
from .Seasoning import COMPOSITE_RECIPES, SKEWERS_KEY, SeasoningLogic, item_name_of


_ROOT = "arrisDiegesisScripts.Vanilla.Server."


def _product(original, read_cells, binding):
    def product(self, match):
        base = original(self, match)
        service = binding.get("service")
        if service is None or not base:
            return base
        recipe = COMPOSITE_RECIPES.get(item_name_of(base))
        if recipe is None:
            return base
        # 工作台朝向决定串的顺序。Shift 每做一份就写回网格，下一份重新读取。
        cells = read_cells(self)
        snapshots = recipe.match(cells) if cells else None
        if not snapshots:
            return base
        return service.composite_product(None, base, snapshots)
    return product


def _settlement(original, binding):
    def step(self, playerId, cells, product):
        # 农夫乐事按 JSON 配方的成品名查余留物。只给结算传基础名，
        # 不改交给玩家的变体，也不在这里另发木棍或碗。
        name = item_name_of(product)
        canonical = SeasoningLogic.canonical_item(name)
        if (binding and name != canonical and canonical in COMPOSITE_RECIPES
                and (product.get("userData") or {}).get(SKEWERS_KEY)):
            product = dict(product, newItemName=canonical)
            if "itemName" in product:
                product["itemName"] = canonical
        return original(self, playerId, cells, product)
    return step


def install(server_api, seasoning_service):
    """仅在两个站点与共用结算方法都可用时启用，返回当前服务端的卸载函数。"""
    importer = getattr(server_api, "ImportModule", None)
    if not callable(importer):
        return None
    binding = {"service": seasoning_service}
    changes = []

    def uninstall():
        # 后装的联动若也包了一层，保留它，让被它引用的本层直接透传。
        binding.clear()
        for owner, key, old, new in reversed(changes):
            if owner.__dict__.get(key) is new:
                setattr(owner, key, old)
        del changes[:]

    try:
        table_module = importer(_ROOT + "TableLogic")
        if table_module is None:
            return None
        table = table_module.TableLogic
        inventory = importer(_ROOT + "InventoryLogic").InventoryLogic
        grid = importer(_ROOT + "GridCraft").GridCraft
        if not (issubclass(table, grid) and issubclass(inventory, grid)):
            return None
        # Python 2 从类字典保存原函数，避免把未绑定方法写回类。
        step = grid.__dict__["_step"]
        previous = getattr(step, "_barbeques_binding", None)
        if previous:
            if previous["service"] is seasoning_service:
                return previous["uninstall"]
            previous["uninstall"]()
            step = grid.__dict__["_step"]
        binding["uninstall"] = uninstall
        settle = _settlement(step, binding)
        settle._barbeques_binding = binding
        changes.append((grid, "_step", step, settle))
        for owner, reader in ((table, "oriented"), (inventory, "cells")):
            old = owner.__dict__["product"]
            read = getattr(owner, reader)
            if not all(callable(fn) for fn in (step, old, read)):
                return None
            changes.append((owner, "product", old, _product(old, read, binding)))
        for owner, key, old, new in changes:
            setattr(owner, key, new)
    except Exception as error:
        uninstall()
        print("[barbequesdelight] 沉浸式合成接口不可用 %r" % error)
        return None
    return uninstall
