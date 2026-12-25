# GBA 无头试玩指纹

🌐 [English](../../tools/gba-playtest/README.md) | [日本語](../ja/gba-playtest.md) | **简体中文**

## 捕获 mGBA 调试寄存器日志

若需执行隔离的真实内核日志捕获，请在调用 `capture` 或 `verify` 前将 `GBA_PLAYTEST_LOG_CAPTURE`
设为可写文件路径。libmGBA 后端会将其常规日志回调以制表符分隔的类别、级别与消息行写入该文件；
未设置时保持静默。Issue #68 的 `tools/gba-playtest/run_debuglog_checks.py` 利用该接口断言
debug ROM 会输出一条 `FE8LOG ready` mGBA 日志，而 release ROM 不输出任何消息。在禁止写入系统
临时目录的环境中运行该命令时，请将 `TMPDIR` 指向仓库本地的构建目录。

`tools/gba-playtest/gba_playtest.py` 通过 libmGBA 回放严格校验的 JSON 输入场景，捕获具名的
帧缓冲/RAM 检查点，并输出确定性 JSON。它用于在 ROM 字节或链接地址合理变动时对比实际行为。
每次捕获都会将行为绑定至机器可读的 ROM 来源信息：SHA-1、字节大小、头部标题与头部游戏码。
后端直接执行经哈希计算的同一份不可变临时 ROM 副本，避免哈希与加载路径竞争。捕获输出始终包含该
诊断身份信息；行为验证不比较 ROM 身份，因此 behavior 策略的期望基线可以省略该字段，但 exact-ROM
验证仍强制要求提供。

本工具不加载存档文件、截图或即时存档。帧缓冲哈希采用基于规范 24 位 RGB 字节序列（不含 alpha/填充及
宿主机字节序）的 FNV-1a-64 算法。精简的 C 后端在每次命令执行时编译至临时目录，不会在工作树中遗留
模拟器二进制产物。编译器、pkg-config 与模拟器进程均设置了有界超时与可操作的诊断输出。`--retries N`
（默认为 0，即仅尝试一次）最多追加 `N` 次重试，无论请求值多大均受 `MAX_RETRIES_CAP`（5）上限约束，
且仅针对进程**超时**生效 — 这是此处唯一可能由宿主机临时调度/负载波动引起的故障类型。非零退出码、
格式错误的后端/编译器诊断输出或指纹不匹配均属于确定性结果，工具中任何代码路径都绝不对其进行重试；
重试这类失败会把真实可复现的缺陷悄悄掩盖为偶发抖动。每一次重试尝试（而不仅是最后一次）都会附带尝试编号
打印至 stderr，因此即使后续尝试成功，偶发超时也始终清晰可见。

## 依赖项

仅需 Python 3.10+ 即可执行解析、序列化、诊断与主机侧测试。
执行捕获与验证还需 C 编译器及 libmGBA 开发文件。

Linux (Debian/Ubuntu)：

```sh
sudo apt-get install build-essential libmgba-dev
python3 tools/gba-playtest/gba_playtest.py backend-check
```

macOS (Homebrew)：

```sh
brew install pkg-config mgba
python3 tools/gba-playtest/gba_playtest.py backend-check
```

若缺少 libmGBA 或编译器，`capture`、`verify` 与 `backend-check` 会输出安装诊断信息并以退出码 2 失败，
绝不会静默通过。唯一允许跳过的测试是后端集成单元测试，且其跳过原因也会附带后端诊断信息。

## 常用命令

```sh
# Host tests (no ROM and no libmGBA needed, except the explicit integration test)
python3 -m unittest discover -s tools/gba-playtest/tests -v

# Same suite, explicitly host-only: every ROM-dependent live-integration test
# skips by mode, regardless of which ROMs exist in the worktree (see
# "Host-only test mode" below). This is the exact CI `host-tests` command.
GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v

# Capture sorted, reproducible JSON
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/boot.json \
  --output build/boot-capture.json

# Replay and compare every checkpoint/hash/probe
python3 tools/gba-playtest/gba_playtest.py verify \
  --rom fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/boot.json \
  --expected tools/gba-playtest/fingerprints/boot.json

# Explicit behavior comparison: report the candidate ROM identity, while an
# older baseline identity is shown when the expected file retains one.
python3 tools/gba-playtest/gba_playtest.py verify \
  --policy behavior \
  --rom candidate.gba \
  --scenario tools/gba-playtest/scenarios/boot.json \
  --expected tools/gba-playtest/fingerprints/boot.json

# Run a finite, normal-fidelity seed batch. The specification declares the
# profile/configuration, explicit writable seed binding, and semantic metrics.
python3 tools/gba-playtest/autoplay_batch.py run \
  --rom fireemblem8.gba --elf fireemblem8.elf \
  --scenario build/my-bounded-scenario.json \
  --specification build/my-batch-specification.json \
  --seeds 1,2,3 --max-jobs 3 \
  --max-frames 18001 --max-turns 3 --max-actions 62 \
  --output build/autoplay-batches/my-report.json

# Compare two immutable reports without rewriting either input.
python3 tools/gba-playtest/autoplay_batch.py compare \
  --baseline build/autoplay-batches/baseline.json \
  --candidate build/autoplay-batches/candidate.json \
  --output build/autoplay-batches/comparison.json
```

对于 `tools/gba-playtest/gba_playtest.py`，退出码 0 表示捕获、验证或 `backend-check` 成功；1 专用于有效验证中
发现指纹不一致；2 表示输入格式错误、缺少依赖或后端/环境初始化失败。验证失败诊断会精确标出 JSON 路径、期望值与捕获值。

### 有界自动试玩批处理报告

`tools/gba-playtest/autoplay_batch.py` 是 issue #91 面向 `TC-AUTOPLAY-BATCH-001` 的仅主机收集器。
它接收最多 256 个互不相同的 uint32 数值组成的有限显式 `--seeds` 列表、范围在 1 到 16 之间的 `--max-jobs`，
以及全部三项正整数单次运行上限。每项上限都必须与所选 schema 版本 2 的 `run_until` 场景严格一致。版本 3 及所有
`execution_profile` 都会被拒绝：该收集器仅支持常规保真（normal-fidelity）的 schema 版本 2 执行。错误的 schema/配置、
缺失回合或行动上限，以及更宽松的命令行上限值，都会在编译后端或启动模拟器之前直接被拒绝。

必需的规格说明文件是带版本号的 JSON，用于声明配置与策略档案名称，强制要求 `"fidelity": "normal"`，并显式指定
可写 EWRAM/IWRAM 种子注入绑定、规范化的已解析数值地址以及注入帧号。完整的 1/2/4 字节写入范围必须落在可写工作 RAM 内，
且帧号必须小于规范场景上限。运行器会在全新的 libmGBA 启动后仅向该位置写入每个种子，绝不会将种子当作装饰标签，也不会
静默修改未知 RNG 状态。每个种子都必须在后端初始化前满足所声明探针的位宽。通用接口 `gba_playtest.capture` 也会在
计划序列化或后端启动前拒绝向固定帧场景传入 `ScheduledWrite`；定时写入计划格式仅适用于有界 run-until 场景。其既有位置参数
顺序截至 `backend_path` 与 `sram_output` 保持稳定，仅批处理使用的 `scheduled_write` 与 `work_dir` 选项追加在末尾。
终止检查点必须声明所选指标用到的全部语义探针。导入的指标定义保留其规范化的已解析地址与大小，即便多个指标刻意共享同一探针，
也必须匹配终止检查点中的某一个探针。规格文件或导入报告必须包含恰好一项终止/帧数/回合/行动指标、恰好一项阵营计数指标、
恰好一项事件结果指标，以及恰好一项经验/道具/资源差值指标。支持的指标种类涵盖上述带类型数值、按阵营/分组统计的存活与阵亡数、
选定招募/村庄/宝箱事件结果，以及配置的经验/道具/资源分组差值。未知指标种类、缺少或重复的必需种类、或未记录的探针均会在
执行前失败。每个阵营、事件与差值定义包含 1 至 64 条已排序且不重复的记录。导入的存活/阵亡值与差值也必须适配其声明的
1/2/4 字节探针位宽。

`autoplay_batch.py run` 仅在所有种子均成功时返回 0；若成功发布了有效报告但其中包含至少一条终止失败或执行失败记录，则
返回 1；若发生初始化、输入、校验、序列化或输出发布失败，则返回 2。`autoplay_batch.py compare` 只要完成有效比较
（即使存在语义差异）就返回 0，遇到无效报告、路径冲突或写入/发布失败时返回 2。

经验/道具/资源指标是有符号差值而非终止快照。在生成当前的格式 7 计划前，`run_batch` 会按数值 `(address, size)` 解析并对
有意设置的符号/字面量差值别名去重。后端拒绝重复序列化的基线记录，在种子帧执行该帧输入与种子写入之前立即读取每个声明地址对一次
（因此对于规范第 0 帧夹具而言即复位后立即读取），随后在终止检查点再次读取同一地址对。通过 `ScheduledWrite` 直接传入的重复基线
项同样会在后端启动前被拒绝。每条报告记录都保留受位宽约束的无符号 `baseline` 与 `terminal` 观测值，以及位于该探针位宽
`[-max, +max]` 范围内的有符号 `delta = terminal - baseline`。格式 7 保留格式 6 的输入记录，并新增一条必需的
`SEED_WRITE_APPLIED` 确认记录，包含帧号、已解析地址、字节大小与观测值。解析器要求在所有基线探针之后且任何终止记录之前
恰好出现一条匹配的确认记录；后端仅出于输入兼容性继续接受格式 6 计划。

报告采用 `format_version: 2`、按键排序的 JSON 对象、按数值排序的种子记录、完整的 ROM/配置/场景/档案/种子绑定/上限来源信息，
以及针对规范化场景语义与完整规格/指标定义的 SHA-256 标识。比较报告会列出所有来源字段的变化，使两个显示名称或版本号相同但
行为定义不同的输入不会被当成同一实验。内联检查点探针期望（包括其存在与否）也属于规范化场景语义的一部分。加载报告时会在比较前
校验每一个嵌套的来源、ROM、终止、指标、汇总与单次运行字段。`success` 与 `terminal_failure` 记录严格只包含种子、状态、
ROM 来源、终止信息与指标；显式的 `execution_failure` 例外仅包含种子、状态、稳定错误文本与 ROM 来源，因为执行过程并未产出
可信的终止或指标观测值。停滞或上限耗尽等非成功终止状态仍会保留在报告中，并使 `run` 返回 1。执行失败文本保留稳定的
`PlaytestError`、请求的 ROM 文件名与场景上下文，同时仅将随机的 `gba-playtest-*`/后端工作区路径替换为稳定占位符，从而在
不掩盖可操作输入上下文的前提下维持串行与并行结果的字节一致。导入报告须包含 1 至 256 个严格递增的唯一种子。来源中的上限必须与
规范场景必需的帧数/回合/行动限制严格相等；终止计数器必须使用所声明的探针，且终止值与指标值均不可超出这些限制。批处理报告中的
回合/行动地址保存为已解析数值字面量，使诸如 `gPlaySt+0x10` 的符号场景能按相同的可执行身份通过校验。导入的目标失败必须事先声明，
停滞状态要求已配置停滞检测，`max_frames` 必须发生在最后一个有界帧，而 `max_turns`/`max_actions` 必须达到对应上限。
`engine_stall` 帧号也必须不小于其配置的 `max_unchanged_frames`，与后端最早能够触发停滞的帧号保持一致。串行与并行运行均不会
在 JSON 中写入调度或耗时细节，因此相同输入产出逐字节相同的报告。汇总部分补充确定性的终止原因计数与各指标值分布，且不省略
任何单条种子记录。

输出路径必须是位于 Git 忽略目录 `build/` 之下的全新文件；`build/` 目录本身（包括尚不存在的根目录或解析指向该目录的符号链接）
会在创建目录前被直接拒绝。目标路径已存在或与并发兄弟预留冲突时一律报错而非覆写；路径解析前会先执行词法存在性检查，因此悬空
输出符号链接也会被保留并拒绝。运行器在启动工作进程前只编译一次共享后端；编译器、libmGBA、后端构建及其他全局初始化失败会直接
返回 2 且不产出任何种子记录，而单个种子的执行失败会保留在已发布报告中并返回 1。输出文件会先写入同目录下独占创建的暂存文件、
刷盘，在全部运行、校验与序列化均成功后才通过不覆写目标的硬链接发布至原本不存在的目标路径并对所在目录执行 fsync。任何失败
仅清理本次调用自身的暂存文件/链接，绝不触碰无关的竞争目标。批处理模式拒绝 `--sram-image`，确保不会复用任何可写存档夹具。
`compare` 读取两份经过深度校验的报告，并写出第三份新文件，记录来源变化、增删种子以及终止与指标差异。它不具备更新/刷新模式，
也绝不重写任一输入报告；比较结果仅客观描述观测到的差异，不作任何统计、难度或平衡性结论。

最新接受的 issue #91 架构交接修正已取代最初的 Issue 正文：加速保真模式（#88）属于可选集成项，既非该初始收集器的依赖，也不是
其支持模式。本批处理契约有意冻结在常规保真 schema 版本 2。

### 基线刷新策略

已签入仓库的指纹文件（`--expected`）是经审阅的真值基准，绝非 `verify` 可以自行写入、改写或刷新的输出 — 本工具任何位置都不存在
类似 `verify --write-baseline` 的参数，无论比对通过还是失败皆如此（见 `tools/gba-playtest/tests/test_baseline_no_autorefresh.py`）。
刷新基线只能由人工显式运行 `capture -o <path>`，并针对变更后的文件走正常的审查提交流程 — 这与 `docs/issue-resolution-policy.md`
中的“基线与指纹审查”一致：不匹配是用于排查行为变化的信号，而不是静默重新生成指纹的理由。提交刷新后的指纹前，请在提交信息或 PR 中
写明：哪些检查点发生变化、旧值与新值的哈希/探针对比，以及语义原因（即本测试套件中“指纹捕获必须显式”的契约）。

### 验证策略

`verify` 默认采用 `--policy exact-rom`。这是安全的回归防护策略：ROM 的 SHA-1、大小、标题、游戏码、场景身份、哈希与探针必须
全部一致，误测其他 ROM 会直接报硬不匹配。

`--policy behavior` 是显式的基线对候选迁移比较模式，在有意允许 ROM 来源不同的前提下比对场景与检查点行为。其期望基线可以省略
未使用的 `"rom"` 对象；诊断信息会标注基线身份已省略，同时始终打印捕获到的候选 ROM 身份。仅在预期 ROM 字节发生变化时才应使用
该策略；它绝不会静默关闭捕获身份报告。无论后续选用哪种验证策略，捕获 JSON 都会在 `"rom"` 下记录来源信息。固定帧场景使用 schema
版本 1，且 exact-ROM 期望指纹要求格式版本 2 中的有效来源信息；有界语义 run-until 场景使用 schema 版本 2 与指纹格式版本 3，
包含一条带类型的终止结果及其动态检查点帧号。

## 仅主机测试模式

`GBA_PLAYTEST_HOST_ONLY=1` 是使该测试套件切换为仅主机运行的唯一公开开关。决定依赖 ROM 的测试是否运行的只有该开关，构建产物的
存在、缺失、新旧或内容绝不左右该决定。

```sh
# Exactly what CI `host-tests` (and the first gate of
# `scripts/upstream_port/verify.py`) runs: fast, deterministic and
# artifact-independent.
GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v
```

* **仅主机模式**：每一项 Category B（实机集成）测试都会在打开、stat、计算哈希或向 libmGBA 传入任何 ROM/ELF/存档产物**之前**
  显式抛出 `unittest.SkipTest` — 即便工作树中同时存在 debug、release 与 legacy ROM，甚至在测试运行中途因并发构建新出现了 ROM，
  也依然如此。Category A 测试（场景/schema 解析、生成器、配置、存档/迁移夹具、超时、重试策略、确定性排序 JSON 输出、来源与诊断、
  主机编译的 debugtools 驱动以及自制 homebrew libmGBA 后端集成）则全部继续运行 — 这并非整套测试的笼统跳过。
* **常规模式**（未设置变量，或设为 `0`/`false`/`no`/`off`）：行为不变。若已构建 ROM，则针对其运行实机场景；若未构建，则按既往方式
  跳过，因此不影响本地运行时调试。
* 无法识别的取值（例如 `GBA_PLAYTEST_HOST_ONLY=maybe`）会直接以可操作的错误拒绝，而不是静默回退到执行实机集成测试。

原因：`build/` 属于被 Git 忽略且由用户支配的目录，按“ROM 文件是否存在”来控制实机运行会让*主机*测试通道依赖于本地产物的时序 —
干净检出时会跳过，而残留过时 ROM 或正在并发重编 ROM 的工作树则会触发实机捕获，并报出与当前待测提交毫无关系的指纹失败（在
`python3 -m scripts.upstream_port verify --jobs 2` 下尤为严重，因为后续门禁恰好在重写同一批产物）。实机/运行时覆盖归属 ROM 门禁 —
`make expansion-modern-linker-check` 与 `make expansion-modern-itemexpansion-check`（build.yml 的 `build` 任务及对应 `verify` 门禁）—
它们会先构建 ROM 再立刻启动测试，因此移除主机通道中的机会式实机运行不会损失任何覆盖。无论在哪种模式下，都不涉及指纹刷新或 `clean`。

每个测试模块的分类、实机 TestCase 类注册表以及强制约束测试位于 `tools/gba-playtest/tests/host_mode.py` 与
`tools/gba-playtest/tests/test_host_only_mode.py`：新增实机测试必须通过 `host_mode` 获取仓库 ROM 或 ELF 路径、注册测试类，并
使用实机产物守卫。使用非默认构建根目录时，请通过 `build_root` 向 `modern_rom` 与 `modern_elf` 传入项目级构建根（启用时包含
`projects/<project>/<profile>`）。所有权检查除了既有的辅助函数与临时/homebrew 检查外，还能识别现有的基于文件相对路径的仓库根表达式
与直接别名；它并非通用 Python 静态分析器，更广泛的辅助来源形态在 #405 中单独追踪。

## 场景格式

一个场景就是一个严格校验的 JSON 对象。未知字段、重复 JSON 键、重叠或乱序的帧区间、重复的检查点或探针、格式错误的期望以及非法按键/
地址名称均会报错。

```json
{
  "schema_version": 1,
  "name": "example",
  "description": "Optional human context.",
  "frames": [
    {"start": 90, "end": 95, "keys": ["A", "RIGHT"]},
    {"start": 150, "end": 155, "keys": ["START"]}
  ],
  "checkpoints": [
    {
      "name": "after-input",
      "frame": 180,
      "framebuffer": true,
      "expected_framebuffer_hash": "fnv1a64-rgb24:0123456789abcdef",
      "probes": []
    }
  ]
}
```

帧区间为闭区间。`keys` 表示该区间内完整的按住按键集合：按键在 `start` 按下并在 `end` 之后松开；区间空隙代表所有按键均已松开。
合法按键名称为 `A`、`B`、`SELECT`、`START`、`RIGHT`、`LEFT`、`UP`、`DOWN`、`R` 和 `L`。对于第 N 帧，工具先施加输入、运行一帧，
然后捕获第 N 帧的检查点。

探针可指向 EWRAM（`0x02000000`-`0x0203ffff`）或 IWRAM（`0x03000000`-`0x03007fff`）中对齐的 1、2 或 4 字节。地址字符串既可写为
8 位十六进制数，也可使用有界 ELF 符号绑定（如 `gExpansionLanguageMenuProbe+0x04`）。符号探针在捕获/验证时必须提供 `--elf`；
可用 `--nm` 显式指定工具，默认回退至配置变量 `MODERN_NM` 与 `MODERN_TOOLCHAIN_ROOT`。传给后端计划的是解析后的 RAM 地址，但捕获
指纹仍保留符号表达式，因此重新链接导致地址变动时无需重写场景或指纹语义。可选探针值采用小写、固定宽度的小端整数十六进制表示。
可选的内联期望会使捕获在不符合时立即失败；常规回归验证则使用单独签入的指纹文件。只应探测在目标编译器/链接器迁移下地址与含义保持
稳定的已文档化语义状态；任意内存区起始字、分配器临时空间及重定位指针都不是有效的行为真值基准。启动/标题场景刻意仅使用帧缓冲检查点；
源码生成的集成夹具之所以使用 `0x02000000`，仅因为其自身有文档记录的程序显式将 KEYINPUT 镜像至该地址。

已禁用的 schema 就绪存根需额外设置 `"disabled": true` 与非空 `"blocker"`。它们可以不包含检查点，捕获命令会显式拒绝执行。

Schema 版本 1 及其格式版本 2 指纹保持不变。既有固定帧文件无需迁移，仍生成完全一致的计划与指纹结构。

### 有界语义 run-until 模式（Schema v2）

Schema 版本 2 用一个有界 `run_until` 配置与一个终止检查点模板取代固定的 `checkpoints` 数组：

```json
{
  "schema_version": 2,
  "name": "bounded-example",
  "frames": [
    {"start": 90, "end": 95, "keys": ["SELECT", "START", "R"]}
  ],
  "run_until": {
    "max_frames": 18001,
    "terminal_conditions": [
      {
        "reason": "success",
        "all": [
          {
            "address": "gExpansionAutoplayTelemetry+0x04",
            "size": 4,
            "operator": "eq",
            "value": "0x00000003"
          }
        ]
      },
      {
        "reason": "objective_failure",
        "all": [
          {
            "address": "gExpansionAutoplayTelemetry+0x04",
            "size": 4,
            "operator": "eq",
            "value": "0x00000004"
          }
        ]
      }
    ],
    "stall": {
      "max_unchanged_frames": 1800,
      "progress": {
        "address": "gExpansionAutoplayTelemetry+0x18",
        "size": 4
      },
      "work_expected": {
        "address": "gExpansionAutoplayTelemetry+0x04",
        "size": 4,
        "operator": "eq",
        "value": "0x00000002"
      }
    },
    "turn_limit": {
      "maximum": 3,
      "address": "gPlaySt+0x10",
      "size": 2
    },
    "action_limit": {
      "maximum": 62,
      "address": "gExpansionAutoplayTelemetry+0x18",
      "size": 4
    },
    "checkpoint": {
      "name": "semantic-terminal",
      "framebuffer": false,
      "probes": [
        {"address": "gExpansionAutoplayTelemetry+0x18", "size": 4}
      ]
    }
  }
}
```

`max_frames` 是无条件的正整数帧上限。取值为 N 时最多执行从 0 开始的第 0 至 N-1 帧；所有输入区间都必须在 N 之前结束。
终止检查点刻意不声明固定 `frame`：后端会在首个终止帧恰好捕获一次。

每项终止条件都是由检查点同款有界 1/2/4 字节字面量或 ELF 符号探针组成的无符号比较合取（`all`）。运算符包括 `eq`、`ne`、`lt`、
`le`、`gt` 与 `ge`；取值为小写固定宽度十六进制字符串。必须恰好定义一项 `success` 条件，`objective_failure` 与
`controller_exhausted` 定义为可选项。重复的谓词/原因、内部自相矛盾的合取式，或可能同时成立的两项终止定义，都会在执行 ROM 前被拒绝。
解析器还会拒绝被声明的回合/行动上限静态排除的成功条件。

`turn_limit` 与 `action_limit` 是可选的具名语义计数器。其正整数 `maximum` 在显式终止条件之后检查，因此恰好在计数器上限处观测到的
成功仍判定为成功。`stall` 为可选项，要求 ROM 提供单调递增的进度纪元（epoch）以及独立的 `work_expected` 比较条件。只有在预期开展
工作的帧内连续未变化的纪元迁移才计入 `max_unchanged_frames`；防守/待机目标可通过报告非预期工作而保持静止，不会被误判为停滞。
任何纪元倒退都属于确定性后端错误，绝不会被归一化为终止结果。

终止优先级依次为：显式条件、`engine_stall`、`max_turns`、`max_actions`，最后是 `max_frames`。结果中会输出以下稳定原因之一：

- `success` - 已观测到声明的成功状态；
- `objective_failure` - ROM 报告了声明的失败/败北状态；
- `controller_exhausted` - 显式 ROM 遥测报告已无合法可执行行动；
- `engine_stall` - 在预期推进工作期间单调进度纪元停滞不前；
- `max_frames`、`max_turns` 或 `max_actions` - 对应的硬性预算率先到达上限。

run-until 捕获输出采用指纹格式版本 3。它保留常规场景与 ROM 来源信息，包含恰好一个检查点，并新增 `terminal.reason`、
`terminal.frame` 以及探针形态的 `terminal.turn` 和 `terminal.actions`（未绑定对应计数器时为 `null`）。检查点帧号必须与终止帧号
一致。behavior 策略验证除检查点数据外还会比对该带类型终止记录。

上述七种原因均属于确定性语义结果而非宿主机进程超时。它们只返回一份指纹且绝不重试。`--retries` 仍仅适用于偶发编译器/pkg-config/
后端进程超时，无法将目标失败、控制器耗尽、停滞或预算耗尽结果变成成功。

### 加速保真模式（Schema v3）

Issue #88 为有界 run-until 场景引入严格的 `execution_profile`：`normal-fidelity` 或 `accelerated-fidelity`。Schema v1/v2 输入与
指纹格式均不受影响。两种模式都会让每一个选定帧完整通过同一条 `core->runFrame()` 路径执行，绝不跳过引擎、Proc、事件、战斗、移动、
镜头、陷阱、阶段、控制器或存档逻辑。

加速模式包含一组显式 `play_state_config` 绑定与 `config_apply_frame`。到达该帧时，仅在一次性 libmGBA 内核内部应用现有
`gPlaySt.config` 中的游戏速度位以及由 `BANIM_PRESENTATION_POLICY_OFF` 选定的战斗动画关闭选项。该绑定必须是对齐的可写 EWRAM/IWRAM 字；
ROM、VRAM、调色板、OAM 与 SRAM 绑定均会被拒绝，且后端必须回读确认值与请求值一致后才输出 `PROFILE`。外部格式 4 指纹必须编码对
`config_before` 的完全等价变换：开启高速、关闭动画、其余无关位保持不变。常规保真模式不接受任何配置写入。该模式还拥有一个非空
`trace` 数组，元素为常规 1/2/4 字节语义探针，按绑定与位宽规范排序以确保输入顺序无法改变指纹结构。后端在第 0 帧输出初始全量快照，
此后仅在发生语义变化时输出增量快照。外部格式 4 指纹必须保留初始快照、严格递增后续快照帧号、单次快照不超过 512 个探针，并保持在
450,000 条总记录上限以内。这样既保留了行动与 RNG 顺序，又不把宿主机挂钟时间当作行为真值基准。仅专用的加速测试 ROM 会在提交缝隙
追加首次观测状态及后续有界有序的指令/槽位 C/计数器/具名目标标志迁移，终止检查点会逐条比对并拒绝溢出。该端点覆盖活跃的蓝方、红方与
绿方单位槽位。声明的帧数上限乘以追踪探针数不得超过 450,000 条记录，以此约束后端标准输出与主机侧追踪缓存占用。

Schema v3 使用计划格式 5 与指纹格式 4。格式 5 仍保留帧缓冲分配与渲染，但新增一项检查点标志：当纯语义检查点设置 `framebuffer: false`
时，不计算也不输出无用的全帧哈希；区域/像素捕获则仍需 `framebuffer: true`。格式 4 指纹在保留常规 ROM 来源、终止原因/计数器与终止
语义检查点的基础上，记录模式应用详情与有序追踪记录。

可复现的聚焦校验命令如下：

```sh
make expansion-modern-autoplay-accelerated-fidelity-check \
  MODERN_CONFIG=debug MODERN_ABI=aapcs
```

该命令会在 debug ROM 旁写入一份被 Git 忽略的基准 JSON 报告，记录 libmGBA 版本、宿主机/运行器身份、源码提交、ROM 来源与配置、
模拟帧数以及三次挂钟耗时样本。经过验证的第 2 章夹具冻结为常规保真 17,135 帧、加速保真 16,869 帧（减少 266 帧）；挂钟样本仅作参考证据。
成对比较器要求 ROM 来源、终止语义状态、有序追踪、RNG 数值、单位状态与道具、标志与目标结果以及回合/行动计数完全一致，且扰动追踪的反例
必须失败。同一模式的重复捕获会比较完整的格式 4 指纹（包含终止帧与追踪帧）；格式 4 校验会拒绝位于终止帧之后的模式应用或追踪帧。
加速运行时还会验证现有演出策略接口确实返回 `BANIM_PRESENTATION_POLICY_OFF`，而不只是配置位数值相符。捕获前会清理旧基准产物，
只有在全部语义、可复现性与冻结帧数检查全部通过后才原子发布新报告。涉及视觉、音频或时序的用例继续停留在各自的常规保真场景中。

## 初始覆盖范围与限制

`boot.json` 为无输入的早期启动捕获。`title-progression.json` 沿用了与 `scripts/shiftcheck/mgba_oracle.c` 相同的确定性 6 帧 A/START
点按思路，并在 `tools/gba-playtest/backend.c` 中保留署名。由于优化选项会改变后续标题动画时序，现代 GCC 使用按配置区分的
`title-progression-modern-{debug,release}.json` 指纹；地址偏移链接产物必须与各自配置的基线一致。旧版指纹基于项目校验和为
`c25b145e37456171ada4b0d440bf88a19f4d509f` 的基线 ROM 使用 libmGBA 0.10.2 捕获；现代标题指纹则直接记录 debug/release ROM
来源。若模拟器版本升级改变了渲染像素，本工具会有意将其报告为指纹差异以供审阅，而非静默抹平。
`tools/gba-playtest/tests/homebrew_fixture.py` 会在临时目录中生成一个小型原创自制 homebrew ROM，驱动松开/按住 A/松开各帧、像素及
语义 RAM 值通过捕获与两种验证策略；仓库仅提交生成器源码。

### 确定性运行时场景覆盖范围（issue #13）

下文每个场景均从干净启动进入，不依赖任何已提交的即时存档或存档文件；所有非帧缓冲的“到达”断言均通过源自当前构建符号表或已文档化结构体
偏移的语义探针（EWRAM/SRAM 字段或整块 SRAM 哈希）证明，绝不仅靠帧缓冲相似度判断。

| 场景 | 验证内容 | 配置 |
| --- | --- | --- |
| `boot.json` | 早期启动推进 | debug + release（behavior 策略） |
| `title-progression.json` | 标题/片头/菜单推进 | debug + release |
| `new-game.json` | 常规存档菜单新建游戏：New Game → Easy → 首个空存档槽，通过前后整块 SRAM 哈希证明真实发生了 `SaveMenuWriteNewGame`/`WriteGameSave` 类写入，并以 `gPlaySt.chapterIndex`/`faction` 探针确认新游戏始于序章（`CHAPTER_L_PROLOGUE`、玩家阶段） | debug + release |
| `debugtools-hub-modern-{debug,release}.json` (issue #11) | 仅 debug 可用的“Fast Boot: Chapter 2”启动器从干净启动确定性**到达**章节/地图：借由与重定位无关的光标/阶段/Proc 状态/中心计数语义探针、逐槽 `struct Unit.state` 字段以及稳定的夹具种子整块 SRAM 哈希，证明进入真实第 2 章地图首个稳定且可交互的玩家阶段（不以单位 `pCharacterData` ROM 指针作为真值基准）；release 镜像验证该中心与启动器已被编译剔除且完全不生效 | debug（实机）/ release（反例） |
| `debugtools-map-hub-modern-{debug,release}.json` (issue #11) | 地图阶段调试中心可达，且退出后真实第 2 章地图依然保持真正可交互 | debug（实机）/ release（反例） |
| `debugtools-{prep,timer}-*` (issue #11) | 其余调试工具热键/诊断行为及 release 不生效反例 — 参见 `docs/debugtools.md` | 按文件区分 debug + release |
| `debugtools-selector-{chapter,skirmish}-modern-debug.json` + `debugtools-selector-modern-release.json` (issue #123) | 由元数据派生的 ID-4 选择器：标题进入第 4 章与实机地图第 4 章遭遇战请求均在会话清理后恰好消费一次、到达可交互出击准备/地图状态，并维持一致的整块 SRAM 哈希；同输入 release 镜像保持所有选择器探针为零 | debug（两条实机路径）/ release（反例） |
| `savecompat-current.json` / `savecompat-dialog-back.json` / `savecompat-erase.json` | 覆盖全部 `SaveCompatState` 取值的存档兼容分类、无损返回以及确认擦除 | debug + release |
| `savesuspend-resume-modern-debug.json` | 完整写入 → 软复位 → 重载闭环：常规地图菜单 **Suspend**、真实软复位组合键以及经由 `ReadSuspendSave()` 的 **Resume**，通过 `gPlaySt.chapterIndex`/`faction`/光标及单位道具探针证明恢复的是手动中断保存的精确状态（而非更早的自动保存） | 仅 debug（依赖仅 debug 的第 2 章启动器） |
| `combat.json` (issue #13) | 选择器默认第 4 章目标经由显式 `L+A` 兼容请求进入章节自带脚本战 `FIGHT`，由真实战斗引擎（`Event3F_ScriptBattle`、`EV_CMD_SCRIPT_BATTLE`）结算：目标敌军 `gUnitArrayRed[0]` 初始满血存活（`maxHP` `0x0202eba6` 与 `curHP` `0x0202eba7` 均为 `15`），在结算 SCRIPT_BATTLE 帧 `maxHP` 维持 `15` 而 `curHP` 从 `15 -> 0`，随后 `pCharacterData`（`0x0202eb94`）清零为 `0x00000000`（阵亡）— 全程采用与重定位无关的语义 HP 标量与空指针标记，而非非零指针、帧缓冲或时序 | 仅 debug（选择器兼容第 4 章启动） |
| `save-load.json` (issue #13) | 常规（非中断）游戏存档写入与读取：SaveMenu New Game → 槽位 0 写入、真实 A+B+SELECT+START 软复位、随后 SaveMenu RESTART → `PostSaveMenuHandler` → `ReadGameSave(0)`；验证 `playthroughIdentifier`（`0x020210bc`）/`chapterModeIndex`（`0x020210bf`）经历 `1 -> 0 -> 1`，`gameSaveSlot`（`0x020210b0`）满足 `== 0`，且前后整块 SRAM 哈希不同 | 仅 debug（面向 debug 校准的软复位） |
| `debugtools-ch4-prep-positive-modern-debug.json` (issue #11，经 #123 与 #583 演进) | 通过选择器默认第 4 章目标实机进入出击准备界面，并在主出击准备菜单（`AtMenu` / `PrepMenu_CtrlLoop`，`gBmSt.lock` `2 -> 3 -> 2`）与出击准备查看地图（`PrepScreenProc_MapIdle`，`gBmSt.lock` `1`）两处同时验证统一 `SELECT+R` 热键：`prepScreenObservedCount`（`0x02031854`）递增 `0 -> 1 -> 2 -> 3 -> 4`，全程保持 `PLAY_FLAG_PREPSCREEN`，二次按键幂等并安全返回准备界面 — 不依赖 Proc ROM 指针基准 | 仅 debug（仅 debug 选择器与热键） |
| `debugtools-tools-modern-{debug,release}.json` (issues #11/#125) | 在真实第 2 章地图中心**实机**驱动全部五项已交付有界工具。Issue #125 新增光标所在槽位/角色/职业检视、只读 HP 预览、精确确认扣血 `17 -> 16`、治疗 `16 -> 17`、带类型的空地格拒绝、前后一致的 SRAM 哈希以及清理后的光标移动。既有的运输队 `0 -> 1`、标志位 `0 -> 1`、RNG 重置种子与只读存档断言继续保留。全程仅使用符号绑定语义探针；release 以完全相同输入回放，既有探针保持为零且编辑器代码/状态/探针符号均已省略 | debug（实机）/ release（反例） |
| `tools/gba-playtest/run_autoplay_checks.py` 生成场景 (issue #85) | `TC-AUTOPLAY-001`：干净第 2 章的仅 debug 激活组合键驱动现有 AI 完成整轮蓝方阶段，记录合法行动、阵营关系检查、完成状态与推进；干净序章的默认 debug/release 对照保持 PLAYER 且蓝方 AI 行动数为零 | debug（正例 + 反例）/ release（反例） |
| `tools/gba-playtest/run_blue_phase_delegate_checks.py` 生成场景 (issues #87/#168) | `TC-AUTOPLAY-CHARGE-001`：启用的 debug ROM 使用真实本地化 Charge 首行菜单项、捕获完整 R 键说明、托管当前蓝方阶段并进入已恢复 PLAYER 控制权的下一可交互蓝方阶段；对应默认 debug/release ROM 保持蓝方 AI 行动数为零 | debug（正例 + 反例）/ release（反例） |
| `tools/gba-playtest/run_map_menu_presentation_checks.py` 生成场景 (issue #168) | `TC-MAP-MENU-168`：具名全语言/全特性 release 捕获本地化 Danger 首行与完整说明、驱动覆盖层完整生命周期、取消并证明地图可交互；聚焦 debug 配置进入已解锁 Guide 的遭遇战并锁定全部九行、有界边框/End 几何与底部屏幕帧缓冲区域；主机覆盖负责全部七种语言输出、特性组合、九行遭遇战/迷宫几何及较短/剧情对照 | release + debug |
| `tools/gba-playtest/run_autoplay_bounds_checks.py` 生成场景 (issue #86) | `TC-AUTOPLAY-BOUNDS-001`：同一 debug COMPUTER 路径在首次语义完成处停止（已验证候选中为第 13834 帧），而干净 debug/release PLAYER 对照以零行动在第 3950 帧抵达 `max_frames`；生成的自制 homebrew 夹具单独覆盖全部七种终止原因 | debug（正例 + 反例）/ release（反例） |
| `tools/gba-playtest/run_accelerated_fidelity_checks.py` 生成成对场景 (issue #88) | `TC-AUTOPLAY-ACCEL-001`：同一 ROM 的常规与加速第 2 章配置在保持终止探针、有序遥测/RNG 追踪、活跃单位状态与道具、目标结果及回合/行动计数完全一致的同时，将 17,135 帧缩减至 16,869 帧；基准输出非门禁挂钟样本，扰动对照会拒绝任何偏离 | 仅 debug |

新建游戏、章节/地图到达、战斗及常规存档/读档均已作为启用并验证的场景运行（见上表）。**仓库中已不存在任何 `*.stub.json` 文件**
（`scenarios/stubs/` 目录已移除）：`combat.json` 与 `save-load.json` 取代了早期的战斗/存档存根，
`debugtools-ch4-prep-positive-modern-debug.json` 证明了实机出击准备界面的到达。
`tools/gba-playtest/tests/test_stub_scenarios.py` 现用于断言不存在任何存根场景且 `combat.json`/`save-load.json` 已启用并配备
语义（非帧缓冲）检查点；没有任何测试把存根当作成功。依旧禁止用即时存档或存档二进制作为捷径：每个场景都必须从干净启动进入，并通过
语义探针（EWRAM/SRAM 字段或整块 SRAM 哈希）证明预期状态，绝不仅依赖帧缓冲或时序相似性。

### 受支持的 CI 宿主机矩阵

CI（`.github/workflows/build.yml`）仅在 `ubuntu-latest` 上运行，分为两项独立任务：快速的 `host-tests` 通道（仅运行本测试套件，
不含 `arm-none-eabi` 工具链）和 `build` 通道（完整的现代 ROM/链接器门禁，覆盖 `debug` 与 `release`，仅 `MODERN_ABI=aapcs` —
参见 `docs/config_identity.md`）。上文面向本地开发记录了 macOS（Homebrew），但 CI 不覆盖该平台。归档/反编译 `agbcc` 的
`fireemblem8.gba` 路径（参见 `docs/issue-resolution-policy.md` 的“受支持的现代路径与归档反编译路径”）仍可在本地独立构建，
与本测试套件无关且不受其影响，但不属于此处的任何 CI 门禁，也绝不可视为现代路径的替代运行时门禁。

## 面向测试人员的操作步骤

[`TC-CORE-007`](../test-cases/core-framework.md#tc-core-007-runtime-harness-detects-mismatch)
记录了干净的 behavior 策略捕获/验证步骤、仅主机开关、故意制造不匹配的对照以及禁止自动刷新边界。
[`TC-PLAYTEST-STUB-AUDIT-001`](../test-cases/core-framework.md#tc-playtest-stub-audit-001-dedicated-former-stub-scenario-checks-and-retained-stub-guards)
记录了聚焦的仅主机原存根去重校验、变异对照以及保留的存根与语义检查点守卫。
[`TC-PLAYTEST-STARTER-HOST-001`](../test-cases/core-framework.md#tc-playtest-starter-host-001-honor-host-only-mode-in-starter-elf-binding-tests)
记录了入门特性 ELF 探针绑定测试中的仅主机访问前跳过及常规模式绑定对照。
[`TC-PLAYTEST-SRAM-EXCLUSION-001`](../test-cases/core-framework.md#tc-playtest-sram-exclusion-001-reject-null-sram-hash-exclusion-ranges)
记录了仅主机 schema 校验回归测试：在 v1、v2 及两种 v3 模式下均拒绝 `null`、空数组和非数组形式的 `sram_hash_exclude_ranges` 声明，
同时保留省略该字段与有效非空数组的行为。
