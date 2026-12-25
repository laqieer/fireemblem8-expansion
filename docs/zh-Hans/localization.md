# 游戏内本地化框架（issue #18）

🌐 [English](../localization.md) | [日本語](../ja/localization.md) | **简体中文**

状态：英语/伪语言、日语（`ja`）、简体中文（`zh-Hans`）、法语（`fr`）、德语（`de`）、
西班牙语（`es`）与意大利语（`it`）均已支持生产配置。默认构建仍为纯英文 16 MiB；
所有真实本地化游戏配置均为显式 32 MiB 构建。扩展目录与全游戏目录、本地化字体、
UTF-8 渲染、语言偏好持久化、缓存切换以及本地化静态图像共享同一套经过验证的配置。
最终压缩目录为每种生产语言均包含全部 3,414 条 FE8U 消息，零回退、零未解析条目。
CJK 来源溯源继续绑定至锁定的 FE8J/FE8CN 源码；欧洲语言的文本、字形、章节标题、
序幕、AP 与 UI 资源绑定至经授权的 FE8EU ROM SHA-256
`80f94bf10da412e6d8d1ba11c043107f4873bc17fecceb02e6a7da3d1a261d6d`。
本文档为架构、内容编写与测试参考，不构成远程 GitHub Issue 状态声明；分支本地的
收口证据保留在 `reports/issue18_localization_closure.md`。

## 面向测试员的操作步骤

面向已交付语言选择器、消息目录、用户偏好、UTF-8 消费者、军师名称输入、本地化图像与
构建配置的权威测试步骤见 [`TC-LOCALIZATION-001` 至
`TC-LOCALIZATION-008`](../test-cases/localization.md)。这些用例将每条确定性断言映射至
现有的主机原生或 libmGBA 语义证据，既不创建第二套注册表，也不改变本框架契约。

## 架构

### 选定原生文本输入与字体度量

各项目可直接度量自身选定的原生字体，而非默认源码清单。
`make expansion-modern-text-inputs` 会在选定的 config/ABI 输出目录中生成单个
`selected-text-inputs.json`。它捕获一份非执行的原生 Make 计划：逻辑源码槽位、
选定的物理路径与编译器输入路径、精确的目标私有编译器/预处理器 argv，以及选定的链接器。
它既不会编译所有翻译单元，也不会产出逐目标文件的附带文件；延迟依赖文件设置与数据预处理器
步骤仍保留在该真实计划之内。
捕获器仅使用 Python 标准库，通过 Linux procfs 或 macOS `sysctl` 读取其自身 GNU Make
调用方的参数向量。它按原序保留所有显式入口文件（包括含空格路径），在不复制环境变量的前提下
保留原始的目标相关设置。无法读取或格式错误的调用数据以及仅来自标准输入的入口会显式失败，
而不会回放另一份配置。
现有上下文生成器通过一个临时传输文件传递 GNU Make 的字面包含 Makefile 名称，并在成功或失败
后立即删除；它既非缓存、也非源码快照或第二份选定输入注册表。
CLI 会还原包含连续空格和引号的真实源码文件名，并在回放前将这些文件标记为旧文件。不可用或
确实存在歧义的名称会在回放前即遭拒绝，绝不触发源码重新生成。所有实际被包含的文件（包括原生
输出目录内以 `.d` 结尾的手写配置文件）都保持为旧文件状态，不会因路径或后缀猜测而取消保护。
CLI 在读取传输文件后再构造 argv，避免将完整的预热依赖族塞入单个 Shell 参数，即便调用方
启用了 GNU Make 的 `.ONESHELL` 规则模式亦如此。普通 `-n` 执行不会写入该临时传输文件。
原生 C 与汇编依赖生成器均先写入同目录暂存文件，仅在编译成功后发布；过滤后的 SIO 依赖同样
仅在过滤成功后发布。这复用了现有的头文件/资源依赖发布模式：并行捕获读到的要么是旧的完整
依赖文件，要么是完整替换后的新文件，绝不会读到编译器尚未刷完的半成品。编译拒绝会保留旧依赖
并显式导致构建失败，无需全局串行化或新增锁。
同样的“仅成功发布”规则在 `.ONESHELL` 下依然成立：规则内快速失败机制可防止成功重命名掩盖
编译拒绝。SIO 汇编器的载荷目录切换被限定在其编译器子 Shell 内；无论采用哪种 Shell 模式，
也无论构建根目录是绝对路径还是相对路径，过滤与发布始终保持在仓库工作目录中。
该计划在完成选定清单之前会先遍历原始真实目标，因此继承的目标作用域由 GNU Make 本身求值，
而非用目标名变量或第二份变量快照近似替代。选定源码路径直接取自这些原生规则，不存在并行的
源码累加器或选定 C 源码列表附带文件。现有事件列表恢复生成器在捕获期间会被保持为旧文件，
从而无法在 GNU Make 的 dry-run 例外机制下执行递归修复。
同一边界也覆盖现有的非 C 链接/多机启动准备。All/ELF/ROM 与链接器检查规划会保留 C 作用域
同时分离已声明的汇编清单，既不进入递归资源/配置构建，也不展开链接器库发现编译器查询。共享的
递归规则适配器仅在元数据模式下跳过子 Make 命令，复合递归检查则会省略其完整动作；普通 dry-link
与真实构建保留原有的递归命令与 jobserver 行为。
对于度量构建，内容稳定的现有上下文是选定字体目标文件与本地化预处理输出的前置依赖。对目标私有
编译器或预处理器参数的增量修改会触发这些输入重建；上下文未变化时则不会强加额外的字体重编译或
逐目标时间戳文件。未请求度量的普通纯英文构建保持原有路径。纯英文/伪语言的
`localized_game_text.o` 构建不会强制生成未使用的声明，而独立的声明命令对这些配置仍保持可用。
真实度量构建在直接目录/头文件请求及继承父目标请求下，也仅读取/重建现有的选定字体数据资源依赖。
修改归属的原始 `INCBIN` 输入会在度量前重建其预处理/目标文件，而无需引导全量源码清单。纯源码
捕获/声明、工具链探测以及清理目标均不进入该扫描。
在真实字体构建读取旧依赖产物之前，现有目录工具仅会为这些字体目标移除已过时的度量头文件边。
对于真实原生消费者（包括默认构建与继承父目标构建），现有归属产物会触发这一窄范围迁移。
纯清理请求复用现有清理分类并跳过目录迁移辅助程序，确保辅助程序失败不会阻碍构建恢复。
纯上下文/声明请求同样保持热依赖输入不变。
纯归档请求复用现有的 `ARCHIVAL_KNOWN_GOALS` 与 `ALL_OBJECTS` 清单：既不启动原生目录迁移器，
也不改写无关的现代热依赖。混合归档/原生请求则保留原生迁移及其显式失败行为。这属于同一套
非消费者分类，而非又一份复制的目标注册表或缓存服务。其他经转义的前置依赖与伪头文件规则保持
原样，从而在不丢弃真实依赖、也不要求全量清理的前提下打破拆分前的载荷/字体循环依赖。
捕获过程仍然求值受信任的项目 Makefile，它并非面向任意手写 Make 表达式的操作系统沙箱。
即使预加载了 `MAKEFILES`，隐式主 Makefile 仍遵循 GNU Make 的常规查找规则；显式入口文件
仍按真实顺序回放。规范化的选定输出会识别编译器/预处理器规则，因此每个翻译单元记录的都是其
实际目标作用域工具，而非全局程序名匹配。CLI 旧版全局工具选项仅保留作兼容提示。
数据预处理与资源依赖产物依赖于实际的目标作用域预处理器/扫描器文件，包括同一路径上的文件更新。
即便路径含空格，每个可执行文件仍是单个字面 Make 前置依赖。现有元数据模式完全省略这些工具
文件边：捕获既不要求全局或目标私有可执行文件存在，也绝不执行编译器/预处理器/扫描器哨兵。
真实构建则保留文件依赖与增量重建，不使用全局分词忽略列表。
当未指定显式目标时，捕获会遍历实际的 `.DEFAULT_GOAL`，同时为调用方条件判断保留空的
`MAKECMDGOALS`。原生链接目标会报告各自选定的链接器（包括私有与继承设置）；相互冲突的链接
选择会直接失败，而非选用无关的全局值。

编译器标志与身份消费者共享同一个带缓存的配置解析器。相同的语言与身份设置可传递至字面目标、
公开别名及自定义继承父目标，无需维护第二份构建目标名列表。公开现代目标保留前置校验，而
清理/归档/仅主机请求不会引入新的配置前置依赖。
每一个实际的原生字体目标文件与本地化预处理输入都依赖于选定上下文，包括纯英文/伪语言的直接
目标文件，以及通过间接方式或默认目标到达捕获的父目标。这条依赖边不以语言或顶层捕获目标拼写
为条件。修改私有/继承标志会重建实际字体输入；上下文未变化时则保持其目标文件修改时间不变，
且不会产出未使用的目录载荷。

`make expansion-modern-game-localization-declarations` 仅凭选定项目的消息头文件（或 Make
依赖图中的延迟 `TEXT_HEADER`，包含其真实生成器）以及已启用语言列表即可输出
`game_localization_declarations.h`，无需载荷或字体。载荷生成器与声明生成器共享同一选定
头文件表达式，因此后续载荷生成无法静默替换消费者已声明的条目数。不兼容的英文源码/头文件范围
会显式失败并保留既有声明，而不会回退生成绑定原版范围的输出。唯有生成目录拥有完整的已度量 CJK
`MsgBuffer`；其余消费者仅使用其不完整类型、保留的旧版前缀与导出容量。分配归属方直接从
`sizeof(sMsgString)` 推导该 CJK 容量，而非在 Python 中维护重复下限。纯英文/伪语言与归档
存储保持 4 KiB；CJK 存储保留现有的 `0x1600` 下限，并按实际生成的解码最大长度（含终止符）
自动扩展。

`scripts/localization/game_catalog/compiled_fonts.py` 中的
`measure_selected_fonts(context_path, output_dir=...)` 会度量选定渲染器 ABI，并将两个选定
字体数据槽位执行可重定位链接。调用前需先依据上下文构建这三个目标文件路径。其带类型返回结果
包含 System/Talk ASCII 映射、已启用区域映射及输入引用。`load_width_metrics`、
`apply_width_contract`、`load_talk_font_metrics`、`build_fixed_width_label_metrics`
与 `build_game_catalog` 均接受可选的 `font_metrics` 参数；省略时保持原有基于源码的推导路径。

常规本地化目录 Make 规则仅构建这些字体输入，并通过现有 CLI 传入 `--compile-context`。
该基础层不会在每次目录构建时引入全源码原生扫描，也不负责校验残留消息引用/事件、认证英文
解码器安全性或重新生成字形语料库；它不新增功能开关、语言、存档/纪元变更、工具链服务或归档
前置条件。缺失或格式错误的 ARM 事实信息，以及陈旧或无输出的编译器/链接器结果均视为错误，
绝不当作度量结果使用。依赖编译器的 Make 生成场景在现有的含 ARM 调试链接器组中运行；基于
源码的目录测试与主机 C/运行时覆盖仍与 ARM GCC 保持独立。参见
[`TC-TEXT-NATIVE-METRICS-001`](../test-cases/core-framework.md#tc-text-native-metrics-001-capture-selected-native-fonts-without-a-payload-cycle)。

### 现有运行时分层

框架采用分层设计，每一层均可独立测试：

1. **稳定 ID 契约**（`scripts/localization/schema.py`、`include/expansion_locale.h`）：
   只增不删的 `ExpansionLocaleId` 列表（`en, ja, zh-Hans, fr, de, es, it, qps-ploc`）与
   16 位 `ExpansionMsgId` 空间（`0xFFFF` 保留表示“无此消息”）。永不重新编号，退役槽位的
   索引也永不复用。Python 与 C 两端手动保持同步，并由 `scripts/localization/tests/test_schema.py`
   与主机 C 驱动测试交叉校验。
2. **源码目录与注册表**（`texts/expansion/registry.json`、
   `texts/expansion/catalog.<locale>.json`、`scripts/localization/catalog.py`）：
   决定哪些消息 ID 存在以及各语言 UTF-8 文本的事实来源。手写映射涵盖 `en`、`ja`、`zh-Hans`、
   `fr`、`de`、`es` 与 `it`；`qps-ploc` 由英文派生。校验会拒绝非法 Unicode 标量、控制/格式/
   私用区文本、除 `\n` 以外的空白控制字符、格式错误的占位符、占位符或换行漂移、界面宽度溢出、
   UTF-8 解码字节数溢出以及未知伪语言策略。活动注册表条目的默认策略为
   `pseudo_policy: "transform"`；宽度敏感的固定行标签可选用 `"compact"`，而与语言无关的
   标识符可选用 `"preserve"`。
   生成器会将 JSON 中手写的 `\n` 输出为引擎的 `0x01` 换行控制码，从而使同一段双行文本在纯英文
   与本地化字体配置下均可正常工作。
   `scripts/localization/generate.py` 将其编译为 `expansion_locale_catalog.c`（ROM 数据）
   和 `expansion_msg_ids.h`（生成头文件），采用“无变更不覆写”策略。其描述符表以稳定的
   `ExpansionLocaleId` 为索引：已填充语言指向各自数据表，未填充槽位则为显式空描述符。预算报告
   输出实际编写/生成的语言、已填充描述符数量、缺失条目、UTF-8 字符串字节数、指针/描述符字节数、
   最大解码暂存区大小，以及 Unicode 标量与字形使用情况。
3. **运行时解析器**（`src/expansion_locale.c`、`include/expansion_locale.h`）：
   提供 `ExpansionLocale_GetCurrent()` / `_SetCurrent()` / `_Resolve()` /
   `_InvalidateCache()`。它保存当前语言、解码字符串缓存（以语言 + 消息 ID 为键，语言切换时
   立即失效）以及小型解码暂存缓冲区 —— 全部位于 `EWRAM_DATA`（原因见下文关于 EWRAM 放置问题
   的说明）。解析时按稳定语言 ID 索引生成描述符；仅当描述符或请求条目缺失时，至多执行一次英文
   查找。它绝不读写原版 `GetLang()`/`SetLang()`/`gLanguageMode`/`gMsgTable`，完全独立于原版
   多语言 ROM 机制。在本地化配置下，`ExpansionLocale_InvalidateCache()` 还会同步使全游戏
   本地化消息缓存失效，避免切换语言后扩展 UI 与 `GetStringFromIndex()` 出现不一致。
4. **用户偏好**（`include/expansion_save_prefs.h`，带版本与校验和的 `ExpansionUserPrefs`，
   Sprint 2）：一条小型 SRAM 记录（语言选择 + 有效状态），自带独立版本号与校验和，通过
   `ExpansionUserPrefs_Load()` 读取、由 `_Normalize()` 分类为 `ExpansionUserPrefsState`
   （`UNSET` / `VALID` / `MIGRATED` / `CORRUPT` / `UNKNOWN_LOCALE` / `DISABLED_LOCALE`），
   并通过 `_Store()` 写入。刻意排除原版 `struct SoundRoomSaveData` 及其他全部既有 SRAM 字段
   —— 详见下文“不擦除”契约。
5. **首次启动选择器 + 设置界面语言行**（`src/expansion_language_menu.c`、
   `include/expansion_language_menu.h`，Sprint 3）：
   `ExpansionLanguageMenu_DecideStartupAction()` 是一个纯函数、可在主机侧直接测试，将
   `(prefs state, enabled locale count)` 映射为 `SHOW_MENU` / `AUTO_SELECT` /
   `APPLY_ONLY` 之一。阻塞式首次启动选择器 Proc 脚本每次开机仅运行一次，位于
   `ProcScr_GameEarlyStartUI` 之后、`ProcScr_OpAnim` 之前（`src/gamecontrol.c` 中受
   `#ifdef
   MODERN` 保护的调用点）；当仅启用一种语言时静默自动选择，绝不展示界面。设置界面的语言行在
   已启用语言不超过四种时全部内联切换；超过四种时仅显示前三个精简语言标签与 `More`，只有选择
   `More` 才打开 `ExpansionLanguageMenu_OpenSettings()`。内联或子菜单选择仅在语言实际发生
   变化时调用 `ExpansionUserPrefs_Store()` 并使解析器缓存失效；选择 `Back` 则保持原样。
   `struct ExpansionLanguageMenuProbe gExpansionLanguageMenuProbe`（位于 EWRAM，定义于
   `include/expansion_language_menu.h`）专门暴露 `active`/`settingsActive`/
   `promptShown`/`autoSelected`/`promptReason`/`prefsState`/`selectedLocale`/
   `currentLocale`/`enabledLocaleCount`/`cacheGeneration`/`startupRunCount`/
   `settingsOpenCount`/`settingsChangeCount` 用于此类诊断读取 —— 它是一个简单、有界、固定
   布局的结构体，绝非原始/任意指针预言机。

   主机原生测试覆盖 CJK 与欧洲语言扩展字符串的精确解析、通用稀疏条目的英文回退、非法/未填充
   槽位，以及扩展与全游戏双缓存失效。生产本地化配置使用 32 MiB 高地址区。已捕获的运行时场景
   涵盖 CJK 切换，以及真实五语欧洲配置中首次启动选择法语的完整路径。

6. **运行时文本流消费者**（`include/text_utf8.h`、`src/text_utf8.c`、`src/msg.c`、
   `src/scene.c`、`src/cgtext.c`、`src/helpbox.c`）：现代本地化构建通过统一的记号迭代器解码
   FE 控制码与 UTF-8 标量。低位控制码、`[LoadFace]` 及其 FID、扩展 `0x80` 控制码、颜色参数、
   U+3000/旧版空格、合法标量以及非法/截断输入均具备明确记号边界。对话、CG/姓名框与帮助框
   解释器绝不会将 UTF-8 续字节误判为控制码。消息替换使用私有的本地化 `msg.c` 工作区，包含
   `0x400` 字节派生输出区与互不重叠的 `0x100` 字节插入区；生产目录测试保守地将当前全部替换流
   界定在 273 字节以内。活动本地化消息缓存保持独立，CG 姓名框拷贝使用调用方持有的 `0x100` 字节
   栈缓冲区。两条路径均不借用处于支援界面/出击准备覆盖层活动状态的 `gBufPrep`。纯英文与归档构建
   完全不产出该工作区。历史双参数 `GetStringFromIndexInBuffer()` ABI 仅面向旧版构建保留；
   在现代本地化构建中进行未知长度调用时，不会无界写入，而是返回 `<!LOC_CAP!>` 并报告
   `LEGACY_BUFFER_UNBOUNDED`。生产调用方统一使用 `GetStringFromIndexInBufferWithLimit()`。

7. **军师名称输入**（`src/sio_tactician.c`、`src/bmio.c`）：持久化字段
   `PlaySt.playerName` 仍为 11 字节，因此所有现代输入与设置路径最多接受 10 个编码字节加 1 个
   NUL 终止符。超长输入会被原子拒绝，绝不会在 UTF-8 标量中间截断。英文、qps-ploc 与归档字表
   保留原有的剧情 5 字符 / 联机斗技场 9 字符行为。

   日语第 1 页为受支持的平假名五十音、浊音/半浊音假名及实用小假名；第 2 页为对应的片假名及
   长音符。所有标量均出自已提交的规范化 FE8J 文本 `texts/locales/ja/indexed.txt` 与
   `fonts/cjk/maps/ja.txt`。简体中文页面采用确定性规则生成：忽略
   `texts/locales/zh-Hans/indexed.txt` 中以 `#` 开头的元数据行，统计 U+4E00--U+9FFF 的
   出现频次，按频次降序、标量值升序排序，取前 150 个汉字按行优先排列为两页、每页 75 格。
   第 3 页沿用现有 ASCII 字表。多语言字表采用 13 像素格距，所有选定字形的宽度均针对已提交的
   生产字体码点/宽度数据完成校验。

## 配置

在调用 `modern.mk`/`make` 时设置（校验逻辑见 `scripts/modernize/expansion_config.py`）：

- `EXPANSION_ENABLED_LOCALES` —— 生产允许列表 `en`、`ja`、`zh-Hans`、`fr`、`de`、
  `es`、`it` 与 `qps-ploc` 的逗号分隔子集（默认：`en`），必须始终包含 `en` 以供回退。
  输入顺序会规范化为稳定语言 ID 顺序。
- `EXPANSION_DEFAULT_LOCALE` —— 必须是 `EXPANSION_ENABLED_LOCALES` 的成员（默认：`en`）。
- `EXPANSION_PSEUDO_LOCALE` —— 设为 `1` 时启用 `qps-ploc`，且要求 `qps-ploc` 确实出现在
  `EXPANSION_ENABLED_LOCALES` 中（二者绝不允许静默不一致，`validate_pseudo_locale` 会直接
  拒绝此类组合）。
- `MODERN_ROM_SIZE` —— 默认仍为 `16M`。启用任意真实本地化游戏语言时必须严格为 `32M`；
  纯英文以及英文 + 伪语言在两种尺寸下均有效。

配置示例：

```bash
# Supported default: unchanged English-only 16 MiB ROM.
make expansion-modern-rom

# Existing pseudo-locale test profile, still 16 MiB.
make expansion-modern-rom \
  EXPANSION_ENABLED_LOCALES=en,qps-ploc \
  EXPANSION_PSEUDO_LOCALE=1

# Named 32 MiB production profiles (MODERN_CONFIG=debug or release).
make expansion-modern-localization-profile-en-ja
make expansion-modern-localization-profile-en-zh-hans
make expansion-modern-localization-profile-en-ja-zh-hans
make expansion-modern-localization-profile-en-fr-de-es-it
make expansion-modern-localization-profile-all

# Optional four-locale profile; Config shows EN, JA, ZH, QPS.
make expansion-modern-localization-profile-en-ja-zh-hans-qps
```

等价的直接构建也可以显式指定 `EXPANSION_ENABLED_LOCALES`、`EXPANSION_DEFAULT_LOCALE` 与
`MODERN_ROM_SIZE=32M`。真实本地化配置搭配 `MODERN_ROM_SIZE=16M` 会在编译前直接失败。各命名
目标使用独立构建根目录，防止生成的目录、字体、元数据与目标文件相互污染。

`make expansion-modern-localization-profile-headroom-check
MODERN_CONFIG={debug,release}` 会串行构建这四个独立根目录，按输出段名、VMA 与大小（包含已
填充的 `.locale_data`）将每份真实链接映射与 ELF 进行比对校验，并要求具备正的 EWRAM 余量以及
链接器 IWRAM 用户栈安全余量。CJK 运行时门禁会在其三语 libmGBA 场景之前执行该矩阵。0x1600 的
解码消息缓存仍位于 EWRAM；独立的 0x500 私有变换工作区属于临时区域，链接在固定 IWRAM 布局之后。
`crt0` 在 `__sp_usr` 初始化向下增长的系统/用户栈；历史固定布局在其下方留有 0x1658 字节余量。
当前余量取决于所链接的配置与工具链，链接器及预算门禁会保证至少 0x1000 字节的最小用户栈余量，
且不削减任何生成上限或变换容量。真实产物回归用例见
[`TC-LINKER-REAL-ARTIFACT-001`](../test-cases/linker-reports.md#tc-linker-real-artifact-001-validate-linked-overlays-and-cjk-headroom)。

这些配置会烧录进 ROM 内嵌的 `ExpansionMetadata`（构建提交、已启用语言掩码、默认语言 ID、
伪语言标志），因此任何 ROM 的配置均可直接从二进制本身恢复，无需依赖当时的构建命令行。

`modern.mk` 从这些经校验的输入推导出 `FE8_EXPANSION_ENABLED_LOCALE_MASK`、
`FE8_EXPANSION_ENABLED_LOCALE_COUNT`、`FE8_EXPANSION_DEFAULT_LOCALE_ID` 与
`FE8_EXPANSION_PSEUDO_LOCALE_ENABLED`。规范化后的启用列表/默认/伪语言设置也会进入配置指纹，
从而在不扩大存档兼容键的前提下保证配置变更可诊断。

## 存档兼容性、迁移与优先级

Issue #18 使用 `SAVE_FORMAT_VERSION_CURRENT=2` 及仓库默认值
`EXPANSION_SAVE_COMPAT_EPOCH=2`。`ExpansionUserPrefs` 占用 `ExpansionSaveMeta.reserved`
中固定的 0x0C 字节子区，具备独立魔数、版本号与校验和，并在尾部保留 0x20 字节预留空间。外层
元数据布局及相邻的 XMAP 偏移均不移动。

分类器优先级至关重要：较旧的 `formatVersion` 会先于纪元比较解析为
`SAVE_COMPAT_MIGRATABLE_OLDER`，因此真正的 version-1/epoch-1 存档会被判定为可迁移的旧版，
而非配置不兼容。主机端 `save_format_tool.py migrate` 路径采用异地输出（out-of-place），
保留旧版/当前记录的预留字节（含有效语言偏好），并在原子发布前完成验证，绝不覆写源文件。运行时
规范化对未设置/损坏/未知/已禁用偏好回退至配置的默认语言并请求修复；仅经校验的有界写入会修改
偏好窗口。完整的记录结构、迁移、不擦除契约与菜单限制以 [`save_format.md`](../save_format.md)
为准。

## 伪语言（`qps-ploc`）契约

`qps-ploc`（`scripts/localization/pseudo.py`）是对英文目录执行的确定性、纯机械变换
（为 ASCII 测试标记添加重音、填充与括号），在构建期直接由 `catalog.en.json` 生成 ——
**绝非翻译、绝非手写外语文本，也不代表任何真实语言**。每条活动注册表项的默认策略为
`pseudo_policy: "transform"`。语言无关的活动标识符可改为声明 `"pseudo_policy": "preserve"`，
此时生成的 qps 条目直接使用完全相同的英文字节，其余条目仍保持常规变换。固定行标签的活动条目
可声明 `"pseudo_policy": "compact"`，在不加括号和元音拉长的前提下保留大小写交替的伪语言信号，
但仍必须校验其真实运行时几何宽度。构建时间戳诊断即采用此策略，使 `en`、`ja`、`zh-Hans`、
`qps-ploc` 与 `gBuildDateTime` 保持逐字节一致。未知策略以及墓碑条目上的策略字段均属于模式错误。
所有可能展示该语言的用户界面（选择器列表与 More 子菜单）均将其标注为 `"Pseudo (Test)"`；
设置行的精简标签为目录中定义的代码 `QPS`。语言固有名称与代码始终按 `EXPANSION_LOCALE_EN`
解析（`Japanese`/`Simplified Chinese`、`JA`/`ZH`），确保在选定语言前首次启动界面的每一行都
清晰可读。日语与中文扩展目录文本的主体为扩展框架原创的 UI/调试文本。
唯二刻意设置的例外是两个 `raw_surface.unit_action.*` 键：它们是面向共享同一 FE8U 消息 ID 的
两个区域版游戏指令的语义化现代适配器。其日/中字符串保留了 `docs/game_locale_sources.md` 中
记录的经授权原始来源溯源，原始地址或导入 ID 绝不会成为运行时键名。包含日文与中文在内的所有当前
语言标签/帮助/返回/调试字符串均经由支持 UTF-8 的 `Text_DrawString` 渲染，不存在任何扩展解析的
框架界面调用 `Text_DrawStringASCII`。如前所述，全部六种真实语言均可在显式 32 MiB 构建中进行
生产配置。

## 内容编写

### 注册表产出契约

每条**活动**注册表项均可使用公开字段 `emission`。省略表示 `always`。`debug_only` 会保留该条目
的稳定数字 ID 以及各目录源文件中必需的手写译文，仅控制所选生成配置是否将该载荷实体化到生成的
语言表中。墓碑条目不可声明 `emission`。

```json
{
  "contract": "registry-emission-v1",
  "field": "emission",
  "active_default": "always",
  "allowed_values": ["always", "debug_only"],
  "stable_ids_and_authored_translations": "retained",
  "materialized_values_by_profile": {
    "debug": ["always", "debug_only"],
    "release": ["always"]
  },
  "cli": {
    "option": "--emission-profile",
    "choices": ["debug", "release"],
    "default": "debug"
  }
}
```

`python3 -m scripts.localization.cli generate`、`check` 与 `budget` 均接受
`--emission-profile`。默认的 `debug` 配置同时实体化两种取值；`--emission-profile release`
仅在生成目录中省略 `debug_only` 载荷，同时保留其源码 ID 与译文。

1. 在 `texts/expansion/registry.json`（只增不删 ID，禁止重新编号或复用退役 ID）以及各份手写
   `texts/expansion/catalog.<locale>.json` 中增改条目。英文是必需的回退语言。使用默认 qps
   变换时省略 `pseudo_policy`；仅对生成后的 qps 宽度已针对真实分配完成校验的固定行标签使用
   `"pseudo_policy": "compact"`；仅对 qps 字节必须与英文完全一致的活动语言无关标识符使用
   `"preserve"`。仓库提交的真实语言目录刻意覆盖了全部活动键；解析器保留防御性缺项回退以应对
   异常或未来稀疏配置，但生产 JA/ZH 报告中实际触发数为零。纯原始游戏界面必须使用语义化的
   `raw_surface.*` 键，而不能使用 ROM 地址或 `fe8cn.raw.import-*` 标识符，并且必须登记在原始
   界面收口台账中。
2. 运行 `make localization-generate`（或令任意现代构建目标依赖之）即可按无变更不覆写方式重新
   生成 `expansion_locale_catalog.c` / `expansion_msg_ids.h` / 本地化预算 JSON。全游戏手写
   译文采用位于 `texts/locales/authored/` 的独立规范化分片平台。其清单锁定历史 259 行源码队列
   及每个分片的哈希，合并器产出规范的 329 键 JA/ZH 运行时目录（259 条已完成的队列条目，加 70 条
   现有的扩展支持或目标特定语义修正）：

   ```bash
   python3 -m scripts.localization.game_locales build-authored-catalogs
   python3 -m scripts.localization.game_locales check-authored-catalogs
   python3 -m scripts.localization.game_locales check-final-mapping \
     --require-no-fallback --require-live-origin
   ```

   主机调用方可向 `build_authored_catalogs` 与 `check_authored_catalogs` 传入仅关键字参数
   `locales=("ja",)` 或 `locales=("zh-Hans",)`。范围必须非空、无重复且限定在 JA/ZH 内，仅构建/
   校验所指定语言的目录；省略范围时保留双语及其键一致性校验。写入器与默认 CLI 保持不变。参见
   [TC-LOCALIZATION-AUTHORED-SCOPE-001](../test-cases/localization.md#tc-localization-authored-scope-001-scope-deterministic-authored-validation)。
   该主机接口不新增运行时开关、ROM/RAM 开销、存档字段、迁移步骤、归档编译器变更或新的功能冲突。

   生产压缩目录在每种真实语言下均为 3,414/3,414 完整齐备，零英文回退、零未解析行。欧洲语言条目
   采用权威 `fe8eu_to_fe8u.json` 台账、官方索引文本、经审查的目标特定译文，以及在 FE8EU 与
   FE8U 区域消息边界不同处的显式拆分消息拼接。独立的 143 条原始界面收口同样保持零回退、零排除、
   零未解析记录。其日语原始符号提供方针对所锁定 FE8J 源码提交的内置 commit/tree/blob 对象实行
   失败即阻断（fail-closed）校验。仅接受真实的 C 初始化器、汇编标号/数据体，或偏移量出自已提交
   FE8J 基线映射的精确授权 ROM 切片；注释、纯 extern 声明与嵌套生成清单均不视为数据。目标切片
   清单锁定 FE8J ROM SHA-256、映射 blob、ROM 偏移、长度、字节哈希、解码值以及最小 23 字节 CP932
   产物。另一份独立提交的 SHA-256 范围证明将这些切片绑定至独立锁定的已知 ROM 默克尔根；离线校验
   仅消费而不刷新该证明。维护者必须执行 [`game_locale_sources.md`](../game_locale_sources.md)
   中记录的强制本地推送前核验流程，按顺序校验手写目录、无回退/实时溯源最终映射、原始界面收口、
   运行时泄漏与已提交 CJK 字体，并报告已校验的 ROM SHA-256 及精确切片。`refresh-ja-raw-origin`
   需要真实的锁定 FE8J ROM。每个提供方的源码路径、符号、槽位与 CP932 字节必须严格精确，基于符号
   的判定不可省略 `provider_anchor`。离线与强制原始收口门禁详见 `docs/game_locale_sources.md`。
   共享现代英文包仍作为真实 `en` 语言存在，CJK 零回退不会删除或复制它。
   `build-final-mapping` 还会重新生成 `texts/locales/mapping/ending_layout_metrics.json`。
   该门禁读取 `src/ending_details.c` 中的真实 `InitText` 宽度分配（全部 33 个角色称号为 120 像素，
   全部 33 条单人结局与 34 条双人结局最多 5 行、每行 208 像素），并使用已提交的运行时系统字体宽度
   度量每一行 JA/ZH 文本；缺字、物理换行、非法行数或超宽均会导致生成失败。
   它同时重新生成 `texts/locales/mapping/fixed_width_label_metrics.json`。该清单从
   `gCharacterData`、`gClassData` 与 `gItemData` 枚举最终 JA/ZH 的全部角色名、职业名与道具名，
   锁定真实的 40/64/56 像素 UI 调用点与字体度量，并要求所有超宽规范名称具备界面专用的精简别名。
   只有经过审计的这三个 `...DisplayNameForWidth(..., maxPixels)` 调用可以选择别名，且每处均先在
   规范名称满足实际宽度时返回规范名称。所有调用都受 `FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED`
   保护；非 CJK 现代构建与归档预处理保持原始表达式不变，规范目录名称本身不作修改。
   最终全游戏目录校验器独立检查每一条存在的 JA/ZH 载荷，而非依赖目标白名单。每个 `ToggleMouthMove`
   在对话边界之前都必须成对闭合；对话边界拓扑与 FE8U 目标一致的 FE8U 域载荷还必须与其口型切换拓扑
   一致。所有带头像的对话载荷中的每一渲染行均以已提交的运行时对话字体宽度度量，必须容纳于 240 像素
   对话宽度分配内。控制码、翻页边界与头像段边界不计入可见宽度，并像运行时一样重置当前度量行。
4. `texts/locales/mapping/text_width_contexts.json`（schema v2）是从每条活动消息 ID 映射到其
   选定渲染器需求**并集**（`box_dialogue_192`、`cg_dialogue_160`、`talk_dialogue_240`、
   `system_default_240`、`fixed_width_label`、`ending_layout`、`subtitle_help_scroll`）的
   带类型权威映射。事件对话模式（包括框式对话继承字体的系统预度量、CG 对话，以及跨 `TEXTSHOW`、
   `WM_TEXT`、`EvtTextShow2`、`Text_BG` 与 `SetBackground` 的普通对话）均从编译后的
   `EventScr` 输入中观测得出；窄标签（`40`/`56`/`64`px）与说明文本合并继承表与替换表，确保覆盖
   单个 `SchemaInputs` 表时绝不会丢失继承表。无论目录基数如何，英文及每种已启用 EU/CJK 语言都
   须通过认证，仅与原版基线逐字节 SHA-256 完全一致的原文可豁免，且换行后的载荷会按最终存储上限
   重新校验。`python3 -m scripts.localization.game_catalog check-width` 解析最终载荷，以
   **对应的已编译系统或对话 VWF 步进宽度**度量每一可见行，遇缺字、不可折行片段或超宽即失败；
   `python3 -m scripts.fonttools.cjk check` 同时强制校验 JA/ZH System/Talk 图集与下游度量/
   映射报告之间的一致性。二者均为 `make game-localization-test` 与 `game-localization-check`
   的组成部分。

### 确定性 CJK 换行与运行时保护

目录生成会在压缩前应用相同的宽度契约：逐字节保留手写的 `[CTRL:0001]`、翻页、头像及其他所有
控制码，仅在必要时于安全标量边界插入既有的单字节 `[NL]` 控制码。拉丁单词绝不在词中拆分；CJK
允许在表意字符之间折行，但绝不在行首禁则左标点之后或行尾禁则右标点之前折行。不存在合法断点的
标量或单词将直接触发显式生成失败，绝不截断或替换。生成的目录报告记录每条目标的上下文、实测最大
宽度与插入换行次数；源码目录始终保留为原始编写源，不会被回写。

默认值为 `EXPANSION_LOCALIZED_TEXT_AUTO_WRAP=0`，保持历史运行时行为。在现代 CJK 构建中将其
设为 `1`（例如 `make ... EXPANSION_ENABLED_LOCALES=en,ja MODERN_ROM_SIZE=32M
EXPANSION_LOCALIZED_TEXT_AUTO_WRAP=1`）会在 `TalkInterpret` 中启用第二道感知分配宽度的保护：
它使用真实 VWF 步进宽度与当前活动的 `Text::tile_width`，在动态替换即将超宽之前提前换行，且
绝不修改原始文本流。生成阶段写入的显式换行仍具最高权威，保护逻辑不会对其重复换行。该标志经 0/1
校验并纳入现代构建指纹。

`SubtitleHelp` 是明确的非标准消费者：`bb.c` 会自行在视觉上切分其滚动对话字体流，但将字节
`0x01` 视作终止符。因此宽度注册表将运输队字幕目标单独分类：其宽度由该渲染器规则审计，目录生成
绝不向其中插入 `[NL]` 控制码。

生成的[原始文本编辑台账](../game_locale_text_edits.md)单独记录每处 JA/ZH 索引文本修改及其
经审查的来源依据，由 `make game-localization-text-edits-check` 校验；目录中新增的纯扩展键
明确位于原版游戏对比范围之外。
3. `python3 -m unittest discover -s scripts/localization/tests -p
   'test_*.py' -v`（或 `make localization-test`）重新校验模式、严格 UTF-8/控制码、界面宽度与
   UTF-8 字节预算、占位符/换行一致性、伪语言变换、描述符生成、主机原生精确/回退/缓存行为以及
   原版隔离审计。
4. CJK 构建必须使用 `MODERN_ROM_SIZE=32M`；纯英文/qps 构建可保持 16 MiB。新增其他真实语言 ID
   前必须先具备完整的消息目录、字体、游戏文本提供方及配置校验。翻译来源必须遵循 `CONTRIBUTING.md`
   与锁定溯源工作流，禁止人工抄录或改写未经批准的第三方文本。

### 高效的本地与合并后验证

编辑期间使用聚焦于本地化变更的定向测试即可。候选分支会并发接受 Build CI 与 Copilot 审查。
同一套综合 Build 门禁会对候选修订与 `master` 修订并行执行 CJK/字体、多语言编解码器以及配置/
链接器预算覆盖检查。语言来源、交叉映射、原始收口、渲染宽度与现代 debug/release 证据均由
Build 唯一统筹一次，不存在额外的手动工作流。

## 测试 —— 真实 libmGBA 运行时证据（Sprint 4）

字节级消费者收口依赖两道聚焦主机门禁：

```sh
python3 scripts/texttools/tests/test_text_renderer_native.py
python3 scripts/texttools/tests/test_text_consumers_native.py
```

它们在主机上直接执行真实的 `msg.c` 有界替换以及真实的场景/CG/帮助度量、姓名拷贝与弹窗组合函数，
涵盖值等于 `0x80` 的 UTF-8 续字节、`[Tact]`/`[Item]`/FID/`[SetName]`、U+3000、停顿/换行、
恰好满容量输出、哨兵保护字节、非法与截断记号、英文/qps 行为以及零未知长度调用方审计。
[弹窗证据用例](../test-cases/localization.md#tc-ci-popup-evidence-001-verify-localized-popup-composition)
还会实际测试掉落/送入运输队包装函数及消息 ID。
生产 CJK 调试场景仍为 `expansion-modern-localization-runtime-cjk-check`，用于证明链接后的
32 MiB ROM 可正常启动并切换/持久化日语与中文。目前仓库已提交的场景中尚无能在单次确定性回放里
推进章节并同时抵达对话、帮助框与 CG 姓名框的脚本，因此这三条消费者路径由主机原生执行加上
debug/release ARM 编译/链接覆盖，而非新建人工合成指纹。

Sprint 4 新增了一批 `tools/gba-playtest` 场景/指纹对，在 libmGBA 下启动**真实编译出的 ROM**，
并通过 `gExpansionLanguageMenuProbe` + SRAM 哈希 + 帧缓冲哈希检查点断言真实到达的运行时状态，
而非仅做主机侧输入回放。所有场景都沿用与现有 `boot.json` 系列相同的启动时序配方抵达真实选择器：
通过显式 `SKIP_HS` 风格的按键按住窗口跳过原版标题/开场动画，因为较长的通用连按开场序列可能会在
到达检查点帧之前意外自动确认掉选择器。

场景（`tools/gba-playtest/scenarios/locale-*.json`，对应指纹位于 `tools/gba-playtest/fingerprints/`
下的同名文件）：

| 场景 | 验证内容 |
|---|---|
| `locale-blank-sram-no-selector-default-modern-{debug,release}` | 空白 SRAM、单一启用语言（`en`）：选择器静默自动选择，可在开场/标题前到达。 |
| `locale-blank-sram-selector-multi-modern-{debug,release}` | 空白 SRAM、多语言构建（`en,qps-ploc`）：issue #18 sprint 6 修复了 `BuildCurrentExpansionSaveMeta()` 在空白 SRAM 启动时不论已启用语言数量都无条件写入语法上 VALID 的偏好记录的缺陷；选择器现在会真实弹出（`active=1`、`needsPreferenceRepair=1`）并停留在标题前，与真实 `UNSET` 夹具的行为一致。取代此前将该缺陷本身编码为“预期”的 `locale-blank-sram-no-selector-multi-modern-{debug,release}`（旧场景对已删除）。 |
| `locale-auto-select-single-locale-modern-{debug,release}` | 单一启用语言下的 `UNSET` 偏好子状态（真实可达夹具而非空白 SRAM）：`AUTO_SELECT`、`promptShown=0`，绝不出现可见选择器 —— 验证“仅启用 en 时自动选择且不显示选择器”契约项。 |
| `locale-selector-multi-switch-qps-modern-debug` | 真实选择器导航选中 `qps-ploc`，通过 `ExpansionUserPrefs_Store` 持久化（探针可见 `cacheGeneration` 递增）。 |
| `locale-prefs-corrupt-no-wipe-modern-debug` | 损坏的 `ExpansionUserPrefs` -> 重新提示；全 SRAM 哈希（扣除下文三处合理排除区）从第 5 帧到第 600 帧保持不变，证明未擦除存档。 |
| `locale-prefs-unknown-locale-no-wipe-modern-debug` | 同上，针对包含未知语言 ID 的偏好记录。 |
| `locale-prefs-disabled-locale-no-wipe-modern-debug` | 同上，针对指向未编入当前构建的语言的偏好记录。 |
| `locale-repair-{unset,corrupt,unknown,disabled}-multi-modern-{debug,release}` | Issue #18 sprint 7：真实 4×2 修复矩阵。与上方三条 `-no-wipe-modern-debug`（单语言构建、仅 debug，修复退化为静默 `AUTO_SELECT`）不同，这 8 个场景启动与本表其余项相同的 `en,qps-ploc` 多语言 ROM，且**同时覆盖** debug 与 release，从而真正驱动并修复阻塞式选择器（`active=1`、`autoSelected=0`、`needsPreferenceRepair=1`，以及按状态对应的 `promptReason`/`prefsState`）。每个场景在启动时计算整块 SRAM 哈希；弹出提示；显式下移至 `qps-ploc` 再上移回 `en`（证明真实光标往返而非单次脚本确认）后再确认*默认*英文项 —— sprint 6 的 `mustRepair` 修复（`src/expansion_language_menu.c`）保证了即使所选语言等于运行时当前回退值也会触发 `ExpansionUserPrefs_Store()`；再次计算整块 SRAM 哈希（沿用与 no-wipe 行相同的三处排除区）以证明修复过程零擦除；随后发送真实的 `A+B+SELECT+START` 软重启，并在由此产生的真实二次启动中证明持久化记录已分类为 `VALID` 且选择器/提示保持静默。替代说明：既有的 `-no-wipe-modern-debug` 场景名称依旧诚实（仍真实捕获其自身的单语言/debug/不擦除断言），但过去不是、现在也不是本矩阵的替代品。 |
| `locale-settings-inline-single-modern-release` | 真实 release 导航至单语言“语言”行；按右键无操作，绝不打开多余子菜单（`settingsActive`/`settingsOpenCount` 保持为零）。 |
| `locale-settings-real-navigation-multi-modern-debug` | 双语言构建中真实执行“出击准备地图 -> 选项 -> 环境设置”导航。RIGHT/LEFT/RIGHT 内联切换 `QPS`/`EN`/`QPS`，持久化每次修改，同时证明 `settingsActive`/`settingsOpenCount` 保持为零。 |
| `locale-softreset-persistence-multi-modern-debug` | 真实首次启动选择器选中 `qps-ploc`，随后按住真实的 A+B+SELECT+START 软重启组合键（经由 libmGBA 自带 HLE BIOS 持续约 20–24 帧 —— 真实硬件重启而非替换夹具）重启 ROM；在连续且未替换的 SRAM 上，重启后跳过选择器（`promptShown`/`active` 保持 0），无需重新选择即恢复 `currentLocale` 为 `qps-ploc`。 |
| `locale-cjk-first-start-{ja,zh-hans}-modern-debug` | 已捕获的三语 `en,ja,zh-Hans` 首次启动选择器证据，通过有界探针验证选择语言 ID 1 或 2。 |
| `locale-cjk-settings-inline-modern-debug` | 已捕获的真实设置界面内联 EN -> JA -> ZH 切换证据；由于三种语言可内联容纳，`settingsOpenCount` 保持为零。 |
| `locale-cjk-softreset-persistence-modern-debug` | 已捕获的简体中文首次启动选择叠加真实软重启持久化证据。 |

所有涉及语言偏好的存档/读档与中断/恢复回归覆盖均复用既有、未改动的
`expansion-modern-saveload-check`/`expansion-modern-savefmt-check` 门禁（见下文
`-runtime-save-check` Make 目标），而非重复造轮子。

使用以下命令运行已捕获的生产 CJK 矩阵：

```bash
make expansion-modern-localization-runtime-cjk-check MODERN_CONFIG=debug
```

### “不擦除（no-wipe）”SRAM 哈希排除范围

三条偏好安全场景的 `sram_hash_exclude_ranges` 严格限定为以下三处：

- `{"offset": "0x7224", "length": "0x24"}` —— 原版 `struct SoundRoomSaveData soundRoomSave`
  （`include/bmsave.h`），其作为既有鉴赏室常规记账在每次启动时都会合法改写自身 2 个字节，
  **与语言/扩展代码及偏好状态完全无关**（已通过按后端每检查点 1024 探针上限分块的全量
  0x8000 字节 SRAM 差异对比确认三份夹具表现完全一致）。
- `{"offset": "0x73A0", "length": "0x04"}` —— 原版 `SramInit()` 硬件自检暂存区
  （`gSram->reserved`，`include/bmsave.h`），主机自身的开机 SRAM 自检每次启动都会合法改写
  该区域，**与语言/扩展代码及偏好状态完全无关**。
- `{"offset": "0x73D4", "length": "0x0C"}` —— `ExpansionUserPrefs` 记录本身：即便因拒绝
  损坏/未知/已禁用值而未改变有效语言选择，该记录也*预期*会被重写（更新自身的校验和与版本号）。

除上述排除外，这三个区域还会在运行时初始化前基线与决策稳定后检查点两个时刻，连同
`ExpansionSaveMeta` 自身的魔数/校验和及未触动的 XMAP 存档头魔数/校验和/`save_magic32`
一并逐字节探查（GBA SRAM 为 8 位宽硬件 —— 多字节读取会将单字节复制到所有通道，因此此处每个
探针均采用 `size: 1`）。这证明被排除区域本身是稳定且已知的，而非借排除悄悄遮掩异常，同时不
手写它们的期望值（仅有上述两个真正源自原版、与语言无关的字段 —— SoundRoom 结构体与 SRAM
自检区 —— 带有内联 `expected` 值；`ExpansionSaveMeta`/XMAP 校验和依赖提交，故始终通过捕获
获得，绝不手写）。

在三份夹具中的任一份上，整个 0x8000 字节 SRAM 镜像在启动前与启动后检查点之间再无其他任何一字节
发生变化 —— 这正是“损坏/未知/已禁用偏好绝不擦除 SRAM”契约项经真实捕获验证的证据，而非臆断。

### 真实多语言修复矩阵（issue #18 sprint 7）

上述三条 `-no-wipe-modern-debug` 场景虽为真实捕获，但仅运行于单语言（默认仅 `en`）构建：
由于仅启用一种语言，`ExpansionLanguageMenu_RuntimeInit()` 自身的选择器逻辑并无可提示选项，
导致损坏/未知/已禁用偏好记录会退化为静默 `AUTO_SELECT` 修复，阻塞式选择器本身从未真正弹出或
接受操作。这使得契约中真正的多语言提示/选择默认项修复路径（及其 release 构建对等路径）处于
未验证状态。`tools/gba-playtest/scenarios/locale-repair-
{unset,corrupt,unknown,disabled}-multi-modern-{debug,release}.json`（共 8 个文件，全部
真实捕获、与 `fingerprints/` 匹配、通过 `--policy behavior` 验证）彻底补齐了该缺口：

- **与本表其余场景相同的 `en,qps-ploc` ROM**，同时覆盖 `debug` 与 `release` —— release
  一半为强制项，绝不跳过。
- **基线**：在 `RuntimeInit()` 运行之前，基于对应状态的夹具（`unset.sav`/`corrupt.sav`/
  `unknown.sav`/`disabled_on_multi.sav` —— 最后一个为本 sprint 新增，使用
  `--disabled-locale-id 1` 构建，因为 `qps-ploc` 自身的 ID 7 在多语言构建中已*启用*，不再能
  代表已禁用语言）计算全量 SRAM 哈希（扣除上文记录的相同三处不擦除排除范围：`0x7224`/`0x24`、
  `0x73A0`/`0x04`、`0x73D4`/`0x0C`）。
- **提示检查点**：`active=1`、`autoSelected=0`（绝非 `AUTO_SELECT` —— 这正是本 sprint 封堵
  的静默修复退化）、`needsPreferenceRepair=1`，且 `promptReason`/`prefsState` 与夹具的真实分类
  （`UNSET`/`CORRUPT`/`UNKNOWN_LOCALE`/`DISABLED_LOCALE`）严格一致。
- **真实光标往返**：在按下 `A` 之前，先按 `DOWN` 移至 `qps-ploc`（采集帧缓冲哈希），再按 `UP`
  返回 `en`（帧缓冲哈希与初始提示检查点逐字节一致 —— 证明这是真实的第二次按键并回到原行，而非
  脚本化单次确认）。
- **显式默认项修复**：此处确认的 `en` 正是运行时当前的回退语言，因此直接验证了 sprint 6 在
  `ExpansionLanguageMenu_RowSelected()`（`src/expansion_language_menu.c`）中加入的
  `mustRepair = active && needsPreferenceRepair` 修复 —— 若缺少该修复，选中已等于回退值的
  行将会短路跳过，永远不会调用 `ExpansionUserPrefs_Store()`。
- **提交检查点**：`active=0`、`needsPreferenceRepair=0`、`cacheGeneration=1`（证明 `Store()`
  已执行），持久化记录读出 `magic=0xA5`/`version=0x01`/`localeId=0x00`（`en`）/`flags=0x01`
  （`EXPLICIT`），且全量 SRAM 哈希（相同三处排除区）与基线哈希逐字节一致 —— 修复全程零擦除。
- **真实软重启而非替换夹具**：与上文 `locale-softreset-persistence-multi-modern-debug`
  完全一致，在同一块从未替换的 SRAM 镜像上直接按住字面的 `A+B+SELECT+START` 组合键。
- **重启后检查点**：先在重启后立刻取一次全新 EWRAM 检查点，随后在稳定检查点验证 `active=0`、
  `promptShown=0`（选择器/提示确实未出现，而非未检查）以及 `prefsState=0x05`（`VALID`）——
  由于该探针字段每次启动仅设置一次、在 `Store()` 之后绝不会在同一次启动中刷新，唯有真实的二次
  启动执行 `Load()`+`Normalize()` 才能产出该分类。

`scripts/modernize/tests/test_modern_localization_header_bootstrap.py` 中的
`ModernLocalizationRepairMatrixTests` 将这套精确的 4×2 矩阵编码为静态主机测试（校验文件与
指纹存在性、必需检查点名、`A+B+SELECT+START` 输入、上述 `autoSelected=0`/提示原因/偏好状态/
不擦除/重启后 VALID 不变量、夹具映射，以及 `modern.mk` 是否无条件将全部 8 对场景接入
`expansion-modern-localization-runtime-multi-check` 而非藏入 `ifeq ($(MODERN_CONFIG),debug)`
守卫内）—— 若遗漏 release 对或任一场景静默退化为 `AUTO_SELECT`，测试将直接失败。

### 真实内联设置导航与软重启持久化

`locale-settings-real-navigation-multi-modern-debug` 完全通过回放手柄输入驱动玩家实际可达的
游戏内 UI 路径 —— 出击准备地图 -> `Options` -> 环境设置 -> `Language`。在双语言构建中，该行
展示精简选项 `EN` 与 `QPS`：RIGHT/LEFT/RIGHT 即可在不打开子菜单的情况下依次选择 QPS/英文/QPS。
`currentLocale`、`cacheGeneration`、`settingsChangeCount` 以及持久化偏好字节随每次真实选择
同步更新，同时 `settingsActive` 与 `settingsOpenCount` 保持为零。仅面向 release 的
`locale-settings-inline-single-modern-release` 路径则证明当英文为唯一启用语言时，按右键为无操作。

`locale-softreset-persistence-multi-modern-debug` 证明的是跨越真实重启而非替换夹具的持久化：
先回放与 `locale-selector-multi-switch-qps` 相同的经验证首次启动选择器输入以选中 `qps-ploc`，
再持续按住真实的 GBA 硬件软重启组合键（`A+B+SELECT+START`）约 20–24 帧。libmGBA 默认的
HLE BIOS 无需任何自定义后端或游戏代码即可实现该组合键 —— 按住它会触发真正的完整重启（全新
EWRAM/BSS，`startupRunCount` 归零），而底层 SRAM 镜像从未被替换或篡改。重启后选择器不再出现
（`promptShown`/`active` 保持 0），无需再次选择即可读回 `currentLocale` 为 `qps-ploc` ——
即连续 SRAM 上跨越真实重启的真正持久化。

内联场景的帧缓冲检查点从视觉上区分了高亮蓝色的已选 `EN`/`QPS` 项，同时其 EWRAM/SRAM 探针
不依赖像素独立确立语义选择与持久化契约。

### 探针结构与边界主机测试

`tools/gba-playtest/tests/test_locale_probe_schema.py` 针对未经修改的真实
`include/expansion_language_menu.h` 编译并运行小型驱动（`tools/gba-playtest/tests/c/
expansion_language_menu_probe_offsets_driver.c`），获取编译器自身给出的每个
`gExpansionLanguageMenuProbe` 字段的 `offsetof()`/`sizeof()`，随后交叉核验所有语言场景与
指纹中的符号表达式 `gExpansionLanguageMenuProbe+0xNN` 是否匹配 `offsetof(field)`，以及每个
探针的长度是否处于结构体真实边界与字段宽度内。字面 EWRAM 地址会触发失败的负向对照。

`tools/gba-playtest/gba_playtest.py --elf <exact-linked.elf>` 在构造后端读取计划前，通过
共享的 `probe_bindings.py` ELF 符号设施解析这些表达式。捕获与指纹校验均保留原始符号表达式，
从而使行为比较独立于符号的链接地址。每个本地化运行时目标都会传入与其精确默认、多语言、CJK、
欧洲或地址偏移 ROM 配对的 ELF，以及 Make 工具链配置的 `MODERN_NM`。因此未来 EWRAM 布局变化
只会影响运行时绑定，不会破坏已提交的语义场景或指纹。

### XMAP / 区域魔数

`scripts/shiftcheck/scan_build_addrs.py` 与现有偏移链接门禁
（`expansion-modern-shifted-check`）在本 sprint 未作改动；下文的
`expansion-modern-localization-runtime-shifted-check` 进一步证明在 `__text_shift=0x40000`
重链接条件下从 `shifted.elf` 自身解析探针时，语言解析器/选择器探针场景仍全部通过，即本特性未
引入任何硬编码或依赖构建地址的行为。

### Make 目标

- `expansion-modern-localization-runtime-debug-check` / `-release-check`：按配置运行空白
  SRAM 选择器与自动选择场景。
- `expansion-modern-localization-runtime-multi-check`：构建独立的 `en,qps-ploc` ROM
  （独立构建根目录，覆盖 `EXPANSION_ENABLED_
  LOCALES`/`EXPANSION_PSEUDO_LOCALE` —— 独立的真实 ROM 构建与指纹集合，绝不与单语言元数据/
  预算数字混为一谈），验证多语言空白 SRAM + 选择器切换至 qps 场景，*并且* —— 在
  `MODERN_CONFIG=debug` 与 `=release` 下均无条件执行，绝不放入限定下方其他单配置场景的
  debug 专属 `ifeq` 守卫中 —— 验证全部 8 个
  `locale-repair-{unset,corrupt,unknown,disabled}-multi-modern-
  {debug,release}` 真实修复矩阵场景（issue #18 sprint 7；详见上文“真实多语言修复矩阵”）。
  4 个新增夹具前置依赖（`unset.sav`/`corrupt.sav`/`unknown.sav`/`disabled_on_multi.sav`）
  在同一文件中与既有夹具并列声明。
- `expansion-modern-localization-runtime-prefs-check`：三条命名诚实的单语言/仅 debug 的损坏/
  未知/已禁用语言不擦除场景。它们依然真实捕获各自的单语言不擦除断言并凭借自身价值留在门禁中，
  但它们过去**不是**、现在也不是上方接入 `-multi-check` 的多语言修复矩阵的替代品（单一启用语言
  意味着其修复会退化为静默 `AUTO_SELECT`，永远不会触及真实阻塞式选择器）。
- `expansion-modern-localization-runtime-save-check`：依赖既有的
  `expansion-modern-saveload-check` + `expansion-modern-
  savefmt-check`（仅作回归覆盖，无新增存档格式场景）。
- `expansion-modern-localization-runtime-shifted-check`：在 `__text_shift=0x40000` 重链接下
  通过 `scripts/shiftcheck/
  modern_shifted_boot.sh` 重新运行空白 SRAM + 自动选择场景。

以上六个目标均已接入 `expansion-modern-linker-check` 的依赖列表（`MODERN_CONFIG=debug` 与
`=release` 均可端到端串行通过 —— 在包含多次子 `$(MAKE)` 调用的复杂多目标图中，以 `-j` 并行
执行完整门禁曾出现偶发且不可复现的误报，因此验证完整门禁时请始终串行执行）。

## 预算

`make expansion-modern-localization-budget`/`-budget-check`
（`scripts/linker_report/localization_budget.py`、
`reports/linker-budget/modern-localization-{debug,release}.json`）报告以下指标：

- `rom_catalog_index` / `rom_catalog_strings`：生成目录/索引 ROM 符号的真实 `nm -S` 大小。
- `ewram_ui_state` / `ewram_resolver_state`：`gExpansionLanguageMenuProbe` 与解析器 EWRAM
  缓存/暂存符号的真实 `nm -S` 大小。
- `source_catalog_budget`：来自 `scripts/localization/generate.py` 的源码侧字符串/索引/最大
  解码长度/已填充描述符数量、UTF-8 字节数、Unicode 标量数及字形使用量。
- `regions_headroom`：依据本次精确构建的**真实**链接器 `.map`（包含直至 `__floating_end`
  的浮动 `.data`/`.bss` 尾部及其后紧随的固定符号）计算的各区域（`rom`/`ewram`/`iwram`）
  `capacity_bytes`/`occupied_bytes`/`free_bytes`/`overflow`。`--check` 仅在映射本身报告真实
  `overflow: true` 时失败；该工具内部不存在任何硬编码字节阈值（尤其是早期调研笔记中的 "2820"/
  "3508" 通过线 —— 这些数字在此从未承担约束作用）。
- `locale_bank`（当当前链接器映射暴露 `.locale_data` 和/或
  `__locale_bank_start`/`__locale_bank_end` 时）：真实高地址区起止位置、占用大小及距
  `0x0A000000` 的余量。不含这些符号的旧报告或旧映射仍可正常读取，仅省略该可选字段。

通用映射/ELF 比对仅将非空已映射段视为可分配预期。GNU ld 会为 16 MiB 构建输出不带 `SHF_ALLOC`
的空 `.locale_data` 占位段，而所有已填充的 CJK 区段均非空且可分配；因此空的默认构建可干净通过
比对，而真实缺失已填充区段仍会明确失败。

## 本地化静态 UI 图像

`graphics/localized_ui/` 存放 CJK 标题、菜单、序幕与章节图像以及 FE8EU 欧洲语言全套资源的
未压缩、带类型源文件。`scripts/localization/eu.py` 为每种欧洲语言提取 46 组与语言相关的压缩
资源、原始 EXP 条图像、3 套 AP 定义、7 张序幕幻灯片及全部 88 个章节标题槽位。通过在
`Decompress`、`RegisterDataMove`、`APProc_Create` 及战斗特效图像加载器中集中重映射，在
保留既有消费者的前提下从 `src/data/localized_eu_ui_graphics.c` 选择对应资源。

`graphics/localized_ui/manifest.json` 锁定源 ROM 哈希、地址、索引 PNG 与原始图块的往返哈希/
尺寸、标题表记录以及共享的 CJK 标题精灵布局。无需参考 ROM 即可检查已提交产物：

```bash
make localized-ui-graphics-check
make eu-localization-check
```

模式选择背景通过 `LocalizedUiGraphics_GetDifficultyMenuObjects()` 使用同一 CJK 注册表：仅当
当前活动语言为日语或简体中文时返回对应区域源图，调用方保留 `Img_DifficultyMenuObjs` 作为英文/
默认回退。清单为两种语言均锁定了区域版 `menu/difficulty_mode` 源地址、图块尺寸与原始哈希，
因此缺失资源或消费者直接绕过均会导致主机测试失败。

#### 模式选择 CJK 回归：`TC-ISSUE18-MODE-SELECT-CJK-001`

使用以下命令构建全语言 release 产物：

```sh
make expansion-modern-localization-profile-all \
  MODERN_CONFIG=release MODERN_ABI=aapcs PREFIX=arm-none-eabi-
```

以空白 SRAM 启动，在首次启动选择器中选择日语（`DOWN`、`A`）或简体中文（`DOWN`、`DOWN`、`A`）。
进入标题画面，选择 **New Game**，并在确认难度前的三项模式选择界面停下。基于图像的标签与背景
必须呈现所选区域的本地化美术，且无图块或 OAM 错乱。切换另一语言重复验证前，仅删除或替换测试用
SRAM，且在该观察前不要创建存档槽。确定性的清单/访问器/消费者测试覆盖了双 CJK 语言与英文/默认
回退的资源选择契约；剩余的手动视觉判据是确认渲染字形在观感上与 FE8J/FE8CN 区域版模式选择美术
一致，仅靠帧缓冲截图不足以完成该比对。

存档菜单的主精灵图集与 OBJ OAM 组合属于同一绑定语言的资源。`GetSaveMenuMainOptionSprite()`
通过 `ExpansionLocale_GetCurrent()` 解析显式的 FE8J 或 FE8CN 布局；英文与欧洲语言保留原版
FE8U 布局。只要启用了任一 CJK 语言，该描述符注册表即生效，且不修改语言偏好、存档或配置身份。

`TC-ISSUE18-ZH-HANS-MAIN-MENU-OAM-001` 由 `locale-cjk-softreset-persistence-modern-debug`
捕获。其 zh-Hans 存档菜单检查点采用 `fnv1a64-rgb24:33ebd93fb62f99e7`：修正后的 FE8CN 描述符
组合仅改变菜单像素，持久化语言与选择器状态探针保持不变。原有的 `fnv1a64-rgb24:0be48d3d7170ba97`
保留作为中文图集经由 FE8U OAM 布局渲染时的显式修复前负向对照。描述符测试在不嵌入源 ROM 字节的
前提下，对照经批准的源哈希锁定了 FE8CN 的数量、形状、尺寸、位置与图块语义；日文、英文与欧洲语言
场景的基准断言保持不变。

经授权的源码刷新属于显式操作，仅重新生成已提交的索引 `.png` 图块源、带头 `.tsa.bin` 输入及
生成的注册表源码：

```bash
make localized-ui-graphics-extract \
  LOCALIZED_UI_GRAPHICS_FE8J_ROOT=/path/to/fireemblem8j \
  LOCALIZED_UI_GRAPHICS_FE8CN_ROM=/path/to/FE8CN.gba

make eu-localization-extract \
  EU_LOCALIZATION_ROM=/path/to/FE8EU\(EnFrDeEsIt\).gba
```

常规资源规则仅在工作树/构建路径下由 PNG 派生被忽略的 `.4bpp` 及 `.lz` 同级文件；二者均非
已提交的本地化 UI 源文件。
