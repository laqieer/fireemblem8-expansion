# Fire Emblem 8 Expansion

🌐 [English](README.md) | [日本語](README.ja.md) | **简体中文**

[![Build CI](https://github.com/laqieer/fireemblem8-expansion/actions/workflows/build.yml/badge.svg)](https://github.com/laqieer/fireemblem8-expansion/actions/workflows/build.yml)

![Fire Emblem 8 Expansion — 现代 GCC/AAPCS 引擎与扩展开发框架](preview/social-preview.png)

基于现代 `arm-none-eabi` GCC/AAPCS 工具链构建与发布的
**《火焰之纹章：圣魔之光石》(GBA) 扩展开发框架**。本仓库已配置为
**GitHub 模板仓库（Template Repository）**，便于你直接以干净的提交历史
开启自己的改版或原创扩展项目。
扩展 ROM 完全由源码编译生成，**不要求**与原版游戏字节完全一致。
原有基于 agbcc 的反编译构建仍作为显式、独立的**归档（archival）**支线完整保留，
仅用于字节一致反编译匹配工作 — 参见 [`docs/zh-Hans/archival-decomp.md`](docs/zh-Hans/archival-decomp.md)。

## 支持的语言

生产级本地化框架支持**英语**、**日语**、**简体中文**、**法语**、**德语**、
**西班牙语**与**意大利语**。英语保持为默认语言；所有真实多语言配置均使用 32 MiB ROM。
此外还提供派生伪语言 `qps-ploc` 用于 UI 测试，但它并非真实翻译。

如需持久化配置，请运行 `./configure --with-enabled-locales=... --with-default-locale=... \
--with-rom-size=32M`；
如需单次构建，可使用命名的 `expansion-modern-localization-profile-*` Make 目标。
完整语言矩阵、文本编写流程、来源规范、运行时语言切换行为与验证命令详见
[`docs/zh-Hans/localization.md`](docs/zh-Hans/localization.md)。

📚 **[完整文档索引](docs/zh-Hans/README.md)** — 从这里快速进入架构说明、
支持矩阵、治理策略与迁移指南。**[项目 Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-ZH)**
提供指向这些权威仓库文档的导航门户，并托管内置示例项目
**《古拉德复兴录》(Restoration of Grado)** 的三语玩家攻略与游戏资料库
（[简体中文](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-ZH) ·
[English](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-EN) ·
[日本語](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-JA)）。

## 创建你自己的项目

由于 `fireemblem8-expansion` 是 **GitHub 模板仓库**，开发自己的游戏或改版时
无需 Fork（仅当计划向本框架贡献代码或文档时才需要 Fork — 参见
[`docs/zh-Hans/CONTRIBUTING.md`](docs/zh-Hans/CONTRIBUTING.md)）：

> **实验性预览：** 如果你希望使用更轻量的面向游戏作者模板（不含框架测试矩阵、
> 归档 `agbcc` 路线、Git 子模块及完整示例战役），可以试用独立模板仓库
> [`fireemblem8-starter`](https://github.com/laqieer/fireemblem8-starter)
> （**实验性预览** — 内置最小可玩起始章与单任务轻量 Build CI）。

1. **基于模板创建新仓库：** 在 GitHub 页面点击
   **[Use this template](https://github.com/laqieer/fireemblem8-expansion/generate)**
   （或 **Use this template → Create a new repository**），或者通过
   GitHub CLI (`gh`) 创建并初始化子模块：

   ```bash
   gh repo create my-fe8-project --template laqieer/fireemblem8-expansion --public --clone
   cd my-fe8-project
   git submodule update --init --recursive
   ./scripts/quickstart.sh
   ```

   如需私有仓库，请将 `--public` 替换为 `--private`；后续克隆可使用
   `git clone --recurse-submodules <your-repo-url>`。
2. **设置你的项目身份：** 在 `config.mk` 中修改 `EXPANSION_ROM_TITLE`、
   `EXPANSION_ROM_GAME_CODE`、`EXPANSION_ROM_MAKER_CODE`、`EXPANSION_VERSION_*`，
   并在存档布局或语义与框架默认不同时更新 `EXPANSION_SAVE_COMPAT_EPOCH`
   （参见 [`docs/config_identity.md`](docs/config_identity.md) 与
   [`docs/save_format.md`](docs/save_format.md)），同时使用 `./configure`
   持久化可选特性与多语言设置。
3. **编写项目内容：** 可直接在仓库中修改 `src/data/*.json`、`texts/`、
   `texts/expansion/`、`assets/` 与 `src/`，或参考
   [`docs/project_selection.md`](docs/project_selection.md) 与内置示例战役
   [`examples/restoration-of-grado`](examples/restoration-of-grado/README.md)，
   将项目文件独立组织在 `examples/<name>/project.mk`（`FE8_PROJECT=<name>`）下。
4. **规范验证与分享：** 请勿将受版权保护的 ROM、存档、即时存档或补丁提交到 Git
   （可用 `python3 scripts/artifact_guard.py --revision HEAD` 检查），使用
   `make` 与 `make expansion-modern-linker-check` 完成验证。完整模板指南与
   框架更新同步提示见
   [`docs/zh-Hans/quickstart.md`](docs/zh-Hans/quickstart.md#使用本模板仓库创建自己的项目)。

## 快速开始

在基于模板创建的新仓库（或框架检出目录）根目录，于 Ubuntu/WSL、Arch Linux 或
macOS/Homebrew 环境下运行：

```bash
./scripts/quickstart.sh [--rom /path/to/baserom.gba] [--legacy] [--refresh-agbcc]
```

默认情况下，该脚本会安装现代工具链、ARM GDB 调试器、mGBA GDB 服务器前端及
libmGBA 自动化测试后端（**不涉及任何形式的 agbcc**），随后构建并启动验证
**受支持的现代 AAPCS 发布版 ROM**
（`build/expansion-modern/release/aapcs/fireemblem8.gba`）。仅当需要构建基于
agbcc 的归档版 `fireemblem8.gba` 时才传入 `--legacy`。构建过程**不需要**原版 ROM —
`baserom.gba` 仅由 `asmdiff.sh` 用于反汇编对比。

完整参数与故障排查请参阅 [`docs/zh-Hans/quickstart.md`](docs/zh-Hans/quickstart.md)，
确切的受支持主机/工具链/构建目标矩阵请参阅
[`docs/zh-Hans/framework-support.md`](docs/zh-Hans/framework-support.md)。

默认配置为纯英文且关闭所有入门特性，无需额外配置步骤。如需持久化启用选项，
请使用 GNU Autoconf 前端：

```bash
./configure --enable-mechanics-hooks --enable-mechanics-sample
make
```

`configure` 会校验完整配置并生成被 Git 忽略的 `config.autotools.mk`/`GNUmakefile`；
单次构建依然支持直接 `make VAR=value` 覆盖。启用可选内容或语言前，请先阅读
[`docs/config_identity.md`](docs/config_identity.md)、
[`docs/zh-Hans/starter_features.md`](docs/zh-Hans/starter_features.md) 与
[`docs/zh-Hans/localization.md`](docs/zh-Hans/localization.md)。

## 默认构建行为

直接运行 `make`（或 `make all`）会确定性地构建并启动验证现代 Release AAPCS ROM —
它绝不依赖、构建或解析任何 `tools/agbcc` 可执行文件或库：

```bash
make                # equivalent to: make all
```

生成的 GNUmakefile 会在每种已配置方案中严格保持这一不变量。由于自动游玩规划器仅限
debug 模式，`./configure --enable-autoplay-planner && make` 会刻意快速失败，
而不会静默改写默认目标。请显式构建该持久化配置：

```bash
make expansion-modern-boot-check MODERN_CONFIG=debug
```

等价的显式调用方式为：

```bash
make expansion-modern-toolchain-check
make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
```

清理构建产物请运行 `make clean`（如希望跳过耗时的战斗动画压缩产物，可使用
`make clean_fast`）。

## 贡献者路线

| 我想要…… | 前往文档 |
| --- | --- |
| 使用本模板创建自己的游戏或改版项目 | [`docs/zh-Hans/quickstart.md`](docs/zh-Hans/quickstart.md#使用本模板仓库创建自己的项目), [`docs/project_selection.md`](docs/project_selection.md) |
| 编写游戏数据（角色、职业、道具、章节） | [`docs/zh-Hans/generated_data_tutorial.md`](docs/zh-Hans/generated_data_tutorial.md) |
| 启用或扩展带类型的入门内容与机制示例 | [`docs/zh-Hans/starter_features.md`](docs/zh-Hans/starter_features.md) |
| 编写扩展 UI 文本或语言目录 | [`docs/zh-Hans/localization.md`](docs/zh-Hans/localization.md) |
| 在现代框架下编写或修改 C 运行时代码 | [`docs/zh-Hans/architecture.md`](docs/zh-Hans/architecture.md), [`docs/zh-Hans/quickstart.md`](docs/zh-Hans/quickstart.md) |
| 调试构建或排查运行时行为 | [`docs/zh-Hans/debugtools.md`](docs/zh-Hans/debugtools.md), `tools/gba-playtest/README.md` |
| 追踪或移植来自官方上游反编译的变更 | [`docs/upstream-porting.md`](docs/upstream-porting.md) |
| 执行与原版 ROM 字节一致的反编译匹配 | [`docs/zh-Hans/archival-decomp.md`](docs/zh-Hans/archival-decomp.md) |

完整贡献流程（环境准备、快速检查、完整门槛、PR 证据记录）详见
[`docs/zh-Hans/CONTRIBUTING.md`](docs/zh-Hans/CONTRIBUTING.md)。

纯仓库内的完整工作流为：quickstart → configure → 编写 JSON/数据与语言目录 →
构建 → 运行主机与 ROM 检查 → 使用有界调试工具与 libmGBA 场景测试套件排查问题。
项目 Wiki 仅作为可选导航门户，上述流程并不依赖 Wiki。

## 基于本框架构建的项目

基于 `fireemblem8-expansion` 构建的项目汇总于
**[基于 Fire Emblem 8 Expansion 构建的项目列表](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-ZH)**
Wiki 页面，当前收录内置示例战役
**[《古拉德复兴录》(Restoration of Grado)](examples/restoration-of-grado/README.md)**。

如果你基于本框架制作了游戏、战役或工具，非常欢迎向 `docs/i18n/wiki_portal.json`
提交 Pull Request 或创建
[GitHub Issue](https://github.com/laqieer/fireemblem8-expansion/issues/new/choose)，
将你的项目加入该 Wiki 列表。

## 支持、兼容性与治理

- **支持范围**：[`docs/zh-Hans/framework-support.md`](docs/zh-Hans/framework-support.md)
- **架构概览**：[`docs/zh-Hans/architecture.md`](docs/zh-Hans/architecture.md)
- **贡献、安全与版权治理**：[`docs/zh-Hans/project-governance.md`](docs/zh-Hans/project-governance.md)
- **Issue 关闭与审查策略**：[`docs/zh-Hans/issue-resolution-policy.md`](docs/zh-Hans/issue-resolution-policy.md)
- **多语言 README / 文档 / Wiki 同步机制**：[`docs/zh-Hans/multilingual_docs.md`](docs/zh-Hans/multilingual_docs.md)

## 历史参考上游 `[historical upstream]`

以下链接追踪本扩展框架所派生的原始反编译项目，仅作为来源与致谢上下文，
不作为本仓库的权威说明 — 参见
[`docs/zh-Hans/project-governance.md`](docs/zh-Hans/project-governance.md#致谢与下游上下文)。

[![Code](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_code_percent&label=Code)](https://decomp.dev/laqieer/fireemblem8u/us)
[![Data](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_data_percent&label=Data)](https://decomp.dev/laqieer/fireemblem8u/us)
[![Functions](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_functions_percent&label=Functions)](https://decomp.dev/laqieer/fireemblem8u/us)

[Upstream wiki](https://github.com/laqieer/fireemblem8u/wiki) · [FE Decomp Portal](https://laqieer.github.io/fe-decomp-portal/) · [decomp.dev](https://decomp.dev/laqieer/fireemblem8u/us)
