# 调试工具子系统（Issue #11、#125 与 #126）

🌐 [English](../debugtools.md) | [日本語](../ja/debugtools.md) | **简体中文**

本文档是针对 Issue #11 构建（并由 Issue #123–#128、#583、#584、#599 与 #610 扩展）的调试工具子系统的唯一参考文档。手动测试人员可以直接从下方的[测试人员用户指南与手册](#测试人员用户指南与手册)开始阅读；工程师与贡献者则可直接跳转至随后的[实现与 API 参考](#文件列表)。

有关 Issue #11 原始冻结检查清单的逐项映射，请参阅 `reports/debugtools_issue11_closure.md`；有关已编目索引的验证流程——包括 [`TC-DEBUGTOOLS-PROTOTYPE-003`](../test-cases/debugtools.md#tc-debugtools-prototype-003-cursor-selected-bounded-unit-inspectoreditor)、[`TC-DEBUGTOOLS-PROTOTYPE-004`](../test-cases/debugtools.md#tc-debugtools-prototype-004-preview-bounded-music-and-restore-its-owner)、[`TC-DEBUGTOOLS-USABILITY-001`](../test-cases/debugtools.md#tc-debugtools-usability-001-functional-weatherfog-titleprep-context-gating-direct-fast-boot-unitconvoyflag-usability-and-r-helpbox) 以及 [`TC-DEBUGTOOLS-DIAGNOSTICS-REFRESH-001`](../test-cases/debugtools.md#tc-debugtools-diagnostics-refresh-001-diagnostics-refresh-vram-safety-consistent-engine-proc-count-flag-prep-gatingpending-turn-banner-and-savebgm-polish)——请参阅 [`docs/test-cases/debugtools.md`](../test-cases/debugtools.md)。

## 测试人员用户指南与手册

本手册介绍如何构建调试 ROM、如何在游戏内打开并操作调试工具中心（Debug Tools Hub），以及如何在手动实机/模拟器测试期间使用每一项内置工具与诊断视图。

### 1. 构建调试 ROM 与发布 ROM

所有交互式调试功能——调试工具中心、诊断视图、存档夹具以及四阵营地图单位数值调试菜单（`EXPANSION_UNIT_STAT_DEBUG_MENU`，Issue #578 / #634 统一整合）——均在**单一统一的现代 debug 构建中默认自动启用**（`MODERN_CONFIG=debug`，补丁统一命名为 `-debug.bps`），并在**现代 release 构建中完全编译剔除**（对发布 ROM 影响为 `0` 字节）。

```bash
# Default English modern debug ROM (Debug Tools enabled)
make MODERN_CONFIG=debug

# Project / CJK example: Restoration of Grado primary debug ROM (en,ja,zh-Hans; default en — switch locale in-game, or use FE8_PROJECT_PROFILE=zh-Hans-backup for zh-Hans default)
make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=debug

# Modern release ROM (Debug Tools omitted; SELECT+R does nothing)
make MODERN_CONFIG=release
```

输出 ROM 位于 `build/expansion-modern/debug/aapcs/fireemblem8.gba`（项目构建则位于 `build/projects/<project>/<profile>/debug/aapcs/fireemblem8.gba`）。请在 mGBA 或其他 GBA 模拟器中加载该 `.gba` 文件。

### 2. 打开、导航与关闭调试中心

| 按键操作 | 生效位置 | 效果 |
| --- | --- | --- |
| **`SELECT + R`** | 标题画面（空闲时）、出击准备 `AtMenu` / `PrepMapMenu` / 查看地图、地图玩家回合（空闲时） | 打开 **调试工具** 中心（`DBGTOOLS` / `调试工具`）。在中心已打开时重复按 `SELECT + R` 会被安全忽略。 |
| **`UP` / `DOWN`** | 中心及所有子菜单 | 在各菜单行之间上下移动选择光标。 |
| **`L` / `R`** | 中心根菜单内 | 循环切换页面：**功能页 1（`1/2`）** ↔ **功能页 2（`2/2`）** ↔ **`State`（`状态`）** ↔ **`Engine`（`系统`）**（若注册了贡献者自定义动作，还会包含额外功能页）。 |
| **`R`** | 地图/出击准备子菜单内（`Weather`、`Fog`、`Unit Inspect` 及各编辑器、`Convoy Inspect`、`Flag/Chapter`、`RNG Inspect`、`Save State`、`Music Preview`） | 打开已本地化的屏幕 **帮助框（Help Box）**，说明当前高亮行的控制方式（按 `B` 关闭帮助框）。标题画面禁用。 |
| **`A`** | 中心及子菜单 | 打开所选工具、确认已预览的修改，或触发动作。 |
| **`B`** 或 **`Back`（`返回`）** | 中心及子菜单 | 取消任何未确认的预览、返回上一级，或关闭中心并干净恢复底层画面。 |

**`SELECT + R` 刻意不响应的情形：**
- 在**战斗**、**战斗动画**、**过场剧情/事件脚本**、**画面淡入淡出**、**镜头移动**、**单位移动**或**联机斗技场（Link Arena）**进行期间——请等待画面回到标题画面、出击准备界面或玩家回合的正常空闲控制状态。

### 3. 上下文可用性矩阵

调试中心始终保持内置动作的位置稳定，并将当前画面不适用的工具置灰（`MENU_DISABLED`）。在置灰行上按 `A` 会播放拒绝音效而不修改任何状态。

| 内置工具（EN / `zh-Hans`） | 中心页码 | 标题画面 | 出击准备 `AtMenu` | 出击准备 查看地图 | 地图 玩家回合 | 战斗 / 事件 |
| --- | --- | --- | --- | --- | --- | --- |
| 1. `Fast Boot: Chapter 2` / `快速启动: 第2章` | `1/2` | 可用（立即启动） | 仅标题画面接管（此处请使用 `Chapter/Skirmish`） | 仅标题画面接管（此处请使用 `Chapter/Skirmish`） | 仅标题画面接管（此处请使用 `Chapter/Skirmish`） | 不可用（中心不打开） |
| 2. `Weather` / `天气` | `1/2` | 禁用（灰色） | 禁用（灰色） | 可用 | 可用 | 不可用（中心不打开） |
| 3. `Fog` / `迷雾` | `1/2` | 禁用（灰色） | 禁用（灰色） | 可用 | 可用 | 不可用（中心不打开） |
| 4. `Chapter/Skirmish` / `章节/魔物战` | `1/2` | 可用 | 可用 | 可用 | 可用 | 不可用（中心不打开） |
| 5. `Unit Inspect` / `单位查看` | `1/2` | 禁用（灰色） | 禁用（灰色） | 可用 | 可用 | 不可用（中心不打开） |
| 6. `Convoy Inspect` / `运输队查看` | `1/2` | 禁用（灰色） | 可用 | 可用 | 可用 | 不可用（中心不打开） |
| 7. `Flag/Chapter` / `标记/章节` | `1/2` | 禁用（灰色） | 可用（仅标记可用；回合/阵营行置灰） | 可用（仅标记可用；回合/阵营行置灰） | 可用（全部行） | 不可用（中心不打开） |
| 8. `RNG Inspect` / `RNG查看` | `2/2` | 可用 | 可用 | 可用 | 可用 | 不可用（中心不打开） |
| 9. `Save State` / `保存状态` | `2/2` | 可用（易失 RAM 存档夹具加载器，若已激活则显示 `Save Blocked`） | 可用（只读状态 / `Save Blocked` 横幅） | 可用（只读状态 / `Save Blocked` 横幅） | 可用（只读状态 / `Save Blocked` 横幅） | 不可用（中心不打开） |
| 10. `Music Preview` / `BGM查看` | `2/2` | 可用 | 可用 | 可用 | 可用 | 不可用（中心不打开） |
| 11. `Unit Stat Editor` / `能力编辑器` | `2/2` | 禁用（灰色） | 禁用（灰色） | 禁用（灰色） | 可用（地图中也可直接按 `SELECT + A`） | 不可用（中心不打开） |
| 12. `Face Viewer` / `头像查看` | `2/2` | 可用 | 可用 | 可用 | 可用 | 不可用（中心不打开） |
| 13. `Clear Chapter` / `直接过关` | `2/2` | 禁用（灰色） | 禁用（灰色） | 禁用（灰色） | 可用（地图菜单中 `End` 上方也提供 `Clear` / `过关` 入口） | 不可用（中心不打开） |
| `State` / `状态` 与 `Engine` / `系统` | `L` / `R` | 可用（仅公共 + RNG 字段；地图/单位显示 `<Field> N/A`） | 可用（含地图字段；空地格上单位显示 `<Field> N/A`） | 可用（完整地图 + 光标处单位） | 可用（完整地图 + 光标处单位） | 不可用（中心不打开） |

### 4. 内置工具参考

#### 1. `Fast Boot: Chapter 2` (`快速启动: 第2章`)
- **功能：** 在**标题画面**下，直接跳过大地图教学与章前开场剧情，立即进入第 2 章战斗地图（`LGAMECTRL_EXEC_BM_EXT`）。
- **操作：** 在标题画面的调试中心按 **`A`** 即可立即启动。
- **上下文说明：** 待启动标志仅由 `Title_IDLE` / `GameControl_PostIntro` 消费。在出击准备或地图画面选择此行不会立即跳转（且会使待启动标志保持挂起直至稍后返回标题画面）；若需在出击准备或地图画面直接切换章节，请改用工具 #4（**`Chapter/Skirmish`**）。
- **存档安全：** 跳转期间会抑制启动时的自动中断存档与音乐鉴赏室 SRAM 写入，确保你现有的存档文件不受影响。

#### 2. `Weather` (`天气`)
- **功能：** 实时预览并应用 GBA 地图全部 7 种天气效果（`Clear`、`Sand`、`Snow`、`Flurry`、`Rain`、`Night`、`Lave`［原版 FE8 `MSG_6B7` 中对 Lava 的原始字面拼写］ / `晴朗`、`沙暴`、`雪`、`风雪`、`雨`、`夜晚`、`熔岩`）。
- **操作：**
  - **`LEFT` / `RIGHT`**：循环切换全部 7 种天气并立即实时生效。
  - **`A`**：重新应用当前显示的天气（停留在天气子菜单内）。
  - **`R`**：打开帮助框。
  - **`B`**：保持当前显示的天气生效并返回调试中心。
- **可用范围：** 仅限地图玩家回合与出击准备查看地图（标题画面与出击准备 `AtMenu` 中置灰）。

#### 3. `Fog` (`迷雾`)
- **功能：** 开关战争迷雾并调整视野范围（`0` = `OFF` / `关`，`1`–`8` = `ON <N>` / `开 <N>`），并支持在原本没有迷雾的章节中主动开启迷雾。
- **操作：**
  - **`LEFT` / `RIGHT`**：步进调整视野范围（`0` ↔ `1..8`；在 `0` 时按 `RIGHT` 会直接跳至本章节默认迷雾视野，非迷雾章则跳至 `3`）。
  - **`A`**：在 `OFF`（`0`）与默认迷雾（`3` 或章节初始迷雾视野）之间直接切换。
  - **`R`**：打开帮助框。
  - **`B`**：返回调试中心。
- **可用范围：** 仅限地图玩家回合与出击准备查看地图（在标题画面与出击准备 `AtMenu` 置灰，防止标题/出击准备背景被涂黑）。

#### 4. `Chapter/Skirmish` (`章节/魔物战`)
- **功能：** 直接跳转至从当前生效 ROM 的章节元数据中发现的任意主线章节或魔物遭遇战（支持艾瑞珂/伊弗列姆双路线及自定义项目的专属章节列表）。
- **操作：**
  - **`LEFT` / `RIGHT`**：在可用章节与遭遇战目标之间循环切换。
  - **`A`**：直接启动进入所选目标。
  - **`L + A`**（在第 4 章按住 `L` 同时按 `A`）：走兼容路径以经过并进入第 4 章出击准备界面。
  - **`B`**：取消并返回调试中心。
- **存档安全：** 仅在 RAM 中创建临时章节状态，并抑制启动时的自动 SRAM 写入。

#### 5. `Unit Inspect` (`单位查看`)
- **如何指定单位：** 在按 `SELECT + R` 之前，先将地图光标直接移动到任意单位（蓝、红或绿方）上。在空地格上打开 `Unit Inspect` 会显示 `UNIT N/A`（`无单位`）状态行并安全拒绝。
- **根菜单布局：**
  - 顶部横幅：`<Unit Name> <curHP>/<maxHP>`
  - 第 0–1 行（只读）：本地化的 **`Unit`**（`人物`）名称与 **`Class`**（`职业`）名称。光标自动停留在第 2 行。
  - 第 2 行 — **`Confirm Heal to Full`**（`完全恢复`）：按 **`A`** 立即将当前 HP 恢复至最大 HP 并刷新地图。
  - 第 3 行 — **`Edit HP`**（`编辑生命`）：打开当前 HP 编辑器（范围 `1` 至当前最大 HP）。
  - 第 4 行 — **`Edit Stats`**（`编辑能力`）：打开 `Max HP`、`Power`、`Skill`、`Speed`、`Defense`、`Resistance` 与 `Luck` 的有界编辑器（受该单位职业上限钳制）。
  - 第 5 行 — **`Edit AI`**（`编辑AI`）：调整 `AI A`（`AI1`）与 `AI B`（`AI2`）的数值 ID，并在每个数值旁显示简洁的预设标签（例如 `0 AtkRng` / `0 范围攻击`、`0 Pursue` / `0 主动追击`、`3 Stay` / `3 原地待命`）。
  - 第 6 行 — **`Confirm Clear Status`**（`清除状态`）：显示当前异常状态与剩余回合数（例如 `Poison 5` / `中毒 5`，健康时为 `--`）；按 **`A`** 清除任意可清除的异常状态（`Poison`、`Sleep`、`Silence`、`Berserk`、`Petrify` 等）。当单位没有可清除状态时置灰禁用。
  - 第 7 行 — **`Back`**（`返回`）：返回调试中心。
- **在 `Edit HP`、`Edit Stats` 与 `Edit AI` 内部：**
  - **`LEFT` / `RIGHT`**：预览 `-1` / `+1`，尚未真正修改单位数据。
  - **`A`**：将当前高亮字段的预览值提交写入单位。
  - **`R`**：打开帮助框。
  - **`B`**：放弃未确认的预览并返回 `Unit Inspect`。
- **可用范围：** 仅限地图玩家回合与出击准备查看地图（标题画面与出击准备 `AtMenu` 中置灰）。注：如果你需要面向全部四个阵营的全屏战斗/数值平衡编辑器，请参阅独立的可选功能 [`docs/unit_stat_debug_menu.md`](../unit_stat_debug_menu.md)（`EXPANSION_UNIT_STAT_DEBUG_MENU=1`）。

#### 6. `Convoy Inspect` (`运输队查看`)
- **功能：** 显示运输队容量占用（`CONVOY <used>/100` / `运输队 <used>/100`），允许以满耐久添加任意有效道具，并可浏览当前存放在运输队中的全部道具。
- **操作：**
  - 第 0 行 — **`+<ID> <Item Name>`**：按 **`LEFT` / `RIGHT`** 逐个切换有效道具 ID（`1..ITEM_ID_CONFIGURED_CAP`，包含入门/扩展道具；默认为伤药 `+6C`），按 **`L`** 向前快进 `+10` 个有效道具，按 **`A`** 向运输队添加 1 个满耐久道具（若运输队已达 `100/100` 满员，则记日志并安全空操作）。
  - 第 1 行 — **`View`**（`查看`）：为空时显示 `View: Empty`（`查看: 空`），有道具时显示 `<slot>/<count> <Item Name>(<uses>)`。光标停在第 1 行时按 **`LEFT` / `RIGHT`** 即可在不修改任何数据的情况下浏览全部已占用槽位。
  - **`R`**：打开第 0 行或第 1 行的帮助框。
  - **`B`** / **`Back`**：返回调试中心。
- **可用范围：** 地图玩家回合、出击准备 `AtMenu` 与出击准备查看地图（标题画面置灰）。

#### 7. `Flag/Chapter` (`标记/章节`)
- **功能：** 查看并切换章节事件标记，以及预约在下一回合边界生效的临时回合数或红/绿阵营控制覆盖。
- **顶部横幅：**
  - 常规状态：`C<chapter> T<turn> R:<mode> G:<mode>`（例如 `C2 T1 R:CPU G:CPU` / `C2 T1 R:电脑 G:电脑`）。
  - 已预约回合覆盖时：`C<chapter> T<current>><target>`（例如 `C2 T1>2`），同时对应的回合行高亮为绿色。
- **操作：**
  - 第 0 行 — **`FLAG <id>:ON/OFF`**（`标记 <id>:开/关`）：默认选中临时标记 `39`。按 **`LEFT` / `RIGHT`** 选择任意有效章节标记 ID（`1` 到 `GetChapterFlagBitsSize()*8 - 1`，通常为 `1..39`），按 **`A`** 切换 `ON` / `OFF`。
  - 第 1–2 行 — **`Apply Turn +1`** / **`Apply Turn -1`**（`回合数 +1` / `回合数 -1`）：预约一个**下一阶段边界**生效的回合数覆盖（`current + 1` 或 `current - 1`）。它会在下次阶段切换（玩家回合结束）时生效，并自动保持持久中断存档与章节统计回合数干净一致。
  - 第 3–6 行 — **`Apply R CPU`**、**`Apply R Block`**、**`Apply G CPU`**、**`Apply G Block`**（`红军:电脑控制`、`红军:禁止行动`、`绿军:电脑控制`、`绿军:禁止行动`）：以绿色高亮当前生效或已预约的模式。选择 `Block` 会在该阵营即将到来的阶段跳过其 AI 行动（地形机关仍照常结算），随后自动恢复正常 AI。
  - **`R`**：打开当前高亮行的帮助框。
  - **`B`** / **`Back`**：不预约任何覆盖直接返回调试中心。
- **务必记住的重要规则：**
  - **同一时间只能挂起 1 条阶段控制覆盖请求。** 若你已预约 `Apply Turn +1`（`C2 T1>2`），继续点击 `Apply R Block` 或 `Apply Turn +1` 将被拒绝，直到下一次阶段切换消费掉挂起请求。
  - **第 1–6 行仅限地图玩家回合：** 在出击准备界面（`AtMenu` 或查看地图）中，第 1–6 行会置灰（`MENU_DISABLED`），仅第 0 行（`FLAG`）保持可用。

#### 8. `RNG Inspect` (`RNG查看`)
- **功能：** 在顶部横幅采样显示当前首个 RNG 种子字（`RNG SEED <XXXX>` / `随机种子 <XXXX>`），并允许将 RNG 重置为确定性调试种子（`0x1EE7C0DE`）。
- **操作：** 在 **`Confirm Reseed`**（`重设随机数`）上按 **`A`** 立即重设种子，按 **`R`** 查看帮助框，或按 **`B`** / **`Back`** 取消而不改变 RNG 状态。

#### 9. `Save State` (`保存状态`)
- **在地图与出击准备界面（只读检查器）：**
  - 正常时顶部横幅显示 `Title Only (S:<N>)` / `仅标题画面 (S:<N>)`；当易失 RAM 存档夹具正在生效并拦截 SRAM 写入时显示 `Save Blocked` / `禁止保存`。仅提供 **`Back`**（`返回`）以及用于帮助框的 **`R`**，绝不写入 SRAM。
  - `<N>` 状态码对应 `enum SaveCompatState`（`include/save_format.h`）：`0` = 空/已擦除 SRAM，`1` = 旧版/原版存档（无扩展元数据），`2` = 头部损坏，`3` = 元数据损坏，`4` = 当前兼容构建，`5` = 可迁移的旧格式，`6` = 不受支持的新格式，`7` = 配置不兼容纪元。
- **在标题画面（易失 RAM 夹具加载器）：**
  - 允许仅在**易失 RAM**中测试任意现有 SRAM 存档槽（`Game 0`、`Game 1`、`Game 2` 或 `Suspend` / `最新中断`），并强制阻断 SRAM 写入，确保真实 `.sav` 文件永不被改动：
    1. 选择源槽位（`Game 0`–`Game 2` 或 `Suspend`）。
    2. 预览界面的可选覆盖项：在 **`Clears:`**（`通关次数:`）按 **`A`** 循环切换 `0..12`，或在 **`Name:`**（`军师名:`）按 **`A`** 切换 `Fixture`（`测试`）与 `Keep`（`保留`）。
    3. 选择 **`Arm RAM`**（`准备临时数据`）。
    4. 在最终确认界面按住 **`L + R`** 并于 **`Run RAM`**（`从RAM继续`）上按 **`A`** 启动易失副本（单独按 `A` 会作为安全保护被刻意拒绝）。
    5. 软复位（`A + B + START + SELECT`）或重启即可清除易失夹具并重新允许正常存档。完整契约细节见 [`docs/debug_save_fixtures.md`](../debug_save_fixtures.md)。

#### 10. `Music Preview` (`BGM查看`)
- **功能：** 浏览并试听音乐鉴赏室目录中的曲目，关闭时自动恢复先前的 BGM（或静音）。
- **顶部横幅：** `BGM <index>/<total> (#<hex song ID>)`，随浏览实时更新。
- **操作：**
  - **`LEFT` / `RIGHT`**：循环切换音乐鉴赏室中的有效曲目。
  - **`A`**：在不关闭菜单的情况下开始试听当前显示的曲目。
  - **`R`**：打开帮助框。
  - **`B`** / **`Back`**：停止试听、恢复先前曲目并返回调试中心。

#### 11. `Unit Stat Editor` (`能力编辑器` / `能力エディタ`)
- **功能：** 干净关闭调试中心并打开统一的四阵营（蓝/红/绿/4P）全屏 RAM 单位能力编辑器（[`docs/unit_stat_debug_menu.md`](../unit_stat_debug_menu.md)）；在地图玩家回合中也可直接按 **`SELECT + A`** 快捷打开。
- **可用范围：** 仅限启用 `EXPANSION_UNIT_STAT_DEBUG_MENU=1` 时的地图玩家回合（所有 `MODERN_CONFIG=debug` 统一调试构建默认开启；在标题画面、出击准备界面或显式指定 `EXPANSION_UNIT_STAT_DEBUG_MENU=0` 时置灰禁用）。

#### 12. `Face Viewer` (`头像查看` / `顔グラ表示`)
- **功能：** 通过引擎原生的 `StartFace`、`FaceMouth` 与 `FaceBlink` 进程，实时预览所有有效的 96×80 角色头像（自动跳过职业卡）及其眨眼与说话口型动画，不修改任何游戏状态或 SRAM（[`TC-DEBUGTOOLS-FACE-VIEWER-001`](../test-cases/debugtools.md#tc-debugtools-face-viewer-001-browse-full-96x80-portraits-with-live-eye-blink-and-talking-mouth-animation)）。
- **操作：**
  - **`LEFT` / `RIGHT`**：按 `-1` / `+1` 循环切换有效完整头像。
  - **`L` / `R`**：按 `-10` / `+10` 快速跳转头像。
  - **`A`**：循环切换口型模式（`Talk`、`Smile+T`、`Closed`、`Smile`）。
  - **`UP` / `DOWN`**：循环切换眼部模式（`Auto`、`Open`、`Half`、`Closed`、`Wink`）。
  - **`START`**：立即触发一次眨眼（在 `Wink` 模式下触发单眼眨眼）。
  - **`SELECT`**：切换水平翻转（`Normal` / `Flipped`）。
  - **`B`**：退出头像查看器，精确恢复 `PAL_OBJ(8)` 与显示控制位并返回调试中心第 2 页。
- **可用范围：** 所有 `MODERN_CONFIG=debug` 构建中的标题画面、出击准备界面与地图玩家回合（`MODERN_CONFIG=release` 与归档构建完全编译剔除，零 SRAM 影响）。

#### 13. `Clear Chapter` (`直接过关` / `章クリア`) 与地图菜单 `过关` (`Clear` / `クリア`)
- **功能：** 立即满足本关胜利标志（`EVFLAG_WIN` + `EVFLAG_HIDE_BLINKING_ICON`）并通过 `CallEndEvent()` 进入关卡真正的过关结局事件（主线/迷宫执行 `endingSceneEvents`，魔物遭遇战执行 `EventScr_SkirmishCommonEnd`），方便手工测试剧情时直接查看每关结局对话、章末选项与下一章衔接，无需逐关手动打完战斗（[`TC-DEBUGTOOLS-WIN-CHAPTER-001`](../test-cases/debugtools.md#tc-debugtools-win-chapter-001-one-click-chapter-victory-from-map-menu-and-debug-tools-hub)）。
- **入口与操作：**
  - **地图菜单（玩家回合在空地格或已待机单位上按 `A`）：** 选中位于结束（`End`）正上方的 **`Clear`**（`过关` / `クリア`），按 **`R`** 可查看本地化帮助说明，按 **`A`** 立即触发胜利并进入过关事件。若在遭遇战/迷宫中其他地图菜单项已占满 GBA 20 图块屏幕上限（9 行，例如同时启用危险范围 + 托管冲锋 + 图鉴），地图菜单项会自动让位避免底部裁切，此时可通过下方的调试中心入口触发。
  - **调试中心（`SELECT + R` → 第 2 页 → 第 6 行）：** 选中 **`Clear Chapter`**（`直接过关` / `章クリア`）并按 **`A`**，干净关闭调试中心后执行同一胜利流程。
- **项目扩展钩子：** 框架核心在 `SetFlag(EVFLAG_WIN)` / `CallEndEvent()` 之前提供弱符号钩子 `int DebugTools_PrepareChapterVictory(int chapterIndex)`。结局脚本自带额外前置校验的下游战役（如 Restoration of Grado 的第 11 章粮车送达与第 15 章使节护送校验）可通过强符号覆写先置好前置条件，再进入真正的胜利结局事件。
- **可用范围：** 仅限处于地图蓝方玩家回合且无事件运行时（标题画面、出击准备界面、联机竞技场、敌/友军回合均禁用或隐藏）。在 `MODERN_CONFIG=release` 与归档构建中完全编译剔除（发布/归档 `0` 字节影响，不改动存档格式）。

### 5. 诊断视图：`State` (`状态`) 与 `Engine` (`系统`)

在调试中心根菜单内按 **`L`** 或 **`R`** 可切换至两个只读实时诊断页面。光标默认停留在 **`Refresh`**（`更新`）上，可随时按 **`A`** 重新采样，或按 **`B`** / **`Back`**（`返回`）退出。

- **`State`（`状态`）各行：**
  - 第 0 行：`CTX <TITLE|MAP|PREP> CLK <frames>`（`场景 … 时钟 …`）
  - 第 1 行：`CH <id> T <turn> <PLAYER|ENEMY|NPC>`（标题画面显示 `CH N/A` / `章节 不可用`）
  - 第 2 行：`W <weather> F <fog> XY <x>,<y>`（标题画面显示 `W N/A` / `天气 不可用`）
  - 第 3 行：`U <slot> C <charId> J <classId>`（光标不在单位上时显示 `U N/A` / `单位 不可用`）
  - 第 4 行：`HP <cur>/<max>`（光标不在单位上时显示 `HP N/A` / `生命 不可用`）
  - 第 5 行：`RNG <w0> <w1> <w2>`（以十六进制显示全部三个 16 位 RNG 状态字）
- **`Engine`（`系统`）各行：**
  - 第 0 行：`PROC <live proc count> EVENT <0|1>`（`进程 … 事件 …`）
  - 第 1 行：`ACT <registered actions> LOG <retained>/8`（`操作 … 日志 …`）
  - 第 2 行：`WRITES <total log events>`（`写入 …`）
  - 第 3 行：`LAST LOG <event code>`（`末日志 …`）
  - 第 4 行：`ASSERT <non-fatal assert count>`（`断言 …`）
  - 第 5 行：`LAST ASSERT <assert code>`（`末断言 …`）

### 6. 快速故障排查与常见问题

- **为什么按了 `Apply Turn +1` 后回合数没有立刻变化？**
  回合数与阵营覆盖属于**下一阶段边界**请求（`TC-DEBUGTOOLS-PROTOTYPE-002`）。重新打开 `Flag/Chapter` 确认横幅显示 `C<ch> T<cur>><target>` 且该行为绿色，随后结束玩家回合（`End` / `结束`）即可生效。请注意，如果在第 1 回合预约 `Turn +1`（`T1>2`），红/绿军将在第 2 回合行动，而随后自然的绿→蓝阶段切换会再推进至第 3 回合。
- **为什么点击 `Apply Turn +1` 后再点 `Apply R Block` 会发出蜂鸣声并被拒绝？**
  同一时间只能排队 1 条阶段控制请求；请等挂起的回合覆盖在阶段切换时执行完毕，再预约阵营阻断。
- **为什么在地图上 `Save State` 显示 `Title Only (S:4)`？**
  加载易失 RAM 存档夹具仅在标题画面安全。在地图/出击准备画面下，`Save State` 仍会以只读方式检查你当前生效的 SRAM 兼容性代码 `(S:<N>)`。
- **为什么在自定义项目章节中用 `Convoy Inspect` 添加道具后，游戏里仍然没有 `Supply` / `Convoy` 指令？**
  `Convoy Inspect` 直接向引擎的运输队数组添加道具，但下游项目（例如 Restoration of Grado 第 1 章）可能会刻意将游戏内的运输队指令锁定到后续章节才开放。你始终可以通过 `Convoy Inspect` 内的第 1 行（`View`）确认已存入的道具。
- **面向全阵营的全屏单位数值平衡菜单在哪里？**
  那是另一个需要显式开启的编译开关（`EXPANSION_UNIT_STAT_DEBUG_MENU=1`，从实时地图菜单打开）；详见 [`docs/unit_stat_debug_menu.md`](../unit_stat_debug_menu.md)。

---

## 文件列表

| 文件 | 职责 |
| --- | --- |
| `include/expansion_debugtools.h` | 公共契约：配置门控、标题/地图/出击准备快捷键掩码与编译期冲突保护、注册 API、待处理请求/启动期抑制 API、`struct DebugToolsProbe` |
| `src/debugtools_registry.c` | 注册表存储、调试中心菜单构建与诊断、标题/地图/出击准备快捷键检测、`gDebugToolsProbe` |
| `src/debugtools_launcher.c` | 内置“Fast Boot: Chapter 2”动作、启动期抑制观察者以及源码兼容的第 4 章初始化别名 |
| `src/debugtools_selector.c` | 内置 ID-4 章节/遭遇战子菜单、源自元数据的目标枚举、带类型一次性请求以及延迟的实时地图/出击准备 GameControl 移交 |
| `src/debugtools_actions.c`（切片 2 + Issue #599） | 内置天气/迷雾动作：自包含的有界单项子菜单，直接调用 `SetWeather()` 与 `UpdateMapViewWithFog()`，带上下文守卫与 `R` 键帮助框（不依赖 `ProcScr_DebugMonitor`；`src/bmdebug.c` 保持不动） |
| `src/titlescreen.c` | 标题画面快捷键调用点（`Title_IDLE`）；亦在调试中心 MenuProc 关闭后、延迟分配器清理释放会话所有权前检测待启动请求 |
| `src/playerphase.c`（切片 2） | 地图阶段快捷键调用点：`PlayerPhase_MainIdle` 在首条语句中调用 `DebugTools_MapHotkeyCheck()`，且在中心打开时立即返回 |
| `src/prep_menuproc.c`（Issue #583） | 主出击准备菜单/准备地图菜单快捷键调用点：`PrepMenu_CtrlLoop` 在顶部防范活动中心，在空闲时（`!proc->do_help && !CheckInLinkArena() && (gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN)`）先于裸 `R`/`A`/`B`/`START` 处理调用 `DebugTools_PrepHotkeyCheck()`，并在中心关闭后干净重绘 `AtMenu` / `PrepMapMenu` |
| `src/prep_sallycursor.c`（切片 2） | 出击准备查看地图快捷键调用点：`PrepScreenProc_MapIdle` 防范活动中心、调用 `DebugTools_PrepHotkeyCheck()`，并在中心打开时立即返回 |
| `src/gamecontrol.c` | `GameControl_PostIntro` 严格一次性消费挂起请求并执行实际的确定性启动 |
| `src/bm.c`、`src/playerphase.c`、`src/soundwrapper.c` | 针对每阶段自动中断存档调用（`BmMain_SuspendBeforePhase`、`PlayerPhase_Suspend`）与音乐鉴赏室解锁写入（`UnlockSoundRoomSong`）的窄范围一次性启动期抑制守卫 |
| `tools/gba-playtest/scenarios/debugtools-hub-modern-{debug,release}.json` | 切片 1 标题中心 playtest 场景（输入脚本与探针预期） |
| `tools/gba-playtest/scenarios/debugtools-map-hub-modern-debug.json`（切片 2） | 实时地图阶段中心场景：在真实可交互的第 2 章地图上使用地图掩码打开中心，依次操作天气与迷雾，并证明关闭中心后地图仍可正常交互 |
| `tools/gba-playtest/scenarios/debugtools-{map,prep}-hub-modern-release.json`（切片 2） | 发布镜像场景，在实时开场大地图上证明两项新快捷键均已编译剔除（`gDebugToolsProbe` 全程保持全零）— 仅使用语义化的 `gPlaySt`/光标进度探针，无帧缓冲预言机 |
| `tools/gba-playtest/fingerprints/debugtools-{hub,map-hub,prep-hub}-modern-{debug,release}.json` | 上述场景捕获的指纹文件 |
| `src/debugtools_diag.c`（收尾） | 诊断基础：有界日志环形缓冲（`DebugTools_LogEvent`/`GetLogEntry`/`GetLogCount`）与非致命断言记录（`DEBUGTOOLS_ASSERT`/`DebugTools_RecordAssertFailure`） |
| `src/debugtools_tools.c`（收尾 + Issue #125/#128） | 五项有界校验工具。Unit Inspect 解析实时光标目标并暴露带类型的 HP/能力/AI/状态编辑；Convoy Inspect、Flag/Chapter 与 RNG Inspect 保留 Issue #11 契约；Save State 仅追加隔离的标题专属易失夹具流程 |
| `src/gamecontrol.c`（Issue #123） | `GameControl_PostIntro` 消费经校验的带类型选择器请求，仅创建临时章节/遭遇战状态、武装启动期写入抑制，并根据请求来源选择直达路径或显式第 4 章兼容路径 |
| `tools/gba-playtest/scenarios/debugtools-selector-{chapter,skirmish}-modern-debug.json` | 标题起点第 4 章与实时地图起点第 4 章遭遇战路线，包含严格一次请求/消费/移交、可交互目的地以及前后字节完全一致的 SRAM 哈希 |
| `tools/gba-playtest/scenarios/debugtools-selector-modern-release.json` | 完全相同输入的发布镜像，证明选择器/动作/请求/移交行为与私有选择器状态符号均已省略，同时未改动的现代 release 调试工具探针保持全零 |
| `src/debugtools_music.c`（Issue #126） | 内置 ID 10：权威曲目导航、本地化曲名、单一带类型试听所有者、精确恢复、遥测与强制清理 |
| `tools/gba-playtest/scenarios/debugtools-ch4-prep-positive-modern-debug.json`（收尾 + Issue #583） | 实时出击准备界面到达（仅限 debug）：驱动第 4 章大地图行进与真实 `PREP` 指令分别抵达实时主出击准备菜单（`AtMenu` / `PrepMenu_CtrlLoop`）与实时出击准备查看地图（`PrepScreenProc_MapIdle`），在两处均触发统一 `SELECT+R` 准备快捷键；证明 `prepScreenObservedCount` 为 `0->1->2->3->4`、幂等重入、`gBmSt.lock` 为 `2->3->2->1`，且全程保持 `PLAY_FLAG_PREPSCREEN`。门禁：`expansion-modern-debugtools-prep-check` 的 DEBUG 分支 |
| `tools/gba-playtest/tests/test_debugtools_registry.py` + `tools/gba-playtest/tests/c/*.c` | 主机测试（见下文“主机测试”） |

本功能刻意**不修改** `src/bmdebug.c`、`src/uidebug.c` 或 `src/menu_def.c` — 这些休眠工具保持不可达状态，而 `src/debugtools_actions.c`（已由 Issue #599 更新）、`src/debugtools_diag.c` 与 `src/debugtools_tools.c` 仅调用现有引擎辅助函数（`SetWeather`、`UpdateMapViewWithFog`、`SetUnitHp`、`UnitCheckStatCaps`、`ChangeUnitAi`、`SetUnitStatus`、`AddItemToConvoy`、`SetFlag`/`ClearFlag`、`SetLCGRNValue`、`ClassifySramSaveCompat` 等 — 见下文“五项有界校验工具”）。

## 配置门控

`FE8_EXPANSION_DEBUGTOOLS_ENABLED` 严格沿用 Issue #8 的 `FE8_EXPANSION_DEBUG`/`NDEBUG` 约定：

```c
#ifndef FE8_EXPANSION_DEBUGTOOLS_ENABLED
#define FE8_EXPANSION_DEBUGTOOLS_ENABLED FE8_EXPANSION_DEBUG
#endif
```

- 受支持的现代 **debug** 构建（`MODERN_CONFIG=debug`、无 `-DNDEBUG`、`FE8_EXPANSION_DEBUG=1`）默认启用本子系统。
- 受支持的现代 **release** 构建（`MODERN_CONFIG=release`、含 `-DNDEBUG`、`FE8_EXPANSION_DEBUG=0`）默认禁用本子系统：`src/debugtools_registry.c`/`src/debugtools_launcher.c`/`src/debugtools_music.c` 中的每个函数均在 `#else /* !FE8_EXPANSION_DEBUGTOOLS_ENABLED */` 下编译为极简的禁用结果桩，而中心菜单表（`gDebugToolsHubMenuDef`）、全部中心内部 static 函数以及启动器的动作实现体不仅运行时不可达，而且**根本不会进入链接产物**。这一点已通过对链接后 release ELF 运行 `nm`（不存在任何 `DebugToolsHub_*`/`gDebugToolsHubMenuDef`/`DebugToolsLauncher_*`/`DebugToolsMusic_*`/带类型试听所有者与临时音频辅助/选择器符号）以及等价的主机编译检查（`test_registry_disabled_path_behavior_and_symbol_omission`）加以证实。
- 归档 agbcc 路径在 `FE8_ARCHIVAL_BUILD` 下排除受支持子系统；Issue #123、#125 与 #126 不对归档路径引入任何运行时行为或字节匹配要求。

`gDebugToolsProbe`（见下文“Playtest 探针面”）是唯一例外：它在现代 debug 与 release 构建中始终参与链接，从而允许 release 场景断言其在整次运行中保持全零。

## 注册 API

本接口适配现有的 `MenuProc`/`MenuItemDef` 引擎（`include/uimenu.h`、`src/uimenu.c`），而非将其替换：

- `MENU_ITEM_MAX` 为 11，且 `StartMenuCore` 向 `MenuProc::menuItems` 追加条目时**不做边界检查** — 写入第 12 个活动条目将破坏相邻的 `MenuProc` 字段。在 20 图块高（`160px`）的 GBA 屏幕上，每个调试工具菜单窗口都从 `rect.y = 2` 开始，紧接位于第 `0..1` 行的专用不透明 2 图块状态横幅之下（`header_bottom_tile = 1 <
  item0_top_tile = 3`），因此每个中心页面最多只渲染 `DEBUGTOOLS_HUB_PAGE_ACTION_MAX`（7）个动作加 Back/Exit（共 8 个活动行 -> 18 图块，占第 `2..19` 行），在确保零标题重叠与零纵向溢出的同时，在 11 个活动槽中保留 3 个安全余量。内置 1–7 占据第 1 页，内置 8–13 占据第 2 页，贡献者动作（存在时）占据第 3、4 页；按 `R`（下一页）或 `L`（上一页）可在动作页与紧凑的 6 行 State/Engine 诊断页之间循环。`ProcessMenuSelectInput()` 刻意忽略 `onRPress` 的返回值，且 `Menu_OnIdle()` 在该回调之后仍会继续使用当前 `MenuProc`。因此调试中心在 `onRPress`/`onIdle` 中仅记录目标页、调度其切换 Proc 并冻结输入；待当前分发调用返回后，切换 Proc 的前导 yield 抵达安全点，随后结束旧菜单、清空所拥有的 `18x20` `BG0`/`BG1` 区域并启动下一页。绝不会在 `onRPress` 中同步调用 `EndMenu()`。
- 贡献者仅通过 `DebugTools_RegisterAction()` 注册 — 绝不直接编辑引擎所有的 `const MenuItemDef` 表。每次打开调试中心时，都会根据当前注册表页面重建位于 RAM 中的 `MenuItemDef` 适配器（`sHubMenuItemDefs`，大小为 `DEBUGTOOLS_HUB_MENU_SLOTS = 11`）。内置动作、Back/Confirm 行、传输进度与状态诊断通过稳定扩展消息 ID 解析 `en`/`ja`/`zh-Hans` 文本；CJK 诊断则使用支持 UTF-8 的系统文本渲染器。ID 1–13 为保留内置身份，只能通过私有内置注册路径进入，从而杜绝贡献者可控 ID 选中本地化标签查表路径。贡献者 ID 被显式限定在 14–65535，并保留原有的原始字符串 ABI 与渲染路径。
- 每次重建前都会将数组完全清零，因此首个未使用槽位（及其后全部槽位）均表现为全零的 `MenuItemsEnd` — 这正是终止 `StartMenuCore` 扫描循环的哨兵。保留的 Back 条目始终紧跟在该页最后一个可见动作之后，终止符位于 Back 的下一槽位。
- 存储由两块固定大小的 EWRAM 数组构成：13 个不可变身份内置槽（`DEBUGTOOLS_BUILTIN_ACTION_MAX`）与 9 个公共贡献者槽（`DEBUGTOOLS_CONTRIBUTOR_ACTION_MAX`）。`DEBUGTOOLS_ACTION_MAX` 为二者合计的自省容量（22）。新增的贡献者/页面状态链接在既有 EWRAM 布局末尾，因此公共探针与后续运行时状态保持既有地址不变。全程无堆分配。
- 内置存储按 ID 索引：ID `N` 始终占据槽位 `N-1`。自省按 ID 升序扫描稀疏槽位，因此无论先调用哪个公共内置初始化函数（`DebugTools_RegisterBuiltinActions`、`DebugTools_RegisterWeatherFogActions`、`DebugTools_RegisterChapter4PrepAction`、`DebugTools_RegisterExtendedToolActions`、`DebugTools_RegisterMusicPreviewAction`、`DebugTools_RegisterFaceViewerAction` 或 `DebugTools_RegisterWinChapterAction`），内置项都始终保持 1–13 的 ID/菜单顺序。Weather 与 Fog 因而固定保持在中心第 1、2 行索引。重复调用任意初始化函数都是成功的空操作，保留当前计数、结果、标签与回调。贡献者条目按仅追加注册顺序排列在独立页面中。

### 结果码

`DebugTools_RegisterAction()` 始终返回 `enum DebugToolsResult` 之一，绝不静默吞掉注册失败：

| 结果码 | 含义 |
| --- | --- |
| `DEBUGTOOLS_OK` | 注册成功 |
| `DEBUGTOOLS_ERR_DISABLED` | 子系统已编译剔除（release 构建） |
| `DEBUGTOOLS_ERR_INVALID_ACTION` | 动作指针、`label` 或 `onSelected` 为 `NULL` |
| `DEBUGTOOLS_ERR_DUPLICATE` | `id` 或 `label` 已被注册 |
| `DEBUGTOOLS_ERR_CAPACITY_FULL` | 9 槽贡献者存储（或私有内置存储）已满 |
| `DEBUGTOOLS_ERR_ALREADY_ACTIVE` | 中心已打开时再次调用 `DebugTools_OpenHub()` |
| `DEBUGTOOLS_ERR_ID_INVALID`（收尾） | `action->id == 0`（保留/疑似未初始化哨兵值；所有内置动作均使用 ID 1–13） |
| `DEBUGTOOLS_ERR_LABEL_INVALID`（收尾） | `label` 为空（`""`）或超过 `DEBUGTOOLS_LABEL_MAX_LENGTH`（24） |
| `DEBUGTOOLS_ERR_ID_RESERVED` | 公共贡献者试图占用内置 ID 1–13；有效贡献者 ID 为 14–65535 |
| `DEBUGTOOLS_ERR_TEXT_CAPACITY` | 当前活动字体无法容纳单次最大中心/状态文本分配 |

收尾阶段新增的全部结果码均追加在 `enum DebugToolsResult` **末尾**，确保既有命名值全部保留原整数编码 — 多个场景 JSON 文件直接按原始整数探测 `gDebugToolsProbe.lastRegisterResult`，因此严禁重新编号任何已有值。标签校验除存储指针本身外不复制或持有任何字节（`src/debugtools_registry.c` 中的 `sContributorActions[sContributorActionCount] = *action` 仍仅保存指针）— 贡献者需自行保证传入具有静态/持久存储期的标签（代码库内所有动作均使用普通 C 字符串字面量，天然满足）；长度上限属于渲染/策略契约，而非 C89 可在运行时检查的生命期校验。两项新结果码的主机执行实证（含精确边界：恰好 `DEBUGTOOLS_LABEL_MAX_LENGTH` 字符的标签被接受，多 1 个字符即拒绝）见 `tools/gba-playtest/tests/c/debugtools_registry_label_validation_driver.c`。

`DebugTools_GetLastRegistrationResult()` 始终镜像最近一次调用结果；`gDebugToolsProbe.lastRegisterResult` 同步镜像同一数值供 playtest 探针读取。

在接纳任意有效公共贡献者注册之前，内置动作会严格按菜单/ID 顺序 1–13 初始化且仅初始化一次。因此在首次打开中心之前发起的贡献者注册，绝不可能占据内置槽位并在之后保留自定义回调却窃取该内置项的本地化标签。首个有效贡献者 ID（14 及以上）必定成功，文档规定的全部 9 个贡献者槽位可与全部 13 个内置动作共存，只有第 10 个贡献者才会收到 `DEBUGTOOLS_ERR_CAPACITY_FULL`。

## 文本分配器生命周期

`StartMenuCore()` 会为每个活动行调用 `InitText(&item->text, rect.w - 1)`，而 `InitText` 会单调递增活动字体的 `chr_counter`。早期调试中心曾在中心结束前启动子菜单，又在子菜单的 `onEnd` 中重新打开新中心，导致反复执行中心→子菜单→中心循环时分配量无限累积。

现在，在每次由调试工具拥有的 `StartOrphanMenu()` 调用之前，`DebugTools_StartOwnedMenu()` 会捕获即将拥有行分配的精确活动字体、其分配前的 `chr_counter` 以及稍后需要恢复的活动字体。该捕获与 `StartMenuCore()` 的行分配同步发生且早于菜单 Proc 进入 `MenuDef::onInit`；因此即使贡献者子菜单在 `onInit` 中切换 `gActiveFont`，也绝不会改变这些已分配行的归属字体。

选中子菜单会启动 `gProcScr_DebugToolsMenuTransition`；按 Back 则从 `onEnd` 启动同一辅助 Proc。按 R 翻页同样启动该切换，但与常规 `MENU_ACT_END` 选择不同的是，它会保存仍存活的中心指针、冻结菜单，仅让切换 Proc 在其前导 `PROC_YIELD` 之后再调用 `EndMenu()`。随后切换 Proc 仅回卷所捕获行所有者字体的计数器，再作为独立步骤恢复所捕获的活动字体，最后启动下一个菜单。它绝不会去回卷在贡献者 `onInit` 之后碰巧处于全局位置的无关字体，也绝不会覆写那套无关字体的计数器。最终按 Back 退出同样走这一延迟路径，之后才释放会话守卫。任何存活的 Text 都不会被过早回卷，且标题/地图/出击准备的输入守卫在子菜单期间及单帧切换期间始终保持生效。

默认 BG 字体从图块 `0x80` 到图块索引 `0x3FF` 共有 448 列可用分配器槽位（每文本列占 2 块 8x8 图块）。单页满载中心（7 动作加 Back）使用 `8 * 17 = 136` 列，本地化状态横幅再加 17 列，受检最坏预算为 `DEBUGTOOLS_HUB_TEXT_ALLOC_BUDGET = 153` 列。若当前基线加上该预算超出活动字体容量，打开操作会以 `DEBUGTOOLS_ERR_TEXT_CAPACITY` 拒绝。每次常规 `DebugTools_OpenHub()` 都会启动显示所有者会话（`DebugToolsDiagnostics_BeginSession()`）：在标题画面下将 `BG0`/`BG1` UI 边框与文本图块隔离到未使用的上位 VRAM（`0x06008000..0x0600F7FF`），同时在 `BG2`/`BG3` 保持原样呈现标题图层，并在关闭时恢复所有标题寄存器、调色板与图块映射；在地图与出击准备查看地图下则干净结束并重启 `PlayerPhaseSideWindows()`，确保侧边栏字体/头像 VRAM（`0xF0..0x17F`）永不损坏。主机测试填满全部 19 项注册、翻阅每一页、执行 64 次中心->子菜单->中心/翻页循环，证明每次重新打开页面均回归同一 153 列峰值，且最终清理完整恢复原始基线。

### 贡献者子菜单契约

需要自定义 `MenuDef` 的贡献者动作必须使用 `include/expansion_debugtools.h` 中的公共移交对；严禁在动作回调中直接调用 `StartOrphanMenu`，因为那会绕过分配器与会话所有权管理：

```c
static struct Font gMyDebugFont;

static void MyDebugSubmenu_OnInit(struct MenuProc* menu)
{
    (void)menu;
    SetTextFont(&gMyDebugFont);
    /* Any gMyDebugFont allocations remain contributor-owned. */
}

static void MyDebugSubmenu_OnEnd(struct MenuProc* menu)
{
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

static u8 MyDebugAction_Selected(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)item;

    MyDebugSubmenu_BuildMenuItems();
    DebugTools_QueueSubmenuTransition(menu, &gMyDebugSubmenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}
```

动作必须在返回包含 `MENU_ACT_END` 的结果**之前**排入子菜单切换。该已排入的所有权标记会令中心的常规 `MenuDef::onEnd` 跳过最终清理，从而不会过早回卷仍存活的中心 `Text`。子菜单自身的 `MenuDef::onEnd` 必须调用 `DebugTools_ReturnToHubAfterMenuEnd`；它会等待一次 yield 让子菜单对象销毁，回收同一有界行分配作用域，恢复 `MyDebugSubmenu_OnInit` 之前处于活动状态的字体，并在不释放会话/重入守卫的情况下重新打开中心。它不会重置 `gMyDebugFont.chr_counter`；从该字体显式做出的分配由贡献者自行负责。禁用构建暴露无操作桩，且在活动调试会话之外的调用均为安全空操作。

### 自省接口

`DebugTools_GetRegisteredCount()` / `DebugTools_GetRegisteredAction(index)`（带边界检查，超出 `[0, count)` 返回 `NULL`）暴露合并后的序列：前 10 项为内置动作，其后按注册顺序排列贡献者动作。

## 诊断与可见反馈

注册或输入失败绝不静默：`DebugToolsHub_ShowDiagnostics()` 复用现有的屏幕调试字体（`SetupDebugFontForBG`/`PrintDebugStringToBG`，`src/fontgrp.c` — 即休眠调试菜单已验证的同一机制），在最近一次注册结果非 `DEBUGTOOLS_OK` 时打印 `"DBGTOOLS ERR <code>"`，存在贡献者时打印计数/页码形式 `"DBGTOOLS <n>/18 <page>/2"`。仅含内置项的配置保留原有的 `"DBGTOOLS 9/9"` 文本行。完整的 `mgba_printf`/AGB 打印协议实现被评估为超出本切片范围并显式延后（见下文“Issue #11 剩余范围”）；该屏幕文本行目前作为常驻可见反馈机制保留。

## 标题画面中心快捷键

本切片中全局中心入口路径有且仅有一处：唯一仅在标题画面执行的空闲调用点 `Title_IDLE`（`src/titlescreen.c`）每帧调用一次 `DebugTools_TitleHotkeyCheck()`。默认掩码为 `SELECT_BUTTON | R_BUTTON`，可通过 `FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK` 覆盖：

```c
#ifndef FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK
#define FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK (SELECT_BUTTON | R_BUTTON)
#endif
```

编译期护栏（`#error`，即使在 release 构建中也无条件检查，以确保错误覆盖在编译期暴露而非静默出货）：

- 不得为 `0`。
- 不得完全等于 `L_BUTTON | R_BUTTON | A_BUTTON | B_BUTTON`（`SoftResetIfKeyComboPressed`、`src/hardware.c` 每帧检测的既有软复位组合键）。
- 不得完全等于 `A_BUTTON | B_BUTTON | SELECT_BUTTON | START_BUTTON`（另一组既有软复位组合键）。

快捷键仅在组合键*刚凑齐*的那一帧精确触发一次（掩码所有位均处于按下状态且至少有一位是本帧新按下）— 不会在按住期间每帧重复触发。release 构建中根本不可能进入：子系统禁用时 `DebugTools_TitleHotkeyCheck()` 编译为空桩（不读按键、不调用 `DebugTools_OpenHub()`）。

### 兄弟 Proc 竞态与 `DebugTools_IsHubActive()`

`Title_IDLE` 位于 `gProcScr_GameControl` 自身的 Proc 树内（`src/gamecontrol.c` 的脚本直接以 `PROC_CALL` 调用 `StartTitleScreen_WithMusic`）。调试中心的菜单（`StartOrphanMenu`）在 `Title_IDLE` *内部*启动，因此一旦打开，中心的菜单 Proc 与 `Title_IDLE` 成为同一棵树下的**独立兄弟 Proc** — 二者每帧都会读取 `newKeys`。若无保护，原本用于选择中心动作的一次“A”键会在同一帧被下方 `Title_IDLE` 无条件的 `A_BUTTON | START_BUTTON` 检测同时读到，使原版标题进游戏流程与中心动作产生竞态。

`DebugTools_IsHubActive()`（由静态标志支撑，在 `DebugTools_OpenHub` 置位、在中心 `MenuDef::onEnd` 清零）堵住了该缺口：只要中心处于打开状态，`Title_IDLE` 在快捷键检查之后立即返回，完全跳过原版 A/START 处理。在 release 构建中恒返回 0。

### 重入保护：重复触发快捷键绝不会生成第二个中心

`DebugTools_OpenHub()` 是整个中心入口面的唯一权威重入保护：它在最顶部、任何副作用（内置初始化、菜单项构建、诊断打印、`hubOpenCount` 自增或 `StartOrphanMenu()`）之前检查完整调试菜单会话状态；只要中心、子菜单或分配器切换已处于活动态，就直接作为纯空操作返回 `DEBUGTOOLS_ERR_ALREADY_ACTIVE`。

之所以关键，是因为 `DebugTools_TitleHotkeyCheck()` 的边沿检测只要求掩码*新近凑齐* — 在中心仍打开时松开再重按 `SELECT + R` 会与首次按键一样重新触发 `newKeys`，从而再次调用 `DebugTools_OpenHub()`。若无该保护，第二次调用会无条件重建菜单并启动第二个并发 `MenuProc`（审查期间复现过的真实缺陷：中心仍打开时于第 600–606 帧与第 650–656 帧发出两次独立脉冲导致 `hubOpenCount` 增至 2）。该保护位于 `DebugTools_OpenHub()` 本身而非在各调用方重复实现，因此当前（`DebugTools_TitleHotkeyCheck`）及未来（地图/出击准备）的所有入口均自动受保护，调用方无需自建忙碌检查。

`tools/gba-playtest/scenarios/debugtools-hub-modern-debug.json` 与主机测试 `test_debugtools_registry.DebugToolsRegistryHostTests
.test_registry_capacity_order_and_errors` 均直接验证了这一行为：前者在按 A 之前回放两次独立快捷键脉冲并断言两次之后 `hubOpenCount` 始终精确为 `1`；后者连续调用 `DebugTools_OpenHub()` 三次，断言首次返回 `DEBUGTOOLS_OK`（计数变为 1），第二、三次均返回 `DEBUGTOOLS_ERR_ALREADY_ACTIVE`（计数保持为 1）。

## 地图/出击准备画面中心入口（切片 2，由 Issue #583 统一）

切片 2 新增了复用上述同一 `DebugTools_OpenHub()` 重入保护的地图阶段与出击准备界面入口路径，随后 Issue #583 将标题、地图与出击准备（含主出击准备菜单与出击准备查看地图）的默认快捷键统一为 **`SELECT + R`**，同时保留全部三个按上下文区分的宏名以保持源码覆盖兼容性：

```c
#ifndef FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK
#define FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK (SELECT_BUTTON | R_BUTTON)
#endif
#ifndef FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK
#define FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK (SELECT_BUTTON | R_BUTTON)
#endif
```

- `PlayerPhase_MainIdle`（`src/playerphase.c`）将 `DebugTools_MapHotkeyCheck()` 作为其**第一条**语句调用，紧接着执行 `if (DebugTools_IsHubActive()) return;` — 早于自身全部光标/菜单/状态界面处理 — 确保触发中心的 `SELECT+R` 绝不会在同一帧顺带触发裸 `R` 或其他地图操作。
- `PrepMenu_CtrlLoop`（`src/prep_menuproc.c`）在顶部使用 `if (DebugTools_IsHubActive()) return;` 防护，并在真实出击准备画面空闲时（`!proc->do_help && !CheckInLinkArena() && (gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN)`）先于 `ShowSysHandCursor()` 及裸 `R`/`A`/`B`/`START` 处理调用 `DebugTools_PrepHotkeyCheck()`，一旦中心打开立即返回。中心关闭时，`PrepMenu_CtrlLoop` 清空 `BG0`/`BG1` 并重绘 `AtMenu` 面板/标签（或 `PrepMapMenu` 边框）且不分配新的文本句柄。若在 `AtMenu` 中排入了章节/遭遇战目标启动，则 `PrepMenu_CtrlLoop` 在移交给 `DebugTools_QueueMapLaunchHandoff()` 之前先沿其常规 label-6 清理路径退出 `AtMenu`。
- `PrepScreenProc_MapIdle`（`src/prep_sallycursor.c`）使用 `if (DebugTools_IsHubActive()) return;` 防护、调用 `DebugTools_PrepHotkeyCheck()`，并在中心打开时立即返回，位于 `HandlePlayerCursorMovement()` 及裸 `R`/`L`/`B`/`A`/`START` 处理之前。
- 每个掩码均保留完整的安全编译期 `#error` 守卫且无条件检查（包括 release 构建）：不得为 `0`；不得等于任一既有软复位组合（`L+R+A+B` 或 `A+B+SELECT+START`）；也不得等于裸 `R_BUTTON`（地图/准备状态画面）、裸 `L_BUTTON`（切换查看单位）或裸 `START_BUTTON`（小地图）。Issue #583 仅移除了过时的互斥不等 `#error`，从而允许标题、地图与出击准备共享统一的 `SELECT+R` 默认值（或任意统一的安全自定义覆盖）。
- `DebugTools_TryOpenFromContext()` 与 `DebugToolsHub_ConsumeEntryCombo()` 在标题、地图与出击准备的首次打开与重入重复按下时均从 `gKeyStatusPtr->newKeys` 中消费入口组合键位，防止裸 `R` 误触发状态画面、帮助框或意外翻页。
- 子系统禁用时，二者与 `DebugTools_TitleHotkeyCheck()` 一样均编译为空的显式禁用/发布桩 — 不读按键、不调用 `DebugTools_OpenHub()`，且 `PrepMenu_RedrawAfterDebugTools` 被物理省略。
- 无论从哪个阶段打开中心，注册过程始终保持确定性：注册表按最终菜单顺序严格执行一次内置初始化序列；后续打开中心不会重新注册或扰动 `lastRegisterResult`。参见 [`TC-DEBUGTOOLS-HOTKEY-001`](../test-cases/debugtools.md#tc-debugtools-hotkey-001-unified-selectr-debug-tools-hotkey-across-title-prep-and-map-screens)。

## 天气/迷雾调试动作（切片 2）

`src/debugtools_actions.c` 通过私有内置路径注册两项内置动作：ID `2`（“Weather”）与 ID `3`（“Fog”）；公共 API 会拒绝这两个保留 ID，使其标签与回调身份对贡献者不可变 — 不直接改动 `gDebugToolsHubMenuDef`/`sHubMenuItemDefs`、`src/bmdebug.c`、`src/menu_def.c` 或 `src/uidebug.c`。

由于注册表动作仅含 `onSelected`（中心菜单选中该行时触发的单个回调），而 `src/bmdebug.c` 中休眠的 `DebugMenu_Weather*`/`DebugMenu_Fog*` 函数本身是完整的 `MenuItemDef` 回调组（`onDraw`/`onIdle`），因此每个动作的 `onSelected` 处理函数（`DebugToolsActions_WeatherSelected`/`DebugToolsActions_FogSelected`）原本会打开一个**有界单项子菜单**（基于单条目 `MenuDef` 的 `StartOrphanMenu`），其唯一 `MenuItemDef` 直接复用既有的休眠 `DebugMenu_WeatherDraw`/`DebugMenu_WeatherIdle`（或 `DebugMenu_FogDraw`/`DebugMenu_FogIdle`）函数指针 — 休眠代码本身从不编辑、复制或重写。每个子菜单自行添加 `B`/Back 处理（`onCancel`/子菜单自身的“Back”行），其 `onEnd` 调度共享的单 yield 切换，仅在子菜单结束后回收文本并重新打开中心。

### 两项经证实且如实记录的既有休眠代码/数据限制

在切片 2 中，Weather 与 Fog 在实际操作中均明显处于**休眠**状态 — 在第 2 章中切换它们不会产生可见画面变化 — 这源于两项不同、已彻底定位根因的既有原因，且按当时切片的 WHERE 约束无法在该切片内修复：

- **Weather**：`DebugMenu_WeatherIdle`/`DebugMenu_WeatherDraw`（`src/bmdebug.c`）都会解引用 `Proc_Find(ProcScr_DebugMonitor)`，该 Proc 由同文件的 `DebugMenu_WeatherSelected`（或本切片打开子菜单时）经 `Proc_Start(ProcScr_DebugMonitor, PROC_TREE_3)` 启动。然而 `ProcScr_DebugMonitor` 自身的脚本（`src/bmdebug.c`）只有一条 `PROC_END` 指令；`Proc_Start()` 会在返回前同步执行脚本，而 `PROC_END` 的处理函数（`ProcCmd_DELETE`，`src/proc.c`）立即结束该 Proc — 于是该 Proc 在同一次 `Proc_Start()` 调用内刚创建*就*被销毁，导致 `Proc_Find()` 永远看不到非 `NULL`。这是不可触碰的 `bmdebug.c` 中本来就存在的真实缺陷（`src/sio_menu.c` 与 `src/mapanim_debug.c` 也存在完全相同的 `ProcScr_DebugMonitor` 模式并出现同样现象），并非本切片引入，且在不修改 `bmdebug.c` 的前提下无法修复。
- **Fog**：`DebugMenu_FogIdle`（`src/bmdebug.c`）在非遭遇战地图上会根据 `GetROMChapterStruct(gPlaySt.chapterIndex)->initialFogLevel` 重新计算视野范围。`src/data/chapter_settings.h` 中第 2 章的 `initialFogLevel` 为 `0`（仅少数其他章节为 `3`）— 因此在第 2 章切换迷雾会合乎逻辑地回到其未变动的数据值。这是既有章节数据本身的特性，而非代码缺陷。

两项限制均在此如实记录并由下文 playtest 证据佐证（经过一次天气/迷雾循环后探针完全如根因分析所预测保持原值），当时切片按原样保留 — 修复任一项都超出切片 2 的 WHERE/HOW MUCH 边界（“Weather/Fog……休眠且非持久化”本身就是当初选取这两项作为安全暴露对象的理由）。

## 有界章节/遭遇战选择器（Issue #123）

Issue #123 是一项**框架能力**：让项目、playtest 自动化与内容作者无需恢复原型/零售调试菜单即可进入权威章节或受支持的大地图遭遇战。它复用现有的中心、子菜单切换与 GameControl 接缝，不新增第二套注册表、功能开关、章节目录或启动回调。

### 动作与控制

内置 ID 4 现为 `Chapter/Skirmish`。它刻意演进自原先单一用途的 `Fast Boot: Ch4 Prep` 行，同时不改变任何稳定内置 ID、9 个内置槽位、贡献者 ID `10..65535`、公共 `struct DebugToolsAction` ABI、9 行页面上限或 18 动作总容量。`DebugTools_RegisterChapter4PrepAction()` 作为 ID-4 选择器的源码兼容初始化别名保留，`expansion-modern-debugtools-ch4prep-check` 亦作为运行选择器门禁的兼容构建目标保留。

选中 ID 4 使用现有的延迟中心到子菜单移交。子菜单包含 1 个活动行加全零终止符：

- 左/右方向键带回绕地选择上一/下一目标。
- 该行显示本地化的章节/遭遇战及路线标签，外加数字章节编号。
- 按 A 重新校验并排入严格一条带类型请求，随后通过延迟 Text 清理关闭子菜单及整个调试会话。
- 在按 A 之前按 B 或发生强制拆卸时不会排入任何请求，并通过同一有界中心会话返回。

不可变的两条目 `MenuItemDef` 表（1 行加终止符）常驻 ROM。选择器仅分配 1 个 18 列菜单 `Text`；左/右重绘直接复用它而绝不再调用 `InitText`。最终清理仅在两个 MenuProc 均结束后才回卷捕获的所有者字体。全程无堆分配。

### 权威目标枚举

不存在手写章节列表。`src/debugtools_selector.c` 扫描引擎已拥有的带类型运行时数据源：

- `gWMNodeData[0..NODE_MAX)` 提供节点、路线、遭遇战以及各路线对应的章节编号。
- `gChapterDataTable` 及其生成的仅限 debug 的 `gChapterDataCount = ARRAY_COUNT(gChapterDataTable)` 约束章节查找边界，并要求具备非空内部名称、地图事件引用、章节标题文本引用、常规友军列表以及开场事件。
- 艾瑞珂与伊弗列姆路线章节编号相同的节点仅生成 1 个 Common 目标；路线分歧节点则分别生成独立的 Eirika 与 Ephraim 目标。
- 遭遇战目标还额外要求属于有界的 `gWMMonsterSpawnLocations[0..min(gWMMonsterSpawnsSize, WM_MON_LOC_MAX))` 表、具备 `GMAP_ENCOUNTERS_MONSTERS`，且在所选 `ChapterEventGroup` 中完整存在全部 3 组带类型友军遭遇列表与全部 3 组带类型敌军遭遇列表。

标准原版元数据会枚举出 45 个目标，但该数字并未硬编码在选择器中。生成数据项目通过修改所属章节/大地图/事件元数据即可改变枚举结果，无需改动 debugtools。无效、占位、越界、非刷新点或残缺遭遇行永不显示。

每个输出目标都有稳定的带类型身份编码：

```text
(DebugToolsLaunchTargetKind << 12) |
(chapterMode << 8) |
worldMapNode
```

4 字节私有状态仅存储该编码加上挂起/移交标志位。消费时会依据当前元数据重新解析，并在 GameControl 栈上构造带类型的 kind/mode/node/chapter 请求。畸形编码返回 `DEBUGTOOLS_LAUNCH_REQUEST_INVALID`；格式合法但元数据不可用的编码返回 `DEBUGTOOLS_LAUNCH_REQUEST_UNAVAILABLE`；已有请求挂起时再次武装返回 `DEBUGTOOLS_LAUNCH_REQUEST_BUSY`。主机自动化测试断言这三种显式结果，并证明它们不会触动当前活动菜单或所有者。

### 生命周期安全的 GameControl 移交

子菜单回调绝不调用 `EndBMapMain`、`Proc_Goto`、`Proc_EndEach`、`StartBattleMap`、任何重启辅助函数或存档 API。

1. **标题画面：** 按 A 排入带类型请求。子菜单 `onEnd` 调度最终调试会话清理。`Title_IDLE` 仅在 `DebugTools_IsHubActive()` 变为假后作出反应，随后走常规的 `GAME_ACTION_EVENT_RETURN`/`Proc_Break` 路径。
2. **实时地图或出击准备：** 拥有方 `PlayerPhase_MainIdle` 或 `PrepScreenProc_MapIdle` 仅在会话清理之后看到挂起请求，并调度 1 个带 yield 的移交 Proc。该独立 Proc 验证 BMap 与 GameControl 仍然存在，仅结束 BMap 一次，然后将现有 GameControl 引导至 `LGAMECTRL_POST_TITLE_IDLE`。绝不销毁或重建 GameControl。重复调度为空操作；若所有者丢失，则由 60 帧取消超时兜底。
3. **GameControl：** `GameControl_PostIntro` 在常规存档菜单分支之前一次性消费请求，并设定确定性 RNG 种子。普通选择器确认会初始化临时游玩状态并进入引擎现有的直达战斗地图标签 `LGAMECTRL_EXEC_BM_EXT`。在确认默认 Common 路线第 4 章目标时按住 L 会将该请求标记为兼容来源，从而保留经由 `LGAMECTRL_EXEC_BM` 的既有 `NODE_BORGO_RIDGE` 行进路径。剧情目标仅将其临时选定节点标为有效/已通关；遭遇战则将权威刷新节点标为有效/未通关、选择遭遇变体 0 并设置 `PLAY_FLAG_EXTRA_MAP`。由于遭遇战友军列表只负责重排现有队伍位置，GameControl 会先从所选章节的权威常规友军列表中生成初始队伍，绝不维护单独的单位夹具。

现有的启动期观察者/写入抑制会保护整个过渡过程直至首个稳定玩家回合。章节与遭遇战的 libmGBA 场景均将选择前的完整 32 KiB SRAM 哈希与出击准备/地图可交互检查点对比，所有数值均严格等于 `fnv1a64-sram:1fb2612031f74d22`。

### 兼容性、限制与冲突

| 接口面 | 契约 |
| --- | --- |
| 配置 | 复用现有 `FE8_EXPANSION_DEBUGTOOLS_ENABLED`；不新增 Autoconf 选项、Make 变量或 C 门控 |
| 现代 debug | 链接 ID-4 选择器/动作/请求/移交及生成的章节计数 |
| 现代 release | 省略选择器实现体/调用点、私有选择器状态与 `gChapterDataCount`；相同输入下既有 release 探针保持全零 |
| 归档路径 | `FE8_ARCHIVAL_BUILD` 将选择器编译为空；不改变源码/布局/一致性要求 |
| 存档 | 无字段、纪元、迁移、槽位写入、通关数变更或军师变更 |
| 生成数据 | 读取生成的章节表/计数与带类型大地图/事件元数据；不提交任何生成产物 |
| 本地化 | 在全部 7 种已编写语言目录中使用稳定的扩展消息 ID 表示动作、类型、路线与不可用标签 |
| ROM/RAM | 4 字节固定 debug EWRAM 用于选中目标/挂起/移交状态，剩余 EWRAM 在默认 debug 中为 1,700 字节、en+ja/en+zh-Hans 中为 112 字节、en+ja+zh-Hans 中为 76 字节、全语言+伪本地化中为 40 字节、扩展道具运行时配置中为 8 字节；不可变菜单定义位于 ROM；1 个临时 Proc；无堆分配；release EWRAM 布局不变 |
| 依赖项 | Issue #11 注册表、延迟菜单所有权、标题/地图/出击准备快捷键、GameControl PostIntro、启动期抑制、生成章节元数据、带类型大地图/事件元数据 |
| 被依赖项 | 无 |
| 冲突项 | 原型/调试补丁、直接修改引擎所有菜单、写入存档的启动器、重复注册表/目录，或从菜单回调直接重启/销毁 BMap |
| 明确无关项 | 入门玩法功能、自定义法术、语言选择、自动游玩策略与存档迁移 |

仅支持有大地图节点背书的章节编号。占位章节表行、任意内存地址、未注册项目地图、非刷新遭遇战、遭遇变体 1/2 以及大地图推进过场动画均刻意不支持。直达进入仅启动所选战斗/出击准备生命周期，不会假装前置剧情节点均已通关。

规范流程见 [`TC-DEBUGTOOLS-PROTOTYPE-001`](../test-cases/debugtools.md#tc-debugtools-prototype-001-bounded-chapter-and-skirmish-selector)。主机自动化覆盖元数据边界、稳定 ID、无效/不可用、重复、取消、强制拆卸、重入、严格一次消费及 release 符号省略。`make expansion-modern-debugtools-selector-check
MODERN_CONFIG=debug MODERN_ABI=aapcs` 覆盖标题第 4 章与实时地图第 4 章遭遇战路线；将同一目标设为 `MODERN_CONFIG=release` 则覆盖禁用路径。无仅限人工验收的条款。

回滚只需单次提交 revert：ID 4 恢复为独立第 4 章动作，生成的计数、带类型请求、选择器界面、场景与目录 ID 一并移除，无需任何存档/内容转换或 ID 迁移。

## 确定性启动器：“Fast Boot: Chapter 2”

该启动器的早期版本曾在自身孤立 `MenuProc` 的 `onSelected` 回调内拆毁并重启整棵 `GameCtrlProc` 树（`Proc_EndEach(gProcScr_GameControl)` + `Proc_Start` + `Proc_Goto(..., LGAMECTRL_EXEC_BM_EXT)`），引发 Proc 树生命周期损坏，导致后续序章/第 1 章/第 2 章实验在无关的事件或淡入淡出阶段挂死。如今该启动器改为跨越既有 Proc 生命周期的三阶段**挂起请求移交**，全程不销毁也不重建任何 Proc：

1. **中心动作仅武装一个标志**（`src/debugtools_launcher.c`，`DebugToolsLauncher_FastBootChapter2`）。选择“Fast Boot: Chapter 2”会调用 `DebugTools_RequestChapter2Launch()`（幂等 — 重复武装不会引起任何可观测变化）并返回 `MENU_ACT_END` 以关闭调试中心。它绝不触碰 `gProcScr_GameControl`/`gProc_BMapMain`，绝不对游戏控制 Proc 调用 `Proc_EndEach`/`Proc_Start`，既不加载单位，也不操纵事件。
2. **`Title_IDLE` 无需额外等待清理帧即可检测到请求**（`src/titlescreen.c`）：由于动作只能在返回 `MENU_ACT_END` 前一刻武装请求，到下一个 `Title_IDLE` 周期时中心的 `MenuProc` 已然结束。挂起检测刻意放在更宽泛的 `DebugTools_IsHubActive()` 会话守卫之前，因为延迟文本清理还会再保留分配器/重入所有权一个 yield。当存在挂起请求时，`Title_IDLE` 使用与常规 `A`/`START` 分支完全一致的 `SetNextGameActionId(GAME_ACTION_EVENT_RETURN); Proc_Break(proc);` 响应 — 从而让该 `TitleScreen` Proc 原本的淡出/结束/解除父级阻塞生命周期毫无改动地完整运行。全程绝不合成任何 `A`/`START` 按键。
3. **`GameControl_PostIntro` 在常规 `StartSaveMenu` 分支前严格一次性消费请求**（`src/gamecontrol.c`）：`DebugTools_ConsumePendingChapter2Launch()` 门控一条分支，先设定固定确定性 RNG 种子（`SetLCGRNValue(DEBUGTOOLS_FASTBOOT_RNG_SEED)` + `InitRN`），复用 `GameControl_InitTutorialGame` 相同的 `InitPlayConfig`/`ResetPermanentFlags`/`ResetChapterFlags`/`InitUnits` 引导序列（`CHAPTER_MODE_COMMON`，非教学模式），设置 `gPlaySt.chapterIndex`/`proc->nextChapter = CHAPTER_L_2`，调用 `GmDataInit()`，将大地图队伍放置于 `NODE_CASTLE_FRELIA`（即正常第 1 章 -> 第 2 章推进所经的同一休整节点 — 若不如此，`GmDataInit()` 默认落在序章休整点 `NODE_BORDER_MULAN`，而常规 `LGAMECTRL_EXEC_BM` 路径的 `WorldMap_CallBeginningEvent` 会无条件根据队伍所在节点重算 `chapterIndex`，从而将刚设好的章节静默覆写回序章），随后武装一次性持久化写入抑制（`DebugTools_ArmBootstrapSuppression()`），最后执行 `Proc_Goto(proc, LGAMECTRL_EXEC_BM)` — 这是在自开机以来始终运行的**同一个** `GameCtrlProc` 上跳转至**常规** Proc 脚本状态。全程未拆毁或重建任何 Proc 树，也未绕过任何章节专属事件或战斗逻辑：自此往后，真实的 `EventScr_Ch2_BeginningScene`、真实可交互的大地图（包含玩家自行按 `L` 跳光标 + `A` 确认节点进入伊德）以及真实的第 2 章战斗地图全部原封不动运行。

### 一次性持久化写入抑制

在启动提交（`DebugTools_ArmBootstrapSuppression()`）与抵达首个稳定玩家回合之间，由一个小型**单例**启动期观察者 Proc（`DebugToolsObserver_WaitForStablePlayerPhase`、`PROC_TREE_3`、`src/debugtools_launcher.c`）负责清除抑制标志。`DebugTools_ArmBootstrapSuppression()` 具有幂等性：它先调用 `DebugTools_CleanupBootstrapObserver()` 结束先前可能因中途放弃而遗留的旧观察者与标志，随后才 `Proc_Start` 严格 1 个新观察者 — 因此反复武装（或在放弃某次运行后重新武装）绝不会残留两个并发观察者或使旧启动的抑制标志卡死。

观察者自身的每帧轮询体有且仅有**两条**终止分支，均通过 `Proc_Break(proc)` 结束：

- **成功** — `gPlaySt.faction == FACTION_BLUE && Proc_Find(gProcScr_PlayerPhase)
  != NULL`（抵达首个稳定玩家回合），或
- **超时** — 经过 `DEBUGTOOLS_BOOTSTRAP_OBSERVER_TIMEOUT_FRAMES`（21600 帧，远高于任意正常第 2 章启动至可交互所需时长）仍未成功，确保即便启动挂死或始终未到达玩家回合，抑制也绝不会永久粘滞。

**第三条**事件驱动路径处理启动完成前即返回标题画面的情形（例如玩家中途取消）：`src/titlescreen.c` 的三个 `StartTitleScreen_*` 函数（`_WithMusic`、`_FlagFalse`、`_FlagTrue` — 仅有的将 `gProcScr_TitleScreen` 作为 `gProcScr_GameControl` 阻塞子进程（重新）启动的调用点）均调用 `DebugTools_NotifyTitleScreenStarting()`，未处于抑制状态时为空操作。此处刻意**不**在观察者内部通过 `Proc_Find
(gProcScr_TitleScreen)` 轮询实现：因为 `FreeProcess`（`src/proc.c`）从不清空已释放 Proc 的 `proc_script` 指针，于是 `Proc_Find` 扫描会在旧 Proc 自然结束的同一帧把已失效槽位误判为假阳性命中 — 而这恰恰会发生在观察者启动前后的真实 `TitleScreen` Proc 上。本功能的早期修订版曾采用该轮询，并造成真实回归（观察者几乎立刻清除抑制，放任 `BmMain_SuspendBeforePhase` 在启动中途写入并卡住第 2 章推进）。直接函数调用通知彻底消除了该陈旧窗口。

三条终止路径全部汇入经 `PROC_SET_END_CB` 安装的唯一结束回调（`DebugToolsObserver_OnEnd`），无条件清零 `sBootstrapSuppressionActive` — 无论观察者以何种方式停止（自身 `Proc_Break` 或外部调用 `DebugTools_CleanupBootstrapObserver()`），清除抑制的方式完全一致，整个代码中只有这一处清零该标志。观察者绝不重定向 `gProcScr_PlayerPhase`、`gProc_BMapMain` 或其他任何 Proc。

抑制激活期间，`DebugTools_IsBootstrapSuppressionActive()` 门控三处原本无条件触发的自动持久化写入点，否则它们会在确定性启动自身开场 NPC 回合切入玩家回合的过渡中自动落盘（已经实证确认：若不同时拦截这三处，即使启动期间没有任何*用户可见*的保存动作，启动前与首次可交互检查点之间的整片 SRAM 哈希仍会变化）：

- `BmMain_SuspendBeforePhase`（`src/bm.c`）— 每次战斗地图阶段开始时的自动中断存档。
- `PlayerPhase_Suspend`（`src/playerphase.c`）— 每次玩家回合伊始（`gProcScr_PlayerPhase` 的 `PROC_LABEL(0)`）的同类自动中断存档，其运行早于上述观察者 Proc 在 `gProcScr_PlayerPhase` 首次出现当帧清除抑制的时机。
- `UnlockSoundRoomSong`（`src/soundwrapper.c`）— 启动流程播放曲目时触发的音乐鉴赏室解锁 SRAM 写入。

在该窄范围一次性启动窗口之外（武装之前及观察者清除之后的全部时间），这三处调用点的行为与以往完全一致 — 常规用户主动触发的中断存档与音乐鉴赏室解锁绝不会被抑制。`src/playerphase.c` 的守卫是对 `src/bm.c`/`src/soundwrapper.c` 既有模式的刻意窄范围扩展：它最初不在该功能的原始允许文件清单内，但对于满足下文“零 SRAM 差异”的硬性门槛不可或缺 — 缺少它时，只要确定性第 2 章启动抵达真实玩家回合（本启动器必然抵达），`PlayerPhase_Suspend` 自身的无条件写入就会在抑制窗口内被触发。

## Playtest 证据

本切片之前，仓库中没有任何场景或指纹使用基于地址的状态探针 — 先前所有场景仅依赖 `framebuffer_hash`/`sram_hash`。`struct DebugToolsProbe`（两种构建均常驻链接、零初始化 EWRAM）成为新的稳定状态证据面：

```c
struct DebugToolsProbe
{
    u32 hubOpenCount;
    u32 registeredActionCount;
    u32 lastRegisterResult;         /* enum DebugToolsResult */
    u32 launcherArmed;              /* DEBUGTOOLS_LAUNCHER_ARMED_MAGIC ("DBL1") once the boot commits */
    u32 titleIdleTimerSample;       /* mirrors proc->timer_idle every Title_IDLE frame */
    u32 pendingLaunchRequest;       /* DEBUGTOOLS_LAUNCH_REQUEST_MAGIC ("DBL2") while armed, 0 once consumed */
    u32 launchRequestConsumedCount; /* increments once per GameControl_PostIntro consume */
    u32 bootstrapSuppressionActive; /* 1 while the one-shot suppression window is open */
    u32 playerPhaseObservedCount;   /* increments once, on the success termination path */
    u32 bootstrapObserverArmCount;  /* increments once per DebugTools_ArmBootstrapSuppression() call */
    u32 observerTitleReturnCount;   /* increments once per DebugTools_NotifyTitleScreenStarting() cleanup */
    u32 observerTimeoutCount;       /* increments once, on the timeout termination path */
};
extern struct DebugToolsProbe gDebugToolsProbe;
```

`tools/gba-playtest/scenarios/debugtools-hub-modern-{debug,release}.json` 直接按链接地址探测该结构体（不同 `MODERN_CONFIG` 下地址不同 — 修改任一场景前务必以 `nm build/expansion-modern/<config>/aapcs/fireemblem8.elf | grep gDebugToolsProbe` 核对）。与共享的 `title-progression.json` 场景不同（`modern.mk` 中仅其*指纹*路径带 `$(MODERN_CONFIG)` 后缀），本检查的场景与指纹**两者**路径均按配置加后缀（`MODERN_DEBUGTOOLS_SCENARIO`/`MODERN_DEBUGTOOLS_FINGERPRINT`），因为 debug 与 release 场景断言的是截然不同的结果（中心真实打开 vs 永久缺席），而不仅仅是同一断言在不同地址上的映射。

### 输入时序（为何快捷键脉冲不在第 0 帧）

两个场景逐帧回放完全相同的输入脚本：

1. 健康与安全警示画面（`src/opanim-healthsafetyscreen.c`）在开场序列解除屏蔽前，会经 `SetKeyStatus_IgnoreMask(0x3FF)` 屏蔽除硬编码 `A+B+START+SELECT` 解锁组合之外的全部按键。
2. 必须先回放与 `title-progression.json` 相同的开场跳过 `A`/`START` 点击（即该场景的“early-title-sequence”->“title-input-progression”->“intro-menu-progression”检查点），才能真正进入 `Title_IDLE`。
3. 快捷键（`SELECT + R`）先在第 600 帧发出一记脉冲，随后在第 650–656 帧发出**第二记**脉冲（重入保护回归覆盖 — 见上文“重入保护”），之后在第 700 帧按 `A` 选中中心首项并武装第 2 章挂起启动请求。
4. 自第 750 帧起，以常规 `A` 点击（`EventScr_Ch2_BeginningScene` 对话期间每 30 帧一次，随后章节引入事件与开场 NPC 回合期间每 60 帧一次）推进真实未改动的第 2 章流程，再于第 1650/1700 帧按 1 次 `L`（大地图光标自弗雷利亚城跳至伊德）与 1 次 `A`（节点确认）进入真实战斗地图，最后于第 14700/14760 帧输入 `RIGHT`/`DOWN` 证明地图可交互后战斗地图光标响应普通输入。

debug 场景包含 7 个检查点：快捷键前基线（第 300 帧，全部 4 项基本探针为零）、首次快捷键脉冲后（第 630 帧，`hubOpenCount == 1`）、第二次重复脉冲后（第 680 帧，`hubOpenCount` 仍为 `== 1` — 重入回归证明检查点）、`pre-launch`（第 706 帧，请求刚武装且中心关闭 — `pendingLaunchRequest == DEBUGTOOLS_LAUNCH_REQUEST_MAGIC`，捕获整片 SRAM 哈希）、`gamecontrol-consumed-launch`（第 950 帧，`launcherArmed == DEBUGTOOLS_LAUNCHER_ARMED_MAGIC`、`launchRequestConsumedCount == 1`、`bootstrapSuppressionActive == 1`、`chapterIndex == CHAPTER_L_2`）、`chapter2-interactive-stable`（第 14000 帧，`bootstrapSuppressionActive == 0`、`playerPhaseObservedCount == 1`，按角色 ID 验证完整蓝/绿/红单位阵容 — 蓝方艾瑞珂、塞思、基利亚姆、弗朗茨、莫尔达、瓦内萨，绿方罗斯，红方博恩及普通山贼 — 艾瑞珂 `items[0]` 低字节 `== ITEM_SWORD_RAPIER`，且整片 SRAM 哈希在零排除区间下与 `pre-launch` **逐字节完全一致**），以及 `post-interactive-cursor-response`（第 14900 帧，`RIGHT`/`DOWN` 点击后证明战斗地图光标发生移动 — 由于过了 `chapter2-interactive-stable` 之后不再抑制常规中断存档，此检查点的 SRAM 哈希预期会与前两者不同）。

**release** 场景（`debugtools-hub-modern-release.json`）在完整编译剔除调试工具子系统的发布构建上，逐帧回放完全相同的输入（全部 259 条帧记录，与 debug 场景一致），因此 `gDebugToolsProbe` 在全部 7 个检查点保持全零（编译剔除证明）。该场景**不携带任何**帧缓冲预言机。早期修订版曾在最后两个检查点断言冻结画面哈希 `fnv1a64-rgb24:d11078d0ec60076d`，但那是空洞断言：当时大地图未定义行为（`-O2` 发布构建将 `Proc_FindNext` 空指针解引用误优化为死循环，已在 `src/worldmap_rm.c` / `src/worldmap_automu.c` 修复，见 `reports/issue6_foundation_evidence.md`）导致画面锁死，无论是否链接调试工具都会命中同一冻结哈希，而在修复解冻画面后反成假阴性。由于 release 中调试快捷键完全无效，同一批 `START`/`A` 点击只是沿着原版标题进新游戏路径进入游戏的**实时开场大地图序列**，如今检查点改用与重定位无关的语义化 `gPlaySt`/光标标量来断言该进展：`chapterIndex` 由第 300–950 帧的 `0x00`（标题）推进至第 14000–14900 帧的真实非标题值 `0x10`，同时 `faction == 0x40`（NPC 阶段）且地图光标初始化为 `0x0e`。这种标题->大地图推进在修复前构建（`chapterIndex` 锁死在 `0x00`）中无法实现，因而该场景真正做到**在冻结构建上失败、在修复构建上通过**，而非在两者上都空洞通过。该大地图序列属于纯原版路径 — **既不是**调试中心，也**不是**真实章节地图（`gBmSt` 战术主循环尚未激活）— 因此 release 检查点已从原先易误导的 debug 风格名称重命名为 `title-idle-preboot-inert`、`title-hotkey-pulse{1,2}-inert`、`title-a-press-inert`、`newgame-intro-pre-worldmap-inert`、`worldmap-intro-live-progress` 与 `worldmap-intro-live-progress-sustained`。

### 标题空闲计时器冻结（`titleIdleTimerSample`）

`gDebugToolsProbe.titleIdleTimerSample`（每帧 `Title_IDLE` 由唯一写入方 `DebugTools_RecordTitleIdleTimer()` 写入，沿用其他探针字段的统一模式）证明审查修复的 MEDIUM 缺陷持续保持修复状态：`Title_IDLE` 中的 `proc->timer_idle`/`proc->timer` 自增现被包裹在 `if (!DebugTools_IsHubActive())` 内，因此只要中心打开，计数器本身便完全不递增，而不是任由计数器越过 815 *之后*仅跳过原版的 `== 815` 演示模式切换判定（后者会因精确相等判定针对单调递增计数而被越过，导致该标题画面实例永久失去演示切换能力）。

`tools/gba-playtest/scenarios/debugtools-timer-freeze-modern-debug.json` 打开中心一次（第 600–606 帧），在无额外输入下保持打开状态，跨越无中心运行时实测 `timer_idle == frame - 477` 穿过 815 阈值的时刻（约第 1292 帧），并断言第 620 帧与第 1290 帧的 `titleIdleTimerSample` 逐字节完全相等 — 证明被阻塞期间计数纹丝未动。随后在第 1300–1306 帧按 B 关闭中心（`MenuCancelSelect` 的 `MENU_ACT_END` 路径），断言第 1450 帧读到更大的值，证明关闭中心后空闲计时恢复递增。全程断言 `hubOpenCount` 恒为 `== 1`：单次打开、保持与关闭绝不会生成或需要第二个中心。这采用了成本更低且经明示认可的证据标准（“至少证明被阻塞时计时器未前进”），而无需一直跑到实际进入演示画面。

无需对应的 release 场景：在 release 构建中 `DebugTools_IsHubActive()` 编译为常量 `0`，`Title_IDLE` 内的冻结分支天然是可证死代码，且 `debugtools-hub-modern-release.json` 已在同等长度的输入窗口内证明 `gDebugToolsProbe` 全程保持全零。

### 确定性启动前 SRAM 夹具

`expansion-modern-debugtools-check`（`modern.mk` 中两种配置）使用 `--sram-image` 指向 `$(MODERN_OUTPUT_DIR)/debugtools-fixtures/` 下生成的 `debugtools-current.sav` 来启动中心场景，而非完全空白的 SRAM。若不如此，`EnsureGlobalSaveInfoLoaded()`（`src/bmsave-lib.c`）会在首次访问时看到 `SAVE_COMPAT_EMPTY` 并调用 `BuildCurrentExpansionSaveMeta()`，把*当前* `FE8_EXPANSION_BUILD_COMMIT` 写入 `ExpansionSaveMeta.buildCommitShort` — 这会导致每次新提交都改变 `pre-launch`/`chapter2-interactive-stable` 的整片 SRAM 哈希，因为中心场景刻意保留零个 `sram_hash_exclude_ranges`（不同于 `savecompat-current.json` 选择将该字段归一化排除）。该夹具由 `tools/gba-playtest/tests/sram_fixture.py write-deterministic-current
<path>` 生成：构造与常规 `STATE_CURRENT` 夹具相同的 `SAVE_COMPAT_CURRENT` 镜像，但将 `buildCommitShort` 覆写为固定哨兵（`00000000`）并重算校验和，于是 SRAM 从一开始即被归类为非空，`BuildCurrentExpansionSaveMeta()` 永不运行。由此得到的整片 SRAM 哈希按构造跨提交稳定，无需向仓库提交任何二进制夹具。它是一个常规的 `modern.mk` 构建目录文件目标（`MODERN_DEBUGTOOLS_SRAM_FIXTURE`）：在 `build/` 下生成一次后即被缓存，仅当缺失或其显式声明的依赖变更时才重新生成 — 包括 `sram_fixture.py` 本身、其真实生成逻辑导入模块（`scripts/modernize/save_format_tool.py`、`scripts/modernize/expansion_config.py`、`scripts/modernize/tests/test_save_format_tool.py`）或 `config.mk`。`expansion-modern-debugtools-check` 的两种配置均注入该夹具（release 场景本身不含 `sram_hash` 检查点，故指纹不受影响）；`expansion-modern-debugtools-timer-check` 则刻意不注入，因为该场景同样不观测 SRAM，注入只会徒增不必要的 WipeSram 时序风险而毫无收益。

### 重新生成场景与指纹文件

```sh
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/expansion-modern/<debug|release>/aapcs/fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/debugtools-hub-modern-<config>.json \
  --sram-image build/expansion-modern/<debug|release>/aapcs/debugtools-fixtures/debugtools-current.sav \
  -o tools/gba-playtest/fingerprints/debugtools-hub-modern-<config>.json
```

计时器冻结场景（仅限 debug）以相同方式重新生成：

```sh
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/expansion-modern/debug/aapcs/fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/debugtools-timer-freeze-modern-debug.json \
  -o tools/gba-playtest/fingerprints/debugtools-timer-freeze-modern-debug.json
```

随后验证：

```sh
make expansion-modern-debugtools-check MODERN_CONFIG=<debug|release> PREFIX=arm-none-eabi-
make expansion-modern-debugtools-timer-check MODERN_CONFIG=<debug|release> PREFIX=arm-none-eabi-
```

`expansion-modern-debugtools-check` 与 `expansion-modern-debugtools-timer-check` 均已与 `expansion-modern-boot-check`/`-title-check`/`-savefmt-check` 一并接入 `expansion-modern-linker-check`，因此现有 CI 链接器检查工作流无需修改工作流文件即可自动执行。`expansion-modern-debugtools-timer-check` 在 `MODERN_CONFIG=release` 下是已明文记录的空操作（打印显式跳过说明，而非缺失或静默跳过）。

### 地图/出击准备中心 Playtest 证据（切片 2）

`tools/gba-playtest/scenarios/debugtools-map-hub-modern-debug.json`（13 个检查点、仅限 debug、实时运行）复用与标题中心场景相同的开场/第 2 章启动前缀，随后在第 2 章地图进入可交互状态后：连续两次触发*地图*快捷键掩码（沿用标题中心同款重入保护证明），选择 Weather 动作并经由 `DebugMenu_WeatherEffect`/`Idle`/`Draw` 循环切换、断言底层天气状态确实改变，按 `B` 返回动作列表，选择 Fog 并循环切换、断言视野/迷雾状态改变，再次返回并关闭中心，最终证明关闭中心后战斗地图仍完全可交互（光标移动探针形态与标题中心场景的 `post-interactive-cursor-response` 一致）。这提供了确凿证据：通过 `src/debugtools_actions.c` 中注册表支撑的适配器可正常访问并操作天气/迷雾，且开关地图中心绝不会破坏常规地图阶段输入处理。

`debugtools-map-hub-modern-release.json` 与 `debugtools-prep-hub-modern-release.json` 是发布镜像场景：二者均原样回放 `debugtools-hub-modern-release.json` 的精确输入脚本，并在末尾追加快捷键输入尾段（分别为地图掩码 + `B`/方向键点击，或出击准备掩码 + `B`/方向键点击）。在 release 构建中，地图/出击准备快捷键掩码被编译剔除，因此 `gDebugToolsProbe` — 包括出击准备专属字段 `pendingCh4PrepLaunchRequest`/`ch4PrepLauncherArmed`/`ch4PrepLaunchRequestConsumedCount`/`prepScreenObservedCount` — 在整个脉冲期间始终全零。这些场景**不携带任何**帧缓冲预言机。早期版本曾在全部检查点断言冻结画面哈希 `fnv1a64-rgb24:d11078d0ec60076d`，认为尾段输入“不再改变任何画面”，但该哈希之所以冻结仅是大地图未定义行为锁死了画面，丝毫无法证明调试工具已编译剔除（并在修复解冻后成为假阴性）。共享前缀已将原版路径推入实时开场大地图序列（`gPlaySt.chapterIndex == 0x10`、`faction == 0x40` NPC、地图光标 `== 0x0e`）；追加的快捷键尾段使这些语义进度标量在全部四个检查点**保持不变**，这才是地图/出击准备快捷键尾段在真实运行且未冻结的大地图上彻底失效的真正证明（修复前构建此处会将 `chapterIndex` 锁死在 `0x00`）。**如实界定范围：** 该 release 输入仅到达开场大地图过场，既不会进入调试中心也不会进入真实出击准备画面（`gPlaySt.chapterStateBits` 永不置位 `PLAY_FLAG_PREPSCREEN`）；各检查点命名已如实反映这一点。

真正抵达引擎活动态出击准备界面的实时场景已在本收尾阶段经由第 4 章**达成**（见下文“Fast Boot: Chapter 4 (Prep)”）。虽然 `src/data/chapter_settings.h` 中全部 79 章的 `hasPrepScreen` 均为 `FALSE`（FE7 遗留字段），但 `PREP` 事件脚本指令（`src/eventscr.c` 的 `EventScr_CommonPrep`）绝非死代码 — 它被众多已链接编入的章节脚本（如 `ch4`/`ch5`/`ch6`/`ch7`/`tower`/`ruin`-eventscript.h 等）真实 `CALL` 调用，因此正常玩法完全能够进入真实出击准备界面。切片 2 自身的启动器仅面向第 2 章，而第 2 章事件脚本（`src/events/ch2-eventscript.h`）从不调用 `EventScr_CommonPrep`；收尾阶段的第二个启动器瞄准会调用它的 `EventScr_Ch4_BeginningScene` 所在第 4 章，从而无需改动章节数据或引入遭遇战选择器便能确定性抵达实时出击准备界面。`PrepScreenProc_MapIdle` 的快捷键入口已完成添加与单元测试（调用点顺序、掩码冲突检查、禁用/发布桩），其 release 镜像场景证明该快捷键在发布构建中彻底无效，而针对真实出击准备界面的 ROM 实时 debug playtest 证明现已由 `debugtools-ch4-prep-positive-modern-debug.json` 提供。

## 历史第 4 章启动器兼容性

由于第 2 章永远不会到达 `EventScr_CommonPrep`，Issue #11 曾引入了独立的第二组第 4 章请求对。那些请求函数与其探针字段仍面向特定运行时探针保持可用，但 Issue #123 已用上述选择器取代了可见的 ID-4 动作。`DebugTools_RegisterChapter4PrepAction()` 现用于初始化该选择器，旧的 `expansion-modern-debugtools-ch4prep-check` 目标亦成为 `expansion-modern-debugtools-selector-check` 的别名。

因此 Weather 与 Fog 仍保持第 1、2 行，而第 3 行现为 Chapter/Skirmish。完整第一页保持 9 个有界动作：Chapter 2 (0)、Weather (1)、Fog (2)、Chapter/Skirmish (3)、Unit Inspect (4)、Convoy Inspect (5)、Flag/Chapter (6)、RNG Inspect (7)、Save State (8)，以及 Back (9)。贡献者排序与容量不变。

选择器章节场景现负责承载第 4 章请求/提交/零存档证据并直接进入实时出击准备界面；既有的 `debugtools-ch4-prep-positive-modern-debug.json` 则继续作为独立的实时出击准备快捷键与生命周期证明，并持续在演进后的菜单行上通过验证。

## 有界音乐试听（Issue #126）

`src/debugtools_music.c` 通过与其他所有内置行相同的私有内置路径注册单项动作。其子菜单有且仅有两行活动项：当前选中曲目与本地化 Back。`LEFT`/`RIGHT` 在 `gSoundRoomTable` 中循环回绕；`A` 试听；`B`/Back 通过既有延迟子菜单生命周期返回。它绝不调用休眠的 `DebugMenu_BgmDraw` 或 `DebugMenu_BgmIdle`，不接受裸数字 ID，不分配堆内存，也不新增游戏内路由。

`IsSoundRoomCatalogEntryValid()` 是与音乐鉴赏室共享的权威有效边界。因本工具面向内容作者检查目录，故刻意包含有效的隐藏/未解锁曲目，同时跳过畸形条目并记录 `DEBUGTOOLS_LOG_MUSIC_REJECTED`。无论是枚举还是试听，均不读取、修改或写入音乐鉴赏室解锁位。

试听时获取 `EXPANSION_BGM_PREVIEW_OWNER_DEBUGTOOLS_MUSIC`，并完整快照带类型的 BGM 上下文及播放/停止状态、曲目、覆盖、淡入淡出与声道状态。快速连续切歌时保留该唯一快照。Back/取消会恢复原状态并清除所有者；试听前取消则仅释放所有权；原本静音的上下文会精确恢复为静音。最终调试会话清理、返回标题与章节切换均调用 `DebugTools_ForceSessionCleanup`，一次性恢复试听前音频、取消挂起切换并释放会话守卫。末尾追加的 `gDebugToolsMusicProbe` 与有界诊断事件构成语义正确性证据；人耳辨识音频仅作辅助参考。

### 实时出击准备界面到达：`DebugTools_PrepHotkeyCheck` 观测（已达成）

独立于上述启动器，`DebugTools_PrepHotkeyCheck()`（`src/debugtools_registry.c`）现会在出击准备快捷键触发的精确时刻观测 `gPlaySt.chapterStateBits &
PLAY_FLAG_PREPSCREEN`（`include/types.h`），仅当其真实置位时才递增 `gDebugToolsProbe.prepScreenObservedCount`。只要真正的 `PrepScreenProc`（`gProcScr_SALLYCURSOR`）处于活动状态，引擎真实出击准备生命周期（`InitPrepScreenUnitsAndCamera`，`src/prep_sallycursor.c`）就会维持 `PLAY_FLAG_PREPSCREEN` — 因此该计数器是*快捷键调用点本身*具体且可由主机/运行时证明的证据：除非在真实运行的出击准备画面期间打开中心，否则它绝不可能非零。已提交的实时场景 `debugtools-ch4-prep-positive-modern-debug.json` 现驱动真实出击准备界面足够深入，用统一 `SELECT+R` 验证了**两条**出击准备入口路径：
- 在**主出击准备菜单（`AtMenu` / `PrepMenu_CtrlLoop`）**：当 `gPlaySt.chapterStateBits`（`0x020210b8`）保持 `PLAY_FLAG_PREPSCREEN`（`0x10`）且 `gBmSt.lock`（`0x020210f1`）保持 `2`（`StdEventEngine` + `AtMenu`）时，`gDebugToolsProbe.prepScreenObservedCount`（`0x02031854`）由 `0 -> 1`，中心打开（`hubOpenCount` `0x02031818` 由 `1 -> 2`、`sHubActive` `0x02031614` 由 `0 -> 1`、`gBmSt.lock` 由 `2 -> 3`），第二次 `SELECT+R` 幂等（`hubOpenCount` 维持 `2`、`prepScreenObservedCount` 由 `1 -> 2`），按 `B` 干净退回仍存活的 `AtMenu`（`sHubActive -> 0`、`gBmSt.lock -> 2`）。
- 随后按常规 `B` 退出 `AtMenu`（`gBmSt.lock -> 1`）并按 `A` 进入**出击准备查看地图（`PrepScreenProc_MapIdle`）**：`SELECT+R` 使 `prepScreenObservedCount` 由 `2 -> 3` 并打开中心（`hubOpenCount` `2 -> 3`、`sHubActive` `0 -> 1`），第二次 `SELECT+R` 幂等（`hubOpenCount` 维持 `3`、`prepScreenObservedCount` `3 -> 4`），按 `B` 干净关闭且出击准备保持活动。该字段始终参与链接，并在 release 构建中遵循与其他所有探针一致的默认全零契约。

## 诊断基础：结构化探针/日志环形缓冲 + 非致命断言记录（Issue #11 收尾）

对应 Issue #11 收尾要求 6：“模拟器日志/断言/崩溃诊断/内存检查基础”。`src/debugtools_diag.c` 明确**不是** `mgba_printf`/AGB 打印协议实现，**不是**交互式调试器，也**不是**任意内存编辑器 — 详见 `reports/debugtools_issue11_closure.md` 中的显式非目标说明。它实际提供以下能力：

- **有界日志环形缓冲**（`DEBUGTOOLS_LOG_RING_SIZE` = 8 条 `struct DebugToolsLogEntry { code; a; b; }` 记录）— `DebugTools_LogEvent(code,
  a, b)` 总是成功；写满后静默覆盖最旧条目（按构造有界，永不增长分配）。`DebugTools_GetLogCount()`/`DebugTools_GetLogEntry(index)` 提供有界、只读、索引 0 为最新条目的自省查询（越界返回 `NULL`/0）。`gDebugToolsProbe.logEventCount` 镜像无上限累计写入总数（证明覆写淘汰不会停止计数），`gDebugToolsProbe.lastLogCode` 镜像最新事件码。
- **非致命断言记录** — `DEBUGTOOLS_ASSERT(cond, code)` 对 `cond` 求值并在失败时调用 `DebugTools_RecordAssertFailure(code)`：递增 `gDebugToolsProbe.assertFailureCount`、设置 `gDebugToolsProbe.lastAssertCode`，同时自身向环形缓冲追加一条携带失败码的 `DEBUGTOOLS_LOG_ASSERT_FAILURE` 记录。它**绝不会中止、崩溃或挂起游戏** — `src/debugtools_tools.c` 中的每处调用点均采用“先断言再安全退出（跳过修改、正常返回）”惯用法，契合每个工具自身的安全返回游戏契约。这就是有界“崩溃诊断”基础：记录本可能出错的事实，而非调试器断点或致命停机。
- **有界、只读、白名单式自省** — `DebugTools_GetLogEntry`/`DebugTools_GetLogCount`/`DebugTools_GetAssertFailureCount`/`DebugTools_GetLastAssertCode` 是唯一读取面；整个 API 没有任何地址参数，因此从结构上不可能被用作任意内存读取器。

本设计不为“Diagnostics”查看器单独占用中心菜单行：第一页保持上文“中心菜单顺序”列出的原 9 项内置动作，维持其既定行号以及既有的帧缓冲与导航预期。环形缓冲与断言状态完全通过 `gDebugToolsProbe` 字段及上述简洁自省函数暴露，足以满足主机测试（`DebugToolsDiagHostTests`、`tools/gba-playtest/tests/test_debugtools_registry.py`）与后续运行时场景的断言需求。

每项有界工具都会在检查及适用的确认步骤中调用 `DebugTools_LogEvent`。Flag 对其固定索引使用 `DEBUGTOOLS_ASSERT`；单位编辑器对提交期的目标/冲突/数值失败同时使用带类型拒绝结果与非致命断言记录。

发布无感：当 `FE8_EXPANSION_DEBUGTOOLS_ENABLED` 为 0 时，`src/debugtools_diag.c` 中的全部函数编译为极简禁用桩（返回 0/`NULL`、不记录任何内容）— 已通过 `nm` 确认（禁用态目标文件仅定义六个公共入口点，完全不存在 `sLogRing`/`sLogRingTotalWrites` 存储）。

## 五项有界校验工具（Issue #11 收尾）

对应 Issue #11 收尾要求 5。每项工具都是通过私有内置路径（ID 5–9）注册的单个注册表动作（`src/debugtools_tools.c`）— 不直接修改 `gDebugToolsHubMenuDef`/`sHubMenuItemDefs`。选中后均立即采样/展示只读状态（经 `DEBUGTOOLS_LOG_*_INSPECT` 记日志）。Convoy、Flag 与 RNG 沿用各自原有的有界 Confirm/Back 菜单；Unit 采用固定根菜单加固定 HP/能力/AI 子菜单，左右键仅更改预览状态，按 A 才是独立确认动作。没有任何工具执行原始/任意地址写入或接受未校验索引；固定操作采用已记录常量，Unit 则通过带类型引擎辅助函数解析并复核光标目标。所有工具均不直接操作 SRAM 或存档块结构体（RNG/标记/单位/运输队均属普通 EWRAM 运行时状态；Save State 除标题专属易失夹具子流程外均只读，而该子流程仅把经校验的源槽位净化克隆到 EWRAM 中，绝不写 SRAM）。

1. **Unit Inspect**（ID 5，由 Issue #125 扩展）— 仅解析真实实时地图光标所在单位：对 `gBmSt.playerCursor` 做越界校验，从 `gBmMapUnit` 读取槽位，再经 `GetUnit` 解析。遇到空地格、紫方/联机斗技场槽位、缺失或非规范角色/职业指针、槽位/坐标/地图格不一致、隐藏/被救出/未出击/阵亡/零 HP 单位、标题/出击准备上下文，或存在活动标准事件、战斗事件、战斗守护进程时，均直接拒绝。有效检查保持只读，并快照槽位、角色/职业编号、坐标、完整 `Unit::state`、当前/最大 HP、状态及 AI A/B。

   固定根菜单保留 **Confirm Heal to Full**，新增有界 HP、能力与 AI 子菜单，将角色/职业/状态展示为禁用的只读行，并仅在存在具名临时异常状态（Poison、Sleep、Silence、Berserk、Attack、Defense、Crit、Avoid、Sick 与 Petrify）时启用 **Confirm Clear Status**。`UNIT_STATUS_RECOVER`、`UNIT_STATUS_12` 与 `UNIT_STATUS_13` 保持不可用：工具绝不揣测原型 Recovery/Condition 语义。

   每个可编辑行按左/右键仅更新 EWRAM 预览。独立的 A 确认会在首次写入前重新校验实时地图上下文、完整目标身份、原始字段值、当前职业上限与枚举范围。当前 HP 经 `SetUnitHp` 限制在 `1..GetUnitMaxHp(unit)`；原始最大 HP/力/技/速/防/魔防/运应用当前职业/引擎上限并调用 `UnitCheckStatCaps`；AI A/B 限制在 `AI_A_00..AI_A_INVALID-1` 与 `AI_B_00..AI_B_INVALID-1` 并经 `ChangeUnitAi` 写入；清除状态则经 `SetUnitStatus(..., UNIT_STATUS_NONE)` 执行。将原始最大 HP 下调至低于当前 HP 的操作会被直接拒绝，绝不暗中同时修改两个字段。Heal 如今只修改当前 HP，不再暗中顺带清除异常状态。

   修改成功后调用 `RefreshEntityBmMaps`、`RenderBmMap` 与 `RefreshUnitSprites`。末尾追加的探针字段与封闭结构化日志码记录操作、字段、精确旧值/新值及结果（已预览、已应用、无变化、已取消、强制清理或带类型拒绝），且不移动 Issue #11 的任何既有探针偏移。取消、目标移动/替换/值漂移、新近启动的事件/战斗、越界预览、不支持状态与强制拆卸均走无写入路径。强制拆卸会调度最终会话清理，而不是重新打开中心。实现不分配堆内存、绝不写 SRAM、不编辑职业/道具/背包/支援，也不接受地址、偏移、原始结构体、任意职业或任意道具。

   相较 Issue #125 精确基线，经审查的现代 debug 预算增量为链接浮动 ROM +8,256 字节、EWRAM +672 字节（EWRAM 仍剩余 1,032 字节；IWRAM 不变）。互斥的 HP/能力/AI 子菜单共用一套 9 槽 `MenuItemDef` 数组。现代 release 因编辑器代码、菜单、状态与遥测探针全部省略，严格维持原有预算。
2. **Convoy Inspect**（ID 6）— 检查时采样 `GetConvoyItemCount()` 写入 `gDebugToolsProbe.convoyLastItemCount`。确认时调用 `AddItemToConvoy(ITEM_VULNERARY)`（固定且安全的消耗品常量）；`AddItemToConvoy`（`src/bmcontainer.c`）内部已做容量边界检查并在满员时返回 `-1` 而不改动任何数据 — 因而满员运输队是带日志（`DEBUGTOOLS_LOG_CONVOY_ADD_SKIPPED_FULL`）的安全空操作，绝不会溢出。成功添加时递增 `gDebugToolsProbe.convoyAddTransactionCount`。
3. **Flag/Chapter**（ID 7）— 检查时将 `gPlaySt.chapterIndex` 采样到 `gDebugToolsProbe.chapterIndexSample`（只读），并将 `CheckFlag(DEBUGTOOLS_DEBUG_EVENT_FLAG_ID)` 采样到 `gDebugToolsProbe.debugFlagLastValue`。`DEBUGTOOLS_DEBUG_EVENT_FLAG_ID`（39）是一个固定、已记录、章节作用域（永非永久）的事件标记索引，刻意落在 `include/constants/event-flags.h` 所标注的“空闲”/临时区间（索引 7–40；0–6 为真实玩法标记），绝不接受调用方传入索引。确认时先以 `DEBUGTOOLS_ASSERT(..., DEBUGTOOLS_ASSERT_FLAG_ID_OUT_OF_RANGE)` 纵深复检 `DEBUGTOOLS_DEBUG_EVENT_FLAG_ID < GetChapterFlagBitsSize() * 8` — 因为 `SetFlag`/`ClearFlag`（`src/eventinfo.c`）本身不对章节作用域索引做越界检查 — 随后翻转该位（若已置位则 `ClearFlag`，否则 `SetFlag`），并递增 `gDebugToolsProbe.debugFlagToggleCount`。
4. **RNG Inspect**（ID 8）— 检查时调用 `StoreRNState(seeds)`（`src/rng.c`）并将 `seeds[0]` 采样至 `gDebugToolsProbe.rngInspectSeedSample0`（直接读取当前真实的 LCG/斐波那契生成器状态，绝不重复实现）。确认时调用 `SetLCGRNValue(DEBUGTOOLS_TOOLS_RNG_SEED)` + `InitRN(AdvanceGetLCGRNValue())` — 与 `GameControl_PostIntro` 中第 2/4 章启动器用于确定性启动的固定重设惯用法完全相同（`DEBUGTOOLS_TOOLS_RNG_SEED` 与 `DEBUGTOOLS_FASTBOOT_RNG_SEED` 为独立常量，避免日志与测试混淆）— 并递增 `gDebugToolsProbe.rngReseedTransactionCount`。
5. **Save State**（ID 9）— 其兼容性检查保持**只读**：调用 `ClassifySramSaveCompat()`（`src/bmsave-lib.c`），仅读取全局存档头部与扩展元数据记录而绝不修改 SRAM 或任何存档块结构体，将结果采样至 `gDebugToolsProbe.saveCompatLastState` 并递增 `gDebugToolsProbe.saveCompatInspectCount`。该工具绝不会对实时 SRAM 目标调用 `BuildCurrentExpansionSaveMeta`、`InitGlobalSaveInfodata` 或任何写入器。Issue #128 仅在标题画面上扩展了这同一稳定菜单行，增加了经校验的 RAM 克隆/预览/Arm/最终 `L+R+A`/一次性继续流程；地图与出击准备界面仍仅保留只读的 Back 子菜单。其 Back 路径捕获实际的 `MenuProc::backBg` 边框几何尺寸、保留无清除取消行为并上报延迟返回结果。详见 [`debug_save_fixtures.md`](../debug_save_fixtures.md)。

### 主机执行证据

`DebugToolsExtendedToolsHostTests`（`tools/gba-playtest/tests/test_debugtools_registry.py`）将未经修改的真实源码 `src/debugtools_tools.c` 与真实 `src/debugtools_registry.c`、`src/debugtools_diag.c` 一同编译、链接并运行于 `tools/gba-playtest/tests/c/debugtools_tools_driver.c` 和 `debugtools_tools_host_stubs.c` 之上（后者为各工具调用的引擎子系统 — 光标/地图/上下文所有权、`GetConvoyItemCount`/`AddItemToConvoy`、`SetFlag`/`ClearFlag`/`CheckFlag`、`StoreRNState`/`SetLCGRNValue`/`InitRN`、`ClassifySramSaveCompat` — 提供小型可测试假实现，准确模拟相关辅助语义并记录调用效果）。单位驱动执行每一个 HP/能力/AI/状态回调，覆盖空地、阵亡、紫方、非规范、陈旧、值漂移、越界、Recovery/Condition、事件/战斗冲突、取消、无变化与强制拆卸控制用例。`test_unit_editor_executes_authoritative_engine_helpers` 还额外带段回收链接真实的 `src/bmunit.c` 与 `src/eventscr3.c`，在主机上直接运行 `SetUnitHp`、`UnitCheckStatCaps`、`SetUnitStatus[Ext]` 与 `ChangeUnitAi` 本体，而非夹具副本。同一套件还证明注册顺序（ID 5–9，确定性且幂等）、其余工具语义、满员运输队拒绝以及 Save State 的只读契约。Issue #128 的标题专属夹具状态机拥有各自的真实源码主机与 libmGBA 测试套件。禁用路径测试则编译禁用分支并证明行为与物理符号省略 — 禁用目标文件仅定义唯一空操作入口 `DebugTools_RegisterExtendedToolActions()`，无需**任何**引擎/菜单/硬件桩即可干净链接（一旦出现未定义引用即说明禁用路径引入了真实运行时依赖）。如今还包含经由地图中心驱动全部五项工具的实时运行时场景（镜像 `debugtools-map-hub-modern-debug.json` 的实时天气/迷雾证明）：`debugtools-tools-modern-debug.json`（门禁 `expansion-modern-debugtools-tools-check`，主机测试 `tools/gba-playtest/tests/test_tools_scenario.py`）进一步实证了真实光标目标、HP `17 -> 16 -> 17`、空地格拒绝、整片 SRAM 哈希一致、release 全零行为以及清理后地图仍可交互。规范人工流程与自动化映射为 `TC-DEBUGTOOLS-PROTOTYPE-003`。


## 主机测试

`tools/gba-playtest/tests/test_debugtools_registry.py`（经由 `python3 -m unittest discover -s tools/gba-playtest/tests -v` 运行）使用原生主机编译器直接测试未经修改的真实源码，而非重新实现或仅做模式匹配。Issue #11 收尾阶段在下述切片 1/2 测试类之外新增了 `DebugToolsDiagHostTests`（日志环形缓冲与断言记录）、`DebugToolsExtendedToolsHostTests`（五项有界工具）、`test_registry_id_and_label_validation`（两项新增 `DebugToolsResult` 结果码）以及 `DebugToolsCh4PrepLaunchScenarioSchemaTests`（第 4 章准备启动场景）— 每项证明的具体内容见上文“Fast Boot: Chapter 4 (Prep)”“诊断基础”与“五项有界校验工具”。

- `scripts/localization/tests/test_debugtools_localization.py` 加载生成的 `en`/`ja`/`zh-Hans`/`qps-ploc` 目录与已提交系统字体度量，逐一检查所有中心/确认/Back 标签是否满足实际的 `(MenuDef.rect.w - 1) * 8` 文本分配宽度，同时核对拼接状态行与本地化 Weather/Fog 标签/数值列是否符合真实 BG 几何尺寸。共享调试菜单宽度为 19 图块（18 文本图块），CJK 状态分配为 24 图块，均处于 30 图块 GBA 屏幕宽度以内。
- **`DebugToolsOverrideIdRegistryTests`** 对真实源码 `src/debugtools_actions.c`、`src/debugtools_tools.c`、`src/debugtools_music.c` 与 `src/menu_def.c` 运行同一套共享生产守卫（`_assert_override_registry_valid`）（解析其中显式 `DEBUGTOOLS_*_OVERRIDE_ID = <int>` 声明、`.overrideId` 赋值及活动 `overrideId == <int>` 分发判定，不宣称覆盖任意 C 语法）：校验 `DEBUGTOOLS_MUSIC_OVERRIDE_ID == 0xFB`、Issue #124 精确保留的阶段控制区间（`0xF6`–`0xFA`、`0xFC`）、所有已解析覆盖常量与活动 `menu_def.c` 分发 ID 间的唯一性，以及生成 C `switch` 在 GNU C11（`-std=gnu11`）下的编译通过性。配套负例测试在临时修改的 `src/debugtools_tools.c` 副本上调用同一共享守卫，证明其会拒绝保留阶段 ID 冲突（`0xF6`）、重复覆盖 ID 冲突及 `menu_def.c` 分发冲突，同时接受语义等价的纯空白排版调整（见 [`TC-DEBUGTOOLS-OVERRIDE-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-override-dedup-001-real-guard-debug-override-id-registry-and-negative-controls)）。
- **`DebugToolsRegistryHostTests`** 将真实 `src/debugtools_registry.c`（启用路径）与小型驱动（`tools/gba-playtest/tests/c/debugtools_registry_driver.c`）通过精确公共 API（`include/expansion_debugtools.h`）编译、链接并运行，证明：在独立内置存储之外贡献者容量精确为 9、追加顺序确定、越界读取返回 `NULL`、重复 ID/标签被拒绝、无效动作（`NULL` 动作/标签/回调）被拒绝、第 10 次贡献者注册返回容量已满 — 且所有拒绝调用绝不静默丢弃或篡改计数。其生命周期用例还链接未经修改的真实 `src/uimenu.c` `ProcessMenuSelectInput()`/`Menu_OnIdle()`/`EndMenu()` 路径并在 `qps-ploc` 下运行：全部 10 项内置与全部 9 项贡献者保持容量/顺序/回调身份不变；QPS 仅适配内置行而贡献者标签维持原始渲染器；R 分发在旧菜单仍存活时完成并仅由 yield 后的 Proc 结束它；经过 64 轮中心/翻页/切换字体子菜单循环后，精确恢复行所有者字体基线，同时完整保留贡献者在独立字体上的所有分配。第二项测试以 `-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0` 编译同一源码，证明行为（每个入口退化为禁用桩且 `gDebugToolsProbe` 保持全零）与物理符号省略（`nm` 在禁用目标文件中找不到 `gDebugToolsHubMenuDef`/`DebugToolsHub_*`）。主机编译仅传入 `-I include -I include/generated` — 刻意**不**引入 `tools/agbcc/include`，因为后者的 newlib `stdio.h` 会遮蔽系统头文件并在链接主机 libc 时造成未解析 `_impure_ptr` 错误。
- **`DebugToolsHotkeyCollisionHostTests`** 针对真实 `include/expansion_debugtools.h` 编译小段代码，证明其 `#error` 守卫确实生效（零掩码、两组保留软复位组合键），且未修改的默认标题/地图/出击准备掩码（由 `test_default_mask_compiles` 统一覆盖一次，见 [`TC-DEBUGTOOLS-DEFAULT-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-default-dedup-001-deduplicated-default-debug-hotkey-compile)）以及合法自定义掩码均可干净编译。
- **`DebugToolsOneEntryPathTests`** 检索真实源码以证明 `DebugTools_TitleHotkeyCheck()` 有且仅有 1 处调用点（位于 `src/titlescreen.c`）以及 1 处启用定义加 1 处禁用定义，并针对 `src/bmdebug.c`、`src/uidebug.c` 与 `src/menu_def.c` 强制执行单一合并编译符号边界（`test_dormant_tools_untouched`，见 [`TC-DEBUGTOOLS-DORMANT-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-dormant-dedup-001-consolidated-dormant-menu-debug-symbol-boundary)）。该主机检查在受支持的归档模式（`-std=gnu89`、`FE8_ARCHIVAL_BUILD=1`）、现代 release（`-std=gnu11 -fgnu89-inline`、`MODERN=1`、`NDEBUG=1`、`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`）、现代 debug（`FE8_EXPANSION_DEBUGTOOLS_ENABLED=1`）以及现代 debug 地图菜单可选模式（`FE8_EXPANSION_DANGER_OVERLAY_MENU=1`、`FE8_EXPANSION_BLUE_PHASE_DELEGATE=1`）四种预处理器配置下编译全部三个翻译单元，并通过 POSIX `nm -P` 检查全部已定义（全局与局部/`static`）及未定义符号，确认均未定义或引用任何 `DebugTools` 符号。这仅作为主机编译的符号边界证据，不宣称全文件不可变性或目标 ROM 执行，后者仍分别由 debug 与 release ROM playtest 门禁覆盖。
- **`DebugToolsScenarioSchemaTests`** 用 `gba_playtest` 自身的模式解析器校验两份中心场景 JSON，并断言 debug/release 场景使用完全相同的（现为双脉冲）输入脚本，同时以互补（而非相同）预期探测各自配置专属地址；断言 debug 场景在按 `A` 之前严格回放两次独立的 `SELECT + R` 脉冲（精确复现审查者松开再重按的场景形态）；并断言首次与第二次脉冲刚结束的两个检查点处 `hubOpenCount` 均读取为 `1`（重入保护修复的核心回归证明断言）。
- **`DebugToolsTimerFreezeTests`** 以两种方式证明空闲计时器冻结修复：结构层面检索 `Title_IDLE` 函数体，确认 `DebugTools_IsHubActive()` 守卫在文本上位于 `proc->timer_idle++` 之前且实际将其包裹在内（确保自增确实受条件控制而非前面恰好存在无关检查）；场景层面解析计时器冻结场景 JSON 中 `titleIdleTimerSample` 的十六进制预期值为整数，断言两个“中心保持打开”检查点精确相等（冻结）且关闭后检查点严格更大（恢复）— 由于场景 JSON 模式本身无法表达关系运算符，故在此主机测试中加以断言。
- **`DebugToolsChapter2LaunchLifecycleHostTests`** 证明挂起请求移交本身，将主机执行行为与链接期及结构性证明（先剥离注释，防止阐述代码*不应*做什么的说明文字反向满足或触发断言）相结合：
  - `test_launcher_pending_request_lifecycle_host_executed` 将真实 `src/debugtools_launcher.c`（启用路径）— 由直接调用真实公共 API 的 `tools/gba-playtest/tests/c/debugtools_launcher_driver.c` 驱动 — 链接至 `tools/gba-playtest/tests/c/debugtools_launcher_host_stubs.c` 并执行。该桩文件对 `Proc_Start`/`Proc_Find`/`Proc_Break` 进行调用计数，同时**刻意绝不定义** `Proc_EndEach`、`gProcScr_GameControl` 或 `gProc_BMapMain` — 从而只要已链接对象图的任何位置引用它们就会直接触发链接失败，而不仅止于漏测断言。该测试证明：武装请求绝不调用 `Proc_Start`/`Proc_Break`；重复武装不引发可观测变化；消费为一次性（每次武装 `DebugTools_ConsumePendingChapter2Launch()` 严格返回一次真随后返回假）；消费空请求为空操作；武装启动期抑制仅启动 1 个 Proc（观察者）；整个周期可在多次启动间反复重新武装。
  - `test_launcher_disabled_path_is_noop` 在 `-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0` 下独立编译、链接并运行 `tools/gba-playtest/tests/c/debugtools_launcher_disabled_driver.c`（无需任何桩或注册表），证明所有公共挂起请求/抑制入口均退化为无操作桩，且 `nm` 确认中心内部符号已被物理省略。
  - `test_launcher_never_references_gamectrl_or_proc_endeach` 与 `test_gamecontrol_chapter2_boot_never_bypasses_events_or_manually_loads_units` 在先去除 C 注释后检索真实源码文本，结构性确认 `src/debugtools_launcher.c` 在代码中从不提及 `Proc_EndEach`/`gProcScr_GameControl`/`gProc_BMapMain`，且 `GameControl_PostIntro` 的第 2 章启动分支仅写入 `gGMData.units[0].location`（唯一已记录的常规大地图行进定位），绝不修改任何其他 `gGMData.units[]` 字段。
  - `test_title_idle_consumes_pending_request_before_session_guard` 与 `test_title_idle_pending_branch_never_synthesizes_input` 检索 `Title_IDLE` 函数体，确认挂起请求在更宽泛会话守卫可能因分配器清理 yield 而推迟一帧之前即被消费，且挂起分支使用与常规 `A`/`START` 分支完全一致的 `SetNextGameActionId`/`Proc_Break` 对响应，绝不合成按键。
  - `test_gamecontrol_consumes_pending_launch_exactly_once_before_savemenu` 确认 `DebugTools_ConsumePendingChapter2Launch()` 在 `src/gamecontrol.c` 中恰好调用一次，且文本位置早于常规 `LGAMECTRL_EXEC_SAVEMENU` 分支。
- **观察者生命周期安全性主机测试**（在审查门禁发现初版设计可能在放弃运行时泄漏抑制或观察者后补充）通过 `tools/gba-playtest/tests/c/debugtools_launcher_driver.c` 驱动同一份真实 `src/debugtools_launcher.c`，纯粹凭借公共 API 与 `gDebugToolsProbe` 计数器证明：
  - 连续武装两次时同一时刻存活的观察者 Proc 严格不超过 1 个（`bootstrapObserverArmCount` 每次调用均递增，但 `Proc_Start` 的净存活观察者计数绝不超过 1 — 第二次武装内部的 `DebugTools_CleanupBootstrapObserver()` 会先结束第一个再启动第二个），且两次之后抑制均处于激活状态；
  - 显式调用 `DebugTools_CleanupBootstrapObserver()` 会结束观察者并将 `bootstrapSuppressionActive` 清零为假；
  - `DebugTools_NotifyTitleScreenStarting()` 在未抑制时为空操作，在激活时清除抑制（并递增 `observerTitleReturnCount`），且可安全重复调用；
  - 清理后重新武装会启动全新观察者并重新激活抑制（证明该周期不是永久一次性锁存）。
  - `test_wait_for_stable_player_phase_never_polls_title_screen_via_proc_find`、`test_observer_has_exactly_two_poll_termination_conditions_each_ending_via_proc_break` 与 `test_notify_title_screen_starting_is_a_noop_unless_suppression_active` 检索真实源码文本，结构性确认观察者轮询体绝不引用 `gProcScr_TitleScreen`/`Proc_Find` 检测标题（仅保留各自经 `Proc_Break` 结束的成功与超时两条分支），且返回标题检测完全依赖未激活时为空操作的事件驱动入口 `DebugTools_NotifyTitleScreenStarting()`。
  - `test_titlescreen_calls_notify_title_screen_starting_from_all_three_start_functions` 检索 `src/titlescreen.c`，确认全部三个 `StartTitleScreen_*` 函数在启动 `gProcScr_TitleScreen` 之前均调用 `DebugTools_NotifyTitleScreenStarting()` — 确保所有（重新）进入标题画面的真实路径全部覆盖而无遗漏。

### 切片 2 主机测试：地图/出击准备掩码与天气/迷雾动作

- **`DebugToolsMapPrepHotkeyCollisionHostTests`** 为 `FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK`/`_PREP_HOTKEY_MASK` 守卫镜像了 `DebugToolsHotkeyCollisionHostTests`：证明每个掩码的零掩码与两组软复位组合 `#error` 均会触发，证明各自针对裸 `R`/`L`/`START`（地图/出击准备阶段的原版按键）的冲突守卫均会触发，证明标题、地图与出击准备使用统一掩码时可干净编译（Issue #583），并证明二者的合法自定义覆盖均可干净编译（三组掩码共用的默认编译检查依托 `DebugToolsHotkeyCollisionHostTests.test_default_mask_compiles`）。
- **`DebugToolsUnifiedHotkeyHostTests`**（Issue #583）在启用与禁用两种构建下将未经修改的真实 `src/debugtools_registry.c` 与 `src/prep_menuproc.c` 链接至 `tools/gba-playtest/tests/c/debugtools_unified_hotkey_driver.c` 并执行，证明统一 `SELECT+R` 可在标题、地图与主出击准备菜单（`PrepMenu_CtrlLoop`）打开中心并先于裸 `R`/`B` 消费 `newKeys`，关闭中心后干净重绘 `AtMenu`/`PrepMapMenu`，拒绝旧版 `SELECT+L`/`SELECT+B`、模态帮助框与联机斗技场上下文，顺畅地从 `AtMenu` 移交挂起的选择器启动，并在 release 中保持无操作且省略 `PrepMenu_RedrawAfterDebugTools`。
- **`DebugToolsMapPrepOneEntryPathTests`** 为地图/出击准备调用点镜像了 `DebugToolsOneEntryPathTests`：校验 `DebugTools_MapHotkeyCheck()` 有且仅有 1 处调用点（`src/playerphase.c`），`DebugTools_PrepHotkeyCheck()` 有且仅有 2 处调用点（主出击准备菜单/准备地图菜单的 `src/prep_menuproc.c` 与出击准备查看地图的 `src/prep_sallycursor.c`），`src/debugtools_registry.c` 中各自仅有 1 处启用定义加 1 处禁用定义，并解析 `PlayerPhase_MainIdle`、`PrepMenu_CtrlLoop` 与 `PrepScreenProc_MapIdle` 以确认活动中心先于原版控制持有输入权并提前返回。`src/bmdebug.c`、`src/uidebug.c` 与 `src/menu_def.c` 的共享休眠菜单编译符号边界由 `DebugToolsOneEntryPathTests.test_dormant_tools_untouched`（[`TC-DEBUGTOOLS-DORMANT-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-dormant-dedup-001-consolidated-dormant-menu-debug-symbol-boundary)）统一覆盖一次，不再重复做第二次原始源码扫描。
- **`DebugToolsWeatherFogActionsHostTests`** 将未经修改的真实 `src/debugtools_actions.c`（启用路径）与真实 `src/debugtools_registry.c` 链接至 `tools/gba-playtest/tests/c/debugtools_actions_driver.c` 并执行，证明：两项动作（ID 2/3，“Weather”/“Fog”）幂等注册，与模拟第 2 章启动器规模的填充项共存时私有内置注册表保持有界，两项单项子菜单具备精确的 `MenuDef`/`MenuItemDef` 哨兵与 `onDraw`/`onIdle`/`onSelected` 回调接线（复用真实休眠 `DebugMenu_Weather*`/`DebugMenu_Fog*` 函数指针而非手写副本），`ProcScr_DebugMonitor` 生命周期所有权正确（Weather 仅在尚未存活时启动并仅在由本模块启动时结束；Fog 完全不触碰它），且 Back/`B` 返回中心动作列表。第二项测试编译禁用路径，证明全部适配器内部元素（两套静态动作/菜单项表、两个 `MenuDef`、全部 `*Selected`/`BuildMenuItems`/`OnEnd` 函数以及监视器所有权标志）均被物理省略 — 禁用目标文件仅定义唯一空操作入口 `DebugTools_RegisterWeatherFogActions()`，无需**任何**菜单/Proc/硬件桩即可干净链接（未定义引用即代表禁用路径产生了真实运行时依赖）。第三项结构测试在剥离注释后检索真实源码，确认从不出现 `SaveGame`/`Sram`/`WriteSaveBlock`/`Proc_Break`/`Proc_End`/`Proc_Delete`，且唯一的 `Proc_EndEach` 目标是 `ProcScr_DebugMonitor`。第四项确认 `src/debugtools_actions.o`/`src/debugtools_actions.c` 已同时接入 `ldscript.txt`（归档）与 `modern.mk`（现代）。
- **`DebugToolsMapPrepScenarioSchemaTests`** 为三份新增场景文件镜像了 `DebugToolsScenarioSchemaTests`：以 `gba_playtest` 模式解析器校验全部三份文件；确认 `debugtools-map-hub-modern-debug.json` 的两次快捷键脉冲复用与标题中心相同的重入保护形态（重复脉冲前后 `hubOpenCount` 不变）且末段检查点证明关闭中心后地图仍支持光标交互；确认两份 `-modern-release.json` 镜像场景逐字复用 `debugtools-hub-modern-release.json` 自身的帧脚本作为前缀（而非手写近似）且不携带帧缓冲预言机 — 改为断言全零的 `gDebugToolsProbe` 字段加上在追加快捷键尾段期间保持恒定的实时大地图语义进度标量（`chapterIndex`/`faction`/光标）（常驻守卫 `test_release_negatives_forbid_any_framebuffer_and_require_semantic_probes` 亦拒绝任何重新引入的帧缓冲或指针预言机）；并确认输入脚本中所用地图/出击准备掩码与头文件实际配置的默认掩码一致（使场景绝不会悄然偏离真实编译生效的快捷键）。

位于 `tools/gba-playtest/tests/c/` 下的仅限测试夹具源码（对少量硬件/菜单引擎符号的桩实现，仅用于满足注册逻辑引用而无需在聚焦注册的主机测试中真正运行）绝不被 `modern.mk`/`Makefile` 引用，亦不属于发布功能的一部分。

## 安全边界与扩展规则

- 贡献者**只能**使用 ID 14–65535 并通过 `DebugTools_RegisterAction()` 添加调试动作；ID 1–13 为保留内置动作，传入会返回 `DEBUGTOOLS_ERR_ID_RESERVED`。严禁直接编辑 `gDebugToolsHubMenuDef` 或 `sHubMenuItemDefs`，严禁新增第二处标题画面（或其他任意位置的）快捷键调用点 — 本切片的单一入口路径是硬性约束，而非起步约定。
- `src/bmdebug.c`、`src/uidebug.c` 与 `src/menu_def.c` 中的休眠调试菜单与 `DebugTools` 保持隔离（无任何已编译的 `DebugTools` 符号定义或引用，已由主机端 `DebugToolsOneEntryPathTests.test_dormant_tools_untouched` 校验）且保持不可达。受支持的单位/运输队/标记/RNG 工具均为带类型、有界、仅限 debug 的动作；不存在存档/金钱/原始内存编辑器。
- 本功能绝不拆毁或重建任何游戏玩法 Proc（不对 `gProcScr_GameControl` 执行 `Proc_EndEach`/`Proc_Start`，不重定向 `gProc_BMapMain`）。唯一新增的 Proc 是上述有界单 yield 菜单切换助手。中心仅负责武装/消费挂起请求标志，而 `Title_IDLE` 的 `Proc_Break` 与 `GameControl_PostIntro` 的 `Proc_Goto` 均作用于已存在并继续运行常规生命周期的既有 Proc。
- 一次性启动期抑制窗口（`src/bm.c`、`src/playerphase.c`、`src/soundwrapper.c`）仅门控恰好落入确定性第 2 章启动开场过渡期内的每阶段自动中断存档与曲目解锁持久化写入；每次启动仅武装一次，并保证通过三条有界路径之一清除：抵达首个稳定玩家回合、中途放弃返回标题画面（`DebugTools_NotifyTitleScreenStarting()`），或超过正常启动时长的安全超时 — 因此任何中断/失败的启动都绝不会把抑制状态（或其观察者 Proc）遗留到后续真实用户会话中。重新武装具有幂等性：每次在启动严格 1 个新观察者前总会清理所有残留观察者与标志。在抑制窗口之外以及对于所有常规用户触发的中断存档或曲目解锁，本切片绝不执行持久化 SRAM 写入、不使用墙钟/时间相关状态，也不引入非确定性 RNG。

## 下游用途：Issue #2 的深度写入 -> 重新加载证明

本启动器同时充当 Issue #2 存档格式工作所依赖但自身不拥有的通用干净启动游戏状态夹具。`tools/gba-playtest/
scenarios/savesuspend-resume-modern-debug.json` 逐字复用中心场景自身的帧序列作为前缀（Fast Boot: Chapter 2 快捷键 -> 中心 -> 启动器），随后驱动一次常规手动地图菜单**中断（Suspend）**、一次真实**软复位**组合键，以及常规标题/存档菜单**继续（Resume）**路径，从而证明经由引擎常规存档路径完成的真实 SRAM 写入/读取持久化 — 完整证明与探针详见 `docs/save_format.md` 的“Save/load acceptance status”一节。这补齐了 Issue #2 此前延后的写入 -> 重新加载验收缺口，也解释了为何上述启动器保持仅限 debug 而非面向 release 开放：release 构建没有等价的确定性入口可驱动该场景，因此该证明（同启动器自身一样）不适用于 `MODERN_CONFIG=release`。

## Issue #11 剩余范围（Issue #11 收尾）

Issue #11 冻结的收尾检查清单已端到端落实 — 完整逐项代码与测试/命令证据映射见 `reports/debugtools_issue11_closure.md`。此前尚待补齐的实时出击准备界面到达现已**达成**（首条）。其余明确且如实保持未覆盖的范围非常有限：

- **实时出击准备界面到达 — 已达成。** 两半均已实机/模拟器实证：其一为选择器直达第 4 章带类型请求/提交并抵达出击准备界面（`debugtools-selector-chapter-modern-debug.json`：目标 `0x1104`、严格一次消费、`gPlaySt.chapterIndex == CHAPTER_L_4`、准备标志置位、SRAM 未变）；其二为统一 `SELECT+R` 出击准备快捷键（`debugtools-ch4-prep-positive-modern-debug.json`，主机测试 `tools/gba-playtest/tests/test_prep_positive_scenario.py`，测试用例 [`TC-DEBUGTOOLS-HOTKEY-001`](../test-cases/debugtools.md#tc-debugtools-hotkey-001-unified-selectr-debug-tools-hotkey-across-title-prep-and-map-screens)）。正例场景直接在实时主出击准备菜单（`AtMenu` / `PrepMenu_CtrlLoop`，`gBmSt.lock` `2 -> 3 -> 2`）以及实时出击准备查看地图（`PrepScreenProc_MapIdle`，`gBmSt.lock == 1`）上触发 `SELECT+R`：在 `gPlaySt.chapterStateBits`（`0x020210b8`）保持 `PLAY_FLAG_PREPSCREEN`（`0x10`）期间，`DebugTools_PrepHotkeyCheck()` 对 `PLAY_FLAG_PREPSCREEN` 的观测计数（`gDebugToolsProbe.prepScreenObservedCount`，`0x02031854`）在运行时依次推进 `0 -> 1 -> 2 -> 3 -> 4`，第二次 `SELECT+R` 按键保持幂等且安全返回仍存活的出击准备界面。门禁：`expansion-modern-debugtools-prep-check` 的 DEBUG 分支（RELEASE 验证编译剔除的 `SELECT+R` 镜像）。由于启动器与快捷键在 release 构建中全部编译剔除，故仅限 debug。
- **经由地图中心驱动全部五项有界工具的实时运行时场景 — 已达成。** `debugtools-tools-modern-debug.json`（门禁 `expansion-modern-debugtools-tools-check`，主机测试 `tools/gba-playtest/tests/test_tools_scenario.py`）复用已验证的 Fast Boot: Chapter 2 地图中心前缀，打开真实地图中心（`registeredActionCount == 10`），从各自真实中心菜单行驱动全部五项工具，并逐一断言语义效果与安全返回中心（全部使用重定位无关的 `gDebugToolsProbe`/`gPlaySt`/`gBmSt` 标量）：Unit Inspect 解析艾瑞珂（16/16），随后独立确认执行完全恢复（`unitHealTransactionCount 0 -> 1`；因艾瑞珂初始满血，受伤->满血的逐字节精确 HP 差值仍由主机证明承担）；Convoy 数量经检查/确认添加/再检查从 `0 -> 1`；Flag 经检查/确认翻转从 `0 -> 1`（`chapterIndex == 2`）；RNG 种子经检查/确认重设/再检查从 `0x0000ee77 ->
  0x0000690b`；Save State 只读分类为 `SAVE_COMPAT_CURRENT`（检查计数 `0 -> 1`，按 Back 不变）。最后一项工具完成后按 `B` 关闭中心，地图依然可交互（玩家光标 `0x06 -> 0x07`）。主机执行测试（未经修改的真实 `src/debugtools_tools.c`）继续提供与实时运行互补的逐字节修改与非法输入证明；配置参数化的 release 镜像则证明相同输入为已编译剔除的全零空操作。
- **任天堂遗留 `AGBPrint*` 打印协议、交互式调试器与任意内存编辑器**仍是明确且刻意的非目标。Issue #68 独立的有界 mGBA 调试寄存器传输通道并未赋予这些遗留声明 mGBA 专属语义。详细理由见 `reports/debugtools_issue11_closure.md` 的“Explicit non-goals”一节。屏幕 BG2 诊断行加上有界日志环形缓冲与断言记录（`src/debugtools_diag.c`）构成该子系统长期保留的可见/可查询替代方案。
- **将 `bmdebug.c`/`uidebug.c`/`menu_def.c` 中其余休眠的章节选择器/BGM 提交工具迁入新注册 API**（已先行迁移天气/迷雾；特别是章节/遭遇战选择器亦将打通上述实时出击准备画面缺口）不属于本次收尾的 WHAT 范围，仍保留为边界清晰的后续工作。

## 发布安全的 mGBA 日志输出（Issue #68）

`include/expansion_log.h` 为现代框架提供了小巧、带类型且仅限主线程的诊断传输通道。它与结构化调试工具环形缓冲相互独立：环形缓冲继续作为 ROM 内有界诊断记录，而本 API 则向 mGBA 的 `gba.debug` 日志器发送临时开发者消息。

本 API 接受从 `EXPANSION_LOG_FATAL` 到 `EXPANSION_LOG_DEBUG` 的级别，并返回显式的 `enum ExpansionLogStatus`。`ExpansionLog_Write` 接受以 NUL 结尾的字符串；`ExpansionLog_Printf`/`ExpansionLog_VPrintf` 支持有界的 `%`、`%c`、`%s`、`%d`/`%i`、`%u`、`%x`/`%X` 与 `%p` 格式化。每条消息最多容纳 255 字节可见 ASCII 字符加终止符；超长消息返回 `EXPANSION_LOG_TRUNCATED`，不支持的格式说明符与非法参数返回显式错误码。

本功能仅受既有 `FE8_EXPANSION_LOGGING_ENABLED` 门控开关控制。现代 debug 构建启用它；现代 release 构建将所有便捷宏编译为 `((void)0)` 且不求值参数，并彻底省略后端实现、mGBA 寄存器访问与仅限调试的消息字面量。归档 agbcc 路径不编译 `src/expansion_log.c`，因此不产生任何目标文件、布局或行为影响。刻意不设立第二个日志功能开关。

在启用构建中，`ExpansionLog_Init` 向 `0x04FFF780` 写入 mGBA 官方握手值 `0xC0DE`，并要求在写入 `0x04FFF600` 的 256 字节负载区或 `0x04FFF700` 发送寄存器之前必须读回 `0x1DEA`。可用性会被缓存。握手失败时返回 `EXPANSION_LOG_UNAVAILABLE` 且不发送任何内容，确保实机与不支持的模拟器快速失败关闭，而不是假装消息已送达。严禁在中断处理程序内或重入调用本 API。

交互式 mGBA SDL 捕获时，请使用隔离的配置与日志路径：

```bash
mgba -C logToStdout=1 -C logLevel.gba.debug=127 build/expansion-modern/debug/aapcs/fireemblem8.gba
mgba -C logToFile=1 -C logFile=build/mgba-debug.log \
  -C logLevel.gba.debug=127 build/expansion-modern/debug/aapcs/fireemblem8.gba
```

`expansion-modern-debuglog-check MODERN_CONFIG=debug MODERN_ABI=aapcs` 通过真实 libmGBA 核心捕获确定性的 `FE8LOG ready` 启动消息。运行对应的 release 命令即可证明负例：

```bash
make expansion-modern-debuglog-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-debuglog-check MODERN_CONFIG=release MODERN_ABI=aapcs
```

第一条命令实现 **TC-DEBUGLOG-001**：从干净的 debug ROM 正常启动，在 mGBA 的 `gba.debug` 输出 info 级别观察到一条 `FE8LOG ready` 记录。主机桩测试还验证了成功与失败握手、全部严重级别编码、格式化及 256 字节边界。第二条命令实现 **TC-DEBUGLOG-002**：在 release 下运行同一路径，观察到零条输出，并验证目标 ELF 省略了后端符号与 ready 字符串。两个用例均不涉及存档、生成数据、本地化、资源分配或调试工具环形缓冲交互；唯一的 debug 资源成本是由常规链接器预算检查度量的代码/ROM 数据体积。

## 测试人员操作流程

[`TC-CORE-006`](../test-cases/core-framework.md#tc-core-006-debug-tools-are-debug-only) 记录了干净启动调试中心的完整步骤、各项有界工具的语义效果、安全返回地图以及 release 编译剔除负例对照。

## 临时回合与阵营控制（Issue #124）

Issue [#124](https://github.com/laqieer/fireemblem8-expansion/issues/124) 是一项直接叠建于既有调试工具会话与 #85/#87 阶段控制契约之上的**框架能力**。它扩展现有的本地化 **Flag/Chapter** 子菜单，而不新增中心、阶段路由器、原型回调或持久化配置界面。

该子菜单在状态行中采样当前回合数与红/绿阵营模式。其有界、显式确认行每次恰好排入一条请求：

- **Apply Turn +1** 与 **Apply Turn -1** 仅接受引擎范围 `1..999`。二者的菜单覆盖 ID 分别独立保留为 `0xF6` 与 `0xFC`；`0xFC` 严禁与 Music Preview 的 `0xFB` 覆盖冲突（已由 `DebugToolsOverrideIdRegistryTests` 校验，见 [`TC-DEBUGTOOLS-OVERRIDE-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-override-dedup-001-real-guard-debug-override-id-registry-and-negative-controls)）。
- **Apply Red/Green CPU** 记录显式的单阶段常规电脑控制路径。
- **Apply Red/Green Block** 仅抑制所请求的下一个红方或绿方电脑阶段，并在再下一个阶段开始前恢复常规电脑控制路径。

仅当地图处于稳定可交互的蓝方 `PLAYER` 阶段时才接受请求：地图与玩家阶段 Proc 必须存活；不得存在任何玩家动作、电脑/狂暴阶段、事件、战斗、淡入淡出或镜头 Proc 占用地图；且 #85 必须未报告失败。`GetGameLock()` 必须等于正常稳定地图的 1，或在活动调试工具会话持有唯一附加锁时精确等于 2；孤立锁与多余锁一律拒绝。在这些所有权守卫下直接调用请求 API 会快速失败关闭：递增拒绝遥测、记录 `DEBUGTOOLS_PHASE_CONTROL_ERR_UNSAFE_BOUNDARY` 并刷新采样的回合/模式，但绝不排入、应用或恢复请求。同一时间最多允许挂起一条请求：第二条请求会返回带类型的挂起错误而不覆写原请求，原请求随后仍按常规生命周期被消费或过期。请求不会在菜单回调中直接生效；`BmMain_StartPhase` 仍是唯一阵营路由器，并在对应边界消费匹配的红/绿请求。回合请求在阶段切换之后、`RunPhaseSwitchEvents` 之前生效，使目标阵营的阶段切换事件能观测到所请求的回合数。`BLOCKED` 请求使地图主控直接跳至机关前尾段，同时跳过常规电脑与狂暴电脑两个子 Proc；因此红方不会凭空产生机关处理，绿方则在下阶段前保留原版 `gProcScr_UpdateTraps` 与 `DecayTraps` 结算。

对红方和绿方请求 `PLAYER` 属于封闭的带类型拒绝，因为现有 `PlayerPhase_CommitActiveUnitMove` 仅提交蓝方单位移动，把其他阵营导向它无法证明安全语义。对蓝方发起请求同样是封闭拒绝：#85 是唯一的蓝方控制器，而 #87 保持其单阶段委派适配器角色。因此当 #85/#87 蓝方电脑阶段正在运行时，会拒绝本子菜单的请求，绝不制造重叠所有者。

请求状态是无指针、无堆分配的固定大小 EWRAM 数据，会在新地图、重开、继续、`EndBMapMain` 以及强制调试工具会话清理时清零。重置已排入请求会记录过期/恢复，绝不会将其带入存档、中断、换章、返回标题或软复位。已生效的回合修改仅在调试专属 EWRAM 中保留修改前原回合数：所有 `WriteSuspendSave` 路径都会借助不可变游玩状态快照临时序列化该原始回合数，随后恢复实时请求的回合数供阶段事件使用；最终中断字段亦在存档块发布前以同一保留值写出。每次原生绿转蓝回合自增都会按引擎 999 上限推进该保留基线，使后续存档遵循常规持久回合推进而非把回合冻结在修改前的值。因此重新 Resume 会恢复当前的持久基线；除既定的构建元数据归一化区间外，对照组与修改组的整片 SRAM 镜像完全相等。当 PlayerPhase 调度器不在 `PlayerPhase_MainIdle`、活动单位持有存活 MU 或单位动作流水线正在运行时，请求同样会被拒绝；移动、战斗、道具与救出阶段均无法排入边界覆盖。在 debug 构建中，探针记录采样回合/模式以及请求、应用、拒绝、过期、恢复计数和最后一次带类型请求及结果；release 构建保持 #124 之前的 `gDebugToolsProbe` 体积与全零契约，同时物理省略请求状态、阶段控制探针扩展及全部 `DebugToolsPhaseControl*` 代码。全程不读写任何 `gPlaySt.config.debugControlRed`/`debugControlGreen` 标志位，因此存档布局、纪元、配置身份、生成数据与归档行为均毫无改动。

既有子菜单保持有界：8 个活动行加终止符，低于 `MENU_ITEM_MAX == 11`。全部 9 条新增消息 ID（121–129）保持稳定并在每个已编写语言目录中完成翻译，但其 `debug_only` 发射策略会在 release ROM 中省略它们的目录索引与 UTF-8 文本负载。仅限 debug 的请求状态经 ARM 目标文件检查限定在 16 字节以内；48 字节的探针扩展同样仅限 debug，完整保护 release 的 EWRAM 与布局。

### TC-DEBUGTOOLS-PROTOTYPE-002：临时回合与阵营控制

- **功能 / 起源 Issue：** `transient-debugtools-phase-control` / [#124](https://github.com/laqieer/fireemblem8-expansion/issues/124)。
- **受支持配置或产物：** 正例路径为现代 AAPCS debug ROM；省略负例为匹配的现代 AAPCS release ROM。
- **前置条件与干净起始状态：** 手动测试时从处于普通蓝方 `PLAYER` 阶段、无事件/战斗/淡入淡出/镜头移动或活动单位动作的干净实时地图开始。确定性自动化复用 #87 的已恢复第 2 章地图夹具以抵达同一稳定状态。
- **操作步骤：** 打开地图调试中心，进入 **Flag/Chapter**，检查回合与红/绿状态，选中一条本地化的 **Apply** 行，关闭中心，并结束当前蓝方阶段。对于 `BLOCKED`，观察所请求的红方或绿方阶段在两个电脑子进程均未行动的情况下直接略过；绿方仍执行其常规机关更新/衰减尾段；随后观察下一次同阵营阶段自动恢复常规电脑控制。
- **预期结果：** 单次确认请求产生一次请求、应用与恢复的遥测状态迁移。回合数在阶段切换之后、目标阵营阶段事件之前变化；被阻断阵营仅跳过一次；红/绿 CPU 仍沿既有路径运行；关闭子菜单与中心后地图输入正常恢复。自动边界中断存档保存修改前原回合数，尽管实时边界观测到所请求回合数，但一次全新的常规 Resume 仍恢复持久化原回合数；在之后自然发生绿转蓝切换时，实时回合与持久回合均通过常规 999 上限调度器同步推进 1 回合。
- **负例对照：** Back/取消保持状态不变。越界回合、蓝方/未知阵营、`PLAYER` 模式、活动事件/战斗/镜头状态、已有挂起请求、移动/MU、战斗、道具、救出、活动 #85/#87 蓝方电脑所有权、强制生命周期重置以及 release 输入均在不产生持久化写入的情况下拒绝或过期。release 目标文件省略请求符号并保持探针字段全零。重复、失败、过期与重置的中断路径均恢复实时回合且不遗留序列化交换状态。
- **交互与存档兼容性：** 依赖 #85 且作为 #87 的叠加子项；无独立控制器、与 #87 蓝方标记无冲突、无功能开关，也无存档字段、迁移、纪元或配置身份输入。
- **自动化验证：** `test_debugtools_phase_control.py` 在合法与对抗状态下执行真实请求函数、`BmMain_ChangePhase`、`BmMain_StartPhase`、强制地图拆卸与强制调试工具会话清理；验证阶段事件顺序、在 BLOCKED 下符合条件的狂暴子进程被绕过同时绿方机关更新/衰减保持生效、战斗/淡入淡出拒绝、ARM 请求状态上限、release 布局/符号省略、所有已编写语言目录以及重复/失败/过期中断写入器对抗用例。`expansion-modern-debugtools-phase-control-check` libmGBA 场景在实时子菜单中选中 **Apply Turn +1**，借助 #87 原生单阶段 Charge 策略与已恢复地图夹具跨越真实红方边界、捕获真实自动中断、在仅归一化既有元数据区间的前提下比对修改组与对照组的整片 SRAM 镜像，随后启动全新模拟器进程并恢复原始已存回合数；稍后的蓝方边界捕获证明保留中断基线在第二次全新 Resume 前已推进至原生下一回合。该门禁同时运行匹配的 release 全零负例。
- **清理与局限：** 按 Back 退出；仅在清理忽略构建产物时使用 `make clean_fast`。本功能并非红/绿方手动操作、持久 AI 策略、任意回合编辑、战略系统或原生原型菜单导入。

## 带类型的视觉/状态诊断（Issue #127）

Issue #127 为现有调试中心增加了只读、固定布局的诊断提供器与两张有界视图。它不注册新动作：内置 ID `1..10`、贡献者 ID `11..65535`、两套 9 条目容量及合并注册表自省均保持不变。

```c
enum DebugToolsResult DebugTools_CaptureDiagnostics(
    struct DebugToolsDiagnosticsSnapshot* out);
```

`struct DebugToolsDiagnosticsSnapshot` 精确占 `0x40` 字节。其有效性掩码区分公共、地图、光标与单位字段，使不可用数值绝不会被误认为真实零值。公共字段包括捕获序号、游戏时钟、Proc 数量、三字 RNG 状态、已注册动作数、结构化日志计数/末次事件码以及断言计数/末次断言码；地图/出击准备字段包括章节、回合、阵营、天气、迷雾视野、光标坐标以及经边界校验的光标单位槽位、角色/职业 ID 与当前/最大 HP。

该提供器仅限主线程，且仅在由权威快捷键调用点打开的会话期间成功。传入 `NULL` 返回 `DEBUGTOOLS_ERR_INVALID_ARGUMENT`；标题/地图/出击准备上下文冲突返回 `DEBUGTOOLS_ERR_CONTEXT_UNAVAILABLE`；禁用构建将非 NULL 输出清零并返回 `DEBUGTOOLS_ERR_DISABLED`。捕获过程绝不推进 RNG、不写日志、不修改游戏状态，也不触碰 SRAM。

在已注册动作页之后按 `R` 依次进入 State、Engine，再循环回到首个动作页。每张诊断视图包含 8 行只读数据、Refresh 与 Back，共 10 个活动行，处于 `MENU_ITEM_MAX == 11` 以内。仅在进入视图时及每次边沿检测到的 Refresh 按键时捕获一次，不做定时器或逐帧刷新。

| 上下文 | 可用性 |
| --- | --- |
| 标题画面 | `Title_IDLE`；仅公共/RNG/日志/断言/Proc/动作字段 |
| 实时地图 | `PlayerPhase_MainIdle`；完整地图/光标字段，仅当光标下存在有效单位时提供单位字段 |
| 出击准备 | 带 `PLAY_FLAG_PREPSCREEN` 的 `PrepScreenProc_MapIdle`；相同的经校验地图/单位字段 |
| 战斗、战斗事件、地图动画、淡入淡出、其他画面 | 在任何显示写入前即判定不可用 |

战斗画面因渲染器独占 BG、OBJ、窗口、混合、调色板甚至 HBlank 状态，继续保持不可用。休眠的黑白/状态快捷键、零售版 `DebugMapMenu_DisplayInfo*`、任意事件/内存/Proc 浏览器、VRAM/OAM 估算与性能剖析仍属非目标。

### 显示所有者与恢复

单个带 `PROC_SET_END_CB` 的 Proc 拥有整个内置会话，且每个菜单均为其阻塞子进程，因此常规 Back、延迟动作/视图/子菜单切换、`EndAllMenus`、显式强制关闭、所有者 `Proc_End` 与软复位全部收敛到幂等的所有者结束回调。在首个菜单之前，它先捕获 BG0/BG1 矩形区域、BG 偏移、活动字体指针/计数器、动画调色板项与游戏锁基线；结束时先恢复它们并调度 BG 同步，随后才释放会话守卫。

诊断所有者与视图在捕获矩形内使用常规 `MenuProc`/`Text` 渲染，独立于光标单位编辑器的有界子菜单状态。该功能仅向常规 debug 构建增加 `0x08` 字节持久序号/上下文状态；其专用标量运行时产物仅在测试宏下增加探针。release 构建省略所有者、视图与备份，仅保留公共禁用桩。归档路径无任何源码、链接或布局变化。

规范的人工步骤与纯标量主机/libmGBA 映射见 [`TC-DEBUGTOOLS-DIAGNOSTICS-001`](../test-cases/debugtools.md#tc-debugtools-diagnostics-001-typed-state-and-engine-diagnostics)。不以截图或帧缓冲哈希作为验收预言机。

## 手动测试易用性修复（Issue #599）

Issue #599 在完全不触动 `MODERN_CONFIG=release`（`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`）与 `FE8_ARCHIVAL_BUILD`（release 增量为 `0` 字节）的前提下，修复了现代 `debug` 构建实时手动测试（`2026-12-22 16-16-57.mp4`）中反馈的七项易用性与正确性缺陷：

- **Weather（`src/debugtools_actions.c`）**：移除原先坏掉的 `ProcScr_DebugMonitor`（`{ PROC_END }`）依赖（该依赖导致 `DebugMenu_WeatherDraw`/`Idle` 解引用 `NULL->unk_58` 即 GBA BIOS `0x00000058`，在 `zh-Hans` 下打印出 `"被盗走了"`），改为自有 `sWeatherSelectedIndex` 状态、`SetWeather()` 与 `MSG_6B1..MSG_6B7`（`src/bmdebug.c` 保持不动）。
- **Fog（`src/debugtools_actions.c`）**：修复颠倒的 `gTextIds_OnOff[]` 显示（`chapterVisionRange == 0` 时显示 `OFF`，激活时显示 `ON <N>`），并支持在非迷雾章实时开启迷雾（在 `0` 时按 `RIGHT` 激活默认视野 `3` 或 `initialFogLevel`，`LEFT`/`RIGHT` 在 `0..8` 步进，按 `A` 经 `UpdateMapViewWithFog()` 在 `0 <-> default` 间切换）。
- **上下文门控（`src/debugtools_registry.c`、`src/debugtools_diagnostics.c`）**：在标题画面将地图/战役专属动作（`Weather`、`Fog`、`Unit Inspect`、`Convoy Inspect`、`Flag/Chapter`）标为 `MENU_DISABLED`，在出击准备 `AtMenu` 将 `Weather`、`Fog`、`Unit Inspect` 标为 `MENU_DISABLED`，保持行号稳定并避免破坏标题/出击准备背景。
- **直达 Fast Boot: Chapter 2（`src/gamecontrol.c`）**：将 `DebugTools_ConsumePendingChapter2Launch()` 路由至位于 `NODE_IDE` 的 `LGAMECTRL_EXEC_BM_EXT`（与 `Chapter/Skirmish` 对齐），跳过大地图教学与过场剧情。
- **Unit Inspect（`src/debugtools_tools.c`）**：在第 0–1 行显示本地化角色名与职业名（经 `DebugToolsTools_UnitMenuOnInit` 将初始光标置于第 2 行 `Confirm Heal to Full`），顶部状态横幅显示 `<Name> cur/max`，以 `GetUnitStatusName()` 取代原始十六进制显示可读状态名，并在 AI1/AI2 数值旁显示简洁的本地化预设说明。
- **Convoy Inspect（`src/debugtools_tools.c`）**：用交互式有效道具选择器取代原先静默添加 0 耐久 `ITEM_VULNERARY` 的行为（`LEFT`/`RIGHT`、`L` +10 遍历 `1..ITEM_ID_CONFIGURED_CAP`，默认 `ITEM_VULNERARY`，通过 `MakeNewItem()` 打包满耐久），并新增显示已存道具名称与剩余使用次数的运输队槽位浏览行。
- **Flag/Chapter 与 R 键帮助框（`src/debugtools_tools.c`、`src/debugtools_registry.c`、`texts/expansion/*`）**：新增带实时 `ON`/`OFF` 显示的 `LEFT`/`RIGHT` 章节标记 ID 选择、更清晰的 `C<ch> T<turn>` 状态与 `zh-Hans` `禁止行动` 标签，以及原生 `R` 键帮助框（`MenuAutoHelpBoxSelect` + `StartHelpBoxString`，屏蔽标题画面并在强制清理时关闭）。所有新增目录键均标记 `"emission": "debug_only"`。

依赖项：既有 Debug-Tools 注册表/诊断/动作/工具/gamecontrol 及 `texts/expansion/` 目录（`debug_only`）。冲突项：无。测试人员操作流程：[`TC-DEBUGTOOLS-USABILITY-001`](../test-cases/debugtools.md#tc-debugtools-usability-001-functional-weatherfog-titleprep-context-gating-direct-fast-boot-unitconvoyflag-usability-and-r-helpbox)。

### Issue #610 诊断刷新、标记阶段控制可见性与子菜单打磨

- **诊断 `Refresh` 的 VRAM 安全性（`src/debugtools_registry.c`、`src/debugtools_registry_legacy.inc`、`src/debugtools_tools.c`）**：`DebugToolsHub_BuiltinActionRowDraw`、`DebugToolsTools_LocalizedMenuItemDraw`、`DebugToolsFlag_TurnMenuItemDraw` 与 `DebugToolsFlag_ModeMenuItemDraw` 在绘制前均调用 `ClearText(&item->text)` 并重置默认白色字体，从而在 `State`/`Engine` 反复触发 `Refresh` 调用 `RedrawMenu(menu)` 时绝不会不断向 `item->text` 追加绘制或溢出到相邻横幅 VRAM 图块。
- **一致的 `Engine` `PROC` 快照与带标签 `State` N/A 行（`src/debugtools_registry.c`）**：诊断视图在 `StartMenuCore` 生成诊断 `MenuProc` 与各 `MenuItemProc` 后立即刷新初始快照（在保持精确 `captureCount == 6` 的同时消除首次 `Refresh` 时 `8 -> 17` 的 `PROC` 跳变）；不可用的 `State` 地图/单位行在 `N/A` 前保留各自的本地化字段标签（`CH`/`W`/`U`/`HP`）。
- **Flag/Chapter 出击准备门控与挂起回合可见性（`src/debugtools_tools.c`、`texts/expansion/*`）**：在安全玩家阶段边界之外（如出击准备界面）通过 `MENU_DISABLED` 禁用第 1–6 行阶段控制项；挂起回合覆盖在横幅中显示为 `T<cur>><target>` 并以绿色高亮对应行；`debug.help.flag_turn`/`debug.help.flag_faction` 明确阐释单条挂起、下阶段生效的契约。
- **Save State `(S:<state>)` 横幅、BGM 顶栏与 R 键帮助框（`src/debugtools_tools.c`、`src/debugtools_music.c`、`texts/expansion/*`）**：非标题画面下的 `Save State` 在 `Title Only` 旁保留所检测到的 `(S:<state>)` 状态码，`BGM Preview` 绘制实时 `BGM <idx>/<total> (#<id>)` 顶部横幅，并为 `RNG Inspect`、`Save State` 与 `BGM Preview` 接入本地化 `debug_only` `R` 键帮助框（`170..172`，release 零增量）。

依赖项：既有 Debug-Tools 注册表/诊断/工具/音乐及 `texts/expansion/` 目录（`debug_only`）。冲突项：无。测试人员操作流程：[`TC-DEBUGTOOLS-DIAGNOSTICS-REFRESH-001`](../test-cases/debugtools.md#tc-debugtools-diagnostics-refresh-001-diagnostics-refresh-vram-safety-consistent-engine-proc-count-flag-prep-gatingpending-turn-banner-and-savebgm-polish)。

