# Fire Emblem 8 Expansion

🌐 **English** | [日本語](README.ja.md) | [简体中文](README.zh-Hans.md)

[![Build CI](https://github.com/laqieer/fireemblem8-expansion/actions/workflows/build.yml/badge.svg)](https://github.com/laqieer/fireemblem8-expansion/actions/workflows/build.yml)

![Fire Emblem 8 Expansion — Modern GCC/AAPCS Engine & Expansion Framework](preview/social-preview.png)

A **Fire Emblem: The Sacred Stones (GBA) expansion framework**, built and
released with a modern `arm-none-eabi` GCC/AAPCS toolchain. This repository is
set up as a **GitHub template repository** so you can start your own ROM-hack
or expansion campaign directly with a clean commit history. The expansion
ROM is built from source and is **not** required to be byte-identical to
the original game. The original agbcc-based decompilation build is kept as
an explicit, unbroken **archival** side lane for decomp-matching work — see
[`docs/archival-decomp.md`](docs/archival-decomp.md).

## Supported languages

The production localization framework supports **English**, **Japanese**,
**Simplified Chinese**, **French**, **German**, **Spanish**, and **Italian**.
English remains the default; every real multilingual profile uses a 32 MiB
ROM. The derived `qps-ploc` pseudo-locale is also available for UI testing,
but is not a translation.

Use `./configure --with-enabled-locales=... --with-default-locale=... \
--with-rom-size=32M` for a persistent profile, or one of the named
`expansion-modern-localization-profile-*` Make targets for a one-off build.
The complete locale matrix, authoring workflow, provenance rules, runtime
selector behavior, and validation commands are in
[`docs/localization.md`](docs/localization.md).

📚 **[Full documentation index](docs/README.md)** — start there for
architecture, support matrix, governance, and migration guides. The
**[project wiki](https://github.com/laqieer/fireemblem8-expansion/wiki)**
provides a navigation portal to those authoritative repository docs and hosts
the trilingual player walkthrough and game-data wiki for the bundled
**Restoration of Grado** example project
([简体中文](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-ZH) ·
[English](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-EN) ·
[日本語](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-JA)).

## Start your own project

Because `fireemblem8-expansion` is a **GitHub template repository**, you do not
need to fork it to build your own game or ROM hack (use **Fork** only when
contributing changes back to the framework — see [`CONTRIBUTING.md`](CONTRIBUTING.md)):

> **Experimental preview:** Looking for a lighter game-author template without
> framework test matrices, archival `agbcc` paths, Git submodules, or the full
> example campaign? Try the standalone
> [`fireemblem8-starter`](https://github.com/laqieer/fireemblem8-starter)
> template repository (**experimental preview** — minimal playable starter
> chapter and single-job Build CI).

1. **Create a new repository from the template:** click
   **[Use this template](https://github.com/laqieer/fireemblem8-expansion/generate)**
   (or **Use this template → Create a new repository** on GitHub), or run with
   the GitHub CLI (`gh`) and clone with submodules:

   ```bash
   gh repo create my-fe8-project --template laqieer/fireemblem8-expansion --public --clone
   cd my-fe8-project
   git submodule update --init --recursive
   ./scripts/quickstart.sh
   ```

   Pass `--private` instead of `--public` if you want a private repository, or
   run `git clone --recurse-submodules <your-repo-url>` when cloning later.
2. **Set your project identity:** update `EXPANSION_ROM_TITLE`,
   `EXPANSION_ROM_GAME_CODE`, `EXPANSION_ROM_MAKER_CODE`, `EXPANSION_VERSION_*`,
   and `EXPANSION_SAVE_COMPAT_EPOCH` (whenever your save layout or semantics
   diverge) in `config.mk` — see [`docs/config_identity.md`](docs/config_identity.md)
   and [`docs/save_format.md`](docs/save_format.md) — and persist feature/locale
   options with `./configure`.
3. **Author your project:** edit `src/data/*.json`, `texts/`, `texts/expansion/`,
   `assets/`, and `src/` directly in your repository, or isolate your project's
   inputs under `examples/<name>/project.mk` (`FE8_PROJECT=<name>`) following
   [`docs/project_selection.md`](docs/project_selection.md) and the bundled
   [`examples/restoration-of-grado`](examples/restoration-of-grado/README.md)
   campaign.
4. **Verify cleanly and share:** keep copyrighted ROMs, saves, savestates, and
   patches out of Git (`python3 scripts/artifact_guard.py --revision HEAD`),
   verify builds with `make` and `make expansion-modern-linker-check`, and see
   [`docs/quickstart.md`](docs/quickstart.md#starting-your-own-project-from-the-template)
   for the full template walkthrough and framework update tips.

## Quick start

From the root of your template-created repository (or a framework checkout), on
Ubuntu/WSL, Arch Linux, or macOS/Homebrew, run:

```bash
./scripts/quickstart.sh [--rom /path/to/baserom.gba] [--legacy] [--refresh-agbcc]
```

By default this installs the modern toolchain, an ARM GDB debugger, the mGBA
GDB-server frontend, and the libmGBA playtest backend (**no agbcc of any
kind**), then builds and boot-verifies the **supported modern AAPCS release ROM**
(`build/expansion-modern/release/aapcs/fireemblem8.gba`). Pass `--legacy`
to build the archival agbcc-based `fireemblem8.gba` instead. The build does
**not** require the original ROM — a `baserom.gba` is only used by
`asmdiff.sh` for disassembly comparison.

See [`docs/quickstart.md`](docs/quickstart.md) for full flags and
troubleshooting, and [`docs/framework-support.md`](docs/framework-support.md)
for the exact supported-host/toolchain/target matrix.


The default is English-only with all starter features off, so no configuration
step is required. For persistent opt-ins, use the GNU Autoconf front end:

```bash
./configure --enable-mechanics-hooks --enable-mechanics-sample
make
```

`configure` validates the complete profile and writes ignored
`config.autotools.mk`/`GNUmakefile` outputs; direct `make VAR=value` overrides
remain available for one-off builds. See
[`docs/config_identity.md`](docs/config_identity.md),
[`docs/starter_features.md`](docs/starter_features.md), and
[`docs/localization.md`](docs/localization.md) before enabling optional
content or locales.

## Default build behavior

A bare `make` (or `make all`) deterministically builds and boot-verifies
the modern release AAPCS ROM — it never requires, builds, or resolves to a
`tools/agbcc` executable or library:

```bash
make                # equivalent to: make all
```

The generated GNUmakefile preserves that invariant for every configured
profile. Because the autoplay planner is debug-only,
`./configure --enable-autoplay-planner && make` deliberately fails closed
rather than redirecting bare Make. Build that persisted profile explicitly:

```bash
make expansion-modern-boot-check MODERN_CONFIG=debug
```

Equivalently, and explicitly:

```bash
make expansion-modern-toolchain-check
make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
```

To clean build artifacts: `make clean` (or `make clean_fast` to skip the
slow battle-animation compression outputs).

## Contributor journeys

| I want to... | Go to |
| --- | --- |
| Start my own game or ROM-hack project from this template | [`docs/quickstart.md`](docs/quickstart.md#starting-your-own-project-from-the-template), [`docs/project_selection.md`](docs/project_selection.md) |
| Author game content (characters, classes, items, chapters) | [`docs/generated_data_tutorial.md`](docs/generated_data_tutorial.md) |
| Enable/extend the typed starter-content and mechanics examples | [`docs/starter_features.md`](docs/starter_features.md) |
| Author expansion UI text or locale catalogs | [`docs/localization.md`](docs/localization.md) |
| Write/modify C runtime code under the modern framework | [`docs/architecture.md`](docs/architecture.md), [`docs/quickstart.md`](docs/quickstart.md) |
| Debug a build or investigate runtime behavior | [`docs/debugtools.md`](docs/debugtools.md), `tools/gba-playtest/README.md` |
| Port/track a change from the canonical upstream decomp | [`docs/upstream-porting.md`](docs/upstream-porting.md) |
| Do byte-for-byte decomp-matching against the original ROM | [`docs/archival-decomp.md`](docs/archival-decomp.md) |

Full contribution workflow (preparation, fast checks, full gates, PR
provenance): [`CONTRIBUTING.md`](CONTRIBUTING.md).


The repository-only path is therefore: quickstart -> configure -> author
JSON/content and locale catalogs -> build -> run host and ROM gates -> debug
with the bounded debug-tools and libmGBA scenario harness. The project wiki is
optional navigation; no wiki is required for that path.

## Projects built on this framework

See the
**[Projects Built on Fire Emblem 8 Expansion](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion)**
wiki showcase for projects built on `fireemblem8-expansion`, starting with the
bundled **[Restoration of Grado](examples/restoration-of-grado/README.md)**
example campaign.

Built a game, campaign, or tool on this framework? You are warmly welcome to
add your project to that wiki list by opening a Pull Request against
`docs/i18n/wiki_portal.json` or filing a
[GitHub Issue](https://github.com/laqieer/fireemblem8-expansion/issues/new/choose).

## Support, compatibility, and governance

- **What's supported**: [`docs/framework-support.md`](docs/framework-support.md)
- **Architecture overview**: [`docs/architecture.md`](docs/architecture.md)
- **Contribution/security/copyright governance**: [`docs/project-governance.md`](docs/project-governance.md)
- **Issue closure and review policy**: [`docs/issue-resolution-policy.md`](docs/issue-resolution-policy.md)
- **Multilingual README / docs / wiki sync**: [`docs/multilingual_docs.md`](docs/multilingual_docs.md)

## Historical upstream `[historical upstream]`

These track the original decompilation project this expansion is derived
from. They are provenance/credits context, not authoritative for this
repository — see [`docs/project-governance.md`](docs/project-governance.md#credits-and-downstream-context).

[![Code](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_code_percent&label=Code)](https://decomp.dev/laqieer/fireemblem8u/us)
[![Data](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_data_percent&label=Data)](https://decomp.dev/laqieer/fireemblem8u/us)
[![Functions](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_functions_percent&label=Functions)](https://decomp.dev/laqieer/fireemblem8u/us)

[Upstream wiki](https://github.com/laqieer/fireemblem8u/wiki) · [FE Decomp Portal](https://laqieer.github.io/fe-decomp-portal/) · [decomp.dev](https://decomp.dev/laqieer/fireemblem8u/us)
