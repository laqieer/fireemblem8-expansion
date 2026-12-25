# 入门特性（issue #6）

🌐 [English](../starter_features.md) | [日本語](../ja/starter_features.md) | **简体中文**

## 可选休闲阵亡策略（issue #34）

`EXPANSION_CASUAL_MODE` 是一个独立的、默认关闭的 GNU Autoconf/Make/C 开关
（`./configure --enable-casual-mode`）。启用后，公开接口 `ExpansionCasualMode_MarkDefeat`
仅由普通战斗与斗技场的我方阵亡处理函数调用。`ChapterChangeUnitCleanup` 会在过关边界恢复
这些被标记的单位，完整保留其 PID、职业、属性、道具栏、BWL 战败记录以及现有存档/中断序列化格式。

剧情杀、地形陷阱与显式永久离队仍直接调用 `UnitKill`，绝不会被标记。该标记复用普通存档中现有
紧凑单位状态标志的未使用位以及中断存档中现有完整状态字，无需变更存档布局或递增
`EXPANSION_SAVE_COMPAT_EPOCH`。默认关闭路径不标记也不恢复任何单位。它与入门机制/内容/本地化
开关无任何依赖或冲突；受支持组合仅为严格按二进制校验的默认态（`0`）与启用态（`1`）。

四个独立、默认关闭的构建开关在现有现代构建之上叠加了一层按需启用的*运行时/配置/钩子/QoL/内容*
入门特性表面。Sprint 1 交付了机制接口与玩家 QoL 覆盖层；随着 issue #10 的带类型扩展道具 ID
合入 `master`，Sprint 2 新增了内置的**生成数据内容示例**。

所有开关默认值均为 `0`，因此默认构建（以及从不接收现代 `-D` 宏的旧版 agbcc 构建）均不链接任何
入门特性，完全保持原版行为。

Issue #42 的 `EXPANSION_AOE_REFERENCE` 是独立可选模块，既非第五个入门开关，也非技能/内容目录。
它与上述四个开关无依赖或冲突；详见 [`../aoe.md`](../aoe.md)。

## 面向测试员的操作案例

已索引的步骤与确切源码配置位于 [`docs/test-cases/optional-gameplay.md`](../test-cases/optional-gameplay.md)：
[`TC-GAMEPLAY-001`](../test-cases/optional-gameplay.md#tc-gameplay-001-mechanics-registry-applies-ordered-bounded-hooks)
至 [`TC-GAMEPLAY-005`](../test-cases/optional-gameplay.md#tc-gameplay-005-casual-defeat-restores-ordinary-player-defeats-only)
覆盖注册表、Full-HP Guard、危险范围、Sample Charm 与休闲阵亡策略，
[`TC-PLAYTEST-CAP-DIAGNOSTIC-001`](../test-cases/optional-gameplay.md#tc-playtest-cap-diagnostic-001-starter-content-invalid-cap-diagnostic-remains-actionable)
覆盖入门内容在默认上限下的可操作编译诊断，
[`TC-GAMEPLAY-007`](../test-cases/optional-gameplay.md#tc-gameplay-007-optional-gameplay-profiles-compose-without-changing-saves)
覆盖受支持组合及依赖报错。目录将全部确定性结果映射至既有主机或 ROM 自动化，绝不会默认开启这些关闭态特性。

## 构建开关

| Autoconf 选项 | Make 变量 | C 宏（`include/expansion_config.h`） | 默认值 | 效果 |
|---|---|---|---|---|
| `--enable-mechanics-hooks` | `EXPANSION_MECHANICS_HOOKS` | `FE8_EXPANSION_MECHANICS_HOOKS` | `0` | 链接公开战斗属性机制钩子注册表。 |
| `--enable-mechanics-sample` | `EXPANSION_MECHANICS_SAMPLE` | `FE8_EXPANSION_MECHANICS_SAMPLE` | `0` | 注册内置示例机制。**依赖机制钩子。** |
| `--enable-danger-overlay-menu` | `EXPANSION_DANGER_OVERLAY_MENU` | `FE8_EXPANSION_DANGER_OVERLAY_MENU` | `0` | 在地图菜单中暴露玩家可见的危险范围覆盖指令。 |
| `--enable-starter-content` | `EXPANSION_STARTER_CONTENT` | `FE8_EXPANSION_STARTER_CONTENT` | `0` | 链接内置生成数据内容示例。**依赖机制钩子且要求 `--with-item-id-cap=0xCE` 或更高。** |

通过 GNU Autoconf 持久化配置：

```bash
./configure --enable-mechanics-hooks --enable-mechanics-sample
make

./configure --enable-danger-overlay-menu
make

./configure \
    --enable-starter-content \
    --enable-mechanics-hooks \
    --with-item-id-cap=0xCE
make
```

单次 Make 覆写继续受支持：

```bash
make expansion-modern-rom EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1
make expansion-modern-rom EXPANSION_DANGER_OVERLAY_MENU=1
FE8_ITEM_ID_CAP=0xCE make expansion-modern-rom \
    EXPANSION_STARTER_CONTENT=1 EXPANSION_MECHANICS_HOOKS=1
```

### 参数校验

`scripts/modernize/expansion_config.py` 在任何现代编译或链接开始前校验每个开关，`configure` 在写出
生成的 Make 片段前也调用同一校验器：

* 每个开关必须严格为 `0` 或 `1`；`-1`、`2` 及非数字文本均会以明确可操作信息报错；
* `EXPANSION_MECHANICS_HOOKS=0` 时启用 `EXPANSION_MECHANICS_SAMPLE=1` 属于硬错误（示例必须*经由*
  注册表注册，钩子关闭时不链接注册表）。同一约束同时在 `include/expansion_config.h` 中以编译期
  `#error` 实现纵深防御。
* `EXPANSION_STARTER_CONTENT=1` 具备**两项**依赖，每项均有独立可操作报错与编译期 `#error`：
  * `EXPANSION_MECHANICS_HOOKS=1`（`include/expansion_config.h`）— 内置内容机制通过同一公开注册表注册；
  * 实际覆盖 `ITEM_EXPANSION_CE` 的活动道具 ID 上限（由包含 `id_space.h` 的
    `include/expansion_starter_content.h` 持有）。`modern.mk` 通过 `--item-id-cap` 将当前
    `FE8_ITEM_ID_CAP` 传给 `expansion_config.py`，使 Python、Make 与 C 保持一致报错。

  该依赖刻意设计为**单向**：issue #10 的 ID 空间平台不依赖此开关，因此在任意上限下关闭
  `EXPANSION_STARTER_CONTENT=0` 的扩容构建依然有效且可独立测试。

### 配置身份与存档格式

四个开关全部折入 SHA-256 配置身份指纹（嵌入每个现代 ROM `ExpansionMetadata` 的
`FE8_EXPANSION_CONFIG_FINGERPRINT`），并作为显式字段写入生成的 `expansion_build_metadata.json`。
因此切换任一开关都会确定性地改变配置指纹。

这些开关**仅供诊断身份标识**，不触及任何存档格式：无论怎样开关，绝不修改 `EXPANSION_SAVE_COMPAT_EPOCH`
或 `ExpansionSaveMeta`/存档块布局，且配置指纹刻意不参与存档兼容键计算 — 开关变化绝不会导致既有存档被
判为不兼容。（`EXPANSION_SAVE_COMPAT_EPOCH` 保持当前默认值 `2`，系由 issue #18 sprint 2 无关的
`struct ExpansionUserPrefs` 变更从 `1` 独立递增 — 当前值与历史见 `docs/save_format.md` 与
`docs/migration_registry.md`，与本页所列开关毫无关联。）嵌入的 `ExpansionMetadata` 结构体布局未变
（无新位掩码），因此 `verify_rom_header.py` 无需调整布局。

## 公开机制钩子注册表

`include/expansion_mechanics.h` + `src/expansion_mechanics.c`。小型固定容量注册表，使贡献者可以通过
单一窄接口、带类型切入点扩展原版战斗属性计算，而无需手改 `src/bmbattle.c`。它与调试工具注册表不共享
任何存储、路由器或菜单接线。

### API 契约

```c
enum ExpansionMechanicsResult ExpansionMechanicsRegister(
    const char* key, const char* label,
    ExpansionMechanicsBattleStatFunc callback);

int         ExpansionMechanicsCount(void);
const char* ExpansionMechanicsKeyAt(int index);   /* NULL out of range */
const char* ExpansionMechanicsLabelAt(int index); /* NULL out of range */
enum ExpansionMechanicsResult ExpansionMechanicsLastResult(void);
int         ExpansionMechanicsIsApplying(void);
void        ExpansionMechanicsReset(void);
void        ExpansionMechanicsInstallBuiltins(void);
void        ExpansionMechanicsApplyBattleStats(
                struct BattleUnit* subject,
                const struct BattleUnit* opponent, u16 battleConfig);
```

回调完全强类型化 — 接收可变 `struct BattleUnit* subject` 与只读 `struct ExpansionMechanicsContext`
（const 对手 + `BATTLE_CONFIG_*` 标志）。绝无 `void*` 或裸道具/角色 ID 跨越边界。

| 属性 | 契约 |
|---|---|
| 容量 | `EXPANSION_MECHANICS_MAX = 8`；第 9 次注册返回 `ERR_CAPACITY`。 |
| 顺序 | 确定性注册（追加）顺序；可通过 `KeyAt`/`LabelAt` 查询。 |
| 错误码 | 明确区分 `DISABLED` / `NULL_ARG` / `KEY_LENGTH` / `LABEL_LENGTH` / `DUPLICATE` / `CAPACITY` / `REENTRANT`；非 OK 时注册表保持不变。 |
| 生命周期 | `key`/`label` 拷贝入固定内部缓冲区，调用方字符串无需长驻；二者须非空并在 `EXPANSION_MECHANICS_KEY_SIZE` (24) / `_LABEL_SIZE` (32) 内以 NUL 终止。 |
| 重入保护 | 执行期间禁止注册（返回 `ERR_REENTRANT`），防止机制在遍历表时扩充表本身。 |
| 禁用态 | `HOOKS=0` 时全部入口退化为返回 `ERR_DISABLED` / 空操作的轻量桩；常驻链接的 `gExpansionMechanicsProbe`（仅含语义计数）保持全零。 |

### 切入点

`ComputeBattleUnitStats()`（`src/bmbattle.c`）在全部原版基础战斗属性算毕、特效克制计算前，
对每个战斗主体恰好调用一次 `ExpansionMechanicsApplyBattleStats()`。该调用被
`#if FE8_EXPANSION_MECHANICS_HOOKS` 包裹，因此默认/归档构建对切入点零引用并算出**完全一致的原版
战斗属性**。（该声明基于主机测试与默认关闭运行时反例证明行为/属性等价，而非宣称 ROM 字节完全一致；
依 `docs/issue-resolution-policy.md` 现代路径无字节一致要求，各构建均嵌入自身提交与配置指纹，故 ROM
字节合理存在差异。）启用时在首次调用安装内置项，并按顺序执行每个已注册机制。

### 示例机制（"Full-HP Guard"）

`EXPANSION_MECHANICS_SAMPLE=1` 通过公开 `ExpansionMechanicsRegister()` API（绝不硬编码属性特例）
注册一项无内容依赖的通用机制：主体满 HP 时赋予严格限幅的 `+1` `battleDefense`。它仅读取主体自身 HP
（不含数字 ID），且在 `ComputeBattleUnitStats()` 执行的全部上下文（实战、战前预测 UI、斗技场）
均生效，确保战前预测与实际交战一致。

### 扩展方式

1. 编写 `static void MyMechanic(struct BattleUnit* subject, const struct ExpansionMechanicsContext* ctx)`，在合理边界内微调 `subject` 已算出的战斗属性。
2. 在初始化阶段通过 `ExpansionMechanicsRegister("my.key", "My Label", MyMechanic)` 注册一次。
3. 使用你自己的构建开关门控，**切勿**直接修改 `ComputeBattleUnitStats()`。

## 内置内容示例（Sprint 2）

`EXPANSION_STARTER_CONTENT=1` 链接框架唯一内置示范，证明三大公开接口可以在**零特判**下自然组合：

| 接口 | 贡献内容 |
|---|---|
| **config** | 具备上述两项依赖的严格 0/1 开关 `FE8_EXPANSION_STARTER_CONTENT`。 |
| **data** | 在 `src/data/items_expansion.json` 编写、由常规生成数据流水线生成至 `gItemData[ITEM_EXPANSION_CE]` 的框架道具记录 `ITEM_EXPANSION_CE`；绝不手改生成 C。 |
| **hook** | 在既有单一安装点 `ExpansionMechanicsInstallBuiltins()` 中经公开 `ExpansionMechanicsRegister()` API 注册的一条机制；`src/bmbattle.c` 保持不动。 |

### 编写记录

| 字段 | 值 | 原因 |
|---|---|---|
| `item` | `ITEM_EXPANSION_CE` | 带类型符号扩展 ID；issue #6 所有实现源码中均不出现裸 `0xCE`。 |
| `authoringName` | `"Sample Charm"` | 直接写在记录内的**原创**显示名称，生成至内容配置专用的构建本地文本表（见下）。 |
| `authoringDescription` / `authoringUseDescription` | 原创文本 | 编写/审计文本，仅输出至生成审计目录 — 见下文“说明文本*不做*什么”。 |
| `nameTextId` / `descTextId` / `useDescTextId` | *留空*（`0`） | 不绑定任何消息 ID：框架自有记录不得向共享霍夫曼消息表追加条目（见下）。 |
| `weaponType` | `ITYPE_ITEM` | 真实非武器道具，而非空槽位。 |
| `attributes` | `IA_UNSELLABLE` | 真实有意义的属性位。 |
| `maxUses` | `3` | 端到端可观测：`MakeNewItem()` 打包后运行时道具半字恒为 `0x03CE`。 |
| `iconId` | `222` | 复用**既有**图标槽位。 |

**版权清洁。** 不借用任何原版消息编号、道具名或美术图标，也**不新增任何图像资源**：`iconId 222`
刻意选用原版数据自带的纯几何占位空框图块（`item_icon_unused_9`，仅含空心方框与斜叉），不描绘任何具体图案。

**为何不绑定消息 ID。** `texts/texts.txt` 无条件编译为单个共享霍夫曼压缩数据块（`src/msg_data.c`）。
添加仅限内容模式的文本会导致**全部构建**（包括默认与无特性构建）重编码整个文本块，造成可选特性绝不应引入的
默认身份回归。本分支早期版本曾如此操作并随之重算了 14 个 savecompat 基线，现已全部撤销（见
`reports/issue6_closure.md` 的“Policy remediation”）。道具原创显示名改由下文配置隔离的内容文本路径提供。

### 按开关隔离的内容文本

道具显示名属于真实原创编写内容，但对默认构建的成本严格为零：

```
src/data/items_expansion.json          "authoringName": "Sample Charm"
  -> scripts/generated_data/items/content_text.py   (EXPANSION_STARTER_CONTENT=1 only)
     -> build/generated/data/items_expansion_content_text.h    (typed, ItemId-keyed)
        -> src/expansion_starter_content.c : ExpansionStarterContentItemName(ItemId)
           -> src/bmitem.c : GetItemName()  (#if FE8_EXPANSION_STARTER_CONTENT)
```

| 属性 | 契约 |
|---|---|
| 编写输入 | 常规受支持 JSON 编写界面。`authoringName` 受模式校验：仅限扩展记录、可打印 7-bit ASCII、首尾无空白、长度有界，且绝不可与 `nameTextId` 共存。 |
| 生成方式 | `python3 -m scripts.generated_data content-text`（因开关属环境/配置值，在 `generated_data.mk` 中沿用与 `FE8_ITEM_ID_CAP` 相同的 FORCE + write-if-changed 印记模式）。`EXPANSION_STARTER_CONTENT=0` 时**不写入任何文件**并清理旧内容构建遗留产物。 |
| 生成产物 | 仅限构建本地（`build/generated/data/`），绝不提交，绝不手改。 |
| 头文件搜索路径 | `modern.mk` 仅在内容配置下将 `build/generated/data` 加入 `-I`，默认构建甚至看不到该头文件，编译参数与目标文件完全不变。 |
| 生产读取 | 唯一窄接口强类型公开访问器 `char *ExpansionStarterContentItemName(ItemId)`，由所有道具名消费者（道具菜单、交换、商店、属性屏、弹窗、`[Item]` 文本替换）共同经过的 `GetItemName()` 调用；返回 `NULL` 表示“非内容记录”，原样走原版逻辑。 |
| 默认构建 | 访问器不声明、不定义、不调用、不链接，`GetItemName()` 预处理后与原版完全一致。目标文件级由 `tools/gba-playtest/tests/test_expansion_starter_content.py` 证明（默认 `bmitem.o`/内容目标中既无 `ExpansionStarterContent*` 符号也无编写字节），ROM 级由入门门禁的内容禁用产物反例证明。 |
| 长度上界 | 生成表发布 `EXPANSION_CONTENT_TEXT_NAME_CAPACITY`，模块静态断言其不超过 `EXPANSION_STARTER_CONTENT_NAME_BUFFER`，使超长文本在编译期报错而非游戏内截断。 |

**说明文本*不做*什么（诚实边界）。** 原版道具说明/帮助框**仅通过**消息 ID 寻址（`GetItemDescId()` ->
共享消息表），而本框架不向共享表新增消息。仅为单个内置示例打造按配置分叉的消息表会给文本流水线带来高风险、
无框架价值的改动，因此刻意排除在范围外。由此：

* 该道具的 `descTextId`/`useDescTextId` 保持 `0`，游戏内帮助框不显示文字，且**绝不借用原版说明充数**；
* 编写的说明文本仍属真实原创输入，会输出至生成审计目录
  （`build/generated/data/items_expansion_content_text.json`）供文档与审阅，并在其中明确标注不在游戏内显示。

仅有**名称**走原始字符串受支持路径，因为那是记录在无消息 ID 情况下唯一可直供的生产文本路径。

### 内置机制

`include/expansion_starter_content.h` + `src/expansion_starter_content.c`。主体携带内置道具时，
"Content Sample Evade" 赋予固定 `+5` `battleAvoidRate` 并限幅于 `120`。道具持有检测使用生产访问器
`GetUnitItemSlot()`，道具名采用符号常量与强类型 `ItemId`。

| 属性 | 契约 |
|---|---|
| 注册方式 | 仅通过公开 `ExpansionMechanicsRegister()`，绝不触碰注册表内部。 |
| 安装点 | 既有唯一 `ExpansionMechanicsInstallBuiltins()`；无第二路由器、无第二注册表。 |
| 影响属性 | 刻意选用与无内容示例 `battleDefense` **不同**的 `battleAvoidRate`，使二者在单次执行中可独立观测，并完整保留既有示例单独语义。 |
| 顺序无关性 | 仅读取主体自身道具栏与已算属性，不读取 `context->opponent->battle*`，两种计算顺序下均正确。 |
| 禁用态 | 整个翻译单元编译为**零** data/bss/rodata 的桩；常驻语义探针保持为零；场景地址绑定至各自链接 ELF 而非假定全局不变。 |
| 存档格式 | 无改动。道具 ID 沿用现有 14-bit 道具字段，无新存档字段、不递增纪元。 |

### 运行时证据

内容示例直接复用**既有** issue #10 道具扩容门禁（`expansion-modern-itemexpansion-check`）及其现有
ROM 构建 — 无需第二测试框架、第二 ROM 或额外 CI 命令。`run_item_expansion_checks.py` 从权威源码读取
全部期望值（经由生成数据模式读取 `src/data/items_expansion.json`、`ITYPE_*`/`IA_*`/`CHARACTER_*`
头文件以及内容模块自身加成常量），任何 ROM 与数据漂移都会触发门禁失败。

| 构建配置 | 证明内容 |
|---|---|
| debug (`--require-stages all`) | 编写记录端到端流转（`GetItemData`、`MakeNewItem`、事件 `GIVEITEM`、道具菜单与属性屏绘制、MultiArena/联机、正式存档与中断往返，全程保持 `0x03CE`）、**生产 `GetItemName()` 返回的原创名称**（由 `authoringName` 重算的长度与 FNV-1a 32 哈希，仅标量、绝不用指针）、**外加**内容开关、带类型道具 ID、经公开 API 注册的两项机制及仅对持有者生效。 |
| release (`--require-stages boot`) | 真实 Release ROM 中编译生效的道具上限与记录数、`GetItemData()` 返回的完整编写记录、内容开关、带类型道具 ID 以及安装后的公开注册表内容。刻意不宣称实机地图链路：该 release 限制早于本工作存在（见 `docs/id_space.md` 的“Release-configuration limitation”），Release ROM 的机制/QoL 运行时证明由入门运行时场景承担。 |

同局负例对照是第二名未获得道具的**出击**单位：同一轮计算下回避 `+0`，而无内容示例的 `+1` 防御同时对
双方生效。

**内容禁用态**负例对照无需额外构建 ROM：`starter-hook-*` 场景在 debug/release 下已构建的入门配置 ROM
（`EXPANSION_MECHANICS_HOOKS/SAMPLE/DANGER_OVERLAY_MENU=1`、内容 `0`、原版道具上限）即可直接承担：

* 场景在该 ROM 上断言 `registerOkCount=1`（仅注册 1 项内置机制），与内容配置中的
  `contentMechanicsCount=2`/`contentRegisterOk=2` 形成计数级区分；
* 随后 `expansion-modern-starter-hook-check` 在同一已构建 ELF/ROM 上断言：内容回调与内容名称访问器
  **完全未链接**、编写显示文本在 ROM 镜像中**无任何出现**，且 `gItemData` 仍为原版上限表。

## 玩家危险范围覆盖层

`EXPANSION_DANGER_OVERLAY_MENU=1` 将原版中存在但未被引用的 `MapMenu_DangerZone_UnusedEffect`
升级为玩家可实际使用的地图菜单指令。

* **界面**：`src/menu_def.c` 中一条受开关门控的 `gMapMenuItems` 表项，使用稳定扩展消息 ID
  `danger_overlay.label` (144) 与 `danger_overlay.help` (145) 提供原创无版权风险的本地化 **Danger**
  标签与帮助文本。该项插在原版指令之前，沿用相同单图块文本缩进与双图块行高，保持 End 位于最末位。
  禁用态构建编译出的 `gMapMenuItems` 目标文件与原版表逐字节相同（由主机测试在真实目标文件上断言，属于
  表级而非 ROM 级声明）；启用态恰好增加一个 `MenuItemDef` 且不超过 `MENU_ITEM_MAX`。
* **本地化 / 帮助**：`en`、`ja`、`zh-Hans`、`fr`、`de`、`es`、`it` 均提供有界标签与完整双行帮助。
  扩展帮助从持久扩展目录解析并按该精确解析串计算框体尺寸，不再依赖无关的原版消息暂存缓冲。
* **可用性 / 效果契约**：只要地图菜单打开即显示且可选。选中后关闭菜单并进入危险范围显示，原封不动复用
  既有路径（`PlayerPhase` 标签 `0xC` -> `PlayerPhase_DisplayDangerZone` -> `GenerateDangerZoneRange`
  -> `DisplayMoveRangeGraphics`）；不重写范围算法，不引入第二路由器。
* **取消 / 返回**：原版取消路径原样保留，按 `B` 或常规取消即可恢复地图光标与交互，可反复安全开关。
* **无持久化**：仅限编译期构建开关，不占用设置位或存档字段。

权威展示回归用例为
[`TC-MAP-MENU-168`](../test-cases/optional-gameplay.md#tc-map-menu-168-optional-map-menu-presentation-and-help-regression)，
覆盖层生命周期仍为
[`TC-GAMEPLAY-003`](../test-cases/optional-gameplay.md#tc-gameplay-003-danger-menu-toggles-and-safely-returns-to-the-map)。

### QoL 语义探针

`include/expansion_danger_overlay.h` 声明零初始化 EWRAM 结构体 `gExpansionDangerOverlayProbe`，仅记录
语义计数（绝不存指针）：菜单选择次数、危险范围显示次数、最近一次非零危险格数、范围图像激活标志与取消/
返回次数。在全部**现代**构建中始终链接（当 `modern.mk` 为每个现代编译单元设置的
`FE8_EXPANSION_MODERN_BUILD` 或特性开关任一为真时定义），确保现代默认与配置 ROM 的 `src/playerphase.o`
位于同一地址。旧版默认构建（无现代 `-D` 宏且特性关闭）绝不定义它，使 `src/playerphase.o` 不产出
`ewram_data` 段，避免在未列出 `src/playerphase.o` 的 `ldscript.txt` 逐对象 `ewram_data` 规则中成为
静默孤立段。所有写操作均由 `FE8_EXPANSION_DANGER_OVERLAY_MENU` 保护，使默认禁用的*现代*构建既保持原版
`playerphase`/`bmmenu` **行为**，又为负例场景保留全零探针符号。默认禁用运行时反例证明：走同一干净路径
到达同一可交互地图时全部探针字段均为 0。

## 运行时证据

直接复用 issue #13 的 gba-playtest 测试框架（不新建框架），每个入库探针均为语义标量 — 绝无指针、帧缓冲
或时序真值（指针真值审计报告零指针真值）。

### 干净启动路线

Sprint 1 场景通过**常规干净启动直接进入真实的序章战斗地图**：无存档/即时存档夹具、无调试快速启动器、
无调试工具、无测试专用入口。路径采用经验证的标题/存档菜单 `A`/`START` 节奏、选 `New Game`、按一次
`DOWN` 选 **Normal** 难度、选首个空档，随后在引擎自有事件跳过通道
（`EventEngine_CanStartSkip`/`EventEngine_StartSkip`、`src/event.c`）上连按 11 次 `START` 跳过
开场独白、世界地图巡览与序章开场事件，于约 3.4k 帧有界且确定性地进入 15x10 序章地图第 1 回合我方阶段
（每条场景验证两次）。

Normal 难度由断言实证而非假设：`SaveMenuWriteNewGame()` 将 Easy/Normal/Difficult 映射为
`(isTutorial, isDifficult)` = `(0,0)`/`(1,0)`/`(1,1)`，`InitPlayConfig()` 将 `isTutorial` 存入
`PlaySt.config.controller`。场景同时断言 `gPlaySt+0x42 == 0x20`（controller 置位）**且**
`chapterStateBits` 的 `PLAY_FLAG_HARD`（`0x40`）清零，唯一确定为 Normal。

### 矩阵

| 场景 | 构建配置 | ROM | 证明内容 |
| --- | --- | --- | --- |
| `starter-danger-overlay-modern-{debug,release}` | 双配置 | 特性配置 | 覆盖层生命周期 |
| `starter-danger-overlay-negative-modern-{debug,release}` | 双配置 | 默认配置 | 探针全零 |
| `starter-hook-clean-modern-release` | release | 特性配置 | 真实交战触发钩子 |
| `starter-hook-clean-negative-modern-release` | release | 默认配置 | 计数全零 |
| `starter-hook-modern-debug` (+ negative) | debug | 特性/默认 | 第 4 章启动路径 |

QoL 正例证明：两次独立选择期间 `menuSelectCount`/`dangerDisplayCount` 为 `0 -> 1 -> 2`，两次显示中
非零 `gBmMapRange` 格数 `lastRangeTileCount` 均为**精确 39**，每次按 `B` 取消时 `rangeGraphicsActive`
由 `1 -> 0`，`cancelReturnCount` 为 `0 -> 1 -> 2`，且前后光标均可移动（地图保持可交互且敌军仍为 23/23）。
debug 与 release 正例断言**完全一致**的语义。

release 钩子正例沿用同一干净路径：序章开场事件包含真实剧情交战，因此 `ComputeBattleUnitStats()`
真实执行。塞思（`gUnitArrayBlue[0]`）因引擎结算伤害从 30/30 降至 13/30，并记录 `registerOkCount=1`、
`registerErrCount=0`、`applyCount=2`、`lastAppliedCount=1`、`lastDefenseDelta=+1`、
`sampleTriggerCount=2`、`lastResult=0`。其反例在默认 ROM 上回放完全相同的输入序列：所有计数保持 0，
同时交战结算仍为 30/30 -> 13/30，证明编译关闭切入点时原版战斗公式丝毫未受影响。

上述检查统一经单一入口 `expansion-modern-starter-runtime-check`（已接入 `expansion-modern-linker-check`）
运行，每个 `(config, abi)` 仅构建一次入门基础配置 ROM 并供全部正例场景复用。结构/契约测试位于
`tools/gba-playtest/tests/test_starter_clean_route_scenarios.py` 与 `test_starter_features_scenarios.py`，
实测计数与逐需求矩阵记录于 `reports/issue6_foundation_evidence.md`。

已提交入门场景与指纹中的机制/危险范围探针绑定均采用符号形式
（`gExpansionMechanicsProbe+0xNN` / `gExpansionDangerOverlayProbe+0xNN`），由
`tools/gba-playtest/check_starter_probe_addresses.py` 与 `gba_playtest.py` 从当前 debug/release
配置 ELF 实时解析，对应 Make 门禁在 libmGBA 读内存前传入配置好的 `MODERN_NM`。重新链接可能改变运行时地址，
但不会改写场景/指纹绑定，也不会刷新语义值或 ROM 身份哈希。

### 构建过程中发现的仅限 Release 卡死缺陷

搭建上述路线时暴露出一个与特性无关的真实缺陷：八个世界地图辅助函数在判空前解引用了 `Proc_FindNext()`
的返回值，导致 `arm-none-eabi-gcc -O2` 优化掉循环退出分支，使 `GmapRmBorder1Exists()` 恒返回 1，
进而令 `EventBA_WmRemoveHighlightNationPart2()` 无限让出，导致包括全关默认 ROM 在内的**所有**现代
*release* ROM 干净启动 New Game 都在世界地图硬卡死。该问题已在
`src/worldmap_rm.c`/`src/worldmap_automu.c` 修复并由
`tools/gba-playtest/tests/test_worldmap_proc_iter_null_guard.py` 锁定回归。

## 资源预算

现代反例插桩精确占用 48 字节 EWRAM：`gExpansionDangerOverlayProbe`（20）加
`gExpansionMechanicsProbe`（28），禁用时全为零且仅存标量计数。入门内容仅在扩容上限配置下增加 1 条
`ItemData` 记录，其名称表位于构建本地并由 `EXPANSION_CONTENT_TEXT_NAME_CAPACITY` 静态限界。
内容禁用产物检查证明回调、访问器、编写文本与扩容表均不存在。debug 与 release 的链接器余量以实时
`expansion-modern-linker-check` 预算报告为准，不在此处抄录易漂移的空闲字节数。

## 安全说明

* 共享 C 代码保持 GNU89/C89 兼容（agbcc + 现代 GCC），不引入新 `//` 注释。
* 无任意/持久化内存：唯一新增 RAM 即两个常驻全零的 EWRAM 探针结构体（仅语义计数，无指针）。
* 两个探针仅用于诊断；关闭特性时始终保持全零。

## 非目标（本阶段）

* **仅提供一个内容示例，且仅作示例。** Sprint 2 仅附带单个内置道具及其对应单个机制，不包含新章节、
  单位、职业、剧情事件或更多道具，切勿解读为内容覆盖包。示例机制在构造上保持无内容依赖，仅内容机制
  感知该道具。
* 无成长 UI、无运输队特性、无调试编辑器、无持久化设置、无额外 QoL 界面、无大规模重写。
* 无裸数字内容 ID、不手改生成 C、无第二路由器/注册表/测试框架、不重写范围算法、不新增存档字段，也不因
  本内容示例递增存档纪元（`EXPANSION_SAVE_COMPAT_EPOCH` 维持当前默认 `2`，`docs/migration_registry.md`
  中独立记录的 `1` -> `2` 变更系 issue #18 sprint 2 的无关原因所致）。
* 无新增美术资源，亦不借用原版消息/名称/图标设计作为编写内容。

Sprint 1 基础证据保留在 `reports/issue6_foundation_evidence.md`；Sprint 2 内容结项映射位于
`reports/issue6_closure.md`。
