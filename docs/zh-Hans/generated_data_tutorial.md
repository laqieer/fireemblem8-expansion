# 生成数据编写教程（Issue #5）

🌐 [English](../generated_data_tutorial.md) | [日本語](../ja/generated_data_tutorial.md) | **简体中文**

本文档是确定性生成数据平台**面向贡献者的实践教程**，通过可运行命令与真实源码路径，
演示如何在绝不手动修改生成 C 文件的前提下新增或修改各类受支持输入数据。完整设计参考
（字段语义、校验规则、链接机制）见 `docs/generated_data.md`；全部数据表及其记录数的
可发现清单见 `reports/generated_data_manifest.md`。

全部脚本仅依赖 Python 标准库，不存在按表硬编码的分发逻辑：同一套三个子命令即可驱动所有表。

## 核心工作流（适用于每一张表）

```sh
# 1. Edit the JSON source under src/data/ (see each section below).
# 2. Validate: reports every diagnostic with file:line:column, not just the first.
python3 -m scripts.generated_data validate --table <table>

# 3. Regenerate C89 output (build/generated/data/) + the committed inventory.
python3 -m scripts.generated_data generate --table <table>

# 4. Drift gate (CI-safe: writes nothing committed, non-zero exit on drift).
python3 -m scripts.generated_data check --table <table>
```

面向全平台（一次覆盖所有数据表）的等价 Make 目标如下：

```sh
make generated-data-validate     # validate every registered table
make generated-data-generate     # regenerate every table's C + inventory + manifest
make generated-data-check        # CI drift gate: per-table + aggregate manifest
make generated-data-test         # the Python unittest suite
make generated-data-manifest     # (re)write reports/generated_data_manifest.md
```

`--table <name>` 接受任意已注册表名。完整表列表（以及每张表的当前记录数、容量与依赖顺序）
可查阅 `reports/generated_data_manifest.md`，或在编译期读取生成的
`build/generated/data/generated_data_manifest.h`
（`GENERATED_DATA_<TABLE>_RECORD_COUNT`、`GENERATED_DATA_TABLE_COUNT`）。

所有诊断均具可操作性：重复、非法、越界或悬空引用均以 `src/data/<file>.json:LINE:COL: <message> (at
<breadcrumb>)` 格式报告，并且单次运行会列出发现的*全部*问题，方便一轮集中修复而非逐条排错。

---

## 全局数据表

### 新增或修改**角色**（`--table characters`）

数据源：`src/data/characters.json`（`characters` 数组，每个 `CHARACTER_*` 一条记录）。
原地修改字段即可，例如调高艾瑞柯的幸运成长率：

```json
{
  "character": "CHARACTER_EIRIKA",
  "defaultClass": "CLASS_EIRIKA_LORD",
  "growth": { "hp": 70, "pow": 40, "skl": 60, "spd": 60, "def": 30, "res": 30, "lck": 65 },
  "supportData": "SupportData_Eirika"
}
```

`characters` 是固定 **256 槽位**数组（`gCharacterData[]`）。清单将使用量报告为 `256/256`，
若数据源超出 256 条记录，`manifest` 命令会立即失败（记录预算诊断）。跨表校验会对照 `classes`
检查 `defaultClass`、对照 `supports` 检查 `supportData`，任何悬空修改都会以 `file:line:column`
报错拦截。

```sh
python3 -m scripts.generated_data validate --table characters
python3 -m scripts.generated_data generate --table characters   # -> build/generated/data/data_characters.c
```

### 新增或修改**职业**（`--table classes`）

数据源：`src/data/classes.json`（`classes` 数组，每个 `CLASS_*` 一条记录）。记录包含
`base`/`max`/`growth`/`promotionGain` 属性块，以及与 `terrainstats`、`movecost` 交叉校验的
地形查表字段。遵循相同的 validate/generate/check 流程（产物：`data_classes.c`）。

### 新增或修改**道具**（`--table items`）

数据源：`src/data/items.json`（`items` 数组，每个 `ITEM_*` 一条记录）。例如提高铁剑威力：

```json
{
  "item": "ITEM_SWORD_IRON",
  "weaponType": "ITYPE_SWORD",
  "attributes": ["IA_WEAPON"],
  "might": 6,
  "range": { "min": 1, "max": 1 }
}
```

`nameTextId`/`descTextId`/`useDescTextId` 按当前 `MSG_COUNT` 范围校验；
`attributes`/`requiredWexp`/`weaponType` 按符号解析。产物：`data_items.c`。

文本 ID 也可采用**符号形式**，按 `include/constants/msg.h` 解析 `MSG_*` 名称：

```json
{ "item": "ITEM_SWORD_STEEL", "nameTextId": "MSG_SAVE_COMPAT_BACK" }
```

（任意当前头文件已定义的 `MSG_*` 常量均可，上例仅为拼写示例。）未知符号会在数据构建阶段
给出清晰报错，绝不会静默把道具指向后续落在该编号上的无关文本。206 条原版记录保持纯整数格式，
继续按字节完全往返一致。

**框架自有（扩展）记录绝不可向共享消息表新增条目。** `texts/texts.txt` 会编译为一个共享的
霍夫曼压缩数据块，追加任何消息都会重编码全部构建（含默认构建）的文本。此类记录应留空文本 ID，
改由配置开关隔离的内容文本路径编写显示名称 — 内置示例见 `docs/starter_features.md`。

对于已合并的带类型示例，请在 `include/constants/items_expansion.h` 中添加符号 ID，在
`src/data/items_expansion.json` 中编写 `ITEM_EXPANSION_CE` 并填写 `authoringName`/
`authoringDescription`/`authoringUseDescription`。当 `EXPANSION_STARTER_CONTENT=1` 时，
`python3 -m scripts.generated_data
content-text` 会产出构建本地的带类型名称表与审计目录；开关关闭时则清理旧产物且不写入任何文件。
该配置同时要求启用机制钩子且活动道具上限达到 `0xCE`；完整矩阵与游戏内说明边界见
[`starter_features.md`](starter_features.md)。

### 编写扩展本地化 UI 字符串

扩展框架 UI 文本独立于道具 `MSG_*` 编号。请在 `texts/expansion/registry.json` 追加消息记录、
在 `texts/expansion/catalog.en.json` 添加对应英文文本，然后执行：

```sh
make localization-validate
make localization-generate
make localization-test
```

`qps-ploc` 由英文自动派生，切勿手写。预留语言槽位当前不含翻译内容；未来启用新真实语言需配齐
完整目录及同等主机/运行时验证矩阵。详见 [`localization.md`](localization.md)。

### 新增或修改**支援**（`--table supports`）

数据源：`src/data/supports.json`。每条记录对应一位角色及其等长并行数组
`characters[]`/`supportExpBase[]`/`supportExpGrowth[]`（长度均须一致、`<= UNIT_SUPPORT_MAX_COUNT`，
且等于 `supportCount`）。为艾瑞柯添加支援对象示例：

```json
{
  "owner": "CHARACTER_EIRIKA",
  "symbol": "SupportData_Eirika",
  "characters": ["CHARACTER_EPHRAIM", "CHARACTER_SETH"],
  "supportExpBase": [30, 25],
  "supportExpGrowth": [4, 3],
  "supportCount": 2
}
```

支援关系必须**互易对称**：若艾瑞柯以指定 `(base, growth)` 列出艾弗拉姆，艾弗拉姆的记录也必须
以相同数值反向列出艾瑞柯 — 请同时修改双方。并行数组长度不匹配、`supportCount` 越界、重复角色、
单向/非对称支援或未知 `CHARACTER_*` 均会以 `file:line:column` 精准报错。产物：`data_supports.c`。

---

## 第 2 章垂直切片

### 新增或修改**单位编组**（`--table units`）

数据源：`src/data/ch2_units.json`（`groups` 数组；每个 `symbol` 为一条 `UnitDef_*` 单位配置表，
包含 `charIndex`/`classIndex`/`allegiance`/坐标/`items[]`/`redas[]` 增援轨迹）。所有
`charIndex`/`classIndex`/`items` 均做符号解析，道具列表与 `redas` 均做容量校验。产物：`data_ch2_units.c`。

### 新增或修改**商店**（`--table shops`）

数据源：`src/data/ch2_shops.json`（`shops` 数组；每个 `symbol` 为含 `items[]` 的 `ShopList_*`）。
添加商品示例：

```json
{
  "symbol": "ShopList_Event_Ch2Armory",
  "items": ["ITEM_SWORD_SLIM", "ITEM_SWORD_IRON", "ITEM_LANCE_IRON"]
}
```

产物：`data_ch2_shops.c`。

### 新增或修改**陷阱**（`--table traps`）

数据源：`src/data/ch2_traps.json`（`traps` 数组；每个 `symbol` 为按 `TRAP_MAX_COUNT` 校验容量的
`entries[]` 列表 `TrapData_*`）。产物：`data_ch2_traps.c`。

### 新增或修改**事件符号**（`--table eventscripts`）

数据源：`src/data/ch2_eventscripts.json`（`scripts` 数组）。此表仅含元数据（不生成 C 文件）：
用于声明手写 `EventScr_*`/`EventListScr_*` 符号、归属类别 `owner`（`turn_based`、
`character_based`、`location_based`、`misc_based`、`tutorial` 等）、`kind` 及声明它的头文件。
登记后 `eventlists` 方可引用该符号。

### 新增或修改**事件列表**（`--table eventlists`）

数据源：`src/data/ch2_eventlists.json`（`lists` 数组 + 30 项 `tutorial` 列表 + `Ch2Events` 清单）。
每条记录为 `{ "macro": ..., "args": [...] }` 事件宏调用。作为符号名的字符串参数
（如 `"EventScr_Ch2_Turn1Player"`）会对照 `eventscripts` 表解析；未知符号、越界教程表或缺失
清单字段均带位置报错。产物：`data_ch2_eventlists.c`。

`eventlists` 通过 `dependency_tables()` 声明依赖 `units`、`shops`、`traps`、`eventscripts`，
因此 `validate` 会自动加载它们解析交叉引用。本地迭代时可用 `--dep-source NAME=PATH` 覆写依赖源文件。

#### 带类型事件脚本助手

可选的 `helperScripts` 数组支持编写有界、带类型的事件操作，而无需另建事件路由器或字节码语言。
每项包含 `symbol` 与 `entries`，每条操作形如 `{"helper": FAMILY, "operation": NAME, "args": [...]}`；
生成器将其降级为一条既有的 `EAstdlib.h`/`eventscript.h` 宏并追加 `ENDA`。指定可选的 `owner`
（`turn_based`、`character_based`、`location_based`、`misc_based` 或 `tutorial`）后，现有事件列表或
教程列表可直接引用生成脚本而无需另行声明 eventscript。此外现有事件列表数组也直接接受列表助手，
降级为 `TURN`、`AFEV`、`AREA`、`Armory`、`Vendor` 或 `SecretShop`。

受支持的脚本家族包括：

* `flag.set` / `flag.clear` -> `ENUT` / `ENUF`；
* `unit.spawn_ally`、`unit.spawn_npc`、`unit.spawn_enemy` -> 对应 `SPAWN_*` 宏，
  以及 `unit.load1`..`unit.load4` -> `LOAD1`..`LOAD4`；
* `bgm.start`、`bgm.fade_in`、`bgm.override`、`bgm.restore` -> `MUSC`、`EvtBgmFadeIn`、`MUSS` 与 `MURE`；
* `recovery.set_hp` -> `SET_HP`（既有事件槽位 1 HP 契约）；
* `escape.warp_out` -> `WARP_OUT`；
* `strategy.activate` / `strategy.deactivate` -> 带类型策略/标志槽位及对应安全边界 `ASMC` 桥接。

列表助手为 `shop.armory`/`shop.vendor`/`shop.secret_shop`、`turn.event`、`flag.event` 与 `escape.area`。
所有 ID 均对照当前角色、曲目、事件标志、阵营、事件脚本、商店与单位表解析，坐标与指令宽度均受范围校验。
未知家族、操作、引用、参数个数、类型或越界均报告源码 `file:line:column` 与 JSON 路径。默认第 2 章
不含 `helperScripts`，其生成 C 保持不变。

### 组合整章：**章节包**（`--table chapterbundle`）

数据源：`src/data/ch2_bundle.json`。这是一致性校验层：声明章节（`CHAPTER_L_2`、
`chapterSettingsIndex` 等）、`Ch2Events` 清单以及该章使用的全部 `units`/`shops`/`traps`/
`eventscripts` 符号，并整体交叉校验切片内部一致（所有引用符号存在且可达、支援互易、引用的角色/职业/
道具 ID 均合法）。它仅含元数据（不生成 C），负责整包漂移门禁 `make generated-data-ch2-check`。

### 新增带类型**章节目标与 AI 编组**（`--table chapterobjectives`）

数据源：`src/data/chapter_objectives.json`。该现代版专用生成表默认为空：既有章节不含目标/编组记录，
行为完全不变。后续章节可添加一个包含稳定符号、大写机器 ID、有界 `aiGroups` 与有界 `objectives` 的包：

```json
{
  "chapter": "CHAPTER_L_2",
  "symbol": "ChapterObjectives_ProjectChapter2",
  "aiGroups": [{
    "id": "AI_GROUP_PROJECT_ESCORT",
    "members": [{
      "character": "CHARACTER_EIRIKA",
      "unitGroup": "UnitDef_Event_Ch2Ally"
    }]
  }],
  "objectives": [{
    "id": "OBJECTIVE_PROJECT_REACH",
    "kind": "reach_area",
    "group": "AI_GROUP_PROJECT_ESCORT",
    "area": { "xMin": 4, "yMin": 2, "xMax": 6, "yMax": 4 }
  }],
  "dependencies": {
    "characters": ["CHARACTER_EIRIKA"],
    "eventFlags": [],
    "unitGroups": ["UnitDef_Event_Ch2Ally"]
  }
}
```

初始仅支持 `protect`（一名角色叠加另一目标）、`reach_area`、`defeat_group`、`event_flag` 与
`hold_until_turn`。每章上限为 8 个目标、8 个 AI 编组、每组 16 名成员。编组成员需同时指定
`CHARACTER_*` 与 `UnitDef_*` 符号，目标模式经由归属章节包的 `tables.units.symbols` 解析该符号，
因此悬空、错配或跨章引用均会按成员源码位置与 JSON 路径报错。必需的 `dependencies` 列表为精确声明：
缺失、重复、陈旧、为空、超容、矛盾、循环、非法区域或未知引用均会带源码位置与 JSON 路径报错。

### 新增带类型**自动游玩策略配置与分配**（`--table autoplaystrategies`）

数据源：`src/data/autoplay_strategies.json`。该现代版专用表默认为空，使原有 `Unit.ai[]` 继续驱动
底层电脑 AI。它负责维护一套注册表及每章一个分配包，不新增战役路由器、玩家选择菜单、存档字段或
项目专属策略。与章节目标相同，`--source` 可选单个文件或目录；目录输入按排序组合 `*_strategies.json`
成员，全部成员均参与依赖失效、归属校验与章节包清单摘要。

每条策略包含大写稳定 ID、一个实现 `bool Callback(const struct ExpansionAutoplayStrategyContext*)`
的 C 回调、显式 `objectiveKinds` 及显式 `actionKinds`。内置参考 ID 为 `AUTOPLAY_STRATEGY_AGGRESSIVE`
与 `AUTOPLAY_STRATEGY_OBJECTIVE_FIRST`。仅在 `EXPANSION_AUTOPLAY_STRATEGIES=1` 时可调用参考策略；
下游项目无需修改分发器即可新增第三个回调与 JSON 记录。生成器会拦截重复/未知 ID、非法回调符号或能力、
容量溢出、未知目标编组/角色/事件标志以及过期的章节包引用。

分配采用确定性 `unit > group > chapter > Unit.ai[]` 优先级。可选 `activationFlag` 为既有
`EVFLAG_*`；编写的事件脚本必须通过 `{"helper": "strategy", "operation": "activate", "args": [STRATEGY_ID, EVFLAG]}`
或对应 `deactivate` 操作修改它，而非裸用 `flag.set` / `flag.clear`。配对校验限定在拥有该事件列表清单的
章节包范围内：其他章节的分配既不授权此带类型操作，也不占用本章节普通标志助手的标志位。事件列表校验同时
接收与 `data_autoplay_strategies.c` 相同的参考策略开关：关闭参考策略时，其带类型助手会被拒绝且不保留
标志位，而被选中的下游自定义描述符/分配仍可用。文件与目录输入使用一致的选择与依赖新鲜度契约。
事件列表所有者须通过 `autoplayStrategies` 声明精确的文件/目录成员集合及所选章节包符号；将自定义源与
默认或过期所有者混配会在生成前被拒绝。同章内两个挂有策略分配的编组不可共享角色或所属 `UnitDef_*` 编组。
无论 JSON 顺序如何，即便策略 ID 相同或存在单位级覆盖，校验均会报告重复身份及双方稳定分配路径。
未分配策略的纯目标编组仍允许重叠。注册表容量、能力校验、分配重叠、代码生成及构建本地 ACTIVE 清单共用
同一筛选视图：参考策略关闭时两个内置描述符计为 0 条活动记录，开启时计为 2 条，选中的下游自定义描述符
在两种模式下均计入。`ExpansionAutoplayStrategies_ActivateAssignment()` 与
`ExpansionAutoplayStrategies_DeactivateAssignment()` 仅接受已声明配对，并在安全边界设置或清除该
既有标志。蓝军 AI 回合期间的直接 C 调用返回 `EXPANSION_AUTOPLAY_STRATEGY_ERR_PHASE_ACTIVE` 且
**绝不入队**请求；仅生成的 `EventActivate` / `EventDeactivate` 包装器会将经校验结果转为单个待执行
配对与操作。最新的不同有效事件请求覆盖待执行操作，重复请求合并，并在电脑回合结束时恰好执行一次。
该 8 字节暂态数据会在地图/章节生命周期复位（含中断恢复）时清零，绝不写入存档。所选策略与目标能力不匹配时
会在 AI 行动前立即停止，不会静默回退。

### 在 C 代码中直接切换分配

直接调用方须处理每种返回码并在自身后续安全边界重试；`ERR_PHASE_ACTIVE` 代表拒绝而非延迟成功：

```c
enum ExpansionAutoplayStrategyResult RequestProjectStrategy(void)
{
    enum ExpansionAutoplayStrategyResult result;

    result = ExpansionAutoplayStrategies_ActivateAssignment(
        EXPANSION_AUTOPLAY_STRATEGY_OBJECTIVE_FIRST_ID,
        EVFLAG_HIDE_BLINKING_ICON
    );
    if (result == EXPANSION_AUTOPLAY_STRATEGY_ERR_PHASE_ACTIVE)
        return result; /* Nothing was queued; the caller may retry later. */

    return result;
}
```

`activationFlag` 与 `deactivationFlag` 均复用现有 `EVFLAG_*` 状态。策略分配标志只能通过会校验配对
并延后蓝军回合内修改的 `strategy.activate` / `strategy.deactivate` 操作；非策略目标标志使用既有
`helperScripts` 的 `flag.set` / `flag.clear` 或常规事件脚本。目标系统不引入新的事件语言、章节清单、
路由器或隐藏运行时开关位。`protect` 需要互异的既有 `failureFlag` 与 `completionFlag`：仅当完成目标
仍在进行中时才锁存受保护成员的阵亡、失踪或救出状态；首次达成完成条件即锁存 `completionFlag`，即便动态
条件后续回退，成功仍保持终态。`hold_until_turn` 需要独立 `failureFlag`，若到达截止回合尚未触发该锁存
即为终态成功，后续离开区域亦不受影响。二者无需新增存档字段即可在中断/恢复后重建。会变更状态的求值仅在
引擎开场事件结束后启动，避免开场加载单位误触发失败锁存。在连通的 protect 完成链中，每个 `deactivationFlag`
还须与所有引用的 `eventFlag`、`failureFlag`、`completionFlag` 互异，防止在观测到终态锁存前提前失活。
同章内所有 `protect` 完成锁存亦须与所有 `protect`/`hold_until_turn` 失败锁存互异，避免一个目标将另一目标
的终态失败改写为成功。例如持续坚守目标在 `group`、`area`、`untilTurn` 之外填写
`"failureFlag": "EVFLAG_PROJECT_ESCORT_FAILED"`，该标志须为项目已定义的现有 `EVFLAG_*` 且不得与该目标
的激活、失活或事件标志共用。所有编写的 `src/data/*_bundle.json` 均按章节身份加载索引，其
`chapterObjectives` 声明即为该章符号归属声明：匹配所有者必须唯一，其 `tables.units.symbols` 是目标
唯一可用的单位组集合。每个包的 `units`、`eventlists` 及关联表依赖均从该包自身的 `TableRef.source`
路径读取，绝不借用其他章节默认表。生成器加载的权威目标源路径必须精确等于 `chapterObjectives.source`，
来自无关文件的同名记录会被拒绝。目录输入按排序加载 `*_objectives.json` 与 `*_bundle.json` 并保留各自
源身份；章节无自定目标时保留声明为空。

现代目标钩子仅在同一权威目标加载器找到至少一条记录时启用，因此非空单文件与非空排序目录编译出完全一致的
地图/阶段遥测钩子，空记录集则省略它们。格式错误或不可读源文件会直接以加载器诊断中止 Make，而非静默落入
禁用路径。

`reach_area` 与 `hold_until_turn` 的矩形必须落在归属章节实际地图尺寸之内。校验通过
`gChapterDataAssetTable` 解析章节 `mainLayerId`，再读取地图 TMX 或布局元数据；紧贴末行末列的合法坐标
允许通过，部分或全部越界的矩形会以越界坐标的 JSON 路径报错拒绝。构建系统确定性发现这些目标/包源文件、
各包表源、章节配置、资源表、地图清单及 TMX/布局元数据，修改任一校验输入都会自动重新生成而非复用旧产物。

```sh
python3 -m scripts.generated_data validate --table chapterobjectives
python3 -m scripts.generated_data generate --table chapterobjectives
python3 -m scripts.generated_data check --table chapterobjectives
make generated-data-ch2-check
```

生成 C 仅由现代框架链接：每个编写章节产出 12 字节包记录、每个 AI 编组 12 字节加每成员 1 字节、每个目标
28 字节；默认空表仅含 12 字节哨兵。运行时状态仅占 1 个 16 字节 EWRAM 遥测记录，绝不入存档。每次遥测刷新
使用 1 KiB 栈单位索引单次扫描 255 个单位槽位，替代逐成员角色扫描并严格留在 4 KiB 栈限以内。所有 ID 为
源码托管的大写机器 ID，其经校验的 FNV-1a 值仅供遥测使用，无需本地化。

---

## 自定义 C 符号 / 回调（逃生舱）

当字段必须引用既有手写 C 代码（回调指针、共享常量/数据表）而非生成器构造的值时，模式会将其声明为绑定
特定头文件的 `CSymbolRefField`。校验器拒绝非法标识符及未在该头文件中*声明*的任意符号（构造即白名单），
生成器将其作为不加引号的裸 C 标记输出，以便按真实引用编译。这样无需手改生成代码即可把生成数据指向手写代码。
端到端契约详见 `scripts/generated_data/escape_hatch.py` 及对应测试。

---

## 验收完成标准

```sh
make generated-data-check   # per-table drift + aggregate manifest/budget gate, all OK
make generated-data-test    # full unittest suite green
```

CI 会在每次推送时执行 `make generated-data-check`（`.github/workflows/build.yml`），因此任何过期的
清单、断链引用、容量/预算溢出或摘要漂移都会在耗时的 ROM 链接门禁之前以清晰诊断快速失败。

## 测试员操作流程

[`TC-CORE-004`](../test-cases/core-framework.md#tc-core-004-generated-data-loop-reports-diagnostics)
覆盖一次性编写的 validate/generate/check/test 循环及跨表诊断反例。
[`TC-CORE-010`](../test-cases/core-framework.md#tc-core-010-typed-authoring-lowers-through-existing-routes)
在不改变默认第 2 章源码行为的前提下验证带类型职业、单位、事件列表与助手降级通道。如需按可配置视觉/子图块
规则检查并确定性自动修复 `.mar` 与 `.tmx` 章节地图，参见
[`docs/map_quality_lint.md`](../map_quality_lint.md) 与
[`TC-ASSETS-MAP-LINT-001`](../test-cases/map-lint.md#tc-assets-map-lint-001-audit-and-auto-repair-map-edge-halo-and-shadow-defects-via-declarative-rules)。
