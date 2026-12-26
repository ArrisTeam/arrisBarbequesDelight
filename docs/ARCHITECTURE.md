# 烧烤乐事实现场景

## 炉灶放置问题

**已收到实机反馈，尚未修复。** 在生存测试存档执行 `/function fdqa/grill`，点燃农夫乐事炉灶，确保正上方一格为空。手持普通烧烤架，潜行使用炉灶顶面。反馈为无法放置，潜行时观察不到预期的 API 触发。引擎是否派发事件、是否有其他交互先行处理，仍需实机日志确认。

希望支持的操作是站立手持普通烧烤架，直接右键炉灶顶面。验收时应保留炉灶，正上方放一个普通架，生存扣一个、创造不扣，上方已有方块时不覆盖也不扣物。另查重复事件、点火熄火、空手正常使用炉灶，以及开关沉浸式交互的差异。

排查入口在 [Server.py](../bp/barbequesDelightScripts/Server.py) 的 `BarbequesDelightBlockService.on_item_use_on` 和 `on_block_use`。目前前者对原版营火有单独分支，农夫乐事炉灶未列入该分支。现有营火交互会生成自带火的架子，和保留外部炉灶的场景不同。离线热源查询测试仅覆盖架子已存在的情况。

## 从生串到成品

- [Config.py](../bp/barbequesDelightScripts/Config.py) 定义穿串、烧烤配方和器具 ID。`Server.py` 中的 `BasinSkeweringService` 核对左右槽与木棍，`GrillRuntime` 跟踪两个槽位，`DisplayService` 负责展示。
- `HeatSourceProvider` 对内置营火直接供热，普通架优先调用农夫乐事的 `ext.devices.isHeated`，缺少接口时只检查原版热源。调试时分别记录放置、热源判定、进度和翻面。
- [Seasoning.py](../bp/barbequesDelightScripts/Seasoning.py) 处理调味和组合料理。[Server.py](../bp/barbequesDelightScripts/Server.py) 的 `CuttingBoardSeasoningAdapter` 查询砧板状态，写回依赖农夫乐事 1.0.7 的 `cuttingDict` 字段。升级前置时应复查读写与同一刻切换手持物的情况。

## 普通与沉浸式合成

普通合成由 `CompositeCraftingService` 处理。沉浸式交互前置 1.0.16 下，[ImmersiveCraft.py](../bp/barbequesDelightScripts/ImmersiveCraft.py) 在运行时包装 `TableLogic.product`、`InventoryLogic.product` 和 `GridCraft._step`。工作台按玩家朝向读取，背包按格子顺序读取。每次合成都重新取串，余留物按基础物品 ID 交由农夫乐事结算，避免多发木棍和碗。

更新沉浸式交互前置时先复查上述方法签名和卸载恢复。用 `test_grid.py` 验证不同朝向、换料、连做及满包拒绝，用 `test_exhaustive.py` 比较 399 种口味排列。两者都使用模拟引擎，最后按[实测清单](TESTING.md)检查预览、取物、食用和重进存档。
