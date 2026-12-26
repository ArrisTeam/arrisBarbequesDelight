# 烧烤乐事实现场景

## 炉灶放置问题

旧版在记录交互日志之前就过滤了炉灶，潜行点炉灶顶面放不下架子时，无法从日志判断引擎是否派发过事件。现在 [Server.py](../bp/barbequesDelightScripts/Server.py) 的 `on_item_use_on` 和 `on_block_use` 都把点燃和熄灭的炉灶交给 `_use_stove`。任一事件都可以独立放置，分别用 `ret` 和 `cancel` 拦下原动作。两者共用本附属的玩家冷却，侧面、空手、食物和点火灭火工具照常处理。

服务端确认主手是普通架、点击顶面、维度和炉灶仍匹配，且上方是允许放置的空气格，才用 `SetBlockNew` 的保留模式放入 `barbequesdelight:grill`。回读成功才结算，生存扣一个，创造不扣。放置期间换手或扣物失败时，若上方仍是普通架，就无掉落撤回。炉灶本身保持原样，烤制继续查实时热源。只有营火合并流程会生成 `grill_lit`。

[核心测试](../tests/test_core.py)模拟两种事件顺序、朝向、扣物与失败回滚。本轮修复已通过[实机验收](TESTING.md#2026-12-27-验收记录)。后续升级前置时，可按[实机清单 02](TESTING.md#02--烧烤--穿串加热与翻面)复测，在脚本日志里搜索 `[BD_ITEM_TEST] stove_grill`，核对事件来源、维度、炉灶坐标和放置结果。

## 烤制烟雾与音效

[服务端](../bp/barbequesDelightScripts/Server.py)的 `GrillState.feedback_due` 按烤架实际加热的游戏刻计时，固定白天或调整世界时间都不会打断播放。架上有串且开始受热时立即触发，之后每 20 刻触发一次。断热或取空会重置计时，恢复烤制时立即触发。

两个槽位共用一次滋滋声，各自按烤制进度决定烟雾浓淡。[客户端](../bp/barbequesDelightScripts/Client.py)按维度和距离筛选粒子，烤架烟雾与撒料粉尘都使用原版粒子图集。农夫乐事的 `ambient.skillet.sizzle` 返回播放失败码 `-4` 时，客户端补播一次原版营火声。

## 从生串到成品

- 服务端优先监听农夫乐事的 `ServerExtensionApiReady`。如果错过广播，等到 `ClientLoadAddonsFinishServerEvent` 再通过公开入口 `getExtensionApi("server")` 接入热源、砧板和木棍返还。同一个接口对象只登记一次。
- [Config.py](../bp/barbequesDelightScripts/Config.py) 定义穿串、烧烤配方和器具 ID。`Server.py` 中的 `BasinSkeweringService` 核对左右槽与木棍，`GrillRuntime` 跟踪两个槽位，`DisplayService` 负责展示。
- `HeatSourceProvider` 对内置营火直接供热，普通架优先调用农夫乐事的 `ext.devices.isHeated`，缺少接口时只检查原版热源。调试时分别记录放置、热源判定、进度和翻面。
- [Seasoning.py](../bp/barbequesDelightScripts/Seasoning.py) 处理调味和组合料理。[Server.py](../bp/barbequesDelightScripts/Server.py) 的 `CuttingBoardSeasoningAdapter` 查询砧板状态，写回依赖农夫乐事 1.0.7 的 `cuttingDict` 字段。升级前置时应复查读写与同一刻切换手持物的情况。

潜行点击砧板时，引擎可能只发物品使用事件。物品使用和方块使用都可以触发调味，共享同一冷却。延迟到主包处理完本次点击后，附属再检查维度、手持调料和板上的烤串，确认没有变化才写回和扣耐久。

## 普通与沉浸式合成

背包读出的完整物品字典比砧板存储和配方生成的字典多出旧版别名、显示属性和空字段。配料盆、托盘和普通合成共用 `ItemStack.same_item_and_tags` 判断能否叠放。比较时只解开本附属调味、烤串列表和版本字段的 NBT 类型包装，保留已有堆叠的原始数据。其他自定义数据不同时仍须分格。

普通合成由 `CompositeCraftingService` 处理。沉浸式交互前置 1.0.16 下，[ImmersiveCraft.py](../bp/barbequesDelightScripts/ImmersiveCraft.py) 在运行时包装 `TableLogic.product`、`InventoryLogic.product` 和 `GridCraft._step`。工作台按玩家朝向读取，背包按格子顺序读取。每次合成都重新取串，余留物按基础物品 ID 交由农夫乐事结算，避免多发木棍和碗。

更新沉浸式交互前置时先复查上述方法签名和卸载恢复。用 `test_grid.py` 验证不同朝向、换料、连做及满包拒绝，用 `test_exhaustive.py` 比较 399 种口味排列。两者都使用模拟引擎，最后按[实测清单](TESTING.md)检查预览、取物、食用和重进存档。
