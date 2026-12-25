# 项目治理

🌐 [English](../project-governance.md) | [日本語](../ja/project-governance.md) | **简体中文**

本文档是贡献治理、安全漏洞报告、版权与来源边界、致谢以及支持与兼容性策略的
总入口。文档通过链接指向更深层的单一事实来源文档，而非重复抄录其内容。

## 贡献治理

关于 Issue 关闭、审查执行以及基线/指纹评审流程的通用治理文档为
[`docs/zh-Hans/issue-resolution-policy.md`](issue-resolution-policy.md)。
对于功能请求与缺陷修复，凡通用审查或关闭条款与之冲突处，均以项目级技能
[`development-workflow`](../../.github/skills/development-workflow/SKILL.md)
为准。要点概括如下：

- Issue 关闭是基于证据的决策，以纯文本证据记录在关联的 PR/Issue 中
  （冻结范围、实际运行的所有验证命令及其结果、以及可能影响行为时的运行时/
  试玩验证证据）。针对功能请求与缺陷修复，项目技能具备最高效力，无需人工代码审查或
  批准，证据完备即可自主合并与关闭。此处刻意不设计机器可读的证据格式校验器。
- `.github/CODEOWNERS` 会针对基线/指纹与产物治理路径请求 `@laqieer` 作为审阅人，
  但**其本身并不强制要求或阻断任何操作** — 只有仓库分支保护或规则集具备强制力。
- `python3 scripts/artifact_guard.py --revision HEAD` 是结构化 Git 对象检查器
  （拒绝提交 ROM/ELF/存档/即时存档/补丁/生成压缩资源文件及特定根目录构建产物）。
  它**并非法律或版权合规确认** — 参见下文“版权与来源”。
- 所有 PR 均应遵循 [`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md)
  的检查清单格式。
- 使用 [`.github/ISSUE_TEMPLATE/`](../../.github/ISSUE_TEMPLATE/) 下的结构化功能请求与
  缺陷报告模板，它们包含开发工作流所需的评审与分诊信息。

高风险或大型变更同时适用[有界兄弟族审查契约](../workflow-pilot.md#sibling-family-review-convergence)
及其[已索引测试案例](../test-cases/workflow-governance.md#tc-workflow-review-family-001-expand-valid-findings-across-complete-sibling-families)。
在首次远程审查前需进行一次全新只读独立审查；有效问题须扩展至完整的有限源码兄弟族，
而非仅做单点修补。第三轮架构保留绝不隐藏已有提交，也不替代任何必需的最终门禁。

## 安全漏洞报告

本仓库目前尚未提供 `SECURITY.md`。请勿编造缺乏真实仓库文件或平台能力支撑的联系地址或流程。
**切勿在公开 Issue、Pull Request 或 PR 审查评论中披露敏感安全漏洞细节** —
在 GitHub 上上述全部渠道默认面向全球公开，用 PR 评论替代公开 Issue 同样属于公开泄露。
在新增 `SECURITY.md` 之前请遵循以下方式：

- 若本仓库已启用 GitHub Private Vulnerability Reporting，请通过该入口提交
  （仓库 → Security 选项卡 → “Report a vulnerability”）。其可用性取决于平台配置，
  本文档不做保证 — 请先亲自查看 Security 选项卡确认。
- 若未启用或无法确认，请勿在本仓库任何公开区域发布漏洞详情；可先提交一条不含敏感信息的
  极简请求，请维护者（唯一 `CODEOWNERS` `@laqieer`）建立或指引私密报告渠道，
  在确认私密渠道可用前暂缓提供具体漏洞细节。

本文档不构成、亦不得被解读为对私密披露邮箱、联络方式或响应 SLA 的承诺。

## 版权与来源

- **本仓库目前不包含 `LICENSE` 文件。** 请勿在其他文档中假设、声明或暗示任何特定开源协议；
  如需进行许可证确认，请单独提出 Issue，而不要依赖此处的沉默。
- 通过 `scripts/artifact_guard.py` **仅代表结构兼容性放行** — 它不表示任何受追踪资源
  （包括其有限放行的 `graphics/`、`preview/`、`sound/` 源资源类别）已通过法律审查、
  获得恰当许可或获准再分发。确切的允许/禁止清单参见
  [`docs/zh-Hans/issue-resolution-policy.md`](issue-resolution-policy.md#法律与版权边界)。
- Wave 0（当前治理基线）不对可分发的“源码发布”清单/白名单作任何决定；该议题由
  issue #9 单独追踪，超出本文档范围。
- **严禁提交 ROM/GBA 文件、ELF 文件、存档/SRAM、即时存档、补丁、生成的压缩资源输出
  （`.lz`/`.4bpp`/`.8bpp`/`.gbapal`）或根目录构建产物（`fireemblem8.map`、
  `fireemblem8_relocs.map`、`objects.lst`、`build/`）。** 这些正是
  `scripts/artifact_guard.py` 所拦截的对象。

## 致谢与下游上下文

### 项目 Wiki

[fireemblem8-expansion 项目 Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-ZH)
作为框架文档导航门户持续维护，并同时托管内置示例战役 `examples/restoration-of-grado`
生成的三语（`zh-Hans`、`en`、`ja`）玩家攻略与游戏资料 Wiki
（参见 [`examples/restoration-of-grado/wiki/README.md`](../../examples/restoration-of-grado/wiki/README.md)）。
对于核心框架，其首页与侧边栏直接链接至仓库中受版本控制的文档，而不重复复制技术手册；
`docs/` 与仓库根目录下的 Markdown 文件始终是权威版本，并由 CI 中的
`scripts/check_docs.py` 负责校验。

Wiki 变更在独立的 `fireemblem8-expansion.wiki.git` 仓库中维护与复核。
仓库 CI 不会联网抓取或实时校验远程 Wiki。下文的上游 `fireemblem8u` Wiki
则是独立的历史来源参考。

消费本仓库 ELF/反编译输出的下游项目：

- [**fe-maps**](https://github.com/laqieer/fe-maps) ([site](https://laqieer.github.io/fe-maps/)) — 使用 `readelf`/`nm -l` 提取的可浏览 ROM/RAM 数据地图。
- [**FE_GBA_Function_Library**](https://github.com/laqieer/FE_GBA_Function_Library) ([site](https://laqieer.github.io/FE_GBA_Function_Library/)) — 跨作品函数文档库。
- [**FE-Clib-Decomp**](https://github.com/laqieer/FE-Clib-Decomp) — 基于本仓库 ELF 生成的改版链接脚本与 Event Assembler 定义。

`[historical upstream]` 参考 — 仅作来源追溯保留，不代表本仓库权威规范：

- [Wiki](https://github.com/laqieer/fireemblem8u/wiki)
- [FE Decomp Portal](https://laqieer.github.io/fe-decomp-portal/)
- [decomp.dev match tracker](https://decomp.dev/laqieer/fireemblem8u/us)

## 支持与兼容性策略

- **受支持的现代路径**（`arm-none-eabi` GCC/AAPCS、`expansion-modern-*` 目标）是
  CI 构建并启动验证的默认主线。确切的主机/工具链/构建目标矩阵见
  [`docs/zh-Hans/framework-support.md`](framework-support.md)。
- **归档 agbcc 路径**（`make legacy`）保持完整可用，但明确不属于默认/受支持发布路径。
  参见 [`docs/zh-Hans/archival-decomp.md`](archival-decomp.md)。
- 两条路径的兼容性假设（ABI、结构体布局、历史约束、存档格式纪元）不同 — 请按
  [`docs/zh-Hans/issue-resolution-policy.md`](issue-resolution-policy.md#受支持的现代路径与归档反编译路径)
  在 Issue/PR 证据中明确注明变更面向哪条路径。
- （待引入版本化发布后）跨版本迁移指南遵循
  [`docs/release-migration-template.md`](../release-migration-template.md)。

## 已合并实现与未来发布范围

Issue **#6**、**#10**、**#11**、**#13** 与 **#18** 的实现均已合并入当前源码树。
这不表示变更或关闭 GitHub Issue 状态，而是意味着其现行 API 必须作为当前生效接口加以
文档化与审查。参见 [`architecture.md`](architecture.md#公开扩展边界) 与
[`framework-support.md`](framework-support.md#已合并的框架契约)。

Issue **#9** 仍属于未来的发布/迁移工作。当前仓库尚未提供发布自动化、标签/更新日志策略、
版本化构建产物或下游升级工具。[`../release-migration-template.md`](../release-migration-template.md)
仅为预留模板，不得作为现行发布流程使用。
