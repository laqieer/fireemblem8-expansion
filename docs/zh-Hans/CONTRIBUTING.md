# Fire Emblem 8 Expansion 贡献指南

🌐 [English](../../CONTRIBUTING.md) | [日本語](../ja/CONTRIBUTING.md) | **简体中文**

本项目默认且受支持的贡献路径是**现代 `arm-none-eabi` GCC/AAPCS 框架**。
原有基于 agbcc 的反编译工作流作为显式的**归档**路径保留 — 参见本文档末尾的
“归档/反编译贡献”章节及完整指南 [`docs/zh-Hans/archival-decomp.md`](archival-decomp.md)。

在深入代码之前了解整体架构，请参阅 [`docs/zh-Hans/architecture.md`](architecture.md)
与 [完整文档索引](README.md)。

对于新进的功能请求或缺陷修复，Copilot CLI 贡献者应调用
[`SKILL.md`](../../.github/skills/development-workflow/SKILL.md) 中定义的项目级
`/development-workflow` 技能。该技能统一负责功能分类、缺陷复现与根因分诊、选择性开关门禁、
依赖与冲突追踪、本地 IDA/Ghidra/GDB 与参考资料选用、自动化运行时证据、客观证据完备时的自主合并，
以及针对代理无法可靠验证项的精确挂起边界。对于功能请求与缺陷修复，凡通用审查或关闭指南与该技能冲突时
均以该技能为准，无需人工代码审查或审批。

## 1. 环境准备

1. 如尚未拥有 [GitHub](https://github.com/) 账号，请先注册。
2. 如需向 `fireemblem8-expansion` 贡献变更，请 Fork 并克隆本仓库，然后初始化子模块
   （若只想开启自己的独立游戏或改版项目，请使用
   **[Use this template](https://github.com/laqieer/fireemblem8-expansion/generate)**
   创建仓库 — 参见
   [`docs/zh-Hans/quickstart.md`](quickstart.md#使用本模板仓库创建自己的项目)）：
   ```bash
   git submodule update --init --recursive
   ```
3. 运行 quickstart 获得可工作的现代构建：
   ```bash
   ./scripts/quickstart.sh
   ```
   完整参数与故障排查见 [`docs/zh-Hans/quickstart.md`](quickstart.md)，受支持主机与工具链见
   [`docs/zh-Hans/framework-support.md`](framework-support.md)。
4. 查阅 `config.mk` 与 [`docs/config_identity.md`](../config_identity.md)。默认配置为纯英文且
   关闭所有 issue #6 入门开关。持久化且经过校验的功能/配置选择请使用 `./configure --help`；
   单次构建仍支持直接 `make VAR=value` 覆写。

### 本地分析工具与 MCP 故障排查

反汇编与反编译优先使用 IDA Pro/IDALib CLI 或 IDA MCP。Ghidra/PyGhidra CLI 仍可用于交叉核验、
回退或批处理分析，但每个并发进程须使用独立项目。本地共享项目的 Ghidra stdio MCP 配置已退役：
每个 Copilot 会话针对同一项目启动独立服务器会争夺 Ghidra 项目锁。将 Claude 与 Copilot 分派到
不同项目并不能隔离多个 Copilot 会话。这是该配置方式的局限，并不意味着 Ghidra MCP 的 HTTP 传输
不能服务多客户端。无需卸载工具，也无需新建共享 HTTP 服务。

请通过 `copilot mcp list` 与 `copilot mcp remove ghidra`（或在交互会话中通过 `/mcp`）管理本地
服务器，保持 IDA 配置不变。用户 MCP 配置属于本机配置而非仓库产物；已有会话可能保留生成的配置快照，
重启这些会话即可生效。

`Failed to register MCP configuration watches: Too many open files (os error
24)` 发生在注册配置监视器阶段，此时尚未涉及服务器并发。在 Linux 上需同时检查失败进程的文件描述符
上限（`/proc/<pid>/limits`）与当前打开描述符（`/proc/<pid>/fd`），以及每用户 inotify 实例上限
（`/proc/sys/fs/inotify/max_user_instances`）。inotify 描述符显示为 `anon_inode:inotify`，
统计时不要假定带方括号。统计结果仅为瞬时观测，可能遗漏不可访问进程或包含重复描述符。打开文件上限高
并不能排除 inotify 耗尽。在明确耗尽资源之前切勿终止无关会话或修改系统限制，仅移除某个服务器也不能
证明监视器错误已修复。

**TC-TOOLS-MCP-001** ([#285](https://github.com/laqieer/fireemblem8-expansion/issues/285))：
从同时包含 IDA 与共享项目 Ghidra 服务器的本地配置出发，保留一份私有变更前快照，仅移除 `ghidra`，
再对比解析后的配置。预期结果是 `ghidra` 条目不存在且 IDA 条目完全一致。对于默认用户配置可执行：

```bash
(
set -eu
before=$(mktemp)
trap 'rm -f -- "$before"' EXIT
trap 'exit 1' HUP INT TERM
cp "$HOME/.copilot/mcp-config.json" "$before"
copilot mcp remove ghidra
python3 -c 'import json, sys; before, after = [json.load(open(path))["mcpServers"] for path in sys.argv[1:]]; assert "ghidra" in before; assert "ghidra" not in after; assert before["ida"] == after["ida"]' "$before" "$HOME/.copilot/mcp-config.json"
)
```

请务必将快照保持私有：其中可能包含凭证，绝不可提交或公开。若快照创建/复制或移除失败，子 shell 会立即
终止并在退出或可捕获中断时自动清理；但 SIGKILL 或断电无法执行清理 trap，如遇此类中断请手动删除残留的
私有快照。JSON 键顺序不影响检查，但 IDA 条目变动或缺失均会触发失败。随后在新进程中运行
`copilot mcp list` 确认 IDA 仍在配置中而 Ghidra 已移除，并重启使用配置快照的现有会话。移除前的配置即
负例对照；不要为了复现锁争用而针对在线项目启动竞争服务器。此项仅检查配置选择，不验证 IDA 运行时连通性
或监视器耗尽恢复。Ghidra 安装及项目文件均不受影响。不涉及框架功能依赖、冲突、存档兼容性、ROM/RAM、
生成数据或本地化变更。

## 2. 选择变更类型

| 变更类型 | 涉及位置 | 主要命令 |
| --- | --- | --- |
| **内容编写**（角色、职业、道具、支援、第 2 章切片） | `src/data/*.json` | `make generated-data-validate`、`make generated-data-generate`、`make generated-data-test` — 见 [`docs/zh-Hans/generated_data_tutorial.md`](generated_data_tutorial.md) |
| **入门内容/机制/QoL** | `src/data/items_expansion.json`、`src/`/`include/` 下带类型回调 | 参见 [`docs/zh-Hans/starter_features.md`](starter_features.md) 中的依赖安全配置与矩阵 |
| **本地化** | `texts/expansion/registry.json`、`texts/expansion/catalog.<locale>.json` | `make localization-validate`、`make localization-generate`、`make localization-test` — 见 [`docs/zh-Hans/localization.md`](localization.md) |
| **共享文本生成** | `scripts/texttools/textprocess.py`、`texts/` | `python3 -m unittest scripts.texttools.tests.test_textprocess_publication -v` — 原子逐文件发布与并发读取证据见 [`docs/text_generation.md`](../text_generation.md) |
| **C / 运行时代码**（现代框架） | `src/`、`include/` | `make expansion-modern-toolchain-check`、`make expansion-modern-cohort`（或 `-all`）、`make expansion-modern-elf`、`make expansion-modern-rom`、`make expansion-modern-boot-check` — 见 [`docs/zh-Hans/quickstart.md`](quickstart.md) |
| **文档** | `README*.md`、`CONTRIBUTING.md`、`docs/*.md`、`docs/{ja,zh-Hans}/*.md`、`docs/i18n/*.json` | 修改 `docs/i18n/manifest.json` 登记文档时同步更新 `en`、`ja`、`zh-Hans`，并运行 `python3 scripts/docs_i18n.py --check --check-diff origin/master` 与 `python3 scripts/check_docs.py --check --check-examples` — 见 [`docs/zh-Hans/multilingual_docs.md`](multilingual_docs.md) |
| **上游移植追踪** | `config/upstream-port-state.json`（仅通过 CLI） | `python3 -m scripts.upstream_port scan/drift/report/update-state/verify` — 见 [`docs/upstream-porting.md`](../upstream-porting.md) |
| **归档/反编译匹配** | `asm/`、`src/`（agbcc 匹配） | `make legacy` — 见 [`docs/zh-Hans/archival-decomp.md`](archival-decomp.md) |

## 3. 快速检查（免 ROM，优先运行）

```bash
python3 scripts/artifact_guard.py --revision HEAD
make generated-data-validate
python3 -m unittest discover -s scripts/artifact_guard_tests -p 'test_*.py'
python3 -m unittest discover -s scripts/modernize/tests -v          # modern build/config/save-format host tests
GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v
python3 -m unittest discover -s scripts/localization/tests -p 'test_*.py' -v
python3 -m unittest discover -s scripts/docs_check_tests -v
python3 scripts/check_docs.py --check --check-examples
python3 -m scripts.upstream_port scan                               # only if your change touches upstream-port tracking
```

`scripts/modernize/tests` 与 `tools/gba-playtest/tests` 假定已运行过 `./build_tools.sh` 与
`git submodule update --init --recursive`（quickstart 均已自动完成）；少量依赖环境的主机测试
（如缺失已编译工具或缺少 `pkg-config` 元数据的 libmGBA 后端）在不完整环境中会给出可操作报错而不会
静默跳过 — 请按各测试诊断处理。

工作流试点模式测试另外使用位于 Linux x86_64（glibc >= 2.17）的独立锁定 CPython 3.12 环境。
按需安装发行版 `python3-venv` 包，并在源码根目录运行：

```bash
/usr/bin/python3 -I scripts/host_python.py create
build/host-python/bin/python3 -I scripts/workflow_pilot/isolated_launcher.py reporter-tests
```

该引导脚本会拒绝已存在的目标目录、校验每个 wheel 的哈希，并仅安装至 `build/host-python` 内部；
请勿以系统安装或 `pip --user` 替代。报告器保留 `-I` 隔离，因此用户站点包无法满足其依赖。详见
[主机 Python 安装与清理流程](../workflow-pilot.md#isolated-host-python-dependencies) 及
[测试案例](../test-cases/workflow-governance.md#tc-workflow-host-python-deps-001-bootstrap-isolated-schema-test-dependencies)。

### 有界独立审查

高风险/大型变更在首次远程审查前需由独立于实现者与协调者的角色完成一次全新只读审查。
有效问题须触发基于完整源码的兄弟族清扫，而非再打一轮单行补丁。前两轮修改请求生成有界交接；
第三轮则挂起新增窄范围修改与合并资格，直至作出绑定该挂起轮次/头提交的架构决策。已有提交仍须立即
以不具备合并资格的 WIP 形式推送至指定分支，且所有最终门禁保持强制有效。

请遵循 [审查兄弟族契约](../workflow-pilot.md#sibling-family-review-convergence) 与
[测试案例](../test-cases/workflow-governance.md#tc-workflow-review-family-001-expand-valid-findings-across-complete-sibling-families)。
其已有用例绑定可在同一功能 PR 内审查，无需代理、签收/签名服务或受保护安装。

## 4. 完整验证策略

迭代期间仅运行聚焦快速检查与变更对应的单一 ROM 配置。Pull Request 候选由并发运行的必需 Build CI
与 Copilot 审查共同把关；两者均通过后即可直接合并，合并操作会自动在 `master` 上启动完整 Build CI。

PR 与 master 的 Build 运行都会并行执行 `host-tests`、`workflow-pilot-tests`、`build`、
`extended-host-tests`、`ownership-probe-tests`、`game-localization-tests` 与 `legacy`，最后由秒级
快速失败的 `summary` 汇总。master 仅在 `build` 的 master 专属步骤中额外打包已构建的发布 ROM。
产物、文档、生成数据、本地化、映射交叉、原始闭包与现代 debug/release 运行时证据均在其指定 Build
归属作业中执行，不存在重复矩阵路径。完整审查先行候选使用文档化的手动派发。总耗时取决于最慢工作作业与
运行器可用性，应以实际运行耗时作为交付证据。仓库分支保护或规则集应要求本工作流规范的 `host-tests`、
`build` 与 `summary` 上下文，同时保持现有独立安全/审查上下文不变。纯元数据 PR 编辑仅在
`host-tests`/`build` 中运行免签出的可信连续性证明以保持必需上下文为绿，其余五个作业由平台跳过，
必需 `summary` 上下文推进至后续元数据连续性运行，而候选资格仍绑定至最新一次包含全部现行作业的完整
Build CI 成功运行。拆分前的历史完整运行不能授权连续性。

若合并后 Build 失败，须立即向前修复或回滚受影响的 `master` 变更。该失败会阻断对应 Issue 的关闭及
`make remote-completion-check`，但不阻断其他无关独立 PR。

固定上游移植验证器可通过 `python3 -m scripts.upstream_port verify --dry-run --jobs 2` 列出当前
master 的 Build CI 命令清单。若变更可能影响启动、存档或玩法行为，请同步记录 `tools/gba-playtest`
场景证据（场景、环境、命令、结果）— 参见
[`docs/zh-Hans/issue-resolution-policy.md`](issue-resolution-policy.md#issue-关闭证据)。

## 5. 保持 Pull Request 与 Issue 一一对应

每个独立 Issue 对应一个专用分支与 PR。不要因为多个独立 Issue 共用文件、Discussion、里程碑或发布计划
就把它们合并在同一个 PR 中实现或关闭。跨多个 Issue 的专项应使用总览 Issue 或 Discussion 维护依赖图与
实时清单，而不是开设总览实现 PR。

独立 Issue 分支直接基于 `master` 创建。仅当子 Issue 确实依赖父 Issue 尚未合入的代码或契约时才堆叠。
非根 PR 必须写明 `Depends on #...`、直接基础分支、栈中位置及已知下游依赖，并确保每层均可基于其直接基础
分支构建与测试。父 PR 打开期间，子 PR 须保持以该直接父分支为基并在其上运行精确头提交 Build CI 与
Copilot 审查。每当父分支头提交变化时，通过普通合并提交将最新父分支合入子分支，重新校验子分支独占差异，
并重跑子 PR 门禁。仅推送父分支不会触发子 PR 的 `pull_request` 事件，更新子头提交才会触发所需的
`synchronize` 事件。切勿仅为触发 CI 而临时将子 PR 改指向 `master`、关闭重开或歪曲栈结构。按自底向上
顺序合并，绝不在必需父 PR 合并前合并子 PR。父 PR 合入后，执行一次基线切换指向 `master`，确认差异仅含
子 Issue 范围，要求由此产生的 `pull_request` `edited` 事件启动全新的精确头提交 Build CI，并因候选基线/
源码树证据变更而重跑 Copilot 审查。`edited` 事件本身不足以充当证据：Build 仍须绑定 `pull_request.head.sha`，
子分支独占差异须经核验且所有新门禁均须通过。

单个 Issue 的实现、测试、文档、生成产物、迁移与来源证据须留在同一 PR 中；切勿按文件类型或行数机械拆分
而留下残缺层。若单个需求包含可独立交付的多个契约，应先拆建显式依赖子 Issue，使每个子 Issue 独立拥有
分支、冻结契约、PR、验证、合并、合并后 Build 验证、Issue 关闭与 `make remote-completion-check`。

### 总览与栈式 PR 实践示例

假设 Discussion `#100` 追踪三个已接受 Issue：

| Issue | 分支与 PR 基线 | 依赖关系 | 合并顺序 |
| --- | --- | --- | --- |
| `#101` 文档检索 | `feat/101-doc-search`, base `master` | 独立根分支 | 自身门禁通过后随时可合 |
| `#102` 带类型注册表 | `feat/102-registry`, base `master` | 独立根分支 | 先于 `#103` |
| `#103` 基于注册表的选择器 | `feat/103-selector`, base `feat/102-registry` | `Depends on #102` 及对应 PR | 晚于 `#102` |

Discussion `#100` 维护三个 PR 的链接与完成状态，但不开设总览实现 PR。即使共享文档，PR `#101` 与
`#102` 依然彼此独立。PR `#103` 在 `#102` 落地前无法基于 `master` 构建，因此属于真正的子 PR。
父 PR 打开期间保持 PR `#103` 基于 `feat/102-registry` 并在真实基线上运行精确头提交 Build CI 与
Copilot 审查，切勿为了触发 CI 而切换至 `master`。若 `feat/102-registry` 先收到新提交，请将更新后的
父分支合入 `feat/103-selector`，触发 `synchronize` 事件针对新父树重跑精确头提交 Build CI 与审查。
按仓库合并提交策略合入 `#102` 后，运行一次 `gh pr edit <child-pr-number> --base master` 切换基线，
检查 `git diff master...feat/103-selector`，要求由此产生的 `pull_request` `edited` 事件启动全新精确
头提交 Build CI，并因候选基线/树证据变更而重跑 Copilot 审查。工作流运行仍绑定未变的子
`pull_request.head.sha`；edited 事件不能替代差异校验或门禁成功。合入后等待自动 master Build 重跑同一
合并证据。待三个 Issue 全部独立合并、在 `master` 验证通过并关闭后，方可完结 Discussion `#100`。

### 审查规模预检

请求审查前，请记录直接基线、变更文件、新增行数、删除行数与总变更行数：

```bash
base_ref=master # or the genuine parent branch for a stacked child
git diff --name-only "$base_ref"...HEAD
git diff --numstat "$base_ref"...HEAD
git diff --shortstat "$base_ref"...HEAD
```

GitHub Copilot 审查的 20,000 行上限是硬顶而非目标，触及前务必重新规划。独立契约拆为独立 Issue；
单一 Issue 内可独立交付的契约须建立显式依赖子 Issue。必需测试、生成证据、迁移、文档与来源证据须随实现
一同提交。

仅当单一 Issue 确实不可分割时才允许例外：须写明为何不存在更小的完整契约、完整变更文件与差异规模统计，
以及替代的自动化与分区审查证据。该例外绝不可合并多个独立 Issue，也不引入人工审批门槛。标准流程仅需
`git` 与 `gh`；Graphite、Git Town 等栈管理工具均为可选项，从不强制要求。

## 6. 提交功能请求或缺陷报告

请使用 [`.github/ISSUE_TEMPLATE/`](../../.github/ISSUE_TEMPLATE/) 中的结构化模板：

- **功能请求**须包含详细能力描述、需求背景、可复用用例、依赖/冲突评估、配置与兼容性影响、验收标准、
  明确非目标及至少一个面向测试员的操作案例提案。
- **缺陷报告**须包含精确提交号、详细构建配置与环境、确定性复现步骤、预期与实际行为对比、修复后回归
  案例提案及游戏截图。请保留失败日志/指纹，使用过 GDB/IDA/Ghidra 时附上证据。回归案例用于补充而非
  替代确定性复现。

普通贡献者无法创建空白 Issue；提问或早期方案探讨请使用关联的 Discussions 页面。

## 7. 编写面向测试员的操作案例

每个已接受的功能请求与已确认缺陷修复在实现前均须冻结至少一个稳定的测试员操作案例。案例 ID 绝不静默
重编号或复用，统一采用如 `TC-SAVE-001` 的可读命名。权威索引目录与覆盖守卫由
[issue #54](https://github.com/laqieer/fireemblem8-expansion/issues/54) 追踪。在其落地前，请将
提案 ID 与完整操作步骤保留在源 Issue 及对应功能/缺陷文档中，切勿另建并行注册表。

每条案例须写明：

- 关联 Issue 与稳定案例 ID；
- 确切的受支持配置/方案或可选下载产物；
- 前置条件、干净初始状态及重置/清理要求；
- 带编号的操作/输入步骤与可观测预期结果；
- 默认/禁用态或修复前负例对照，或不适用的明确原因；
- 依赖、冲突、特性交互与存档兼容预期；
- 覆盖各项断言的确定性主机/ROM 测试、命令或场景，或精确的仅限人工验证原因；
- 已知限制与不支持的配置。

测试员步骤与自动化证据互为补充。即使单元测试或 `tools/gba-playtest` 场景已覆盖全部断言，也须保留
人类可执行步骤，确保测试员不必逆向阅读自动化脚本。反过来，所有确定性结果都必须自动化，不可仅以书面步骤
充当证明。人工判断仅适用于无法可靠自动化断言的精确视觉、音频或交互体验标准；若该标准关键且尚未验证，
应在该精确挂起点保持 PR 与 Issue 打开，而不是请求泛化的人工审查。

案例必须可从文档化的源码配置运行。可同时列出可用的下载或打包产物，但不能作为唯一方式。PR 证据中须记录
已执行的案例 ID、定义/目录链接、确切配置或产物、运行环境、正反例实测结果、交互/存档预期以及自动化结果
或精确的仅人工验证原因。

### 可操作的人工测试交接

权威机读协议位于 [`.github/manual-testing-handoff.json`](../../.github/manual-testing-handoff.json)。
请严格遵循其资格、产物预览、激活、挂起、完成与队列字段。它并非人工代码审查门禁，确定性标准仍须保持
自动化。两个已标识的非插桩产物角色均需提供确定性模拟器截图或同步模拟器音视频证据。由 GitHub 关联打开
PR 发现机制确定激活目标；完成清理覆盖每个带标签条目（包括已关闭或被取代的 PR），仅在存在独立所有权时
保留指派人。每条交接评论均须包含精确 `@laqieer` 提及、非空编号步骤列表以及真实合并/关闭挂起项。每个
待办 Issue 及关联打开 PR 都须具备独立带类型评论载荷，含稳定案例 ID、完整 Git SHA、产物路径与 SHA-256
值以及非空环境、状态、预期与判断字段。清理与自动恢复前，每个带标签条目还须有逐项完成评论，其实际结果与
GitHub 证据链接须匹配原交接案例 ID 与提交。仅接受结论允许清理；拒绝结论保留两项挂起并维持待办状态。
证据链接须指向同仓库的 Issue/PR 评论、审查评论、工作流运行或产物、提交固定 blob 或 GitHub 附件，
不可仅填裸 Issue/PR 主页。正例与对照的路径+SHA-256 身份必须不同。接受清理还要求每个打开 PR 的当前
GitHub 头提交等于激活评论中的提交；头提交变更需重新交接取证。保留指派须附非空独立所有权原因。
拒绝证据保持标签、指派、挂起与待办状态不变。

- **资格：** 需具备关键的视觉、音频或交互体验标准，且自动化对该标准不可靠。
- **激活：** 为源 Issue 及每个打开的实现 PR 添加 `waiting-for-manual-testing` 标签、指派 `laqieer`
  并在每条评论中 `@laqieer`。
- **挂起：** 针对该人工标准阻断合并与 Issue 关闭。
- **完成：** 收到认可证据后，从源 Issue 及所有带标签实现 PR 移除 `waiting-for-manual-testing`，
  若无独立所有权则移除临时 `laqieer` 指派，并自动恢复精确候选门禁与合并。

可操作队列见
  [`repo:laqieer/fireemblem8-expansion is:open assignee:laqieer label:"waiting-for-manual-testing"`](https://github.com/laqieer/fireemblem8-expansion/issues?q=repo%3Alaqieer%2Ffireemblem8-expansion+is%3Aopen+assignee%3Alaqieer+label%3A%22waiting-for-manual-testing%22)。
仅当独立 GitHub 关联发现未找到打开的实现 PR 时，源 Issue 才可单独出现；否则所有已发现的打开 PR 须遵循
同一契约。队列为空时不发送任何定时通知或评论。

完整纯源码生命周期见
[`TC-WORKFLOW-MANUAL-HANDOFF-001`](../test-cases/workflow-governance.md#tc-workflow-manual-handoff-001-surface-actionable-manual-testing-and-resume-automatically)。

## 8. 提报回归前先调试定位

发布安全调试界面请参考 [`docs/zh-Hans/debugtools.md`](debugtools.md)，确定性场景/指纹诊断请参考
[`docs/zh-Hans/gba-playtest.md`](gba-playtest.md)。切勿为消除报错而直接刷新经审阅的指纹；请保留失败
输出、定位根因，并完整记录任何合理的基准变更。进行实时源码级调试前，请先运行
`make expansion-modern-gdb-smoke` 证明 ARM GDB 能通过 mGBA 远程服务器控制现代 debug ROM，
再采信调试器证据。

## 9. PR 来源证据与交付

本仓库通用 Wave 0 治理基线规定了 PR/Issue 关闭前必须记录的内容：
[`docs/zh-Hans/issue-resolution-policy.md`](issue-resolution-policy.md)。对于功能请求与缺陷修复，
凡通用审查或关闭指南与 `/development-workflow` 冲突处均以该技能为准。简而言之：

- 每产生一个新的任务提交（含 WIP/检查点）须立即以仓库所有者上下文推送，绝不因等待审查、补充验证、CI
  或批处理而滞留本地。实现代理须立即交接精确提交且不得自行推送。及时打开或更新专用 PR（未完成时用草稿）
  及规范证据评论，明确标出 Issue、分支/头提交、负责人、范围、状态、剩余工作与阻塞项，防止其他贡献者或
  代理重复劳动。持久化不等同于验收或完成；须保留全部最终质量门禁并明确报告推送失败。遵循权威
  [发布协议](../../.github/skills/development-workflow/SKILL.md#immediate-publication-and-visible-work) 与
  [测试案例](../test-cases/workflow-governance.md#tc-workflow-immediate-push-001-publish-new-commits-immediately-and-expose-wip-ownership)。
- Issue 关闭是基于记录在 PR/Issue 讨论串中的证据（冻结范围、每个执行过的命令及结果、相关运行时/试玩证据）
  作出的决策，而非机器可读模式。对于功能请求与缺陷修复，证据完备时项目技能允许自主合并并关闭，无需人工
  审查或批准。
- 采用 [`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md) 的冻结契约格式。
  按 [`docs/workflow-pilot.md`](../workflow-pilot.md#build-event-classification-and-candidate-evidence)
  规定，将动态变化的命令结果、测试观测、审查规模统计、候选 SHA、工作流/审查 ID 与完成状态集中维护在
  唯一一条原位更新的规范评论中，切勿把该评论标记复制到 PR 正文或模板中。
- 推送候选前先定稿稳定的 PR 标题与正文；推送后在精确头提交完整 Build 运行期间冻结标题与正文，仅更新规范
  证据评论。后续修正标题/正文请使用仓库独立的 `pr-metadata edit` 助手（默认路径会延后处理而避免与运行中的
  完整 Build 竞态）。关键修正须附非空原因，并在同一 SHA 完整 Build 成功后调用绑定确认评论的
  `pr-metadata reconcile`。务必保留返回的 intent 与 confirmation 评论 ID；这对仅追加的所有者评论与
  元数据专属 GitHub 版本才是权威依据，而非调用方入参或本地可变账本。该助手绝不编辑/删除事务评论，
  也绝不取消或派发完整 Build — 参见
  [`docs/workflow-pilot.md`](../workflow-pilot.md#safe-pull-request-metadata-ordering)。
- `reports/baseline/`、`tools/gba-playtest/fingerprints/` 与 `scripts/shiftcheck/tas/fingerprint.lua`
  均属于经审阅真值基准。PR 正文只保留冻结基线/指纹计划；若候选实际改动了基准，请将精确改动、理由与独立
  验证写入上述唯一规范标记评论。
- `python3 scripts/artifact_guard.py --revision HEAD` 用于拦截受追踪的 ROM/ELF/存档/即时存档/补丁/
  生成压缩资源文件；它仅属于结构检查，**并非法律/版权合规认定** — 见
  [`docs/zh-Hans/project-governance.md`](project-governance.md#版权与来源)。

**第一次提交 Pull Request？** 欢迎观看免费教程系列：
[How to Contribute to an Open Source Project on GitHub](https://egghead.io/series/how-to-contribute-to-an-open-source-project-on-github)。

## 归档/反编译贡献

若你的变更是针对原版 ROM 的字节一致反编译匹配（而非受支持的现代框架），请使用归档 agbcc 路径：

```bash
make legacy -j$(nproc)
```

完整的反编译教程、规则、环境配置步骤及相关资源提取说明详见
[`docs/zh-Hans/archival-decomp.md`](archival-decomp.md) — 该文档明确标示不支持扩展发布，
切勿将其当作默认框架路径的指引。
