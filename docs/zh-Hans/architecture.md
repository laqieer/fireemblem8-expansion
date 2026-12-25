# 架构概览

🌐 [English](../architecture.md) | [日本語](../ja/architecture.md) | **简体中文**

本文档提供扩展框架架构的精简总览地图。每个章节均直接链接至真实权威源码路径与
深度参考文档，不在此重复抄录完整细则。

## 构建与链接器

- **现代路径（受支持发布线）**：`Makefile` 的 `all:` 目标无条件执行
  `expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs`。
  现代构建规则位于 `modern.mk`，链接脚本为 `linker/expansion.ld`
  （面向段区管理 ROM、IWRAM、持久 EWRAM 与互斥 EWRAM 覆盖区，并通过链接器断言
  拦截孤立段、内存重叠与溢出）。
- **归档路径**：`make legacy`（`make fireemblem8.gba`）使用原有 `ldscript.txt`
  与 agbcc。参见 [`docs/zh-Hans/archival-decomp.md`](archival-decomp.md)。
- 深入参考：[`docs/zh-Hans/quickstart.md`](quickstart.md)（构建目标、编译参数、
  IWRAM 固定布局原因）与 [`docs/zh-Hans/framework-support.md`](framework-support.md)
  （构建目标与产物矩阵）。

## 生成数据平台

`src/data/` 下的结构化 JSON（角色、职业、道具、支援、地形/移动/武器克制机制以及
第 2 章切片）经由 `scripts/generated_data/`（由 `generated_data.mk` 驱动）校验并
编译为带类型的 C89 代码。这是受支持的 FE8 内容编写方式；禁止手动修改
`build/generated/data/` 下的生成 C 文件。

- 完整设计与参考：[`docs/generated_data.md`](../generated_data.md)
- 贡献者实践教程：[`docs/zh-Hans/generated_data_tutorial.md`](generated_data_tutorial.md)
- 可发现数据表与记录清单：[`reports/generated_data_manifest.md`](../../reports/generated_data_manifest.md)

## 入门扩展层（issue #6）

四个独立的、纳入配置指纹的开关默认全部关闭：机制钩子、无内容依赖的示例机制、
危险范围菜单与入门示例内容。`include/expansion_mechanics.h` 提供固定容量的带类型
战斗属性注册表；回调接收可变主体与只读对手/配置上下文，并明确规定容量、生命周期拷贝、
重复注册、长度、关闭态与重入行为。带类型的 `ITEM_EXPANSION_CE` 示例由生成数据/
内容文本流水线产出，需同时启用钩子开关且活动道具上限至少为 `0xCE`。完整 API、
依赖、debug/release、正反运行时测试、预算、存档与法律边界详见
[`starter_features.md`](starter_features.md)。

## 本地化层（issue #18）

`texts/expansion/registry.json` 与 `catalog.en.json` 是只增不删的
`ExpansionMsgId` 编号与英文字符串的稳定事实来源；`ExpansionLocaleId` 预留稳定语言槽位。
现代运行时链接英文目录及派生 `qps-ploc` QA 变换、EWRAM 解析缓存、现有存档元数据中的
带校验和语言偏好记录、首次启动选择/修复界面以及设置子菜单。该机制独立于原版
`MSG_*`/`GetLang()` 状态。完整编写方式、存档优先级/迁移、运行时/地址偏移/预算矩阵与
法律非目标详见 [`localization.md`](localization.md) 与 [`../save_format.md`](../save_format.md)。

## 配置身份与存档格式

- 仓库根目录已提交的 `config.mk`、可选 Autoconf 生成的 `config.autotools.mk` 覆盖项，
  以及 `modern.mk` 中的 `MODERN_CONFIG`/`MODERN_ABI`/`MODERN_ROM_SIZE`/
  `MODERN_TEXT_SHIFT` 预设共同定义框架版本、ROM 身份、功能配置与 ABI/布局选项，
  并折叠为确定性配置身份指纹写入每个现代 ROM（`struct ExpansionMetadata`、
  `include/expansion_metadata.h`）。完整参考见
  [`docs/config_identity.md`](../config_identity.md)。
- 存档格式兼容性（介质记录、原始字节分类器、存档菜单兼容门槛与界面）使用独立且更窄的
  键值 `EXPANSION_SAVE_COMPAT_EPOCH`，与上述配置指纹分离 — 何时递增及控制范围详见
  [`docs/save_format.md`](../save_format.md)。

## Proc 系统、运行时与调试工具

- 引擎协作式多任务核心是 **Proc** 系统（`include/proc.h`、`src/proc.c`）：
  树状调度器、`struct Proc` 实体与 `struct ProcCmd[]` 脚本表
  （`PROC_CALL`、`PROC_REPEAT`、`PROC_SLEEP`、`PROC_YIELD`、`PROC_START_CHILD_BLOCKING` 等）。
- **调试工具（issue #11，已合并）**：发布安全开关（`FE8_EXPANSION_DEBUGTOOLS_ENABLED`）、
  固定容量动作注册 API、标题/地图/出击准备快捷键入口、五项有界校验工具
  （单位/运输队/标志位/随机数/存档状态）及结构化诊断（探针/日志环形缓冲、非致命断言记录）
  均属于已合并的受支持界面 — 详见 [`docs/zh-Hans/debugtools.md`](debugtools.md) 与
  `reports/debugtools_issue11_closure.md`。其“Remaining #11 scope”章节是少数刻意保留
  非目标的权威说明（不提供完整 `mgba_printf` 调试打印协议、交互式调试器或任意内存编辑器；
  将 `bmdebug.c`/`uidebug.c` 中其余休眠章节/BGM 提交工具迁出属于边界明确的后续工作），
  绝不宣称包含超出该 Issue 范围的 `mgba_printf`/交互调试器/内存编辑器。

## 运行时验证与测试接口

- `tools/gba-playtest/` 通过 libmGBA 回放 JSON 输入场景并校验确定性帧缓冲/RAM
  检查点指纹。捕获输出始终记录 ROM 来源信息（SHA-1、体积、头部标题/游戏码）；
  精确 ROM 校验要求该信息，而 behavior 策略的预期基线省略这些未使用的元数据。
  场景/指纹格式与主机测试详见其自身 `README.md`。
- `expansion-modern-boot-check` 以 `--policy behavior` 校验 `boot.json` 场景的
  第 0/60/120 帧（而非字节一致 — 现代 ROM 不与旧版 ROM 字节一致）。
  `expansion-modern-linker-check` 在此基础上增加预算漂移、地址偏移与覆盖区审计门槛。
- **这是 issue #13 已合并的完整回归测试套件，而非单场景抽检。** `tools/gba-playtest`
  现已覆盖全套确定性场景/指纹（启动、标题、新游戏、章节加载、战斗、中断/恢复、存档/读档、
  调试工具中心/子工具 — 参见其 README 的“Deterministic runtime scenario coverage (issue #13)”表）、
  支持免工具链的主机模式与真实 ROM 运行模式（`GBA_PLAYTEST_HOST_ONLY=1`，同时是当前
  `scripts/upstream_port/verify.py` 清单的第 1 项门禁，跳过实 ROM 集成测试的同时保留场景/
  结构/生成器/配置/超时/重试策略测试）、明确的人工基线刷新策略（不存在 `verify --write-baseline`
  类参数，刷新指纹必须通过经审查的 `capture -o <path>` 提交 — 参见
  `docs/issue-resolution-policy.md` 的“Baseline and fingerprint review”），以及不依赖
  proc ROM 指针的重定位无关探针。受支持的 CI 主机矩阵为 Ubuntu + `arm-none-eabi` —
  各场景完成证据详见 [`docs/zh-Hans/framework-support.md`](framework-support.md#已合并的框架契约)
  与 `reports/gba_playtest_issue13_closure.md`。

## 上游移植追踪工具

`scripts/upstream_port/`（issue #12）默认以只读方式追踪官方上游反编译仓库
（`https://github.com/laqieer/fireemblem8u.git`）的变更漂移，对未审阅提交分类，
并允许维护者显式挑选、审阅及手动应用补丁。未经显式子命令，它绝不会自动应用、合并、
提交、建分支、推送或拉取。完整参考见 [`docs/upstream-porting.md`](../upstream-porting.md)。

## 公开扩展边界

**已合并至当前源码树**（此为源码状态陈述，并非 GitHub Issue 的状态变更或关闭操作）：

- **#6 入门特性：** 四个默认关闭开关、带类型机制注册表、生成的 `ITEM_EXPANSION_CE`
  内容文本示例与危险范围 QoL。不承诺第二套注册表、持久化选项、新图像、借用原版文本或大型内容包。
- **#10 带类型 ID：** DEFAULT/ACTIVE ID 空间契约及现代版专用道具上限试点。
  角色/职业/章节/单位扩容仍不在范围内。
- **#11 调试工具：** 发布安全的注册/中心/五项有界工具与标量诊断；不包含任意内存编辑器或交互调试器。
- **#13 回归测试套件：** 确定性纯主机与真实 libmGBA 场景；Ubuntu 为 CI 主机，macOS 仅限本地支持。
- **#18 本地化：** 稳定语言/消息 ID、英文与派生伪语言目录、解析器/缓存、带校验和偏好、
  首次启动/设置界面以及运行时与预算门禁。预留语言槽位并非翻译，亦不附带受版权保护的外语文本目录。

**仅限未来的 #9 边界：** 当前不存在发布自动化、标签/更新日志契约、版本化构建产物或下游升级工具。
现有治理策略与 [`../release-migration-template.md`](../release-migration-template.md)
并非正式发布流程。

## 另请参阅

- [`docs/zh-Hans/README.md`](README.md) — 完整文档索引与学习路径。
- [`docs/zh-Hans/framework-support.md`](framework-support.md) — 主机、工具链、目标与产物矩阵。
- [`docs/zh-Hans/project-governance.md`](project-governance.md) — 贡献、安全、来源与兼容性治理。
