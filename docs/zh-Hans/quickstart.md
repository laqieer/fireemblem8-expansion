# Fire Emblem 8U 快速开始

🌐 [English](../quickstart.md) | [日本語](../ja/quickstart.md) | **简体中文**

> 属于[文档索引](README.md)的一部分。本文档同时涵盖受支持的现代框架（默认）与
> 归档 agbcc 路径（`--legacy`）的环境搭建指南 — 完整受支持主机/工具链/构建目标矩阵见
> [`framework-support.md`](framework-support.md)，手动归档环境配置及反编译工作流详见
> [`archival-decomp.md`](archival-decomp.md)。

使用仓库内置的 `scripts/quickstart.sh` 助手脚本，一条命令即可获得可工作的 ROM 改版开发构建环境。
若运行在不受自动安装支持的包管理器环境中，请参阅下文“故障排查”中的“不支持的发行版”，或查阅
[`framework-support.md`](framework-support.md) 了解哪些主机支持自动安装与 CI 持续验证。

## 先决条件

- _（可选）_ 一份合法获取的 **Fire Emblem: The Sacred Stones (USA)** ROM。
  构建过程**不需要**该文件，仅在使用 `asmdiff.sh` 进行反汇编对比时才会用到。
  如已准备，请将其放在仓库根目录命名为 `baserom.gba`，或通过
  `--rom /path/to/rom.gba`（或环境变量 `FIREEMBLEM8U_ROM=/path/to/rom.gba`）指定。
- 拥有 sudo/管理员权限的 Ubuntu/WSL (apt)、Arch Linux/pacman 或 macOS/Homebrew。
  脚本仅针对这些包管理器自动安装依赖；其他环境仍可手动安装后运行。
- 约 2.5 GB 可用磁盘空间，首次完整构建最长约需 15 分钟。

## 使用本模板仓库创建自己的项目

`laqieer/fireemblem8-expansion` 已设置为 **GitHub 模板仓库**。如果你希望构建自己的
《火焰之纹章：圣魔之光石》改版、原创战役或机制作品，请从模板创建独立仓库，
而无需 Fork（仅在向 `fireemblem8-expansion` 反馈贡献代码时才需要 Fork — 参见
[`CONTRIBUTING.md`](CONTRIBUTING.md)）：

> **实验性预览：** 如果你希望使用更轻量的独立游戏作者模板（不含框架研发测试套件、
> 归档 `agbcc` 工具、Git 子模块与内置示例战役），也可以试用
> [`fireemblem8-starter`](https://github.com/laqieer/fireemblem8-starter)
> （**实验性预览**）。

1. **创建你的项目仓库：**
   - **GitHub 网页端：** 打开
     **[Use this template](https://github.com/laqieer/fireemblem8-expansion/generate)**
     （或在 GitHub 仓库页点击 **Use this template → Create a new repository**），
     选择归属账号和仓库名，然后连同子模块一起克隆：
     ```bash
     git clone --recurse-submodules <your-repo-url>
     cd <your-repo-dir>
     ```
   - **GitHub CLI (`gh`)：** 一条命令创建并克隆，随后初始化子模块（如需私有仓库，
     可将 `--public` 替换为 `--private`）：
     ```bash
     gh repo create my-fe8-project --template laqieer/fireemblem8-expansion --public --clone
     cd my-fe8-project
     git submodule update --init --recursive
     ```
2. **验证基线构建：** 运行下文“一键安装与构建”中的 `./scripts/quickstart.sh`，
   自动安装现代工具链与 libmGBA，确认初始 ROM 能正常编译并通过启动验证。
3. **设置项目身份与存档兼容性：** 编辑 `config.mk`，修改 `EXPANSION_ROM_TITLE`、
   `EXPANSION_ROM_GAME_CODE`、`EXPANSION_ROM_MAKER_CODE`、`EXPANSION_ROM_REVISION`
   及 `EXPANSION_VERSION_*`。如果项目调整了存档结构体布局或标志位/数据块语义，
   请递增 `EXPANSION_SAVE_COMPAT_EPOCH`，确保来自其他构建的存档被安全识别而非误读
   （参见 [`../config_identity.md`](../config_identity.md) 与
   [`../save_format.md`](../save_format.md)）。可选功能开关、道具 ID 上限、
   ROM 容量（启用除英语外的真实语言时需使用 `32M`）与语言选项可通过 `./configure` 持久化。
4. **选择项目源码组织方式：**
   - *直接修改仓库源码：* 直接在模板生成的仓库中编辑 `src/data/*.json`、`texts/`、
     `texts/expansion/`、`assets/` 与 `src/`。
   - *使用隔离的 `FE8_PROJECT` 配置：* 保持框架核心文件不变，将你替换的数据表、
     C 提供方、文本目录、字体与资源放置在 `examples/<name>/` 下并编写
     `examples/<name>/project.mk`，通过 `make FE8_PROJECT=<name>` 或
     `./configure --with-project=<name>` 构建
     （参见 [`../project_selection.md`](../project_selection.md) 及内置示例
     [`../../examples/restoration-of-grado/README.md`](../../examples/restoration-of-grado/README.md)）。
5. **保持干净的仓库历史并按需同步框架更新：**
   - 切勿提交受版权保护的 ROM、ELF、SRAM 存档、即时存档、补丁或生成的
     `.lz`/`.4bpp`/`.8bpp`/`.gbapal` 产物 — 可通过
     `python3 scripts/artifact_guard.py --revision HEAD` 校验。
   - 由于模板仓库以全新的单提交历史起步，若日后希望拉取框架上游改进，可添加远程分支并
     按需 cherry-pick 或合并：
     ```bash
     git remote add framework https://github.com/laqieer/fireemblem8-expansion.git
     git fetch framework
     ```
   - 项目成型后，欢迎将其添加到
     **[基于 Fire Emblem 8 Expansion 构建的项目列表](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-ZH)**。

## 一键安装与构建

在仓库根目录执行：

```bash
./scripts/quickstart.sh [--rom /path/to/baserom.gba] [--legacy] [--refresh-agbcc]
```

默认情况下（不带 `--legacy`），脚本执行以下步骤 — **此路径绝不安装或调用任何形式的 agbcc**：

1. 若提供了 `--rom` 路径（或 `FIREEMBLEM8U_ROM`），则复制为 `baserom.gba`。缺少该 ROM 完全没问题 — 它是可选的，并非构建必需。
2. 自动检测包管理器（`apt`、`pacman` 或 `brew`），仅安装尚未就绪的依赖：
   - 工具链（`arm-none-eabi-binutils`、`arm-none-eabi-gcc` 与 newlib 头文件；macOS 上为官方 Arm cask）
   - ARM 调试器（apt 为 `gdb-multiarch`，pacman/Homebrew 为 `arm-none-eabi-gdb`）
   - libmGBA 自动化测试后端与 GDB 服务器前端（apt 为 `libmgba-dev` 与 `mgba-sdl`，pacman/Homebrew 为 `mgba`）
   - `pkg-config` / `pkgconf`
   - `libpng`
   - `python3`, `pip3`, `numpy`, `pillow`
3. 拉取子模块（`git submodule update --init --recursive`）。FE6 SIO 联机载荷通过 [mgfembp](https://github.com/StanHash/mgfembp) 子模块以现代 GCC 从源码编译 — 此路径不拉取也不构建任何 agbcc 变体。
4. 通过 `./build_tools.sh` 编译辅助工具。
5. 探测 `arm-none-eabi-gdb` 或 `gdb-multiarch`，运行 `make expansion-modern-toolchain-check`，随后运行 `make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs -j"${jobs}"`（依次按 `nproc`、`sysctl -n hw.logicalcpu` 或 1 确定并行度），完成完整现代目标文件/ELF/ROM 构建链路并校验全部三个启动检查点（第 0/60/120 帧）。

成功后会看到如下输出：

```
[✓] Modern build complete: /path/to/fireemblem8-expansion/build/expansion-modern/release/aapcs/fireemblem8.gba
```

## 持久化功能配置（GNU Autotools）

使用已提交默认配置时无需额外配置步骤。若希望持久化功能与语言选项而不必反复输入长 Make 命令，
请运行仓库内置的 Autoconf `configure` 脚本，再按常规方式构建：

```bash
./configure \
    --enable-mechanics-hooks \
    --enable-mechanics-sample \
    --enable-danger-overlay-menu
make
```

内置入门内容示例还需要同时指定其带类型道具上限依赖：

```bash
./configure \
    --enable-mechanics-hooks \
    --enable-starter-content \
    --with-item-id-cap=0xCE
make
```

生产级 CJK 配置可选择启用语言与所需的 ROM 容量：

```bash
./configure \
    --with-enabled-locales=en,ja,zh-Hans \
    --with-default-locale=ja \
    --with-rom-size=32M
make
```

执行 `./configure --help` 可查看所有受支持选项。配置会在写入任何文件前完成全量校验；
非法的开关依赖、语言组合、道具上限、ROM 体积或文本偏移均会立即报错终止。
生成的 `config.autotools.mk`、`GNUmakefile`、`config.status` 与 `config.log` 均为
Git 忽略的工作树文件，`make distclean` 会将其与常规构建产物一并清理。专用 ROM/资源构建规则
仍保存在已提交的 Makefile 中，因此现有的直接 `make VAR=value` 命令与默认裸 `make` 行为保持不变。

直接执行 `make` 或 `make all` 始终选择现代 Release 目标，即使配置了 `--enable-autoplay-planner`
也是如此。因为该持久化规划器开关仅限 debug 模式，此时裸 Make 会给出明确提示并快速失败，
而不会静默切换配置。请使用 `make expansion-modern-boot-check MODERN_CONFIG=debug` 显式构建；
若显式要求构建启用了规划器的 Release 版，也会在编译前直接报错。

## 安装完成后：配置、编写、测试与调试

1. 保持受支持的链接 ABI 为 `MODERN_ABI=aapcs`；日常开发可选 `MODERN_CONFIG=debug`，
   默认发布路径使用 `release`。
2. 持久化语言/入门特性选择通过 `./configure` 配置，高级身份设置或单次构建则遵循
   [`../config_identity.md`](../config_identity.md)、
   [`starter_features.md`](starter_features.md) 与
   [`localization.md`](localization.md) 使用 `config.mk` 或直接 `make` 覆盖。
   非法语言/开关/依赖组合会在编译前立即报错。
3. 在 `src/data/` 下编写带类型游戏数据，在 `texts/expansion/` 下编写扩展 UI 文本；
   切勿手改 `build/generated/` 下的生成产物。具体操作见
   [`generated_data_tutorial.md`](generated_data_tutorial.md)。
4. 运行 [`CONTRIBUTING.md`](CONTRIBUTING.md) 中的主机快速检查，
   然后同时执行 debug 与 release 的 `expansion-modern-linker-check` 门禁，
   覆盖运行时、存档、内存预算、偏移链接、入门特性与本地化验证。
5. 使用 [`debugtools.md`](debugtools.md) 与
   [`gba-playtest.md`](gba-playtest.md) 中的场景测试套件
   定位问题。当需要寄存器、调用栈、符号、内存或控制流证据时，使用 `arm-none-eabi-gdb`
   （首选）或 `gdb-multiarch`。

### 通过 mGBA 模拟器使用 ARM GDB

交叉编译生成的 GBA 产物无法直接在宿主机运行。请使用以下命令验证完整调试链路：

```bash
make expansion-modern-gdb-smoke
```

该目标会构建现代 debug ELF/ROM，在默认本地端口 `2345` 无头启动 `mgba --gdb`，加载 ELF 符号并挂载
ARM GDB，读取 ARM 寄存器，设置并命中符号断点 `AgbMain`，输出调用栈回溯，随后断开连接并清理临时
ROM/存档目录。仅检查调试器版本号不能作为调试链路有效的证据。

### 归档 `--legacy` 路径

传入 `--legacy`（或隐含启用该路径的 `--refresh-agbcc`）可改为构建基于 agbcc 的归档版
`fireemblem8.gba` — 此路径仅用于字节一致反编译匹配（参见 `CONTRIBUTING.md`），
不属于默认或受支持的发布构建。传入 `--legacy` 时，脚本会额外执行：

1. 检查 `tools/agbcc/bin/agbcc` 是否已存在。存在则直接复用；否则在 `.deps/agbcc`（已被 git 忽略）中克隆并编译 [`pret/agbcc`](https://github.com/pret/agbcc) 并安装到 `tools/agbcc`，随时可通过 `--refresh-agbcc` 强制刷新。
2. 执行 `make legacy -j"${jobs}"`（显式且语义清晰的归档别名 — 等价于原有的 `make fireemblem8.gba -j"${jobs}"`）以生成 `fireemblem8.gba`，替代现代启动检查。裸 `make`/`make all` 始终无条件构建现代 Release 路径（issue #15），不存在任何环境变量或 `make` 命令行变量能将其重定向为归档构建，因此 quickstart 直接调用 `legacy` 目标。首次归档构建还会拉取并编译 mgfembp 专用的 agbcc 变体（`010110-ThumbPatch`）以完成 FE6 SIO 子构建，这仅发生在归档路径中。

成功后会看到如下输出：

```
[✓] Legacy build complete: /path/to/fireemblem8-expansion/fireemblem8.gba
```

## 故障排查

- **缺少 ROM** – `baserom.gba` 为可选项，没有它也能正常构建。仅在需要使用 `asmdiff.sh` 时
  才提供 `--rom /path/to/rom.gba`（或 `FIREEMBLEM8U_ROM=/path/to/rom.gba`）。
- **无 sudo/root 权限** – apt/pacman 安装需要管理员权限。缺少 sudo 时脚本会停止并提示你
  手动安装依赖；Homebrew 安装无需 sudo。
- **不支持的发行版** – 手动安装所需工具（`arm-none-eabi` 工具链与 GDB、libmGBA、pkg-config、
  libpng、python3、pip、numpy、pillow）后再重新运行脚本；一旦工具位于 PATH 中，脚本会自动跳过包安装。
- **缺少调试器** – Ubuntu/WSL 请安装 `gdb-multiarch`，Arch/Homebrew 请安装 `arm-none-eabi-gdb`。
  若两种调试器均无法切换 ARM 架构，quickstart 会给出可操作的报错。
- **缺少模拟器 GDB 服务器** – Ubuntu/WSL 请安装 `mgba-sdl`，Arch/Homebrew 请安装 `mgba`。
  默认 quickstart 要求 `mgba --gdb`；可使用 `make expansion-modern-gdb-smoke` 验证实时远程调试链路。
- **已安装工具链** – 脚本会自动检测 `arm-none-eabi-*` 可执行文件并跳过重复安装。`--legacy` 模式下也会复用已有 `tools/agbcc`；如需全新编译，运行 `./scripts/quickstart.sh --legacy --refresh-agbcc`。
- **Arch 软件源数据库过期** – 脚本绝不执行部分 `pacman` 升级。请先完成完整的
  `sudo pacman --sync --refresh --sysupgrade`，再重新运行脚本。
- **重新构建较慢** – 后续增量构建会快得多。现代路径增量构建可手动运行
  `make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs -j4`
  （或选用合适的并行数），或者直接运行等价的 `make -j4`/`make all -j4`（现已成为默认 Release 路径）；
  `--legacy` 重新构建则显式使用 `make legacy -j4`（或原有 `make fireemblem8.gba -j4`）。

脚本完成后，即可用你喜欢的模拟器打开输出的 ROM 路径，或立即开始修改源码。

## 现代 GCC 仅编译目标文件子集

现代引导流程会将一组经验证的 C 文件（请对当前工作树运行 `make print-MODERN_COHORT_C_OBJECTS`
以获取真实数量，切勿轻信文档中写死的数字）以及少量固定手写汇编文件（下文具名）编译为 ARM 可重定位目标文件。
该子集目标本身**不会**链接 ELF 或 ROM — 后文介绍的完整现代链路
（`expansion-modern-elf` → `expansion-modern-rom` → `expansion-modern-boot-check`）
才是默认 quickstart 构建并启动验证的受支持 Release ROM，并已取代旧版 ROM 成为默认/受支持产出；
`--legacy` 仍为归档/反编译工作保留。裸 `make`/`make all`（issue #15）无需 quickstart 脚本、
也绝不依赖或解析 `tools/agbcc` 可执行文件或库，直接构建并启动验证同一现代 Release ROM；
进入归档路径则显式调用 `make legacy`（等价于原有 `make fireemblem8.gba`）。现代版的 `ap.o`、
存档目标文件（`bmsave-misc.o`、`bmsave-gmap.o`、`bmsave-lib.o`、`bmsave.o`、`bmsave-xmap.o`）、
运输队/容器目标文件（为闭合存档依赖而定义 `ClearSupplyItems` 与 `GetConvoyItemArray`，但其本身并非
存档目标文件的 `bmcontainer.o`）、Proc 调度器目标文件（`proc.o`）、硬件/输入目标文件
（调用 `proc.o` 中 `Proc_Start` 的 `hardware.o`）以及定义 `AgbMain` 的目标文件，*在该目标下*均属于
仅编译：`expansion-modern-cohort` 本身绝不链接 ELF 或 ROM，因此运行该目标时它们不会被链接或执行。
但这并不等于它们永不被链接 — 子集 C 源码是 `MODERN_ALL_C_SOURCES` 的严格子集，且子集目标与全量/
链接目标共享同一隔离输出树 `build/expansion-modern/<config>/<abi>/`，因此特定
`MODERN_CONFIG`/`MODERN_ABI` 下已编译的子集目标文件在随后以匹配 `MODERN_CONFIG` 与
`MODERN_ABI=aapcs`（链接目标唯一接受的 ABI）运行 `expansion-modern-elf`/`-rom`/`-boot-check`
时会被直接复用而无需重新编译 — 也就是说，完整链路运行时这些目标文件正是被链接进现代 AAPCS ROM
并实际运行的目标文件。`proc.o` 与 `hardware.o` 既非存档也非容器目标，它们仅闭合子集内部的
Proc 与按键/VBlank 依赖，单独并不宣称 OAM、软重启、回调、ABI、SRAM、EWRAM 覆盖区或其他运行时就绪。
跨 ABI 布局探针覆盖了世界地图存档结构体，但同样不宣称回调、ABI、SRAM、EWRAM 覆盖区或存档持久化就绪。

该子集还会汇编禁止反编译的手写文件（参见 `CONTRIBUTING.md`）：`libagbsyscall.o` 是一组自包含的
BIOS SWI 跳板（`SoftReset`、`SoundBiasReset`、`SoundBiasSet` 等），而 `arm.o` 与 `arm_call.o`
则是紧耦合的 ARM/Thumb 互操作对 — `arm_call.o` 的 Thumb 跳板直接跳转至 `arm.o` 中的 ARM 函数，
因此必须成对纳入。加入后闭合了此前 17 个子集未满足符号（debug/aapcs 未满足集合由 139 变为 131，
包括 `ClearOAMBuffer`、`SoftReset`、`SoundBiasReset` 与 `SoundBiasSet`），同时暴露出 9 个
由 `arm.o` 引用但未定义的 IWRAM/ROM 全局数据符号：`gBmMapTerrain`、`gBmMapUnit`、
`gMovMapFillStPool1`、`gMovMapFillStPool2`、`gMovMapFillState`、`gMsgHuffmanTable`、
`gMsgHuffmanTableRoot`、`gWorkingBmMap` 与 `gWorkingTerrainMoveCosts`。`arm.s` 导出的 13 个函数
在 `include/functions.h` 中尚未补全类型声明（大多仍为占位注释 `// ??? Name(???);`）；本次子集纳入
仅按原样汇编手写源码，不对其导出函数补全类型，也不宣称链接、启动或运行时就绪。

请安装 GCC、binutils、newlib 头文件及 ARM 调试器。Ubuntu/WSL 下的包名为
`gcc-arm-none-eabi`、`binutils-arm-none-eabi`、`libnewlib-arm-none-eabi` 及 `gdb-multiarch`；
Arch 下为 `arm-none-eabi-gcc`、`arm-none-eabi-binutils`、`arm-none-eabi-newlib` 与 `arm-none-eabi-gdb`；
macOS 下使用官方 Homebrew cask `gcc-arm-embedded` 及 `arm-none-eabi-gdb`：

```bash
brew install --cask gcc-arm-embedded
brew install arm-none-eabi-gdb
```

请勿对该子集使用 Homebrew core 中的 `arm-none-eabi-gcc` formula：它在编译配置时未包含目标头文件。
若此前已安装并位于查找优先级前列，请运行 `brew uninstall arm-none-eabi-gcc`，安装上述 cask，
然后重新运行 quickstart。脚本会在安装后同时校验 `<stdlib.h>` 与 `global.h`。

默认使用现有 `PREFIX`（默认 `arm-none-eabi-`）指定的系统工具链。Ubuntu 下的 `/usr/include/newlib`
存在时会自动探测，因此 apt 用户可直接执行：

```bash
make expansion-modern-toolchain-check
make expansion-modern-cohort
```

产物隔离输出至 `build/expansion-modern/<config>/<abi>/`（C 目标位于 `src/` 下，手写汇编目标按各自源码
目录位于 `src/` 与 `asm/` 下），每个子集源文件对应一对 `.o`/`.d`；请在当前工作树运行
`make print-MODERN_COHORT_C_OBJECTS`、`make print-MODERN_COHORT_ASM_OBJECTS` 与
`make print-MODERN_COHORT_OBJECTS` 复现当前 C、汇编与总计数量，切勿信赖文档静态数值。
可选 `MODERN_CONFIG=debug`（`-Og -g`，默认）或 `MODERN_CONFIG=release`（`-O2 -g0 -DNDEBUG`）。
可选 `MODERN_ABI=aapcs`（GCC 默认 ABI，也是链接产出唯一受支持的选择）或 `MODERN_ABI=apcs-gnu`
（仅限编译态结构体布局对比，与 EABI5 运行时库不兼容）。语言标准保持 `-std=gnu11`，仅出于让普通
（非 static）`inline` 定义继续像旧版 agbcc 那样生成外部符号的目的才额外启用 `-fgnu89-inline`，
并非全面切换至 GNU89 语言模式。

若使用解压版/本地工具链，请通过通用变量覆盖而不要修改 Makefile，且支持包含空格的路径：

```bash
make expansion-modern-cohort \
  MODERN_TOOLCHAIN_ROOT="/path with spaces/toolchain/usr" \
  MODERN_BINUTILS_DIR="/path with spaces/binutils" \
  MODERN_NEWLIB_INCLUDE="/path with spaces/newlib"
```

`MODERN_BINUTILS_DIR` 会以 `-B<dir>/` 传给 GCC；当 GCC 本身已能找到目标头文件时
`MODERN_NEWLIB_INCLUDE` 为可选项。`MODERN_CC` 与 `MODERN_OBJDUMP` 支持直接覆写可执行文件路径。
运行 `make expansion-modern-clean` 仅删除 `build/expansion-modern`（由于两者共享隔离输出树，
下文的全量源码产物也会一并清理）。

### 全量源码现代编译目标

`expansion-modern-all` 将当前全部受支持的编译单元 — 所有权威 C 文件（包含生成的 `src/msg_data.c`
在内的常规 `src/*.c` 源码，以及 `src/data/**` 下需预处理的数据文件；运行
`make print-MODERN_ALL_C_OBJECTS` 与 `make print-MODERN_ALL_DATA_OBJECTS` 获取当前拆分）以及与快速子集
相同的手写汇编文件（`make print-MODERN_ALL_ASM_OBJECTS`） — 全部编译为可重定位目标文件。
与 `expansion-modern-cohort` 一样，它不链接 ELF 或现代 ROM。`expansion-modern-cohort` 仍是聚焦
依赖闭包的快速默认迁移目标，而 `expansion-modern-all` 用于随着源码树演进证明全部受支持源码在现代
GCC 下始终可顺利编译。

```bash
make expansion-modern-toolchain-check
make expansion-modern-all
```

产物同样输出在 `build/expansion-modern/<config>/<abi>/` 隔离树中（因快速子集的 C 源码是完整
`MODERN_ALL_C_SOURCES` 的严格子集，已由 `expansion-modern-cohort` 编译的对象不会重复编译），每个源码
生成一对 `.o`/主 `.d` 文件；运行 `make print-MODERN_ALL_OBJECTS` 复现当前总数。上述 `MODERN_CONFIG`、
`MODERN_ABI` 及工具链变量覆盖规则完全适用。

`src/data/**` 下的数据文件内嵌了现代 GCC 无法直接解析的 `INCBIN_U8`/`INCBIN_U16` 二进制与图像资源，
每个文件分两步编译：先由 `tools/preproc` 将 `INCBIN_*` 宏展开为中间文件 `<name>.pre.c`
（同时保持 `#include` 指令不变），再由现代 GCC 启用自身 `-MMD`/`-MP` 头文件追踪进行编译。
由于纯 `expansion-modern-all` 请求会继承用于跳过旧版依赖机制的隐式 `NODEP=1` 抑制，它不会按 `NODEP`
关闭自身的资源依赖追踪 — 否则会静默破坏现代构建的 INCBIN 增量重建检测。同时指定直接归档非 C 目标的
混合请求会刻意保留该目标的 scaninc 新鲜度。相应地，对于每个数据 C 源码，`tools/scaninc` 会对原始未
预处理文件扫描一次并生成确定性的 `<name>.assets.d`，声明 `<name>.pre.c` 的真实前置依赖（`<name>.c`
加上扫描到的所有 `INCBIN_*`/`#include` 路径）；普通（非数据）C 源码则通过 GCC 自身的 `cpp -MM -MG`
（“假定缺失头文件为待生成文件”）并行生成 `<name>.headers.d`，因为 scaninc 的 `#include` 扫描会静默
忽略磁盘上尚未存在的文件，从而完全无法发现尚未生成的头文件（例如来自 `json_data_rules.mk` 的 JSON
派生头文件）。`.assets.d` 与 `.headers.d` 均直接通过 `include`（而非 `$(wildcard ...)`）引入，
借助 GNU Make“重制被包含的 makefile 并重启”的语义，任何缺失的生成资源或头文件都会在首次执行、
无需任何预构建的情况下，于 `.pre.c`/`.o` 配方运行之前作为普通前置依赖自动完成生成（因该 `Makefile` 会 `include`
`modern.mk`，所以通过顶层 `Makefile` 中既有生成/压缩规则在同一次调用内完成）。部分被引用资源（如 `.4bpp.lz`
图像）本身即由这些规则根据入库的未压缩源码生成。若数据或普通 C 源码引用了既无对应文件也无生成规则的
目标，GNU Make 仍会立即抛出清晰的 “No rule to make target” 错误并指出缺失资源或头文件。
此目标仍只产出可重定位目标文件，从不链接 ELF 或 ROM。`MODERN_ALL_C_SOURCES`、
`MODERN_ALL_DATA_C_SOURCES` 与 `MODERN_ALL_ASM_SOURCES`（与 `MODERN_COHORT_ASM_SOURCES` 相互独立，
覆写其一不会清空另一方）默认覆盖完整受支持源码集，并支持与子集变量相同的覆写方式。

### 现代扩展 ELF 目标

`expansion-modern-elf` 使用全部现代目标文件（在当前工作树运行 `make print-MODERN_ALL_OBJECTS` 复现总数）
及现代运行时库（`-lc -lnosys -lgcc`）链接出完整现代 ELF，不依赖任何 agbcc 库。
结构清晰的面向段链接脚本 `linker/expansion.ld` 负责管理 ROM、IWRAM、持久 EWRAM 与互斥 EWRAM 覆盖区；
持久 EWRAM 紧随最大覆盖区之后排布，链接器断言会拦截孤立段、段重叠及内存溢出。

```bash
make expansion-modern-elf MODERN_CONFIG=debug MODERN_ABI=aapcs
```

产物位于 `build/expansion-modern/<config>/<abi>/` 下：
- `fireemblem8.elf` — 链接完成的现代 ELF（入口 `Init` 位于 `0x08000000`）
- `fireemblem8.map` — 链接器映射表
- `link/` — 确定性目标文件列表与链接参数印记

该目标在配方执行时根据已配置的 `MODERN_CC` 自动查找现代 `libgcc.a`、`libc.a` 与 `libnosys.a` 路径；
若自动查找失败，可通过 `MODERN_NEWLIB_LIB` 指定具体 newlib 库目录。`MODERN_LD` 默认为 `$(PREFIX)ld`
或 `$(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)ld`。

FE6 SIO 多卡联机引导载荷使用现代 GCC 从 `mgfembp` 子模块源码编译（`expansion-modern-mgfembp`）。
受编译器与优化差异影响，现代二进制在设计上与历史 SHA 不同，但主程序启动行为已经过验证。
由于尚无自动化多卡联机测试，SIO 联机线协议时序仍作为已记录的残余风险保留。经由 mgfembp 自身构建系统
的旧版归档路径仍可单独产出原版字节一致二进制。

ELF 目标本身即证明完整链接零未定义符号；运行时行为验证请使用下文 ROM/运行时目标。

**IWRAM 符号固定排布**：八个性能关键符号（`ReadSramFast`、`VerifySramFast`、`gSoundInfo`、
`gMPlayJumpTable`、`gCgbChans`、`gMPlayMemAccArea`、`SoundMainRAM_Buffer`、`gText_GoldBox`）
通过逐符号 BSS 段固定在原版精确的 IWRAM 偏移处。需要此处理的源文件均启用 `-fdata-sections`，
以便现代 GCC 生成具名的 `.bss.<symbol>` 段供链接脚本固定排布。当前启用该覆写的权威源文件列表位于
`modern.mk` 的“IWRAM-placed symbols need per-symbol BSS sections”代码块，随着更多符号移入 IWRAM
会持续扩展；请直接检索该文件中的 `-fdata-sections`（例如 `grep -n -- '-fdata-sections' modern.mk`），
切勿依赖此处固定列举。所有经预处理的资源/数据 C 编译均使用 `-fno-toplevel-reorder`。这些源码仍保留
刻意的声明顺序与字节相邻契约：难度菜单调色板横跨相邻符号，而章节标题/存档槽调色板区块还要求显式
2 字节符号对齐以防止现代 GCC 在逻辑调色板表中插入填充字节；违反任一契约都会导致调色板拷贝读取无关字节
（issue #19）。固定战斗动画表目标在 `linker/expansion.ld` 中同样按文件名基名选取，因为 `EXCLUDE_FILE`
匹配输入基名，而现代目标文件位于构建根目录之下。偏移布局校验器会将表头与数组固定在原版
`0x08C00000`/`0x08EE0000`/`0x08EF8000` 地址。

`src/banim-ekrbattle.o` 同样启用 `-fno-toplevel-reorder`：其覆盖区 EWRAM 缓冲区存在运行时跨符号偏移契约
（`gBanimOaml + 0x5800`、`gBanimScrLeft + 0x2A00` 及四个相邻 `0x1000` 图像缓冲区）。若翻转声明顺序，
战斗开场精灵转换会越界覆盖栈缓冲区并触发未定义指令异常。偏移布局校验器会在基准 ELF 与偏移 ELF 中同时检查
这些相对跨度。

部队表（Unit List）的排序、瓦片图、文本、翻页与图标缓冲区构成一个有序覆盖区。现代构建将它们发射至
带编号的 `ewram_overlay_0.unitlist.*` 子段中，链接器在 overlay 0 其余内容之前按名称排序放置；校验器会
检查 `gSortedUnitsBuf` 到 `gUnitlistscreen_9` 的完整跨度链。现代设置菜单新增的 Language 行是第 14 项，
其双行瓦片绘制起于 BG 第 31 行，因此图标与文本绘制会显式将第二行瓦片回绕至第 0 行，避免写穿 32x32
瓦片图缓冲。Language 行在启用不超过 4 种语言时直接同行内联切换（精简语言标签共享同一数值行）；超过 4 种
语言时显示前 3 项加 `More`，仅当选中 `More` 时打开剩余语言子菜单。子菜单激活期间保留设置界面标题栏并
隐藏原菜单指针/卷轴精灵，退出回调会在清理后重绘 6 个可见行与帮助文本。

`UnpackUiFrameBuffered()` 会将 UI 边框图像解压至以 `gFadeComponentStep` 结尾的临时缓冲区，
因此现代链接器将该符号紧放在 `gGenericBuffer` 与 `gOpAnimSt` 之后，并断言 `gMainCallback` 位于该范围之外。
若 GCC 将回调排在淡入淡出数组之前，关闭战斗预测时解压帧数据会将其覆写，导致每次确认攻击都表现为卡死。

`src/agb_sram.o` 单独启用 `-fno-toplevel-reorder -fno-reorder-functions`：`SetSramFastFunc()`
在运行时通过相邻函数地址相减来计算复制长度，把 `ReadSramFast_Core`/`VerifySramFast_Core` 复制进
IWRAM 临时缓冲；显式函数顺序标志保证了这一沿袭自 agbcc 的运行时长度计算始终安全。

### 现代 ROM 与确定性启动检查目标

`expansion-modern-rom` 将现代 ELF 转换为独立的 16 MiB 或 32 MiB GBA ROM 并校验其头部；
`expansion-modern-boot-check` 在该 ROM 上执行仓库现有的 behavior 策略自动化测试指纹，
证明在第 0/60/120 帧具备确定性运行推进（而不仅仅是链接成功）。

```bash
make expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs
make expansion-modern-boot-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs
make expansion-modern-linker-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-linker-check MODERN_CONFIG=release MODERN_ABI=aapcs
```

产物位于 `build/expansion-modern/<config>/<abi>/` 下：
- `fireemblem8.gba` — 经补齐与头部校验的平坦现代 ROM

`expansion-modern-rom` 使用与旧版 `%.gba` 规则相同的 `--strip-debug -O binary --pad-to 0x9000000 --gap-fill=0xff`
参数对 `$(MODERN_ELF)` 执行 objcopy，随后立即通过 `scripts/modernize/verify_rom_header.py` 校验精确的
16 MiB 体积、标题/游戏码/厂商码/固定字节以及由 `0xA0..0xBC` 重算得到的偏移 `0xBD` 校验和字节。
校验失败时会自动删除 ROM，避免静默复用陈旧无效镜像。`MODERN_OBJCOPY` 与 `MODERN_LD`/`MODERN_OBJDUMP`
并行解析（`$(PREFIX)objcopy` 或 `$(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)objcopy`），并可直接覆盖。

`expansion-modern-boot-check` 首先执行 `expansion-modern-boot-preflight`，确认
`tools/gba-playtest/scenarios/boot.json` 与 `tools/gba-playtest/fingerprints/boot.json` 存在且
libmGBA 后端可用（`gba_playtest.py backend-check`），若缺失则立即给出包含重跑命令的可操作报错，
避免晦涩的下游崩溃。随后构建 ROM 并对全部三个检查点（第 0/60/120 帧）执行
`gba_playtest.py verify --policy behavior`（绝不弱化为仅测第 0 帧）。因现代 ROM 不与旧版基线字节一致，
此处必须使用 `--policy behavior`（而非 `--policy exact-rom`）。该目标不对 ROM 字节一致性作任何宣称，
仅验证二者到达相同确定性运行态，因此 behavior 策略预期指纹省略未使用的 ROM 身份元数据。

配置 libmGBA 后端的方法与所有 `tools/gba-playtest` 使用方一致 — 编译器与库依赖见其自身文档。
`expansion-modern-linker-check` 在此基础上增加配置专属标题指纹、确定性内存预算漂移检查、
跨覆盖区保留重定位分析、裸地址扫描，以及在保持启动与战斗动画固定地址不变前提下的 `+0x40000`
地址偏移启动/标题运行测试。

## 测试员操作流程

[`TC-CORE-001`](../test-cases/core-framework.md#tc-core-001-modern-default-build-and-archival-split)
记录了受支持的现代默认构建流程、显式归档边界及其映射的语义工具链/链接器自动化验证。
