# 归档反编译匹配工作流

🌐 [English](../archival-decomp.md) | [日本語](../ja/archival-decomp.md) | **简体中文**

> ⚠️ **不适用于扩展框架发布。** 本文档完整描述的都是**归档 agbcc 路径**
> （`make legacy` / `make fireemblem8.gba`），仅保留用于对照原版
> *Fire Emblem: The Sacred Stones* (USA) ROM 开展逐字节反编译匹配工作。它不是
> 默认或受支持的构建路径 — 直接运行 `make`/`make all` 构建的是**现代 GCC/AAPCS 发布路径**
> （参见 [`README.zh-Hans.md`](../../README.zh-Hans.md) 与
> [`docs/zh-Hans/quickstart.md`](quickstart.md)）。若你希望在受支持框架中新增或修改
> 玩法与内容，请改为参阅 [`docs/zh-Hans/architecture.md`](architecture.md) 和
> [`docs/zh-Hans/generated_data_tutorial.md`](generated_data_tutorial.md)。
>
> 历史上的上游项目仓库及其 Wiki
> （[`fireemblem8u`](https://github.com/laqieer/fireemblem8u.git)、
> [`fireemblem8u/wiki`](https://github.com/laqieer/fireemblem8u/wiki)）仅作为
> `[historical upstream]` 背景信息 — 用于说明本代码库的起源与历史参考，而非本仓库的
> 事实来源。只有本仓库自身追踪维护的文档，包括本文档与
> [`docs/upstream-porting.md`](../upstream-porting.md)（权威上游差异追踪工具），
> 才对本代码库具有权威性。

## 何时使用此路径

仅当你的目标是对照原版 ROM 反汇编代码（`asm/`）实现逐字节匹配，或者需要处理本质上依赖
agbcc 精确代码生成的工具链组件（例如通过 `mgfembp` 子模块构建 FE6 SIO 联机载荷自身的
归档子构建）时，才使用 `make legacy`/`make fireemblem8.gba`。其余一切工作均应使用现代路径。

## 配置归档构建环境

1. 安装 [devkitPro](https://devkitpro.org/wiki/Getting_Started) 或
   [GNU Arm Embedded Toolchain](https://developer.arm.com/tools-and-software/open-source-software/developer-tools/gnu-toolchain/gnu-rm)。
   ```
   # for Ubuntu/WSL users
   apt install binutils-arm-none-eabi
   ```
2. 将 [agbcc](https://github.com/pret/agbcc) 安装到本项目中。
   ```
   cd /path/to/agbcc
   ./build.sh
   ./install.sh /path/to/fireemblem8u
   ```
3. 拉取子模块。FE6 SIO 联机载荷通过 [mgfembp](https://github.com/StanHash/mgfembp)
   子模块从源码构建（并非已提交的二进制块）；首次运行 `make legacy` 时还会为其自动拉取并
   编译专用的 agbcc 变体。
   ```
   cd /path/to/fireemblem8u
   git submodule update --init --recursive
   ```
4. 编译辅助工具。
   ```
   ./build_tools.sh
   ```
5. 构建归档 ROM（直接执行 `make`/`make all` 构建的是现代发布 ROM，因此必须显式指定归档路径）：
   ```
   make legacy
   ```
6. 成功执行 `make legacy` 后会生成 `fireemblem8.gba`。原先的全量源码/目标文件/ROM
   一致性哈希门禁已经移除：源码历史由 Git 记录，当本地拥有合法获取的 `baserom.gba` 时，
   `./asmdiff.sh` 仍是显式逐字节比对工具。

`./scripts/quickstart.sh --legacy` 可自动完成第 1 至 6 步；详见
[`docs/zh-Hans/quickstart.md`](quickstart.md#归档---legacy-路径)。

### 归档构建常见问题（FAQ）

Q: `fatal error: png.h: No such file or directory`

A: 请安装 [libpng](http://www.libpng.org/pub/png/libpng.html) 以编译 `tools/gbagfx`。

Q: `make: *** No rule to make target 'baserom.gba', needed by 'xxx'.  Stop.`

A: 当前代码树无需原版 ROM 即可构建，因此在最新检出版本上不应出现此报错。若你在较旧的提交上
遇到该问题，请先更新代码。

Q: `unrecognized option '--add-symbol'`

A: 请更新 devkitPro 或嵌入式工具链。详情请参阅 [此处说明](https://github.com/bminor/binutils-gdb/blob/3451a2d7a3501e9c3fc344cbc4950c495f30c16d/binutils/ChangeLog-2015#L120)。

Q: `.dep/src/xxx.d:2: *** missing separator.  Stop.`

A: 执行 `rm -rf .dep`，或者在已安装的情况下禁用 [VSCode 扩展：Makefile Tools](https://marketplace.visualstudio.com/items?itemName=ms-vscode.makefile-tools)。

若在配置环境时遇到困难，也可参考 [INSTALL.md](https://github.com/pret/pokeruby/blob/master/INSTALL.md) 与 [INSTALL.md](https://github.com/pret/pokeemerald/blob/master/INSTALL.md)。

若不想自行编译 agbcc 及其他工具，可查看 [remove_tools](https://github.com/laqieer/fireemblem8u/tree/remove_tools) 分支；该分支使用 Docker 简化环境搭建，按其 [README.md](https://github.com/laqieer/fireemblem8u/blob/remove_tools/README.md) 操作即可。

## 反编译指南

代码最初位于 `asm/` 目录下。反编译为 C 代码后，移入 `src/` 目录。此归档工作流的目标是
将剩余汇编代码全部反编译，并使其在 agbcc 编译下与原版逐字节一致。

`asm/` 中有一部分属于手写汇编，无法也不应当反编译。这些文件已经写好注释，无需进一步处理：
* `asm/crt0.s`
* `asm/libagbsyscall.s`
* `asm/libgcnmultiboot.s`
* `asm/m4a_1.s`
* `asm/m4a_3.s`

`asm/` 目录中其余 `.s` 文件均可作为反编译对象。

基本反编译流程如下：
* 从 `asm/` 中选择一个文件（例如 `asm/x.s`），并新建对应的 C 文件 `src/x.c`。
* 将 `asm/x.s` 中的第一个函数翻译成 C 代码写入 `src/x.c`。
* 运行 `make legacy`，并不断调整函数直至完全匹配。
* 整理代码并添加必要注释。
* 对每个函数重复上述过程，直到 `asm/x.s` 为空。

### 示例：反编译 `asm/cable_car.s`

#### 1. 创建 `src/cable_car.c`

```c
#include "global.h"
```

`global.h` 包含 GBA 编程所需的类型定义及公共声明。
它必须作为文件中的首个包含项，后续其他头文件都会假定已先包含该文件。

#### 2. 将其纳入 ROM

在 `ld_script.txt` 中添加 `src/cable_car.o`，将 `src/cable_car.c` 链接进 ROM：
```diff
         asm/battle_message.o(.text);
         asm/choose_party.o(.text);
+        src/cable_car.o(.text);
         asm/cable_car.o(.text);
         asm/roulette_util.o(.text);
```
不要删除 `asm/cable_car.o(.text)`。此阶段需要同时将 `src/cable_car.c` 和 `asm/cable_car.s` 留在 ROM 中。

#### 3. 将函数翻译为 C 代码

取出 `asm/cable_car.s` 中的第一个函数，按你的习惯将其注释掉或直接移除。

```asm
	thumb_func_start sub_81231EC
sub_81231EC: @ 81231EC
	push {r4,lr}
	lsls r0, 24
	lsrs r4, r0, 24
	ldr r0, _08123210 @ =gPaletteFade
	ldrb r1, [r0, 0x7]
	movs r0, 0x80
	ands r0, r1
	cmp r0, 0
	bne _0812320A
	ldr r0, _08123214 @ =sub_8123244
	bl SetMainCallback2
	adds r0, r4, 0
	bl DestroyTask
_0812320A:
	pop {r4}
	pop {r0}
	bx r0
	.align 2, 0
_08123210: .4byte gPaletteFade
_08123214: .4byte sub_8123244
	thumb_func_end sub_81231EC
```
---

接下来，将代码逐段翻译到 `src/cable_car.c` 中：

```asm
	lsls r0, 24
	lsrs r4, r0, 24
```
```c
void sub_81231EC(u8 r4) {
```
---
```asm
	ldr r0, _08123210 @ =gPaletteFade
	ldrb r1, [r0, 0x7]
	movs r0, 0x80
	ands r0, r1
```
```c
	r0 = (u8 *)(&gPaletteFade + 7) & 0x80;
```
---

---
```asm
	cmp r0, 0
	bne _0812320A
```
```c
	if (!r0) {
```
---
```asm
	ldr r0, _08123214 @ =sub_8123244
	bl SetMainCallback2
```
```c
		SetMainCallback2(&sub_8123244);
```
---
```asm
	adds r0, r4, 0
	bl DestroyTask
```
```c
		DestroyTask(r4);
```
---
```asm
_0812320A:
```
```c
	}
```
---
```asm
	pop {r4}
	pop {r0}
	bx r0
```
```c
	return;
```
函数的类型签名取决于返回值类型：
* `bx r0`: `void`
* `bx r1`: `*`
* `bx lr`: `void`、`*`

若返回值不是 void，需要结合调用方与函数序言来确认精确类型。

此处使用的是 `bx r0`，因此可以确定返回类型为 `void`。

---

将各段拼合起来得到：
```c
void sub_81231EC(u8 r4) {
	r0 = (u8 *)(&gPaletteFade + 7) & 0x80;
	if (!r0) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(r4);
	}
	return;
}
```

#### 4. 简化代码并补充注释

下面这一行看起来还不太自然：

```c
	r0 = (u8 *)(&gPaletteFade + 7) & 0x80;
```

`gPaletteFade` 是什么？可以用 `git grep` 查找其声明位置：

```sh
git grep "gPaletteFade" include/
```
```grep
include/palette.h:extern struct PaletteFadeControl gPaletteFade;
```

可见它是一个名为 `PaletteFadeControl` 的结构体。打开 `palette.h` 查看定义：

```c
struct PaletteFadeControl
{
    u32 multipurpose1;
    u8 delayCounter:6;
    u16 y:5; // blend coefficient
    u16 targetY:5; // target blend coefficient
    u16 blendColor:15;
    u16 active:1;
    u16 multipurpose2:6;
    u16 yDec:1; // whether blend coefficient is decreasing
    u16 bufferTransferDisabled:1;
    u16 mode:2;
    u16 shouldResetBlendRegisters:1;
    u16 hardwareFadeFinishing:1;
    u16 softwareFadeFinishingCounter:5;
    u16 softwareFadeFinishing:1;
    u16 objPaletteToggle:1;
    u8 deltaY:4; // rate of change of blend coefficient
};
```
---

该结构体的第 7 个字节对应哪些字段？
```c
    u32 multipurpose1; // 0-3
    u8 delayCounter:6; // 4
    u16 y:5;           // 5
    u16 targetY:5;     // 5-6
    u16 blendColor:15; // 7
    u16 active:1;      // 7
```

第 7 个字节同时包含 `.blendColor` 与 `.active`。

---

那么 0x80 代表什么？它的二进制是 `0b10000000`，即一个字节中的最高位。

`.active` 排在后面，位于高位，且宽度恰好只有 1 位，因此基本可以确定就是它：

```c
	r0 = gPaletteFade.active;
```

这样清楚多了。

---

```c
void sub_81231EC(u8 r4) {
	r0 = gPaletteFade.active;
	if (!r0) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(r4);
	}
	return;
}
```

现在临时变量 `r0` 显得多余，可以进一步简化为：

```c
void sub_81231EC(u8 taskId) {
	if (!gPaletteFade.active) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(taskId);
	}
}
```

看起来已经完成了吧？
这个函数非常简洁，目前不需要额外注释。

至于 `sub_8123244`，目前还看不出它的用途，等到后续反编译该函数时自然就能明确。

#### 5. 构建

```sh
make legacy
```
```gcc
src/cable_car.c: In function `sub_81231EC':
src/cable_car.c:4: `gPaletteFade' undeclared (first use in this function)
src/cable_car.c:4: (Each undeclared identifier is reported only once for each function it appears in.)
src/cable_car.c:5: warning: implicit declaration of function `SetMainCallback2'
src/cable_car.c:5: `sub_8123244' undeclared (first use in this function)
src/cable_car.c:6: warning: implicit declaration of function `DestroyTask'
```

编译报错了。我们需要告诉编译器 `gPaletteFade`、`SetMainCallback2`、`sub_8123244` 和 `DestroyTask` 分别是什么。

已知 `gPaletteFade` 来自 `palette.h`，其余函数也用同样方式找出所属头文件并放在函数上方：
```c
#include "palette.h"
#include "main.h"
#include "task.h"
```
唯一例外是 `sub_8123244`，它还在 `asm/cable_car.s` 中！怎么办呢？
```c
void sub_8123244();
```
通常我们会写成 `extern void sub_8123244();`，但当整个文件反编译完成后它就不属于 `extern`，因此直接前向声明即可。

---

现在完整文件内容如下：
```c
#include "global.h"
#include "palette.h"
#include "main.h"
#include "task.h"

void sub_8123244();

void sub_81231EC(u8 taskId) {
	if (!gPaletteFade.active) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(taskId);
	}
}
```

---

再次构建：
```sh
make legacy
```

这说明源码已能正常编译并链接。需要排查指令级匹配差异时，请使用项目的反汇编比对工具。

---

若构建失败，`make legacy` 会给出待修复的编译器或链接器错误。

---

如果忘记从 `asm/cable_car.s` 中移除该函数，会看到如下错误：
```gcc
asm/cable_car.o: In function `sub_81231EC':
(.text+0x0): multiple definition of `sub_81231EC'
src/cable_car.o:(.text+0x0): first defined here
```

#### 6. 重复上述步骤直至 `asm/cable_car.s` 为空

全部完成后，就可以删除 `asm/cable_car.s`，并将其从 `ld_script.txt` 中移除。

## 反编译法则

* 法则 1：拿不准的时候，就重写打磨 C 代码
* 法则 2：永远不要假设某段代码不会被编译器优化掉
* 法则 3：百思不得其解时，永远不要排除拼写错误的可能
* 法则 4：随时做好把方榫硬塞进圆孔的心理准备
* 法则 5：如果还是匹配不上，那一定存在一种你以为试过、其实根本没试过的组合
* 法则 6：volatile 是一种随时可能引爆的危险魔法调料
* 法则 7：如果你担心这里得动用数学，那你的担心没错
* 法则 8：每当你觉得自己摸透了编译器，编译器就会立刻证明你并没有
* 法则 10：法则 9 被编译器优化掉了

## 相关归档参考资料

以下深度报告记录了早期针对原版 ROM 数据开展的二进制资源提取与类型化工作，仅与归档/反编译匹配相关，不面向受支持的现代框架：

- [`docs/dump_extraction_plan.md`](../dump_extraction_plan.md) — 将原始 `dump/`
  字节块转化为源码表示。
- [`docs/lz_suffix_diagnostic.md`](../lz_suffix_diagnostic.md) — 诊断拼接与隐藏的压缩资源。
- [`docs/tsa_audit.md`](../tsa_audit.md) — 图块映射（TSA）数据审计。
- [`docs/banim_asset_extraction.md`](../banim_asset_extraction.md)、
  [`docs/Banim_AnimScr_Decompilation_Report.md`](../Banim_AnimScr_Decompilation_Report.md)、
  [`docs/Banim_TSA_Preservation_Report.md`](../Banim_TSA_Preservation_Report.md) —
  战斗动画资源的提取与保留。

## 资源汇总

- [GitHub 帮助](https://help.github.com/en)
- [Compiler Explorer](https://cexplore.karathan.at/z/KhyRi3) [源代码](https://github.com/SBird1337/cexplore)
- [在线反编译器](https://feuniverse.us/t/use-free-online-service-to-assist-the-routine-analysis/3219)（现已下线，请改用 [IDA](https://www.hex-rays.com/products/ida/) / [Ghidra](https://ghidra-sre.org/) / [RetDec](https://retdec.com/)。）
- [Decomp Permuter](https://github.com/laqieer/decomp-permuter-arm)
- [datadump & funchash](https://github.com/TwitchPlaysPokemon/pret3)
- [Pokemon 反编译项目](https://github.com/pret/pokeemerald)
- [GCC 在线文档](https://gcc.gnu.org/onlinedocs/)
- [GCC 2.95 特性说明](https://gcc.gnu.org/gcc-2.95/features.html)
