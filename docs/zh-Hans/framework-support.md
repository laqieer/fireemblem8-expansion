# 框架支持矩阵

🌐 [English](../framework-support.md) | [日本語](../ja/framework-support.md) | **简体中文**

本文档权威说明本仓库**实际受支持的主机、工具链、构建目标与输出产物**，以及
安装配置与排障文档的去向。本文刻意不重复已在 [`docs/zh-Hans/quickstart.md`](quickstart.md)
与 [`docs/config_identity.md`](../config_identity.md) 中维护的逐条命令，而是直接链接过去。

## 受支持的主机

| 主机 | 包管理器 | `scripts/quickstart.sh` 自动安装 | CI 持续验证 |
| --- | --- | --- | --- |
| Ubuntu / Debian / WSL | `apt` | 是 | 是 — 在 `ubuntu-latest` 上自动运行 `.github/workflows/build.yml`，并在 PR 与 master 上并行执行扩展主机与归档任务 |
| Arch Linux | `pacman` | 是 | 否（社区支持，使用与 Ubuntu 相同的脚本路径） |
| macOS | Homebrew (`brew`) | 是 | 否（社区支持） |

依据：`scripts/quickstart.sh` 按顺序检测 `apt-get`、`pacman` 或 `brew`，遇到其他包管理器时
会输出可操作提示并停止 — 详见 [`docs/zh-Hans/quickstart.md`](quickstart.md#故障排查) 中的
“不支持的发行版”。本仓库不提供原生 Windows 包管理器路径，Windows 用户应通过 WSL（即上述
Ubuntu/`apt` 路径）开发。切勿将本文解读为原生 Windows 保障 — `scripts/quickstart.sh`、
Makefile 与 CI 均不直接面向原生 Windows。

**自动 Build CI 是本仓库在每次涉及源码变动的推送/PR 上重新验证的唯一主机环境。**
PR 候选提交会并行执行完整合并的 Build 门禁与 Copilot 审查。仅修改 PR 正文/标题的编辑会保留
身份校验器/路由器、运行中的 `metadata-classifier` 上下文以及规范工作检查 `host-tests`、
`workflow-pilot-tests`、`build`、`extended-host-tests`、`ownership-probe-tests`、
`game-localization-tests`、`legacy` 与 `summary`。在元数据模式下，`host-tests` 与 `build`
仅运行免签出的可信连续性证明以保持必需检查上下文为绿色，其余五个工作作业由平台跳过且不占用运行器。
该证明直接读取运行器持有的文件型 `GITHUB_EVENT_PATH` 载荷，绝不通过环境变量复制 PR 正文/标题/变更 JSON。
元数据 `summary` 同样仅为连续性证明：仅当免签出的可信 Actions API 证明按从新到旧严格分类历史运行、
仅跳过确认为纯元数据的运行，并确认同一仓库、PR 编号、权威基线 SHA 与不可变头提交 SHA 下最新且
确认为完整的 Build CI 运行成功完成后，它才会成功。该证明首先要求完整的分页结果，包含稳定的 `total_count`、
单页省略 `Link`、非末页具备精确的 `next`/`last` 关系、末页无 `next`、精确的每页条目数、稳定的
`workflow_id`、正值且有序的 `run_number`/`run_attempt`、对当前运行的唯一精确观测，并在任何二次认证
请求前拒绝重定向。更新的失败、取消、进行中或畸形完整运行都会阻断旧成功记录。拆分前的完整运行仅被识别为
历史记录，不能授权连续性，必须存在包含全部现行工作作业的新成功完整运行。因此线上分支保护仍维持现行规范的
`host-tests` + `build` + `summary` Build 契约，同时保留独立的安全/审查上下文；纯元数据运行本身始终不能
单独作为候选合并证据。基线变更、混合变更、未知/不完整事件以及具备完整身份的 opened/synchronize/reopened
事件均快速失败回落到完整作业图。若具备有效精确 PR 头提交但基线 ref/SHA 缺失、畸形或不一致，同样会在该头提交
运行全部七个工作作业并令常规 summary 失败（有效基线 SHA 仅可留作诊断）。若头提交身份缺失、畸形、陈旧或伪造，
则不运行任何工作作业。若在具备经校验权威 PR 头提交时分类器失败，则使用规范作业名在该精确头提交运行全部七个
工作作业，随后 summary 仍失败。master 推送分类器失败同样在经校验 `github.sha` 上执行，并在失败前审计
仅限 master 的发布步骤；若无经校验的事件专属回退 SHA，则不启动任何工作作业或发布步骤。分类器引导在 PR
基线身份缺失或不可用时可使用可信默认分支，但工作作业签出绝不使用合并/默认分支回退。默认分支校验推迟至
引导确实需要时执行；默认分支缺失或畸形绝不会令独立有效的 PR 头提交或推送回退失效。若不再存在任何分类器权威，
路由器在无签出状态下失败，分类器失败，精确回退工作作业（及推送发布步骤）仍照常运行，且 summary 保持失败。
基线 ref 限制在 1024 UTF-8 字节内，并须满足完整 `git check-ref-format refs/heads/<base.ref>` 语义
（不使用 `--branch` 简写，且拒绝单独的 `@`）。Python 无需子进程直接施加等价文法，可信引导则将完整 ref
加引号传给系统 Git 且不执行签出。非法基线 ref 视为不完整身份：有效精确头提交运行全部七个工作作业并令
summary 失败；无效头提交不运行任何作业。可信事件初始化仅接受精确的 40 位小写十六进制 SHA。PR 还要求数字
事件编号与精确的 `refs/pull/<number>/merge` ref；推送要求 `refs/heads/master` 且事件 `after`/`github.sha`
一致。每次成功的完整/元数据分类、工作作业与 summary 都严格绑定到该事件类型与 SHA。缺失、大写、过短、
非十六进制、ref 名称错误、ref 编号不匹配、畸形或跨事件身份均不运行任何工作作业，也无法产出成功 summary。
候选归一化在两种模式下均要求公共身份与路由器初始化成功，拒绝缺失、失败、跳过、改名、重复或未知初始化上下文。
两种模式下均强制要求规范且成功的 `event-identity` 上下文。两种模式下均强制要求规范且成功的 `event-router`
上下文。纯元数据模式仅限 PR；推送形态的元数据输出会失败回退到经校验的完整运行。工作作业仅消费该经校验 SHA。
补丁打包与常规 CI 一样信任经审查并合入 master 的源码及锁定/声明工具，并非针对恶意仓库写入者、敌对同 UID
进程、被污染依赖或运行器沦陷的沙箱。常规现代构建作业在干净精确签出下将命名发布配置构建/校验一次；仅当经认证的
master 推送执行时才在同一作业内打包该现有 ROM 与元数据，PR 与 Fork 既不接收私有基线也不上传补丁。
打包脚本不调用任何 Make 目标。现有生成器检查获批基线哈希/头部、目标头部与嵌入元数据、精确提交/配置、BPS 往返
校验及三文件产物。私有输入使用唯一 mode-0700 目录、mode-0400 基线与失败/信号清理，下载诊断绝不泄露 URL
或私有字节。仅在完成私有清理后上传经校验的 BPS/清单/README 文件，ROM 本体留在构建作业内，不经产物或缓存传递。
打包或清理失败均会使 `build` 及必需 summary 失败。本契约不包含自定义 UID、命名空间、cgroup、监管进程、
代理或能力平台；已退役的隔离提案已被取代，不宣称通过测试。

现代 `build` 作业（含 master 专属打包）与五个主机工作作业保留 90 分钟上限；归档作业保留 60 分钟；
身份/路由/分类器与 summary 保留 5 分钟。候选与 master 执行相同验证作业，仅打包/上传步骤限 master。
主机运行时修复的候选与自动 master 作业注记属于独立远程交付证据，位于纯源码试点基线流程之外。
要求全部十一个作业成功：一小时超时取消不算完成的主机证据；本地静态拓扑解析不能证明端到端 CI 通过。
Arch 与 macOS 支持由同一脚本逻辑驱动但不在 CI 中复跑，因此相关回归视为社区反馈而非 CI 拦截。

## 受支持的工具链

| 工具链 | 状态 | 用途 |
| --- | --- | --- |
| `arm-none-eabi` GCC（现代，AAPCS） | **受支持的发布路径** | 默认 `make`/`make all` 目标、全部 `expansion-modern-*` 目标以及 CI 链接器/启动门禁 |
| `arm-none-eabi-gdb` 或 `gdb-multiarch` | **受支持的开发者调试器** | 寄存器、调用栈、符号、内存与控制流诊断；由 quickstart 自动安装并校验 ARM 支持，但无人值守 Build CI 不要求 |
| mGBA SDL GDB 服务器 | **受支持的调试目标** | 在 `mgba --gdb` 下运行交叉编译的 debug ROM；`make expansion-modern-gdb-smoke` 实证远程挂载、寄存器读取、符号断点、继续执行与回溯 |
| agbcc（原版 GBA 时代 GCC 2.95 分支） | **仅限归档，非受支持发布路径** | `make legacy`（`make fireemblem8.gba`）— 仅用于字节一致反编译匹配；参见 [`docs/archival-decomp.md`](../archival-decomp.md) |

裸 `make`/`make all` 绝不要求、构建或解析 `tools/agbcc` 可执行文件或库（issue #15；参见
`Makefile` 的 `all:` 目标与 `docs/quickstart.md` 的“Modern GCC compile-only object cohort”章节）。
仅当按名称显式调用 `make legacy`、`make fireemblem8.gba` 或 `./scripts/quickstart.sh --legacy` 时，
才会拉取并编译 agbcc。

## 构建目标与产物

| 命令 | 产出内容 | 是否构建 ROM？ | 是否需要 libmGBA？ |
| --- | --- | --- | --- |
| `make` / `make all` | 经启动校验的现代 Release AAPCS ROM：`build/expansion-modern/release/aapcs/fireemblem8.gba` | 是 | 是 |
| `make expansion-modern-toolchain-check` | 校验现代编译器/汇编器/参数解析正常（无构建产物） | 否 | 否 |
| `make expansion-modern-cohort` | 快速依赖闭包子集的仅编译现代目标文件（`modern.mk` 中的 `MODERN_COHORT_OBJECTS`，含 `src/*.c` 子集与少量手写汇编目标；运行 `make print-MODERN_COHORT_C_OBJECTS`/`print-MODERN_COHORT_ASM_OBJECTS`/`print-MODERN_COHORT_OBJECTS` 获取当前拆分 — 以命令而非文档数字为准）。接受 `MODERN_ABI=aapcs`（默认）或 `MODERN_ABI=apcs-gnu`；二者此处均不链接，适合安全的结构体布局编译对比 — 见表下 ABI 契约说明。 | 否 | 否 |
| `make expansion-modern-all` | 当前全部受支持源码集合的仅编译现代目标文件（`modern.mk` 中的 `MODERN_ALL_OBJECTS`，通过 `wildcard` 由 `src/*.c`/`src/data/**/*.c` + 手写汇编推导；运行 `make print-MODERN_ALL_C_OBJECTS`/`print-MODERN_ALL_DATA_OBJECTS`/`print-MODERN_ALL_ASM_OBJECTS`/`print-MODERN_ALL_OBJECTS` 获取当前拆分）；该数量随源码增删变化，以命令为准。与 `expansion-modern-cohort` 一样接受 `MODERN_ABI=apcs-gnu` 用于仅编译布局对比。 | 否 | 否 |
| `make expansion-modern-elf MODERN_CONFIG=<debug\|release> MODERN_ABI=aapcs` | 链接完成的现代 ELF 与映射表。`aapcs` 是该目标（及以下所有链接/ROM/运行时目标）唯一接受的 ABI — `MODERN_ABI=apcs-gnu` 会在 `modern.mk` 链接门禁中立即报错，避免产出不兼容 EABI5 的链接；见表下 ABI 契约说明。 | 否 | 否 |
| `make expansion-modern-rom MODERN_CONFIG=... MODERN_ABI=aapcs` | 经头部校验的现代 ROM | 是 | 否 |
| `make expansion-modern-boot-check MODERN_CONFIG=... MODERN_ABI=aapcs` | 现代 ROM + 确定性启动指纹校验（第 0/60/120 帧） | 是 | 是 |
| `make expansion-modern-gdb-smoke` | Debug ELF/ROM + 通过无头 mGBA GDB 服务器执行真实 ARM GDB 调试会话 | 是 | mGBA SDL 前端 |
| `make expansion-modern-linker-check MODERN_CONFIG=... MODERN_ABI=aapcs` | 启动检查 + 预算/偏移/覆盖区/标题指纹门禁 | 是 | 是 |
| `make legacy` / `make fireemblem8.gba` | 归档 agbcc 版 `fireemblem8.gba` | 是 | 否（首次使用时拉取 agbcc） |
| `make clean` / `make clean_fast` | 清理构建产物（见 [`README.zh-Hans.md`](../../README.zh-Hans.md)） | — | — |
| `make assets-validate` / `make assets-generate` / `make assets-check` / `make assets-test` | 资源清单校验、生成、漂移检查与主机测试（见 [`../asset_manifest.md`](../asset_manifest.md)） | 否 | 否 |
| `make generated-data-validate` / `-generate` / `-check` / `-test` | 结构化内容数据编写（见 [`docs/generated_data_tutorial.md`](../generated_data_tutorial.md)） | 否 | 否 |
| `make localization-validate` / `make localization-generate` / `make localization-check` / `make localization-test` | 扩展语言注册表/目录编写与主机测试（见 [`../localization.md`](../localization.md)） | 否 | 否 |
| `make expansion-modern-starter-runtime-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #6 启用/禁用机制与危险范围运行时矩阵 | 是 | 是 |
| `make expansion-modern-aoe-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #42 带类型 AoE 启用参考与默认禁用语义运行时矩阵 | 是 | 是 |
| `make expansion-modern-hq-mixer-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #83 启用/禁用 HQ PCM 混音器、链接预算与 libmGBA PCM/中断缓冲矩阵 | 是 | 是 |
| `make expansion-modern-flashcart-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #558 启用/禁用 EZ-FLASH OMEGA 头部掩码、零自动存档运行时与手动中断/恢复矩阵 | 是 | 是 |
| `make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #578 启用/禁用地图单位属性调试菜单元数据、符号省略与实机 libmGBA 蓝/红军 RAM 编辑运行时矩阵 | 是 | 是 |
| `make expansion-modern-localization-budget-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #18 目录/解析器/UI 的源码与链接预算及真实内存余量检查 | 不额外构建新 ROM | 否 |
| `python3 -m scripts.upstream_port {scan,drift,report,verify,...}` | 上游变更漂移追踪（见 [`docs/upstream-porting.md`](../upstream-porting.md)） | `scan`/`drift`/`report` 为否；`verify` 构建完整门禁集 | `scan`/`drift`/`report` 为否；`verify` 视门禁集而定 |

上述纯主机资源/生成数据/本地化目标，以及裸 `make`/`make all` 与显式注册在 `MODERN_GOALS` 中的
现代目标，单独运行时均不会切换至归档路径，也不会预先触发来自旧版目标规则的无关归档 C 依赖文件重制或
scaninc 展开。`make legacy`/`make fireemblem8.gba` 仍是显式归档选择器。其他目标（包括未注册的
modern 命名入口）继续采取保守依赖策略，绝不凭目标名推断安全性。当命令行混合安全目标与归档/C 目标或
未知目标时，GNU Make 仍会生成并包含归档依赖文件，并在编译旧版目标前恢复其 scaninc 前置依赖。
同一安全注册表也覆盖 `expansion-modern-localization-profile-headroom-check` 调用的递归纯现代
本地化配置辅助目标，避免子 Make 间退回无关归档依赖重制。类似 `make expansion-modern-clean asm/arm.o`
的混合请求亦遵循该规则：纯现代目标仍跳过无关依赖重制，而显式指定的旧版非 C 目标保留其基于 scaninc 的
包含新鲜度。已知的非 C 汇编、MIDI 与战斗动画目标清单仅对依赖文件侧安全：现代构建的递归 `NODEP=0`
准备步骤仍保留其真实 scaninc 与资源新鲜度，而 C 目标名（含与上述清单重叠者）、任意 `.o` 名称及自定义
别名绝不会意外获得主机/默认扫描抑制。

**ABI 契约：** `MODERN_ABI=aapcs` 是上述所有链接、生成 ROM 或运行时门禁目标
（`expansion-modern-elf`、`-rom`、`-boot-check`、`-linker-check` 及所有传递依赖它们的目标，
如 `-savefmt-check`/`-title-check`/`-debugtools-*-check`/`-budget`/`-budget-check`/`-relocs`/
`-overlay-audit`/`-shifted-check`）唯一受支持的选择。对其中任一目标传入 `MODERN_ABI=apcs-gnu`
都会在 `modern.mk` 中快速报错（`... requires MODERN_ABI=aapcs; ... apcs-gnu objects are incompatible with EABI5 newlib/libgcc`），
而不会静默产出损坏链接 — 可自行运行 `make -n expansion-modern-elf MODERN_CONFIG=debug MODERN_ABI=apcs-gnu`
（干跑，仍在任何配方执行前触发报错）进行验证。**唯一**接受 `MODERN_ABI=apcs-gnu` 的目标是用于跨 ABI
结构体布局对比的仅编译目标 `expansion-modern-cohort`/`expansion-modern-all`（参见
[`docs/save_format.md`](../save_format.md#cross-compiler-persisted-struct-layout-compatibility)）；
二者均不执行链接，因此 apcs-gnu 目标文件绝不会进入链接器。

本页所有 `make TARGET` 调用均由 [`scripts/check_docs.py`](../../scripts/check_docs.py)
校验（`parse_make_targets`/`make_target_exists` 静态解析 `Makefile`/`modern.mk`/`generated_data.mk`
的包含图 — 原理详见
[`reports/issue17_documentation_audit.md`](../../reports/issue17_documentation_audit.md#stale-reference-and-command-existence-evidence)），
因此任何重命名或删除的目标都会在合并前令 `scripts/check_docs.py --check` 失败。若要在当前工作树
自行复现目标解析或目标文件数量，请运行 `make -n <target>`（干跑，绝不调用编译器）或
`make print-<VARIABLE>`（如 `make print-MODERN_COHORT_OBJECTS`）— 二者均无需构建 ROM 或联网。

### 快速（免 ROM）命令与完整（构建 ROM，可选 + libmGBA）命令

- **快速 / 免 ROM**：`expansion-modern-toolchain-check`、`expansion-modern-cohort`、
  `expansion-modern-all`、`expansion-modern-elf`、
  `generated-data-validate`/`-generate`/`-check`/`-test`、
  `scripts.upstream_port scan`/`drift`/`report`、`scripts/artifact_guard.py`、
  以及各类 `python3 -m unittest discover -s .../tests`。
- **完整 / 构建 ROM**：`expansion-modern-rom`（无需 libmGBA）、
  `make legacy`/`make fireemblem8.gba`（无需 libmGBA）、默认裸 `make`/`make all`、
  `expansion-modern-boot-check`、`expansion-modern-linker-check`、
  `expansion-modern-debugtools-*-check`、`expansion-modern-savefmt-check`
  （这五项同时需要 libmGBA）以及 `scripts.upstream_port verify`。

### 合并后的 Build CI

开发迭代期间请优先运行聚焦本地测试。免签出的 `event-identity` 校验器、以基线为权威的 `event-router`
及按模式运行的分类器检查先于七个验证工作作业、快速失败的 `summary` 作业及并行 Copilot 审查执行。
纯元数据编辑使用基于运行器的 `host-tests`/`build` 连续性适配器并照常产出规范 `summary`；适配器不执行
签出或候选代码导入，直接从运行器持有的文件型 `GITHUB_EVENT_PATH` 独立重验原始 PR 编辑事件、精确的
正文/标题专用 `changes` 键及发生变化的旧值。它们仅接受同所有者、不超过 1 MiB 的常规事件文件，最多额外读取
1 字节用于 EOF 判断，绝不经环境变量传递大型正文/标题/变更 JSON。元数据 `summary` 仅在免签出的可信
Actions API 证明按从新到旧严格分类历史运行、仅跳过确认为纯元数据的运行，并确认同一仓库、PR 编号、权威基线
SHA 与不可变头提交 SHA 下最新且确认为完整的 Build CI 运行成功完成后才会通过。证明首先要求完整分页结果，
具备稳定 `total_count`、单页省略 `Link`、非末页精确 `next`/`last` 关系、末页无 `next`、精确每页条目数、
稳定 `workflow_id`、正值有序 `run_number`/`run_attempt`、当前运行唯一精确观测，并在二次认证请求前拒绝重定向。
更新的失败、取消、进行中或畸形完整运行均会阻断历史成功记录。常规 `summary` 仍是唯一候选证明，
`candidate_evidence` 依然将纯元数据运行视为单独不具备合并资格。仅当经解析确认为纯正文/标题编辑时才抑制
高开销工作作业；两个必需适配器与规范 summary 连续性作业仍可能短暂占用运行器以执行固定可信证明与 API 校验。
合入 `master` 的推送会重跑完整合并门禁，仅在 `build` 中追加 master 专属打包步骤。独特的 CJK/字体、编解码、
配置/预算及归档证据与 Build 所属现代 debug/release、产物、文档、生成数据及本地化检查并行执行。
预期端到端耗时约 35–40 分钟，但并非硬性时间门禁。

规范 Build CI 门禁以 `-j4` 运行 `expansion-modern-linker-check`：战斗动画生成器在暂存新产物期间保留
上一份完整目标文件，再于同目录内原子替换发布，避免并发链接消费者看到缺失或半成品目标文件。目标文件本体与其
`.sym.o` 伴随文件构成世代对：所有受支持链接消费者在打开二者期间持有同一输出锁，从而始终观测到完整旧对或
完整新对，绝不落入单文件替换间隙。`TC-BUILD-BANIM-001` 将该生产/消费并发场景映射至
`python3 -m unittest scripts.modernize.tests.test_arm_compressing_linker_lock -v`；其显式保留的旧版
delete-before-build 反例复现修复前的缺失输入故障，暂存输出与首次构建断言则验证失败/中断清理与无先发污染行为。

## 配置表面

完整配置参考（版本、ROM 身份、`MODERN_CONFIG`/`MODERN_ABI`/`MODERN_ROM_SIZE`/`MODERN_TEXT_SHIFT`、
配置身份指纹以及哪些选项影响存档兼容性）位于 [`docs/config_identity.md`](../config_identity.md)，
本文不再重复。持久化功能/配置选择使用 GNU Autoconf 前端（先 `./configure --help`，再 `make`）；
单次构建仍支持直接 Make 变量覆盖。

## 故障排查

环境搭建排障（缺少 sudo、Arch 软件源过期、已安装工具链、构建速度慢）统一维护于
[`docs/zh-Hans/quickstart.md`](quickstart.md#故障排查)。现代工具链编译探针失败及 Homebrew
cask 与 formula 的注意事项详见 [`docs/zh-Hans/quickstart.md`](quickstart.md#现代-gcc-仅编译目标文件子集)。

## 已合并的框架契约

Issue **#6**、**#10**、**#11**、**#13** 与 **#18** 的实现均已合并至当前源码树。这并非关闭 Issue 操作；
每个能力面均受各自现行参考文档与证据报告约束。

- **#6 入门特性：** `EXPANSION_MECHANICS_HOOKS`、`EXPANSION_MECHANICS_SAMPLE`、
  `EXPANSION_DANGER_OVERLAY_MENU` 与 `EXPANSION_STARTER_CONTENT` 默认均为 `0`。
  sample 依赖 hooks；starter content 依赖 hooks 且要求 `FE8_ITEM_ID_CAP>=0xCE`。机制注册表提供
  带类型回调、8 个槽位、键/标签拷贝存储、确定性顺序、显式错误码与重入保护。debug 与 release 均运行启用态
  与默认禁用态运行时反例；内容配置在当前 `scripts/upstream_port/verify.py` 流程中由
  `modern-itemexpansion-check-debug` 与 `modern-itemexpansion-check-release` 覆盖。参见
  [`../starter_features.md`](../starter_features.md)。
- **#10 带类型 ID：** 支持已提交 DEFAULT 与构建本地 ACTIVE 契约、消费者清查以及现代版专用 `0xCE` 道具上限试点；
  其 debug/release 运行时命令为当前上游移植验证器中的 `modern-itemexpansion-check-debug` 与
  `modern-itemexpansion-check-release`。`modern-all-locales-all-features-profile` 单次构建补丁配置并执行
  必需的地图菜单展示场景。不包含职业/章节/单位/角色扩容或隐式存档迁移。参见 [`../id_space.md`](../id_space.md)。
- **#11 调试工具：** 支持发布安全配置开关、固定容量动作 API、标题/地图/出击准备入口、五项有界工具与标量诊断。
  不宣称完整调试打印协议、任意内存编辑器或 ROM 内交互调试器。外部 ARM GDB 是 quickstart 安装的独立受支持开发工具。
  参见 [`../debugtools.md`](../debugtools.md)。
- **#13 运行时测试套件：** 支持确定性 JSON 场景/指纹、`GBA_PLAYTEST_HOST_ONLY=1`、超时/重试/来源策略与真实
  ROM 验证。Ubuntu + `arm-none-eabi` 是唯一 CI 矩阵；macOS/Homebrew 仅属文档化本地支持而非 CI 证据。
- **#18 本地化：** 支持只增不删的语言/消息 ID、英文与生成的 `qps-ploc`、构建配置/派生宏定义、解析器/缓存、
  独立校验和偏好设置、存档格式/纪元 2 迁移优先级、首次启动选择/修复、设置菜单与软重启持久化、源码/链接预算
  以及主机/debug/release/偏移/存档运行时矩阵。预留语言槽位不含目录内容，伪语言不是真实翻译。参见
  [`../localization.md`](../localization.md) 与 [`../save_format.md`](../save_format.md)。
- **#42 带类型 AoE：** 现代 AAPCS 构建中支持固定容量形状/筛选目标选取、确定性效果执行、统一道具/动作/AI 路由
  注册表、显式经验/动画/事件/AI/存档契约以及默认关闭的项目无关范围治疗参考实现。参见 [`../aoe.md`](../aoe.md)。

对于上述扩展特性，归档 agbcc 路径保持显式且仅限默认配置。现代产物的正确性由链接/启动/运行时行为判定，
绝不以原版 ROM 字节一致为标准。

## 测试员操作流程

[`TC-CORE-009`](../test-cases/core-framework.md#tc-core-009-reproduce-default-release-from-a-successful-build-ci-run)
说明如何将一次成功的 Build CI URL/头提交 SHA 绑定到本地复现的默认 AAPCS 发布版、校验其头部，并将其与
issue #49 发布的纯补丁全功能 BPS 产物明确区分。

## 未来版本化发布工作（issue #9）

当前代码树中不存在发布自动化、语义化版本/标签/更新日志契约、版本化产物发布或下游升级工具。
[`../release-migration-template.md`](../release-migration-template.md) 仅为未填写的未来预留模板，
并非现行发布流程。
