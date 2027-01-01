# 多语言文档与 Wiki 同步机制

🌐 [English](../multilingual_docs.md) | [日本語](../ja/multilingual_docs.md) | **简体中文**

本文档定义本仓库在 `README.md`、`docs/` 核心框架文档与
[项目 Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-ZH)
上的**英文 (`en`)**、**日文 (`ja`)** 与**简体中文 (`zh-Hans`)** 同步契约
（issue #627）。其目标是在不提交逐文件内容哈希台账的前提下，
通过 CI 确定性地消除多语言文档之间的内容冲突。

## 单一数据源与注册镜像

- **多语言文档清单：** `docs/i18n/manifest.json` 声明每组三语文档
  （`README.md`、`docs/README.md` 以及核心入门与治理指南）的权威 `en` 路径与同步的
  `ja`、`zh-Hans` 镜像路径。所有位于 `docs/ja/`、`docs/zh-Hans/` 或仓库根目录
  `README.<locale>.md` 的文件都必须在此登记；任何未登记的孤立译文都会使 CI 立即失败。
- **三语 Wiki 框架门户：** `docs/i18n/wiki_portal.json` 是框架 Wiki 页面
  （`Home.md`、`Home-JA.md`、`Home-ZH.md`、`Projects-Built-on-FE8-Expansion.md`、
  `Projects-Built-on-FE8-Expansion-JA.md`、`Projects-Built-on-FE8-Expansion-ZH.md`
  与 `_Sidebar.md`）的唯一数据源。
  `scripts/docs_i18n.py` 与 `examples/restoration-of-grado/wiki/generate_wiki.py`
  共用同一规范渲染这些页面，确保全部 178 个生成的 Wiki 页面与仓库实时文档保持一致。
- **无哈希台账：** 同步校验直接基于实时工作树与 Git 差异计算，不维护提交入库的 SHA-256 台账。

## 自动化防冲突不变量

每次 Build CI 执行 `scripts/check_docs.py --check` 时会自动调用 `scripts/docs_i18n.py`，
以下任一不变量遭到破坏均会快速失败：

| 检查项 | 强制内容 | 防止的问题 |
| --- | --- | --- |
| 清单与孤立文件覆盖 | 严格登记 `en`/`ja`/`zh-Hans`、强制覆盖 `README.md` + `docs/README.md`、`docs/ja/` 与 `docs/zh-Hans/` 下零未登记文件 | 缺失译文或失控的分叉副本 |
| 双向语言切换栏 | 顶部标准 `🌐` 切换栏链接全部三种语言并加粗当前语言 | 语言导航失效或不对称 |
| 标题层级一致性 | `en`、`ja`、`zh-Hans` 三者的 ATX 标题级别序列完全一致 | 仅在单一语言增删、重排或更改章节层级 |
| 代码块一致性 | 每个章节中围栏代码块的语言标记与命令/代码行完全一致 | 构建命令、CLI 参数或示例输出发生漂移 |
| 行内技术符号一致性 | 每个章节经规范化后的反引号代码片段多重集完全一致 | 过时的 Make 目标、C 符号、文件路径或配置名 |
| 表格结构一致性 | 每个章节中所有 Markdown 表格的列数与数据行数完全一致 | 支持矩阵、API 索引或文档清单漏行/多行 |
| 链接与 URL 一致性 | 每个章节规范化后的内部链接与外部 URL 完全一致，并强制译文优先链接同语种镜像（`ja` → `docs/ja/...`、`zh-Hans` → `docs/zh-Hans/...` 及对应语言的 Wiki 首页） | 失效交叉引用或意外跳回英文页 |
| Issue / 用例编号一致性 | 每个章节中的 `#NNN` 与 `TC-...` 引用多重集完全一致 | Issue 或测试用例引用不同步 |
| 语种字符规范 | `ja` 必须包含假名、`zh-Hans` 必须包含汉字且禁混入假名、`en` 禁混入异常 CJK 字符、禁用 `TODO`/`TBD`/`FIXME` 占位符 | 未翻译直接复制或混语污染 |
| Wiki 门户真实路径校验 | 渲染出的 `Home.md`/`Home-JA.md`/`Home-ZH.md`/`_Sidebar.md` 中所有 `blob/master/...` 链接、`raw/master/...` 资源与 `make TARGET` 均能在真实仓库解析 | Wiki 死链、缺失预览资源或缺失多语言入口 |

## 贡献者工作流与命令

修改 `docs/i18n/manifest.json` 中登记的任意英文权威文档时，
请在同一提交中同步更新其 `ja` 与 `zh-Hans` 对应文档，并运行：

```bash
python3 scripts/docs_i18n.py --check --check-diff origin/master
python3 scripts/check_docs.py --check --check-examples
```

- `--check` 校验全仓的结构、技术事实、字符规范与 Wiki 门户不变量。
- `--check-diff <base>` 检查 `git diff --name-only <base>...HEAD`，
  若权威 `en` 文档变更但未同步更新 `ja` 与 `zh-Hans`（即使仅改动纯正文描述）也会报错。
- `--status` 打印所有已登记的三语文档组。

如需重新生成或核验独立的 `fireemblem8-expansion.wiki.git` 本地签出目录：

```bash
python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate
python3 scripts/docs_i18n.py --check-wiki /path/to/fireemblem8-expansion.wiki
```

## 为更多文档扩展多语言同步

1. 将权威英文文档翻译为 `docs/ja/<name>.md` 与 `docs/zh-Hans/<name>.md`，
   保持完全一致的章节结构、代码块、行内技术符号、表格、链接与 Issue/用例编号。
2. 在三个文件顶部添加互链的 `🌐` 语言切换栏，并将已有译文中指向该文档的链接更新为对应语种镜像。
3. 在 `docs/i18n/manifest.json` 中登记该文档组，并在 `docs/documentation-inventory.md`
   中添加新增的两个译文路径。
4. 运行 `python3 scripts/check_docs.py --check --check-examples` 与
   `python3 -m unittest discover -s scripts/docs_check_tests -v`。

## 依赖、冲突与测试用例

- **依赖：** `scripts/check_docs.py`、`examples/restoration-of-grado/wiki/generate_wiki.py`。
- **冲突 / ROM / RAM / 存档影响：** 无（`none`）。本能力仅属于主机侧文档治理工具，
  对目标 ROM 与归档构建路径零影响。
- **测试员操作流程：** [`TC-DOCS-I18N-001`](../test-cases/foundation.md#tc-docs-i18n-001-multilingual-readme-docs-and-wiki-sync-enforces-trilingual-parity)。
