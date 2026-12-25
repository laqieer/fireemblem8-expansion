# 从反编译基准 / agbcc 工作流迁移至现代框架

🌐 [English](../migration-from-decomp.md) | [日本語](../ja/migration-from-decomp.md) | **简体中文**

本实用指南面向熟悉原有反编译基准/agbcc 工作流（`make fireemblem8.gba`、对照 `asm/`
做字节匹配）、现希望转向**受支持的现代 GCC/AAPCS 框架**的贡献者。本文不替代
[`docs/zh-Hans/quickstart.md`](quickstart.md) 或
[`docs/archival-decomp.md`](../archival-decomp.md)，而是作为二者之间的迁移桥梁。

## 为何提供此指南

历史上，本仓库的默认构建、工具链与贡献指南全部以反编译字节匹配（agbcc、字节一致输出）
为核心。如今该流程已转为**归档用途且明确不作为发布支持的独立支线**；默认且受支持的路径
是不要求与原版 ROM 字节一致的现代 `arm-none-eabi` GCC/AAPCS 发布构建。具体原因详见
[`docs/zh-Hans/architecture.md`](architecture.md)，治理定位详见
[`docs/zh-Hans/issue-resolution-policy.md`](issue-resolution-policy.md#受支持的现代路径与归档反编译路径)。

## 分步迁移指南

1. **不再默认 `make`/`make all` 构建 agbcc ROM。** 如今它无条件构建并启动验证现代
   Release ROM（`build/expansion-modern/release/aapcs/fireemblem8.gba`）。若需构建
   归档 ROM，必须显式指定目标名：
   ```bash
   make legacy -j$(nproc)      # identical output to the old `make fireemblem8.gba`
   ```
2. **不带 `--legacy` 重新运行 quickstart。**
   ```bash
   ./scripts/quickstart.sh
   ```
   该脚本会安装现代工具链与 libmGBA（不含 agbcc），完成构建并执行现代 Release ROM 的
   启动验证。完整参数与排障见 [`docs/zh-Hans/quickstart.md`](quickstart.md)，
   仅在实际进行反编译匹配工作时传入 `--legacy`/`--refresh-agbcc`。
3. **将内容编写从手写 C 数据表转向生成数据平台。** 角色、职业、道具、支援与第 2 章切片
   均以受校验的 JSON 编写在 `src/data/` 下，再编译为带类型的 C89 — 参见
   [`docs/generated_data_tutorial.md`](../generated_data_tutorial.md)。
   在两条构建路径下，手动编辑 `build/generated/data/*.c` 均不受支持。
4. **将验证标准从字节对比转向编译/链接/启动行为成功。** 现代路径的正确性由
   `expansion-modern-boot-check`/`expansion-modern-linker-check`（第 0/60/120 帧的
   确定性运行时指纹、预算/地址偏移/覆盖区门禁）判定，而非与原版 ROM 字节相同。
   `asmdiff.sh` 与字节匹配仅对归档路径有意义。
5. **了解配置与数据差异。**
   - 现代路径在每个 ROM 中嵌入显式版本化的配置身份指纹（`config.mk` + `modern.mk` 预设）
     — 参见 [`docs/config_identity.md`](../config_identity.md)。归档路径不包含该指纹，
     继续保留完全不受 `config.mk` 影响的硬编码头身份（`src/rom_header.s`）。
   - 由于带校验和的语言偏好子记录赋予了预留尾部的明确语义，当前存档格式兼容性为格式/纪元 2。
     分类器先检查格式再检查纪元，且主机侧迁移采用异地输出 — 参见
     [`docs/save_format.md`](../save_format.md)。
   - issue #6 的四个入门特性开关默认关闭并带依赖校验；扩展本地化文本使用独立于原版
     `MSG_*` 的稳定 ID 与目录。参见 [`../starter_features.md`](../starter_features.md)
     与 [`../localization.md`](../localization.md)。
6. **同步切换编写与测试命令。** 修改数据后运行 `make generated-data-check`，
   修改目录/语言后运行 `make localization-test`。涉及运行时修改时，须同时运行 debug 与
   release 的现代链接器检查；切勿以归档字节对比代替现代行为证据。
7. **选用正确的 Issue/PR 证据模板。** 明确标注变更面向哪条路径（现代/归档），并运行
   [`../../CONTRIBUTING.md`](../../CONTRIBUTING.md) 快速检查/完整门禁章节中对应路径的命令。

## 保持不变的部分

- 归档 agbcc 路径（`make legacy`）未被删除，依旧完整可用，适合字节匹配反编译工作。
- 若你的目标仍是将单个 `asm/` 函数反编译至 `src/*.c`，流程完全依照
  [`docs/archival-decomp.md`](../archival-decomp.md) 不变。
- 无论最终构建哪条路径的 ROM，生成数据清单与索引（`reports/generated_data_*`）
  均由同一平台统一产出。

## 回滚边界

若现代路径的改动引发了无法立即修复的回归，你在反编译匹配工作中仍可随时回退至
`make legacy`/`make fireemblem8.gba` — 归档路径的构建规则、链接脚本（`ldscript.txt`）
及 ROM 头（`src/rom_header.s`）完全不受现代路径变更影响。不存在删除或要求删除归档路径的
迁移步骤，两条构建路径在设计上相互独立（参见
[`docs/zh-Hans/framework-support.md`](framework-support.md)）。
