# 文档索引

🌐 [English](../README.md) | [日本語](../ja/README.md) | **简体中文**

本页面是本仓库文档的权威总入口。本项目的默认受支持路径是**现代 `arm-none-eabi`
GCC/AAPCS 发布框架**；原有基于 agbcc 的反编译工作流作为显式、清晰隔离的**归档**支线保留。
项目顶层概览请参阅 [`../../README.zh-Hans.md`](../../README.zh-Hans.md)。
[项目 Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-ZH)
提供导航门户，并托管 `examples/restoration-of-grado` 生成的三语玩家攻略与资料 Wiki
（[生成器说明](../../examples/restoration-of-grado/wiki/README.md)）；此处索引的受版本控制
仓库文档始终是权威技术资料，并由 CI 强制检查。

## 从这里开始

| 我想要…… | 阅读文档 |
| --- | --- |
| 使用此 GitHub 模板创建自己的项目 | [`quickstart.md`](quickstart.md#使用本模板仓库创建自己的项目), [`../project_selection.md`](../project_selection.md), [`../config_identity.md`](../config_identity.md) |
| 首次构建本项目 | [`quickstart.md`](quickstart.md) |
| 了解真实受支持的范围（主机、工具链、构建目标） | [`framework-support.md`](framework-support.md) |
| 在深入源码前先掌握整体架构图谱 | [`architecture.md`](architecture.md) |
| 编写游戏内容（角色/职业/道具等） | [`generated_data_tutorial.md`](generated_data_tutorial.md) |
| 选择内置项目输入与独立构建配置 | [`../project_selection.md`](../project_selection.md) |
| 启用/扩展入门内容、机制或危险范围 QoL | [`starter_features.md`](starter_features.md) |
| 新增有界范围效果（AoE）的目标/效果或道具入口 | [`../aoe.md`](../aoe.md) |
| 通过现有 AI 驱动或按需委派蓝军单位，包含有界语义运行时场景 | [`../autoplay.md`](../autoplay.md) |
| 为有界自动游玩编写带类型的章节目标与 AI 编组归属 | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| 编写有界自动游玩策略分配或下游配置 | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| 编写并启用严格的自定义战斗魔法特效包 | [`../custom_spell_effects.md`](../custom_spell_effects.md) |
| 配置休闲模式阵亡恢复策略 | [`starter_features.md`](starter_features.md#可选休闲阵亡策略issue-34) |
| 启用可选高解析度 MP2K PCM 混音器 | [`../audio.md`](../audio.md) |
| 构建烧录卡安全版或 EZ-FLASH OMEGA 专用 ROM（禁用自动存档 / 掩码原版头部） | [`../flashcart.md`](../flashcart.md) |
| 在地图上直接调整 RAM 中蓝/红/绿/第4势力单位属性以做平衡性测试 | [`../unit_stat_debug_menu.md`](../unit_stat_debug_menu.md) |
| 配置头像/小头像解析规则 | [`../portrait_resolver.md`](../portrait_resolver.md) |
| 执行面向测试员的功能验证步骤 | [`../test-cases/README.md`](../test-cases/README.md) |
| 在提出适配器前先审计社区资源格式 | [`../community_asset_coverage.md`](../community_asset_coverage.md) |
| 编写源码托管的资源清单记录或新增资源适配器 | [`../asset_manifest.md`](../asset_manifest.md) |
| 编写严格的社区战斗动画文本/PNG 资源包 | [`../battle_animation_packages.md`](../battle_animation_packages.md) |
| 编写严格的格式化完整头像资源包 | [`../portrait_packages.md`](../portrait_packages.md) |
| 编写安全的 Tiled 章节地图布局 | [`../tmx_map_layouts.md`](../tmx_map_layouts.md) |
| 检查或自动修复章节地图的图块过渡、草地光晕与阴影 | [`../map_quality_lint.md`](../map_quality_lint.md) |
| 编写扩展本地化 UI 文本与多语言目录 | [`localization.md`](localization.md) |
| 保持 README、核心文档与 GitHub Wiki 的英/日/中三语同步 | [`multilingual_docs.md`](multilingual_docs.md) |
| 构建或验证纯补丁全功能配置产物 | [`../patch_release.md`](../patch_release.md) |
| 生成或测试全游戏本地化消息目录 | [`../game_localization_catalog.md`](../game_localization_catalog.md) |
| 使用 Copilot 评估并交付功能需求或缺陷修复 | [`development-workflow`](../../.github/skills/development-workflow/SKILL.md) |
| 配置工程技能的 Issue 追踪、分诊与领域文档约定 | [`../../AGENTS.md`](../../AGENTS.md) |
| 复现工作流效率基线、事件分类或精确 SHA 交接机制 | [`../workflow-pilot.md`](../workflow-pilot.md) |
| 贡献代码/文档并了解审查流程 | [`CONTRIBUTING.md`](CONTRIBUTING.md), [`project-governance.md`](project-governance.md) |
| 从旧版反编译基准/agbcc 工作流迁移过来 | [`migration-from-decomp.md`](migration-from-decomp.md) |
| 进行与原版字节一致的反编译匹配工作 | [`archival-decomp.md`](archival-decomp.md) |
| 编写未来跨版本迁移指南 | [`../release-migration-template.md`](../release-migration-template.md) |

## 学习路径

**基于模板创建自己的游戏或改版项目（下游作品作者）：**
1. [`quickstart.md`](quickstart.md#使用本模板仓库创建自己的项目) — 通过 **Use this template**（`gh repo create --template`）创建仓库并完成基线启动验证。
2. [`../config_identity.md`](../config_identity.md) 与 [`../save_format.md`](../save_format.md) — 设置你的 `EXPANSION_ROM_TITLE`、游戏代码、版本号与 `EXPANSION_SAVE_COMPAT_EPOCH`。
3. [`../project_selection.md`](../project_selection.md) — 选择直接修改仓库文件，或在 `examples/<name>/project.mk` 下使用独立的 `FE8_PROJECT` 配置。
4. [`generated_data_tutorial.md`](generated_data_tutorial.md)、[`../asset_manifest.md`](../asset_manifest.md)、[`starter_features.md`](starter_features.md) 与 [`localization.md`](localization.md) — 编写游戏数据、资源、机制与多语言内容。
5. [`debugtools.md`](debugtools.md) 与 [`gba-playtest.md`](gba-playtest.md) — 规范调试并编写确定性测试场景。

**新贡献者（现代框架，大多数人的首选）：**
1. [`quickstart.md`](quickstart.md) — 安装依赖并完成首次构建与启动验证。
2. [`../config_identity.md`](../config_identity.md) — 配置 ROM 身份、debug/release、入门开关与多语言。
3. [`architecture.md`](architecture.md) — 快速掌握代码整体结构。
4. [`generated_data_tutorial.md`](generated_data_tutorial.md) 与
   [`localization.md`](localization.md) — 编写带类型游戏数据与扩展 UI 文本。
5. [`CONTRIBUTING.md`](CONTRIBUTING.md) — 运行主机检查、双 ROM 门禁并记录 PR 证据。
6. [`debugtools.md`](debugtools.md) 与
   [`gba-playtest.md`](gba-playtest.md) — 调试有界运行时行为。

**从旧版反编译优先流程迁移：**
1. [`migration-from-decomp.md`](migration-from-decomp.md) — 变更内容及缘由。
2. [`archival-decomp.md`](archival-decomp.md) — 若目标仍是字节一致匹配，此路径完整不变且继续*专为此目的*提供支持。

**维护框架身份、存档格式、带类型 ID 或调试工具：**
1. [`../config_identity.md`](../config_identity.md)
2. [`../save_format.md`](../save_format.md)
3. [`../id_space.md`](../id_space.md) — 带类型 ID / DEFAULT 与 ACTIVE 契约（issue #10）
4. [`debugtools.md`](debugtools.md)

**追踪或移植上游反编译变更：**
1. [`../upstream-porting.md`](../upstream-porting.md)

## 公开 API 索引（按子系统划分的权威入口）

下游贡献者实际调用、引入或扩展的具体入口 — 每一行均指向已落地的参考文档，
而非规划愿景；Issue 编号仅标注已合并（已关闭）的契约：

| 子系统 | 公开入口 | 参考文档 |
| --- | --- | --- |
| 生成数据编写 | `src/data/*.json` JSON 源码 + `scripts/generated_data/*/schema.py` 数据表模式；`make generated-data-check`/`generated-data-active-heal-check` | [`../generated_data.md`](../generated_data.md), [`generated_data_tutorial.md`](generated_data_tutorial.md) |
| 带类型 BGM 路由与续播 | 公共上下文路由器、经校验章节/标志位变体、舞娘/法杖选择器及保留/续播/重播策略 | [`../bgm_routing.md`](../bgm_routing.md), [`../config_identity.md`](../config_identity.md) |
| 可选 HQ PCM 混音器（issue #83） | 默认关闭的现代 MP2K 混音器选择、IWRAM 预算与目标 PCM 测试流程 | [`../audio.md`](../audio.md) |
| 带类型 ID 与上限（issue #10） | `include/id_space.h` (DEFAULT)、`build/generated/data/id_space_active.h` (ACTIVE)、`FE8_ITEM_ID_CAP` | [`../id_space.md`](../id_space.md), [`../../reports/id_space_audit.md`](../../reports/id_space_audit.md) |
| 配置与 ROM 身份 | `struct ExpansionMetadata` (`include/expansion_metadata.h`)、`EXPANSION_SAVE_COMPAT_EPOCH` | [`../config_identity.md`](../config_identity.md), [`../save_format.md`](../save_format.md) |
| 项目输入选择 | `FE8_PROJECT`、`FE8_PROJECT_PROFILE`、经审阅 `examples/NAME/project.mk`、现有 inherit/replace 提供方 | [`../project_selection.md`](../project_selection.md) |
| 调试工具扩展（issues #11/#128） | 动作注册 API (`include/expansion_debugtools.h`)、`FE8_EXPANSION_DEBUGTOOLS_ENABLED`、隔离易失存档夹具 | [`debugtools.md`](debugtools.md), [`../debug_save_fixtures.md`](../debug_save_fixtures.md) |
| 发布安全 mGBA 日志（issue #68） | 有界带类型 API (`include/expansion_log.h`)、既有 `FE8_EXPANSION_LOGGING_ENABLED` debug 开关 | [`debugtools.md`](debugtools.md#发布安全的-mgba-日志输出issue-68) |
| 入门特性（issue #6） | 四个默认关闭开关；`include/expansion_mechanics.h`；`include/expansion_starter_content.h`；危险范围菜单 | [`starter_features.md`](starter_features.md) |
| 带类型范围效果动作（issue #42） | `include/expansion_aoe.h`；有界目标/效果 API 及共享道具/动作/AI 路由注册表 | [`../aoe.md`](../aoe.md) |
| 临时蓝军 AI 托管（issue #85） | `include/expansion_autoplay.h`；`PLAYER`/`COMPUTER` 控制与无指针语义遥测 | [`../autoplay.md`](../autoplay.md) |
| 有界语义 run-until 场景（issue #86） | `tools/gba-playtest` schema v2、指纹格式 v3、七种带类型终止原因与固定帧兼容 | [`../autoplay.md`](../autoplay.md), [`gba-playtest.md`](gba-playtest.md) |
| 带类型章节目标与 AI 编组（issue #89） | `include/expansion_chapter_objectives.h`；生成的 `chapterobjectives` 记录、章节包归属与语义遥测 | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| 带类型自动游玩策略配置（issue #90） | `include/expansion_autoplay_strategies.h`；生成的 `autoplaystrategies` 注册表及章节/编组/单位分配 | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| 可选单回合突击委派（issue #87） | `include/expansion_autoplay.h`；构建于 #85 控制/遥测 API 之上的默认关闭单回合地图指令 | [`../autoplay.md`](../autoplay.md) |
| 加速保真对比（issue #88） | `tools/gba-playtest` schema v3、配置内闭环游戏速度/关闭战斗动画、语义差分轨迹与固定帧缩减 | [`../autoplay.md`](../autoplay.md), [`gba-playtest.md`](gba-playtest.md) |
| 自定义战斗魔法特效（issues #77/#78） | `include/custom_spell_effect.h` 与 `custom-spell-effect` 清单类型；带类型运行时与严格生成包绑定 | [`../custom_spell_effects.md`](../custom_spell_effects.md) |
| 头像/小头像解析器（issue #35） | 带旧版回退的带类型角色/职业/章节/标志位注册表 | [`../portrait_resolver.md`](../portrait_resolver.md) |
| 社区资源覆盖清单（issue #59） | 资源家族归属与缺口目录（并非导入器或运行时 API） | [`../community_asset_coverage.md`](../community_asset_coverage.md) |
| 资源清单（issue #60） | 版本化源码资源记录及面向既有接口的生成依赖 | [`../asset_manifest.md`](../asset_manifest.md) |
| 战斗动画资源包（issue #62） | 接入既有战斗动画与压缩通道的严格文本/PNG 资源包适配器 | [`../battle_animation_packages.md`](../battle_animation_packages.md) |
| 格式化头像资源包（issue #63） | 严格图集契约、生成的 FaceData 注册与测试步骤 | [`../portrait_packages.md`](../portrait_packages.md) |
| 安全 TMX 章节地图（issue #64） | 快速失败的 Tiled 1.10 地图布局子集与源码工作流 | [`../tmx_map_layouts.md`](../tmx_map_layouts.md) |
| 地图质量检查与自动修复 CLI（issue #617） | `python3 -m scripts.assets.map_lint` (`check`/`dry-run`/`autofix`) + 声明式规则集 `scripts/assets/fe8_map_rules.json` | [`../map_quality_lint.md`](../map_quality_lint.md) |
| 自定义地图图块与自定义地形（issue #708） | `include/expansion_custom_terrain.h` (`TERRAIN_CUSTOM_0..14`) + `python3 -m scripts.assets.custom_tiles` | [`../custom_terrains.md`](../custom_terrains.md) |
| 全新自定义地图图块集制作流水线（issue #709） | `python3 -m scripts.assets.custom_tileset` (`fe8.custom-tileset.v1`) + `include/expansion_custom_tileset.h`（槽位 `236..255`） | [`../custom_map_tilesets.md`](../custom_map_tilesets.md) |
| 本地化（issue #18） | `ExpansionLocaleId`/`ExpansionMsgId`、`texts/expansion/`、偏好设置与选择/设置 API | [`localization.md`](localization.md), [`../save_format.md`](../save_format.md) |
| 运行时测试套件（issue #13） | JSON 场景格式 + 指纹、`GBA_PLAYTEST_HOST_ONLY` | [`gba-playtest.md`](gba-playtest.md) |
| 上游移植追踪工具 | `python3 -m scripts.upstream_port {scan,drift,verify,update-state}` | [`../upstream-porting.md`](../upstream-porting.md) |
| Proc / 运行时核心 | `include/proc.h` (`struct Proc`, `struct ProcCmd[]`) | [`architecture.md`](architecture.md) |

当前尚不属于公开 API 的部分：issue #9 规划中的版本化发布与下游升级工具。
本仓库目前没有发布自动化、标签/更新日志契约、版本化产物流水线或下游升级器；
迁移模板目前仅作脚手架预留。

## 文档治理

本文档面向人类读者提供叙述性索引。覆盖本仓库全部 Markdown 文件（责任人、状态、范围）的
**机器校验完全覆盖清单**位于 [`../documentation-inventory.md`](../documentation-inventory.md)；
所有文档中出现的外部 URL 均分类登记在 [`../external-link-registry.md`](../external-link-registry.md)。
二者均由 [`scripts/check_docs.py`](../../scripts/check_docs.py)（仅用 Python 标准库、零联网）
在 CI 中强制校验 — 详见其 `--help` 与 [`scripts/docs_check_tests/`](../../scripts/docs_check_tests/)。
文档治理本身的关闭候选证据报告位于
[`reports/issue7_documentation_foundation.md`](../../reports/issue7_documentation_foundation.md) 与
[`reports/issue17_documentation_audit.md`](../../reports/issue17_documentation_audit.md) —
二者均不宣称 GitHub Issue 已关闭，参见
[`docs/zh-Hans/issue-resolution-policy.md`](issue-resolution-policy.md#issue-关闭证据)。

## 全部文档清单与状态

| 文档 | 状态 | 范围 |
| --- | --- | --- |
| [`../../AGENTS.md`](../../AGENTS.md) | Current | 仓库治理与工程技能配置入口 |
| [`../agents/issue-tracker.md`](../agents/issue-tracker.md) | Current | GitHub Issue 追踪、工单操作与 Wayfinder 约定 |
| [`../agents/triage-labels.md`](../agents/triage-labels.md) | Current | 默认工程技能分诊角色与 GitHub 标签映射 |
| [`../agents/domain.md`](../agents/domain.md) | Current | 单上下文领域文档使用规则与配置维护 |
| [`quickstart.md`](quickstart.md) | Current | 一键配置、现代默认构建 + 归档 `--legacy` 路径 |
| [`framework-support.md`](framework-support.md) | Current | 受支持的主机/工具链/构建目标/产物矩阵 |
| [`architecture.md`](architecture.md) | Current | 精简架构图谱与扩展槽位说明 |
| [`project-governance.md`](project-governance.md) | Current | 贡献/安全/版权/致谢/兼容性治理策略 |
| [`migration-from-decomp.md`](migration-from-decomp.md) | Current | 旧反编译基准/agbcc → 现代框架迁移桥梁 |
| [`../release-migration-template.md`](../release-migration-template.md) | Template | 留待未来真实版本迁移时填写的模板 |
| [`archival-decomp.md`](archival-decomp.md) | Current, archival scope | 不用于发布线的字节一致反编译匹配工作流 |
| [`../workflow-pilot.md`](../workflow-pilot.md) | Current | 工作流效率基线、事件/证据协议、产物生命周期与精确 SHA 交接（issues #176/#177/#178） |
| [`../ownership-probe-foundation.md`](../ownership-probe-foundation.md) | Current | 受限原生 Make/注册表执行权限、总量预算、源码准入与下游图接口（issue #206） |
| [`../ownership-probe-producers.md`](../ownership-probe-producers.md) | Current | 实时注册生产者、有界发布、原生重制与残余总量资源（issue #225） |
| [`../ownership-probe-dependencies.md`](../ownership-probe-dependencies.md) | Current | 受限仅依赖 C 预处理、执行绑定头文件来源与真实 Make 发布（issue #228） |
| [`../config_identity.md`](../config_identity.md) | Current | 配置接口 + ROM 身份指纹（issue #8） |
| [`../save_format.md`](../save_format.md) | Current | 存档格式 + 兼容性门禁（issue #2） |
| [`../id_space.md`](../id_space.md) | Current | 带类型 ID DEFAULT 与 ACTIVE 契约及上限切换（issue #10） |
| [`debugtools.md`](debugtools.md) | Current | 调试工具测试员使用手册与子系统参考（issues #11/#599/#610/#621）；少数非目标见其“Remaining #11 scope” |
| [`../generated_data.md`](../generated_data.md) | Current, reference | 生成数据平台完整设计参考（issue #5） |
| [`generated_data_tutorial.md`](generated_data_tutorial.md) | Current, tutorial | 面向贡献者的生成数据编写教程 |
| [`starter_features.md`](starter_features.md) | Current | 四个可选开关、带类型机制/内容 API、QoL 与验证矩阵（issue #6） |
| [`../aoe.md`](../aoe.md) | Current | 带类型有界 AoE 目标/效果、共享道具接口与默认关闭参考（issue #42） |
| [`../autoplay.md`](../autoplay.md) | Current | 临时蓝军控制/遥测、有界语义结果、可选突击委派与加速保真对比（issues #85/#86/#87/#88） |
| [`../custom_spell_effects.md`](../custom_spell_effects.md) | Current | 默认关闭的带类型自定义魔法运行时、严格 FEditor 子集适配器、包结构、资源与测试用例（issues #77/#78） |
| [`../portrait_resolver.md`](../portrait_resolver.md) | Current | 带类型数据驱动头像/小头像解析器与验证契约（issue #35） |
| [`../community_asset_coverage.md`](../community_asset_coverage.md) | Current | 权威社区资源家族归属、构建/运行时接口与缺口目录（issue #59） |
| [`../asset_manifest.md`](../asset_manifest.md) | Current | 版本化资源清单、面向既有接口的生成依赖与适配器契约（issue #60） |
| [`../battle_animation_packages.md`](../battle_animation_packages.md) | Current | 严格版本化社区战斗动画文本/PNG 资源包适配器（issue #62） |
| [`../portrait_packages.md`](../portrait_packages.md) | Current | 严格格式化头像包、生成的 FaceData 注册与测试步骤（issue #63） |
| [`../tmx_map_layouts.md`](../tmx_map_layouts.md) | Current | 快速失败的 TMX 地图布局适配器与 Tiled 制作边界（issue #64） |
| [`../map_quality_lint.md`](../map_quality_lint.md) | Current | 声明式规则驱动地图质量检查与自动修复 CLI（`check`/`dry-run`/`autofix`，issue #617） |
| [`../custom_terrains.md`](../custom_terrains.md) | Current | 自定义地图图块量化 CLI 与通用自定义地形扩展接口 `TERRAIN_CUSTOM_0..14`（issue #708） |
| [`../custom_map_tilesets.md`](../custom_map_tilesets.md) | Current | GBA FE8 地图图块集硬件规范、全新自定义图块集流水线与章节资源扩展槽位 `236..255`（issue #709） |
| [`localization.md`](localization.md) | Current | 稳定语言/消息 ID、目录编写、偏好/界面、预算与矩阵（issue #18） |
| [`../patch_release.md`](../patch_release.md) | Current | 可信纯 BPS 全功能产物与本地校验契约（issue #49） |
| [`../ui_presentation_registry.md`](../ui_presentation_registry.md) | Current | 带类型战斗动画、章节/界面清单与实用偏好注册表（issues #41/#43/#44） |
| [`../test-cases/README.md`](../test-cases/README.md) | Current | 已索引测试员操作案例目录、结构与回填周期（issue #54） |
| [`../test-cases/template.md`](../test-cases/template.md) | Template | 可复用测试员操作案例模板（issue #54） |
| [`../test-cases/foundation.md`](../test-cases/foundation.md) | Current | 目录与检查器基础操作步骤（issue #54） |
| [`../test-cases/core-framework.md`](../test-cases/core-framework.md) | Current | 核心框架与内容编写步骤、配置、反例与自动化（issue #57） |
| [`../test-cases/optional-gameplay.md`](../test-cases/optional-gameplay.md) | Current | 可选玩法步骤、配置、反例与自动化（issue #55） |
| [`../test-cases/presentation-audio-utility.md`](../test-cases/presentation-audio-utility.md) | Current | 演出、音频与实用工具步骤、配置、反例与自动化（issue #58） |
| [`../test-cases/asset-authoring.md`](../test-cases/asset-authoring.md) | Current | 源资源适配器步骤、反例、运行时证据与清理（issue #62） |
| [`../test-cases/map-lint.md`](../test-cases/map-lint.md) | Current | 规则驱动地图质量检查与自动修复步骤 `TC-ASSETS-MAP-LINT-001`（issue #617） |
| [`../test-cases/workflow-governance.md`](../test-cases/workflow-governance.md) | Current | 可信/即时推送、WIP 可见性、CI 等待、人工交接、栈式 CI、工作流试点、兄弟族审查、元数据编辑与安全工作树清理步骤（issues #93/#169/#171/#176/#177/#179/#207/#208） |
| [`../test-cases/debugtools.md`](../test-cases/debugtools.md) | Current | 光标单位编辑器与有界音乐试听步骤、关闭反例与存档无影响证据（issues #125 and #126） |
| [`../test-cases/localization.md`](../test-cases/localization.md) | Current | 本地化与语言持久化步骤、语义运行时映射与反例（issue #56） |
| [`../test-cases/patch-release.md`](../test-cases/patch-release.md) | Current | 可信 BPS 产物校验/应用与非法输入步骤（issue #49） |
| [`../test-cases/autoplay.md`](../test-cases/autoplay.md) | Current | 控制器冒烟、有界语义终止、单回合突击委派与加速保真步骤（issues #85/#86/#87/#88） |
| [`../test-cases/codeql-alerts.md`](../test-cases/codeql-alerts.md) | Current | 通信斗技场与已确认 CodeQL 告警回归步骤（issue #84） |
| [`../flashcart.md`](../flashcart.md) | Current | 烧录卡安全门禁：禁用自动存档、头部掩码与 EZ-FLASH OMEGA 配置（issue #558） |
| [`../test-cases/flashcart.md`](../test-cases/flashcart.md) | Current | 已索引烧录卡安全与 EZ-FLASH OMEGA 测试步骤（issue #558） |
| [`../unit_stat_debug_menu.md`](../unit_stat_debug_menu.md) | Current | 按开关启用的地图单位属性调试菜单，支持在 RAM 调整蓝/红/绿/第4势力数值（issue #578） |
| [`../test-cases/unit-stat-debug-menu.md`](../test-cases/unit-stat-debug-menu.md) | Current | 已索引地图单位属性调试菜单测试步骤 `TC-UNITSTAT-001`（issue #578） |
| [`../test-cases/muzaipixel-fallback.md`](../test-cases/muzaipixel-fallback.md) | Current | 已索引 MuzaiPixel CJK 缺字回退测试步骤 `TC-FONTS-MUZAIPIXEL-001`（issue #655） |
| [`../story_autoplay.md`](../story_autoplay.md) | Current | 默认启用的剧情自动推进配置项与对话中 `L` 键实时切换（issue #710） |
| [`../test-cases/story-autoplay.md`](../test-cases/story-autoplay.md) | Current | 已索引剧情自动推进测试步骤 `TC-UI-STORY-AUTOPLAY-001`（issue #710） |
| [`../game_localization_catalog.md`](../game_localization_catalog.md) | Current | 全游戏 FE8U 索引 CJK 目录生成、运行时界限与合成链接门禁 |
| [`../documentation-inventory.md`](../documentation-inventory.md) | Current | 受识别 Markdown 文件精确覆盖清单 |
| [`../external-link-registry.md`](../external-link-registry.md) | Current | 离线外部 URL 归属与状态覆盖台账 |
| [`multilingual_docs.md`](multilingual_docs.md) | Current | 三语 (`en`, `ja`, `zh-Hans`) README、核心文档与 Wiki 同步契约（issue #627） |
| [`../upstream-porting.md`](../upstream-porting.md) | Current | 官方上游变更漂移追踪工具（issue #12） |
| [`issue-resolution-policy.md`](issue-resolution-policy.md) | Current, general policy | Issue 证据、审查与法律边界通用政策（冲突时以开发工作流技能为准） |
| [`../dump_extraction_plan.md`](../dump_extraction_plan.md) | Archival | 原始二进制转源码提取工作流 |
| [`../lz_suffix_diagnostic.md`](../lz_suffix_diagnostic.md) | Archival | 隐藏资源 LZ 压缩诊断技巧 |
| [`../tsa_audit.md`](../tsa_audit.md) | Archival, point-in-time | 瓦片图（TSA）数据审计快照 |
| [`../banim_asset_extraction.md`](../banim_asset_extraction.md) | Archival | 战斗动画资源提取流程 |
| [`../Banim_AnimScr_Decompilation_Report.md`](../Banim_AnimScr_Decompilation_Report.md) | Archival | 战斗动画脚本反编译报告 |
| [`../Banim_TSA_Preservation_Report.md`](../Banim_TSA_Preservation_Report.md) | Archival | 战斗动画 TSA 保留报告 |

“Current”表示积极维护并预期与 `master` 保持一致。
“Archival”表示特定历史时点或仅适用于归档路径的文档，不再针对现代框架复核。
“Template”表示刻意留白的脚手架模板。

## 已合并契约与未来发布槽位

Issue **#6**、**#10**、**#11**、**#13** 与 **#18** 的实现均已合并至当前源码树；
此陈述不宣称或变更其 GitHub Issue 状态。各自受支持的接口与明确非目标汇总于
[`architecture.md`](architecture.md#公开扩展边界) 与
[`framework-support.md`](framework-support.md#已合并的框架契约)。

Issue **#9** 仍为未来工作。当前仅有现行 Issue 解决策略及一份未填写的迁移模板；
请勿据此推断已存在发布自动化或现行发布流程。
