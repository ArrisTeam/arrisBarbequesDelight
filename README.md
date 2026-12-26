# 棱花 Arris · 网易版烧烤乐事（arrisBarbequesDelight）

网易版农夫乐事的附属。用配料盆做十种生串，在双槽烧烤架上分面烤制，再用六种调料搭配风味。熟串可以直接吃、放上托盘，或做成烧烤三明治、烧烤卷饼和烤肉盖饭。

例如，把两块生牛肉放进配料盆左槽，两片卷心菜叶放进右槽，拿木棍点盆就能穿一根牛肉串。烤好后在砧板上撒胡椒粉，再和面包、卷心菜叶合成卷饼，成品会继承胡椒的快速食用效果。

手持普通烧烤架，站立或潜行右键农夫乐事炉灶的顶面。上方一格要留空，放好后仍由炉灶供热。点燃的普通营火则会和架子合成自带火的烧烤架。[炉灶放置说明](docs/ARCHITECTURE.md#炉灶放置问题)

## 2026-12-27 修复与验收

**烧烤乐事 1.0.2 已通过离线联装测试和实机测试。** 本轮修复了炉灶顶面放置、烤制时的烟雾与滋滋声、潜行使用砧板调味，以及合成时料理和返还物的叠放问题。改动仅涉及烧烤乐事，农夫乐事主包保持不变。详见[修复提交与验收记录](docs/TESTING.md#2026-12-27-验收记录)。

## 工程结构

本次接手版本为 **1.0.2**，保留原工程的包 UUID 和 `barbequesdelight:` 命名空间。在 MC Studio / MCDK 中加载下列两个目录，另行启用农夫乐事前置。

| 包 | 文件夹 | 内容 |
| --- | --- | --- |
| 烧烤乐事行为包 | [`bp/`](bp/) | 方块、物品、配方、掉落和 Python 脚本 |
| 烧烤乐事资源包 | [`rp/`](rp/) | 客户端物品定义、模型、贴图和语言文件 |

## 和其他模组一起用

- 联调基准是[农夫乐事前置 1.0.7](https://github.com/ArrisTeam/arrisFarmersDelight/tree/3960724dbda2fd2d35193ddb446ac9ec4ec69c7e) 的 `bp/` 和 `rp/`。全部内容都在前置里。上架时在开发者平台设置前置依赖。
- 普通烧烤架读取实时热源，砧板支持整叠调味并按数量扣耐久。熟串与焦串的木棍按余留物规则返还。
- 可选装[沉浸式交互前置 1.0.16](https://github.com/ArrisTeam/netease-diegesis/tree/60b169716228438b818121eadb6b7ffdbe3b6f72)。工作台 3×3 与背包 2×2 的合成会按格子顺序保留串和调味。升级前置时需复核[站点方法和砧板数据](docs/ARCHITECTURE.md)。

## 开发与实测

- 仓库根目录运行 `py -3 tools/run_tests.py --static` 检查包体。完整离线测试运行 `py -3 tools/run_tests.py`，另需 Python 2.7，可用 `FD_PY2` 指定其可执行文件。
- 默认在同级目录查找 `arrisFarmersDelight` 和 `netease-diegesis`，也可以用 `BD_FD_DIR` 和 `BD_DIEGESIS_DIR` 指向相应仓库根目录。单跑 `py -3 tools/run_tests.py core` 只需农夫乐事。
- [实机复测清单](docs/TESTING.md#复测准备)包含六组领料命令、操作与预期。测试函数在 [tests/fdqa](tests/fdqa)，复制到行为包的 `functions/fdqa/` 后完整重启。建议从 `/function fdqa/table` 开始。
- [模块与联动说明](docs/ARCHITECTURE.md) · [开发约定](AGENTS.md)

## 发版

用 `py -3 tools/release.py --dry-run` 检查，去掉 `--dry-run` 生成 `arrisBarbequesDelight_v1.0.2.zip`。标签工作流生成 Release 草稿，详见[交付步骤](docs/RELEASE.md)。

## 许可与来源

原工程未附统一许可文件。公开分发前需核实[源码及资源授权](THIRD_PARTY_NOTICES.md)。
