# Issue 解决策略

🌐 [English](../issue-resolution-policy.md) | [日本語](../ja/issue-resolution-policy.md) | **简体中文**

本文档是本仓库用于关闭 Issue 与审查变更的通用 Wave 0 治理政策。对于功能请求与
缺陷修复，凡通用审查或关闭条款与实现 Discussion #30 的项目级技能
[`development-workflow`](../../.github/skills/development-workflow/SKILL.md)
发生冲突时，均以该技能为准。它不要求人工代码审查或审批。

## Issue 关闭证据

关闭 Issue 是基于证据的决策，而非单一检查器的输出结果。当已接受范围全部交付且
所需证据完整时，代理即可关闭功能或缺陷 Issue。关闭前，关联的 Pull Request 或
Issue 评论应以纯文本记录以下信息：

- 冻结的条目化范围以及明确的非目标；
- 实际运行过的全部验证命令及其结果（粘贴输出或附 CI 运行链接，不要仅概括为“测试通过”）；
- 当变更可能影响启动、存档或玩法行为时的运行时/试玩证据（场景、环境、精确命令与结果）；
- 存档格式、生成数据、debug 构建与 release 构建中哪些受到影响及各自验证方式。

此处刻意**不设机器可读的证据格式或校验器**。Issue/PR 讨论串中的纯文本证据本身即契约。
检查清单格式见 [`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md)。

文档本身在 CI 中采用快速失败校验：所有受识别 Markdown 扩展名均纳入清单，链接/锚点及
离线外部 URL 注册表覆盖均受检查，文档中出现的 Make 目标必须真实存在。固定的上游移植
验证器镜像当前 master 的完整门禁清单；独立的文档工作流门禁属于额外检查，刻意不包含在
`verify.gates()` 中。二者通过均属于证据，而非关闭 Issue 的决定本身。

## 基线与指纹审查

`reports/baseline/`、`tools/gba-playtest/fingerprints/` 与
`scripts/shiftcheck/tas/fingerprint.lua` 是经审阅的真值基准，而非工具应静默覆写的
生成产物。出现不匹配时应调查改动原因，而非直接刷新指纹。PR 正文仅保留冻结的基线/指纹计划。
若候选变更确实修改了这些路径，须依照
[`workflow-pilot.md`](../workflow-pilot.md#build-event-classification-and-candidate-evidence)
在唯一规范标记评论中记录确切的基准变更、原因与独立验证。`CODEOWNERS` 为这些路径指定
`@laqieer` 以便 GitHub 发起审阅请求，但其本身并不阻断合并（见下文）。

本仓库**不提供自动化基线差异/历史对比引擎**。评审基线/指纹变更依托 `git diff` 与常规 CI
作出基于证据的判断，而非定制比对工具。实现代理可以作出并记录该判断；若无法可靠验证
基准变更，则必须明确挂起该精确条目，而不是请求笼统的人工审查。

## 法律与版权边界

`scripts/artifact_guard.py` 会拦截 ROM/GBA 与 ELF 文件、存档/SRAM、即时存档、补丁、
生成的 `.lz`/`.4bpp`/`.8bpp`/`.gbapal` 文件、诸如 `build/` 的禁用路径段，以及仓库根目录产物
`fireemblem8.map`、`fireemblem8_relocs.map` 与 `objects.lst`。它不会拦截任意 `.map`、
`.a`、`.d` 或 `.hex` 文件，并对仓库已追踪的源资源类别（例如 `graphics/` 下的
`.png`/`.agbpal`/`.pal`/`.mar`/`.tmap`/`.tsa`、`preview/` 下的 `.png`、`sound/` 下的
`.aif`/`.mid`/`.pcm`）予以窄范围放行，以保障日常反编译与图像/音频源码开发正常进行。
源码托管的格式化头像包拥有唯一一项额外窄范围豁免：仅允许
`assets/portraits/<package>/<package>.png` 及可选的
`assets/portraits/<package>/<package>.pal` 配套文件；`assets/` 下其他 PNG/调色板命名、
嵌套、扩展名与位置仍被拒绝。元数据、来源与包结构校验由资源清单校验器负责，此守卫仅识别
安全的源输入位置。

**这仅属于结构兼容性放行。** 通过检查器并不代表任何已追踪资源已获法律审查、具备适当授权
或允许再分发。Wave 0 变更既不作出也不应被解读为作出任何法律认定。若贡献者或审阅人对特定
已追踪文件的来源/许可存在疑问，应单独提出 Issue，切勿依赖检查器未报错。

## 强制机制：依赖分支保护而非仅靠 CODEOWNERS

`CODEOWNERS` 可针对 [`.github/CODEOWNERS`](../../.github/CODEOWNERS) 所列路径请求
`@laqieer` 审阅，但**CODEOWNERS 本身不强制要求或阻断任何流程**。仓库分支保护或规则集
可以施加外部控制，但开发工作流不会额外引入人工审查或审批门槛。绿色的 `Build CI` 运行或
通过 `scripts/artifact_guard.py` 属于证据，但单独一项不构成完整交付证明。

## 受支持的现代路径与归档反编译路径

如 [`README.zh-Hans.md`](../../README.zh-Hans.md) 与 [`CONTRIBUTING.md`](../../CONTRIBUTING.md)
所述，本仓库包含两条构建路径：

- **受支持的现代路径** — `arm-none-eabi` GCC/AAPCS、`make expansion-modern-*` 目标、
  不要求与原版 ROM 字节一致；这是 CI 构建并启动验证的默认主线；
- **归档/反编译 agbcc 路径** — 原有的 `fireemblem8.gba` 目标，仅用于 `CONTRIBUTING.md`
  所述的字节匹配反编译工作，不属于默认 quickstart 或 CI 主路径。

由于两条路径的兼容性假设（ABI、结构体布局、历史约束）不同，Issue 证据与评审应明确说明
变更面向哪条路径。

## Wave 0 不设定源码发布白名单

Wave 0 不对可分发“源码发布”应包含哪些文件作出决定，`scripts/artifact_guard.py`
亦刻意不在上述窄范围已追踪源资源放行之外实现任何发布清单或白名单。若项目后续需要制定
来源/发布范围规范，该决策属于未来单独追踪的变更（issue #9）。请将本策略与发布清单之间的
任何表面相似视为无意之举并排除在范围之外。
