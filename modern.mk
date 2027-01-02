# Opt-in modern GCC object cohort and clean expansion ELF target.

MODERN_GOALS := \
	expansion-modern-toolchain-check \
	expansion-modern-text-inputs \
	expansion-modern-text-observations \
	expansion-modern-game-localization-declarations \
	expansion-modern-cohort \
	expansion-modern-all \
	expansion-modern-elf \
	expansion-modern-rom \
	expansion-modern-gdb-smoke \
	expansion-modern-banim-presentation-check \
	expansion-modern-boot-check \
	expansion-modern-savefmt-check \
	expansion-modern-itemexpansion-check \
	expansion-modern-custom-spell-check \
	expansion-modern-title-check \
	expansion-modern-debugtools-check \
	expansion-modern-debugtools-timer-check \
	expansion-modern-debugtools-map-check \
	expansion-modern-debugtools-music-check \
	expansion-modern-debugtools-face-check \
	expansion-modern-debugtools-win-check \
	expansion-modern-debugtools-tools-check \
	expansion-modern-debug-save-fixture-check \
	expansion-modern-debugtools-phase-control-check \
	expansion-modern-debugtools-phase-control-profile-rom \
	expansion-modern-debugtools-diagnostics-check \
	expansion-modern-debugtools-prep-check \
	expansion-modern-debugtools-ch4prep-check \
	expansion-modern-debugtools-selector-check \
	expansion-modern-debuglog-check \
	expansion-modern-newgame-check \
	expansion-modern-combat-check \
	expansion-modern-saveload-check \
	expansion-modern-budget \
	expansion-modern-budget-check \
	expansion-modern-relocs \
	expansion-modern-overlay-audit \
	expansion-modern-shifted-check \
	expansion-modern-linker-check \
	expansion-modern-review-arm-check \
	expansion-modern-localization-budget \
	expansion-modern-localization-budget-check \
	expansion-modern-localization-profile-headroom-check \
	expansion-modern-localization-profile-en-ja \
	expansion-modern-localization-profile-en-zh-hans \
	expansion-modern-localization-profile-en-ja-zh-hans \
	expansion-modern-localization-profile-en-ja-zh-hans-qps \
	expansion-modern-localization-profile-en-fr-de-es-it \
	expansion-modern-localization-profile-all \
	expansion-modern-localization-runtime-debug-check \
	expansion-modern-localization-runtime-release-check \
	expansion-modern-localization-runtime-multi-check \
	expansion-modern-localization-runtime-cjk-check \
	expansion-modern-localization-runtime-eu-check \
	expansion-modern-localization-runtime-prefs-check \
	expansion-modern-localization-runtime-save-check \
	expansion-modern-localization-runtime-shifted-check \
	expansion-modern-game-localization-config-check \
	expansion-modern-starter-hook-check \
	expansion-modern-starter-qol-check \
	expansion-modern-starter-runtime-check \
	expansion-modern-hq-mixer-profile-rom \
	expansion-modern-hq-mixer-disabled-profile-rom \
	expansion-modern-hq-mixer-listening-enabled-rom \
	expansion-modern-hq-mixer-listening-control-rom \
	expansion-modern-hq-mixer-listening-roms \
	expansion-modern-hq-mixer-check \
	expansion-modern-flashcart-enabled-rom \
	expansion-modern-flashcart-disabled-rom \
	expansion-modern-flashcart-unit-stat-bundle-rom \
	expansion-modern-flashcart-check \
	expansion-modern-unit-stat-debug-menu-enabled-rom \
	expansion-modern-unit-stat-debug-menu-disabled-rom \
	expansion-modern-unit-stat-debug-menu-check \
	expansion-modern-story-autoplay-enabled-rom \
	expansion-modern-story-autoplay-disabled-rom \
	expansion-modern-story-autoplay-check \
	expansion-modern-udf-check \
	expansion-modern-bgm-registry-check \
	expansion-modern-autoplay-check \
	expansion-modern-banim-package-runtime-check \
	expansion-modern-blue-phase-delegate-profile-rom \
	expansion-modern-blue-phase-delegate-check \
	expansion-modern-map-menu-presentation-check \
	expansion-modern-autoplay-bounds-check \
	expansion-modern-debug-probe-bundle-rom \
	expansion-modern-autoplay-accelerated-fidelity-check \
	expansion-modern-chapter-objectives-profile-rom \
	expansion-modern-chapter-objectives-profile-boot-check \
	expansion-modern-chapter-objectives-check \
	expansion-modern-autoplay-strategy-runtime-check \
	expansion-modern-autoplay-strategy-router-absent-budget \
	expansion-modern-autoplay-strategy-enabled-budget \
	expansion-modern-autoplay-strategy-budget \
	expansion-modern-autoplay-strategies-objects \
	expansion-modern-autoplay-planner-check \
	expansion-modern-autoplay-planner-objects \
	expansion-modern-aoe-profile-rom \
	expansion-modern-aoe-check \
	expansion-modern-idspace-active-check \
	expansion-modern-native-project-shard-1-check \
	expansion-modern-native-project-shard-2-check \
	expansion-modern-native-project-shard-3-check \
	expansion-modern-native-project-shard-4-check \
	expansion-modern-clean

MODERN_CONFIG ?= debug
MODERN_ABI ?= aapcs

MODERN_CONFIGS := debug release
MODERN_ABIS := aapcs apcs-gnu

# MODERN_TEXT_SHIFT: link-time shift padding (bytes, 4-aligned, default 0).
# Link settings are tracked below so changing this value invalidates the
# ELF/ROM without requiring a clean rebuild.
MODERN_TEXT_SHIFT ?= 0
MODERN_TEXT_SHIFT_IS_NUM := $(shell printf '%s\n' '$(MODERN_TEXT_SHIFT)' | python3 -c "import re, sys; v = sys.stdin.read().strip(); sys.stdout.write('ok' if re.fullmatch(r'(0x[0-9a-fA-F]+|[0-9]+)', v) else '')")
ifeq ($(MODERN_TEXT_SHIFT_IS_NUM),)
  $(error MODERN_TEXT_SHIFT '$(MODERN_TEXT_SHIFT)' is not a valid number)
endif
MODERN_TEXT_SHIFT_IS_ALIGNED := $(shell printf '%s\n' '$(MODERN_TEXT_SHIFT)' | python3 -c "import sys; v = sys.stdin.read().strip(); sys.stdout.write('ok' if int(v, 0) % 4 == 0 else '')")
ifeq ($(MODERN_TEXT_SHIFT_IS_ALIGNED),)
  $(error MODERN_TEXT_SHIFT '$(MODERN_TEXT_SHIFT)' must be 4-byte aligned)
endif

ifeq (,$(filter $(MODERN_CONFIG),$(MODERN_CONFIGS)))
  $(error modern.mk: unsupported MODERN_CONFIG '$(MODERN_CONFIG)'; expected debug or release)
endif
ifeq (,$(filter $(MODERN_ABI),$(MODERN_ABIS)))
  $(error modern.mk: unsupported MODERN_ABI '$(MODERN_ABI)'; expected aapcs or apcs-gnu)
endif

# config.mk: the committed, central configuration surface for the expansion
# framework's semantic version and default GBA ROM identity (issue #8).
# config.autotools.mk is an optional, ignored override fragment generated by
# `./configure` (issue #28). The root Makefile preloads it before
# generated_data.mk; this second include keeps standalone modern.mk fixtures
# and callers correct after config.mk supplies its `?=` defaults. An explicit
# `make VAR=value` still has GNU Make's highest normal precedence.
# MODERN_CONFIG/MODERN_ABI remain owned here.
# `-include` (not `include`): this repository always commits config.mk, but
# some existing tests build a minimal synthetic tree that copies in only
# modern.mk (plus a throwaway Makefile) to exercise unrelated cohort/all/
# elf/fetsatool-lock/budget behavior in isolation, without config.mk. A
# missing config.mk there must not hard-fail an unrelated test; the
# MODERN_EXPANSION_CONFIG_AVAILABLE gate further below skips issue #8's own
# resolution logic gracefully in exactly that situation.
-include config.mk
AUTOTOOLS_CONFIG_MK ?= config.autotools.mk
-include $(wildcard $(AUTOTOOLS_CONFIG_MK))

MODERN_TOOLCHAIN_ROOT ?=
MODERN_BINUTILS_DIR ?=

# Debian/Ubuntu package newlib's target headers here rather than in GCC's
# built-in search path. An explicitly set (even empty) value always wins.
ifeq ($(origin MODERN_NEWLIB_INCLUDE),undefined)
  ifneq ($(wildcard /usr/include/newlib/stdlib.h),)
    MODERN_NEWLIB_INCLUDE := /usr/include/newlib
  else
    MODERN_NEWLIB_INCLUDE :=
  endif
endif

ifeq ($(MODERN_TOOLCHAIN_ROOT),)
  MODERN_CC ?= $(PREFIX)gcc$(EXE)
  MODERN_OBJDUMP ?= $(PREFIX)objdump$(EXE)
else
  MODERN_CC ?= $(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)gcc$(EXE)
  MODERN_OBJDUMP ?= $(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)objdump$(EXE)
endif

# Quotes are part of the recipe text after make expansion, preserving spaces.
# Do not treat user-supplied paths as make word lists.
MODERN_BINUTILS_FLAG = $(if $(MODERN_BINUTILS_DIR),"-B$(MODERN_BINUTILS_DIR)/")
MODERN_NEWLIB_FLAG = $(if $(MODERN_NEWLIB_INCLUDE),-isystem "$(MODERN_NEWLIB_INCLUDE)")
MODERN_DRIVER_FLAGS := $(MODERN_BINUTILS_FLAG) $(MODERN_NEWLIB_FLAG)

MODERN_ARCH_FLAGS := -mcpu=arm7tdmi -mthumb -mthumb-interwork
# -fgnu89-inline restores legacy-compatible emission for plain (non-static,
# non-extern) `inline` definitions: under -std=gnu11 alone, GCC may elide the
# external definition of such a function once every internal call site is
# inlined, silently breaking any other translation unit that still calls it.
# agbcc always emitted these externally; this flag matches that behavior.
MODERN_LANGUAGE_FLAGS := -std=gnu11 -fgnu89-inline
MODERN_RUNTIME_FLAGS := \
	-ffreestanding -fno-builtin -fno-common \
	-fno-pic -fno-pie \
	-fno-unwind-tables -fno-asynchronous-unwind-tables
MODERN_LAYOUT_FLAGS := \
	-fno-function-sections -fno-data-sections \
	-fno-merge-constants -fno-merge-all-constants
# Preprocessed asset/data sources still contain deliberate declaration-order
# contracts. For example, difficulty-menu code copies Pal_DifficultyMenuObjs
# and the immediately following gMenuMainObjs_0 as one ten-palette span.
MODERN_DATA_LAYOUT_FLAGS := -fno-toplevel-reorder
# The battle overlay uses fixed cross-symbol offsets (for example
# gBanimOaml + 0x5800 and gBanimScrLeft + 0x2A00) as part of its runtime ABI.
MODERN_BANIM_OVERLAY_LAYOUT_FLAGS := -fno-toplevel-reorder
# Modern framework builds favor corrected behavior; the archival lane leaves
# BUGFIX undefined to preserve byte-identical original behavior.
MODERN_DEFINE_FLAGS := -DMODERN=1 -DNONMATCHING=1 -DBUGFIX=1

# Private test instrumentation is accepted only through a dedicated target
# below. It is intentionally outside the configured feature surface and
# default-empty, so supported debug/release/profile builds have no test state.
MODERN_INTERNAL_TEST_DEFINES ?=
MODERN_DEFINE_FLAGS += $(MODERN_INTERNAL_TEST_DEFINES)

# Internal-only battle-presentation runtime evidence. The probe is compiled
# solely by expansion-modern-banim-presentation-check's dedicated debug
# profiles; ordinary debug and every release/production build omit it.
MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY ?=
ifneq ($(strip $(MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY)),)
  ifneq ($(MODERN_CONFIG),debug)
    $(error MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY is debug-test-only)
  endif
  ifeq (,$(filter 0 3,$(MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY)))
    $(error MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY must be 0 (standard) or 3 (off))
  endif
  MODERN_DEFINE_FLAGS += \
	-DBANIM_PRESENTATION_RUNTIME_PROBE_POLICY=$(MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY)
endif

# Issue #10: the item ID cap is a single build input shared by the data
# generator (scripts/generated_data/idspace.py resolve_item_id_cap, via the
# FE8_ITEM_ID_CAP env var) and the compiled item consumer
# (include/id_space.h -> ITEM_ID_CONFIGURED_CAP, consumed by src/bmitem.c).
# Flow the same value into the compile so the generated (up to 207-record)
# gItemData[] table and bmitem.c's compile-time cap contract resolve one
# identical cap. Unset leaves id_space.h's built-in 0xCD default in force.
ifneq ($(FE8_ITEM_ID_CAP),)
MODERN_DEFINE_FLAGS += -DFE8_ITEM_ID_CAP=$(FE8_ITEM_ID_CAP)
endif

# Issue #10: opt-in runtime item-expansion probe (src/expansion_itemtest.c,
# include/expansion_itemtest.h). Explicitly separate from the debug/release
# preset and from FE8_EXPANSION_DEBUG, so the identical probe runs in a real
# debug ROM and a real release ROM; unset (the default) compiles that
# translation unit to an empty object and reaches no hook at all. The header
# itself #errors when it is enabled without an expanded FE8_ITEM_ID_CAP.
ifeq ($(FE8_EXPANSION_ITEMTEST),1)
MODERN_DEFINE_FLAGS += -DFE8_EXPANSION_ITEMTEST_ENABLED=1
endif

# Issue #77: isolated, test-only custom-spell lifecycle ROM. Ordinary debug,
# release, default, and archival builds compile this seam out completely.
ifeq ($(FE8_EXPANSION_CUSTOM_SPELL_TEST),1)
MODERN_DEFINE_FLAGS += -DFE8_EXPANSION_CUSTOM_SPELL_TEST=1
endif

ifeq ($(FE8_BANIM_PACKAGE_RUNTIME_TEST),1)
MODERN_DEFINE_FLAGS += -DFE8_BANIM_PACKAGE_RUNTIME_TEST=1
endif
ifeq ($(GENERATED_DATA_CHAPTEROBJECTIVES_ENABLED),1)
MODERN_DEFINE_FLAGS += -DFE8_CHAPTER_OBJECTIVES_ENABLED=1
endif
MODERN_INCLUDE_FLAGS := -Iinclude -I.

# Issue #6 bundled content example: its ORIGINAL display text is authored in
# src/data/items_expansion.json and generated into a BUILD-LOCAL header
# (build/generated/data/items_expansion_content_text.h, see generated_data.mk)
# rather than added to the shared, Huffman-compressed message table, which
# would re-encode a DEFAULT build's text blob. Only the content profile puts
# that directory on the include path, so a default build cannot even see the
# header -- and its compile flags, and therefore its objects, are unchanged.
ifeq ($(EXPANSION_STARTER_CONTENT),1)
MODERN_INCLUDE_FLAGS += -I$(GENERATED_DATA_OUT_DIR)
endif
MODERN_WARNING_FLAGS := \
	-Wall -Wextra \
	-Werror=strict-prototypes \
	-Werror=implicit-function-declaration \
	-Werror=incompatible-pointer-types

ifeq ($(MODERN_CONFIG),debug)
  MODERN_CONFIG_FLAGS := -Og -g
else
  MODERN_CONFIG_FLAGS := -O2 -g0 -DNDEBUG
endif

# aapcs uses GCC's default ABI and is the supported choice for linked
# outputs.  apcs-gnu remains available for compile-only layout comparison.
ifeq ($(MODERN_ABI),aapcs)
  MODERN_ABI_FLAGS :=
else
  MODERN_ABI_FLAGS := -mabi=apcs-gnu
endif

MODERN_CFLAGS := \
	$(MODERN_DRIVER_FLAGS) \
	$(MODERN_ARCH_FLAGS) \
	$(MODERN_LANGUAGE_FLAGS) \
	$(MODERN_RUNTIME_FLAGS) \
	$(MODERN_LAYOUT_FLAGS) \
	$(MODERN_DEFINE_FLAGS) \
	$(MODERN_INCLUDE_FLAGS) \
	$(MODERN_WARNING_FLAGS) \
	$(MODERN_CONFIG_FLAGS) \
	$(MODERN_ABI_FLAGS)

# Issue #10 (expansion-modern-idspace-active-check hermeticity): MODERN_CFLAGS
# bakes in whatever FE8_ITEM_ID_CAP happened to be resolved when *this*
# running instance of make parsed modern.mk (an ambient shell environment
# variable, or a `make FE8_ITEM_ID_CAP=... <goal>` command-line assignment
# for this very invocation) via MODERN_DEFINE_FLAGS above -- MODERN_CFLAGS
# base is a `:=` snapshot, taken once before configuration is consumed.
# expansion-modern-idspace-active-check needs to compile three
# DIFFERENT, explicit cap states (no cap define at all, -DFE8_ITEM_ID_CAP=0xCE,
# and "the 0xCE-record table with no cap define") in the course of ONE gate
# run, regardless of whatever ambient value the *caller* happened to invoke
# it under. Reusing $(MODERN_CFLAGS) as-is for any of those three compiles
# would silently fold the caller's ambient cap into all of them instead
# (e.g. an ambient/CLI FE8_ITEM_ID_CAP=0xCE would make the "no cap flag"
# steps compile with the flag anyway, turning the gate's own default and
# negative-mismatch assertions into false failures/false passes). Strip any
# existing -DFE8_ITEM_ID_CAP=... word so the gate can supply its own,
# explicit, per-step cap define (or none) on top of this instead.
MODERN_CFLAGS_NOCAP := $(filter-out -DFE8_ITEM_ID_CAP=%,$(MODERN_CFLAGS))

MODERN_BUILD_ROOT ?= $(if $(filter-out default,$(FE8_PROJECT)),build,build/expansion-modern)
fe8_project_build_root ?= $(1)
fe8_project_output_dir ?= $(1)/$(2)/$(3)
fe8_project_aux_root ?= $(2)
fe8_project_aux_output_dir ?= $(1)
MODERN_SELECTED_BUILD_ROOT := $(call fe8_project_build_root,$(MODERN_BUILD_ROOT))
MODERN_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_BUILD_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))

ifneq ($(filter game-text,$(FE8_PROJECT_REPLACE)),)
MODERN_PROJECT_TEXT_DIR := $(MODERN_OUTPUT_DIR)/generated/text
MODERN_PROJECT_TEXT_C := $(MODERN_PROJECT_TEXT_DIR)/msg_data.c
MODERN_PROJECT_MSG_HEADER := $(MODERN_PROJECT_TEXT_DIR)/include/constants/msg.h
MODERN_CFLAGS += -I$(MODERN_PROJECT_TEXT_DIR)/include -include $(MODERN_PROJECT_MSG_HEADER)

# The content-stable writer follows actual includes without a second scanner.
# Avoid grouped target "&:" with .PHONY FORCE_MODERN_PROJECT_TEXT: GNU Make 4.3
# marks FORCE-triggered grouped targets changed even when mtimes are preserved,
# causing included src/msg_data.headers.d to loop indefinitely on Re-exec.
# Instead follow Makefile's non-grouped two-step chain so Make 4.3 re-stats both
# outputs cleanly while keeping parallel builds serialized on msg_data.c.
.PHONY: FORCE_MODERN_PROJECT_TEXT
FORCE_MODERN_PROJECT_TEXT:

$(MODERN_PROJECT_TEXT_C): FORCE_MODERN_PROJECT_TEXT \
	$(FE8_PROJECT_TEXT_MAIN) $(FE8_PROJECT_TEXT_DEFS) \
	$(FE8_PROJECT_DECLARATION) scripts/texttools/textprocess.py scripts/texttools/huffman.py
	@mkdir -p "$(MODERN_PROJECT_TEXT_DIR)/include/constants"
	$(PYTHON) scripts/texttools/textprocess.py "$(FE8_PROJECT_TEXT_MAIN)" \
		"$(FE8_PROJECT_TEXT_DEFS)" "$(MODERN_PROJECT_TEXT_C)" "$(MODERN_PROJECT_MSG_HEADER)" utf8 --grammar native

$(MODERN_PROJECT_MSG_HEADER): FORCE_MODERN_PROJECT_TEXT $(MODERN_PROJECT_TEXT_C)
	@test -e "$@"
endif

MODERN_COHORT_SOURCES ?= \
	src/fe3_dummy.c \
	src/unit_facing.c \
	src/time.c \
	src/ramfunc.c \
	src/agb_sram.c \
	src/bmlib-math.c \
	src/rng.c \
	src/irq.c \
	src/main.c \
	src/ap.c \
	src/bmsave-misc.c \
	src/bmsave-gmap.c \
	src/bmsave-lib.c \
	src/bmsave.c \
	src/bmsave-xmap.c \
	src/bmcontainer.c \
	src/proc.c \
	src/hardware.c \
	src/debugtools_registry.c \
	src/debugtools_launcher.c \
	src/debugtools_selector.c \
	src/debugtools_actions.c \
	src/debugtools_diag.c \
	src/debugtools_diagnostics.c \
	src/debugtools_tools.c \
	src/debugtools_music.c \
	src/debugtools_face.c \
	src/debugtools_win.c

# Handwritten assembly that must not be decompiled (see CONTRIBUTING.md).
# libagbsyscall.s is a self-contained set of BIOS SWI trampolines; arm.s and
# arm_call.s are a coupled pair (arm_call.s's Thumb trampolines branch into
# arm.s's ARM-mode functions) and must stay together in this cohort.
MODERN_COHORT_ASM_SOURCES ?= \
	src/libagbsyscall.s \
	asm/arm.s \
	asm/arm_call.s

MODERN_ASFLAGS := \
	$(MODERN_DRIVER_FLAGS) \
	$(MODERN_ARCH_FLAGS) \
	$(MODERN_INCLUDE_FLAGS) \
	$(MODERN_ABI_FLAGS) \
	-Wa,--defsym,FE8_EXPANSION_HQ_MIXER=$(EXPANSION_HQ_MIXER)

MODERN_COHORT_C_OBJECTS := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_COHORT_SOURCES:.c=.o))
MODERN_COHORT_ASM_OBJECTS := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_COHORT_ASM_SOURCES:.s=.o))
MODERN_COHORT_OBJECTS := $(MODERN_COHORT_C_OBJECTS) $(MODERN_COHORT_ASM_OBJECTS)
MODERN_COHORT_DEPS := $(MODERN_COHORT_OBJECTS:.o=.d)

# Full-source cohort: every currently supported translation unit, not just the
# fast/default 18-file cohort above. Self-contained $(wildcard ...) defaults so
# this works when modern.mk is included standalone by test fixtures (which
# override these variables with small synthetic lists rather than relying on
# the top-level Makefile's own CFILES/DATA_SRC_C_FILES).
MODERN_ALL_C_SOURCES ?= $(wildcard src/*.c)
ifeq (,$(findstring src/msg_data.c,$(MODERN_ALL_C_SOURCES)))
MODERN_ALL_C_SOURCES += src/msg_data.c
endif

# Issue #5 Batch 2c-1: same swap as the legacy Makefile's CFILES filtering
# (generated_data.mk) -- a hand C table superseded by a linked
# generated-data equivalent is filtered out of MODERN_ALL_C_SOURCES here
# (true removal, not a rename/substitution): the generated equivalent's
# object is reinstated afterwards below (once MODERN_ALL_C_OBJECTS exists)
# via MODERN_ALL_C_OBJECTS +=, using the *original* hand object's own
# output path, not one derived from the generated .c's own (differently
# prefixed) location -- see the comment there for why. A safe no-op when
# modern.mk is included standalone (e.g. by test fixtures that don't
# `include generated_data.mk`): GENERATED_DATA_LINKED_HAND_SOURCES is then
# simply empty/undefined, so this filters out nothing.
MODERN_ALL_C_SOURCES := $(filter-out $(GENERATED_DATA_LINKED_HAND_SOURCES),$(MODERN_ALL_C_SOURCES))
ifeq ($(MODERN_INTERNAL_AUTOPLAY_STRATEGY_ROUTER_ABSENT),1)
MODERN_ALL_C_SOURCES := $(filter-out src/expansion_autoplay_strategies.c,$(MODERN_ALL_C_SOURCES))
endif

MODERN_ALL_DATA_C_SOURCES ?= $(wildcard src/data/*.c src/data/mapanim/*.c src/data/menu/*.c src/data/ending/*.c src/data/worldmap/*.c src/data/ui/*.c)

ifneq ($(filter-out $(MODERN_ALL_C_SOURCES) $(MODERN_ALL_DATA_C_SOURCES),$(FE8_PROJECT_C_SLOTS)),)
$(error project replacement has no ordinary C object slot: $(filter-out $(MODERN_ALL_C_SOURCES) $(MODERN_ALL_DATA_C_SOURCES),$(FE8_PROJECT_C_SLOTS)))
endif
MODERN_ALL_C_SOURCES += $(FE8_PROJECT_C_SOURCES)
modern_c_source = $(if $(and $(filter src/msg_data.c,$(1)),$(MODERN_PROJECT_TEXT_C)),$(MODERN_PROJECT_TEXT_C),$(or $(call fe8_project_c_source,$(1)),$(1)))

# A separate default list from MODERN_COHORT_ASM_SOURCES (not derived from
# it), so a caller overriding one does not silently blank out the other.
MODERN_ALL_ASM_SOURCES ?= \
	src/libagbsyscall.s \
	asm/arm.s \
	asm/arm_call.s

# tools/preproc expands INCBIN_U8/INCBIN_U16 macros into inline literal byte
# arrays but leaves #include directives untouched; tools/scaninc reports both
# the header includes and the INCBIN binary/graphics asset paths of a raw,
# un-preprocessed data source file.
MODERN_PREPROC ?= tools/preproc/preproc$(EXE)
MODERN_SCANINC ?= tools/scaninc/scaninc$(EXE)

# Explicit host build rule for the default tools/scaninc/scaninc$(EXE),
# parallel to the top-level Makefile's own $(PREPROC) rule. Without this,
# the .assets.d rule below's own "$(MODERN_SCANINC)" prerequisite would be
# reachable, when missing, only through GNU Make's built-in implicit rule
# chain (%: %.o, %.o: %.cpp): that chain compiles just scaninc.cpp (missing
# c_file.cpp/asm_file.cpp/source_file.cpp) with default host flags plus any
# CPPFLAGS already exported for the legacy agbcc pipeline (e.g. -nostdinc),
# producing a broken link or a "cstdio: No such file or directory" failure
# instead of a correct scaninc binary. This exact-path explicit rule always
# takes precedence over that implicit chain and builds scaninc the correct
# way, using its own Makefile's host C++ flags. An overridden MODERN_SCANINC
# pointing elsewhere never matches this literal target path, so it is
# unaffected. The prerequisite list is $(wildcard)-based (evaluated once at
# parse time) rather than literal filenames, so a prebuilt/stubbed scaninc
# binary sitting next to no (or different) sources -- e.g. test fixtures --
# is still treated as already up to date instead of failing with "No rule
# to make target tools/scaninc/scaninc.cpp".
tools/scaninc/scaninc$(EXE): $(wildcard tools/scaninc/*.cpp tools/scaninc/*.h tools/scaninc/Makefile)
	+$(modern_recursive_make) -C tools/scaninc

# --- Localization catalog availability/paths (issue #18 sprint 1) ----------
# Computed here (early, before MODERN_ALL_C_OBJECTS/MODERN_ALL_OBJECTS are
# finalized just below) purely from file existence -- never from a
# resolved config identity -- exactly like MODERN_EXPANSION_CONFIG_AVAILABLE
# further down, so a real checkout (which always has both files committed)
# always registers the generated catalog object, while a minimal synthetic
# modern.mk-only fixture tree (neither file present) safely no-ops instead
# of failing to find a rule for a target nothing added to
# MODERN_ALL_C_OBJECTS. The generated catalog/header/budget files
# themselves live under $(MODERN_BUILD_ROOT) and use a config-specific
# directory. A debug-only registry message retains its stable ID/header
# macro in release but is intentionally omitted from the release catalog
# payload, so debug and release content must never share generated output.
#
# Issue #18 sprint 5 root-cause fix: this used to be a single, hardcoded
# "build/expansion-localization" path shared by *every* build root,
# including expansion-modern-localization-runtime-multi-check's own
# recursive `+$(MAKE) expansion-modern-rom MODERN_BUILD_ROOT=build/
# expansion-modern-multi ...` sub-invocation (modern.mk's own
# "Localization runtime checks" section below). Content-wise this was
# always safe (the generator is a pure function of the registry/catalog,
# never of MODERN_BUILD_ROOT/MODERN_CONFIG/EXPANSION_ENABLED_LOCALES), but
# *process*-wise it meant the default single-locale build and the
# multi-locale build's own independent `make` process tree both read/wrote
# the exact same on-disk generated header/catalog/budget files -- a real
# recursive-make/shared-output hazard (see the "&:" grouped-target comment
# on the generation recipe below for the *intra*-process-tree version of
# this same class of hazard, which grouped targets already close) whenever
# two independent process trees raced this shared path (observed as a
# transient "missing generated header" clean-build failure specifically on
# the multi-locale build). Keying this path off $(MODERN_BUILD_ROOT)
# instead gives the default build and every recursively-invoked
# alternate-build-root sub-make (multi-locale today; any future one) its
# own private, non-shared copy -- eliminating the cross-process-tree race
# at its root instead of merely documenting a "never run this with -j"
# workaround. A useful side effect: expansion-modern-clean's `$(RM) -r
# $(MODERN_BUILD_ROOT)` now also cleans this build root's own generated
# localization output, instead of silently leaving it behind under a
# sibling path clean never touched.
MODERN_LOCALIZATION_CLI := scripts/localization/cli.py
MODERN_LOCALIZATION_REGISTRY := $(or $(FE8_PROJECT_UI_REGISTRY),texts/expansion/registry.json)
MODERN_LOCALIZATION_AVAILABLE := $(and $(wildcard $(MODERN_LOCALIZATION_CLI)),$(wildcard $(MODERN_LOCALIZATION_REGISTRY)))
MODERN_LOCALIZATION_ROOT := $(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_OUTPUT_DIR)/expansion-localization,$(MODERN_BUILD_ROOT)/expansion-localization/$(MODERN_CONFIG))
MODERN_LOCALIZATION_GENERATED_DIR := $(MODERN_LOCALIZATION_ROOT)/generated
MODERN_LOCALIZATION_CATALOG_C := $(MODERN_LOCALIZATION_GENERATED_DIR)/expansion_locale_catalog.c
MODERN_LOCALIZATION_MSG_IDS_H := $(MODERN_LOCALIZATION_GENERATED_DIR)/expansion_msg_ids.h
MODERN_LOCALIZATION_BUDGET_JSON := $(MODERN_LOCALIZATION_GENERATED_DIR)/budget.json
MODERN_LOCALIZATION_EMISSION_PROFILE := $(if $(filter debug,$(MODERN_CONFIG)),debug,release)
# Kept only as an atomically published compatibility header for dependency
# files written before catalog payloads became profile-specific. New objects
# depend on MODERN_LOCALIZATION_MSG_IDS_H above; the stable-ID header here is
# safe because it never filters debug-only IDs.
MODERN_LOCALIZATION_LEGACY_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_OUTPUT_DIR)/expansion-localization/compat,$(MODERN_BUILD_ROOT)/expansion-localization/generated)
MODERN_LOCALIZATION_LEGACY_MSG_IDS_H := $(MODERN_LOCALIZATION_LEGACY_GENERATED_DIR)/expansion_msg_ids.h

# --- Full-game CJK catalog (issue #18 game-catalog slice) -------------------
# The validated production EXPANSION_ENABLED_LOCALES profile is the only
# source of truth for framework identity, full-game catalogs, and localized
# fonts. The generator receives the selected real CJK subset in stable locale
# order; English is emitted once as the bounded fallback whenever that subset
# is non-empty. English/qps-only profiles emit no full-game localization
# payload and keep the historical message buffer/decoder path.
MODERN_COMMA := ,
MODERN_ENABLED_LOCALE_WORDS := $(strip \
	$(subst $(MODERN_COMMA), ,$(EXPANSION_ENABLED_LOCALES)))
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES :=
ifneq ($(filter ja,$(MODERN_ENABLED_LOCALE_WORDS)),)
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := ja
endif
ifneq ($(filter zh-Hans,$(MODERN_ENABLED_LOCALE_WORDS)),)
 ifeq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := zh-Hans
 else
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES),zh-Hans
 endif
endif
ifneq ($(filter fr,$(MODERN_ENABLED_LOCALE_WORDS)),)
 ifeq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := fr
 else
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES),fr
 endif
endif
ifneq ($(filter de,$(MODERN_ENABLED_LOCALE_WORDS)),)
 ifeq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := de
 else
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES),de
 endif
endif
ifneq ($(filter es,$(MODERN_ENABLED_LOCALE_WORDS)),)
 ifeq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := es
 else
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES),es
 endif
endif
ifneq ($(filter it,$(MODERN_ENABLED_LOCALE_WORDS)),)
 ifeq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := it
 else
MODERN_GAME_LOCALIZATION_CATALOG_LOCALES := $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES),it
 endif
endif
MODERN_GAME_LOCALIZATION_AVAILABLE := $(and \
	$(wildcard scripts/localization/game_catalog/cli.py),\
	$(wildcard scripts/localization/game_locales/fixed_width_labels.py),\
	$(wildcard texts/locales/fixed_width_display_aliases.json),\
	$(wildcard texts/locales/mapping/fe8u_target_map.json),\
	$(wildcard texts/locales/mapping/fe8eu_to_fe8u.json))
MODERN_GAME_LOCALIZATION_ROOT := $(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_OUTPUT_DIR)/game-localization,$(MODERN_BUILD_ROOT)/game-localization)
MODERN_GAME_LOCALIZATION_GENERATED_DIR := $(MODERN_GAME_LOCALIZATION_ROOT)/generated
MODERN_GAME_LOCALIZATION_CONFIG_H := $(MODERN_GAME_LOCALIZATION_GENERATED_DIR)/localized_game_text_data.h
MODERN_GAME_LOCALIZATION_HEADER := $(MODERN_GAME_LOCALIZATION_GENERATED_DIR)/game_localization_catalog.h
MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER := $(MODERN_GAME_LOCALIZATION_GENERATED_DIR)/game_localization_declarations.h
MODERN_GAME_LOCALIZATION_C := $(MODERN_GAME_LOCALIZATION_GENERATED_DIR)/game_localization_catalog.c
MODERN_GAME_LOCALIZATION_REPORT_JSON := $(MODERN_GAME_LOCALIZATION_GENERATED_DIR)/game_localization_report.json
MODERN_GAME_LOCALIZATION_BUDGET_JSON := $(MODERN_GAME_LOCALIZATION_GENERATED_DIR)/game_localization_budget.json
MODERN_TEXT_ADMISSION_REPORT := $(MODERN_OUTPUT_DIR)/english-text-admission.json

ifneq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
 ifeq ($(strip $(MODERN_GAME_LOCALIZATION_AVAILABLE)),)
  $(error Full-game localization inputs/generator are unavailable)
 endif
 MODERN_CFLAGS += -I$(MODERN_GAME_LOCALIZATION_GENERATED_DIR)
endif

# Lets a future sprint's C source #include "expansion_msg_ids.h" (the
# generated EXP_MSG_* numeric-id header) without a further modern.mk change;
# sprint 1 itself has no such consumer yet (src/expansion_locale.c only
# uses the `extern` data declarations already reachable via -Iinclude, see
# include/expansion_locale.h's own file comment for why). A safe no-op
# when MODERN_LOCALIZATION_AVAILABLE is empty.
ifneq ($(strip $(MODERN_LOCALIZATION_AVAILABLE)),)
MODERN_CFLAGS += -I$(MODERN_LOCALIZATION_GENERATED_DIR)
endif

MODERN_BGM_REGISTRY_JSON := src/data/bgm_registry.json
MODERN_BGM_REGISTRY_SCRIPT := scripts/modernize/bgm_registry.py
MODERN_BGM_REGISTRY_C := src/expansion_bgm_data.c
MODERN_BGM_REGISTRY_AVAILABLE := $(and \
	$(wildcard $(MODERN_BGM_REGISTRY_JSON)),\
	$(wildcard $(MODERN_BGM_REGISTRY_SCRIPT)))
ifneq ($(strip $(MODERN_BGM_REGISTRY_AVAILABLE)),)
ifeq (,$(findstring $(MODERN_BGM_REGISTRY_C),$(MODERN_ALL_C_SOURCES)))
MODERN_ALL_C_SOURCES += $(MODERN_BGM_REGISTRY_C)
endif
endif

MODERN_ALL_C_OBJECTS := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_ALL_C_SOURCES:.c=.o))
MODERN_TEXT_COMPILE_CONTEXT := $(MODERN_OUTPUT_DIR)/selected-text-inputs.json
MODERN_TEXT_FONT_OBJECTS := \
	$(MODERN_OUTPUT_DIR)/src/fontgrp.o \
	$(MODERN_OUTPUT_DIR)/src/fontgrp-data.o \
	$(MODERN_OUTPUT_DIR)/src/data/localized_font_data.o

# Reinstate a linked table's object at exactly its *original* (hand
# source's) output path, e.g. $(MODERN_OUTPUT_DIR)/src/data_classes.o --
# not $(MODERN_OUTPUT_DIR)/build/generated/data/data_classes.o (which is
# what deriving it from GENERATED_DATA_LINKED_C via the ordinary
# addprefix/:.c=.o substitution above would give). This is deliberate, not
# cosmetic: MODERN_ELF_OBJECTS_LST/MANIFEST (further below) both
# alphabetically $(sort) the full object-path list before writing the
# linker's response file, so the modern ELF's final .data/.bss placement
# is controlled by each object's path string, not by MODERN_ALL_C_SOURCES'
# list order -- a "build/generated/data/..." object would sort before
# every "src/..." object regardless of position in the sources list,
# shifting every other object's address and spuriously breaking the
# debugtools/savefmt runtime checkpoint fixtures' recorded absolute
# addresses even though no code changed. Reusing the exact original path
# keeps the linked table's object in precisely the same sorted slot the
# hand object always occupied. An explicit (non-pattern) rule for that
# same literal path is defined further below, after $(MODERN_CC)/
# $(MODERN_CFLAGS) exist; GNU Make always prefers an explicit rule over
# the generic `$(MODERN_OUTPUT_DIR)/%.o: %.c` pattern rule for the same
# target, so this never falls back to (re)compiling the real, on-disk
# src/data_classes.c. A safe no-op when GENERATED_DATA_LINKED_HAND_SOURCES
# is undefined (modern.mk included standalone).
MODERN_ALL_C_OBJECTS += $(addprefix $(MODERN_OUTPUT_DIR)/,$(GENERATED_DATA_LINKED_HAND_SOURCES:.c=.o))

# Issue #5 Batch 3a: $(GENERATED_DATA_CH2_UNITS_OBJECT) (generated_data.mk)
# is additive, not a replacement -- src/events_udefs.c has no "original
# hand path" to reuse the way GENERATED_DATA_LINKED_HAND_SOURCES does
# above, since it stays fully linked itself (only its Chapter 2 prefix
# slice is guarded out, internally, by the macro described in
# generated_data.mk). Reinstating it at its own build/generated/data/
# path would sort ("build/..." < "src/...") before every "src/..."
# object once $(sort) orders MODERN_ELF_OBJECTS_LST/MANIFEST (see the
# comment above this one), shifting far more than just Chapter 2's
# data. Instead it's reinstated at a synthetic slot path chosen so it
# sorts immediately between src/events_trapdata.o and src/events_udefs.o
# -- the same adjacency ldscript.txt gives it in the legacy build (see
# generated_data.mk's own comment for the full reasoning) -- so no other
# object's relative order changes. A safe no-op when
# GENERATED_DATA_CH2_UNITS_OBJECT is undefined (modern.mk included
# standalone). An explicit (non-pattern) rule for this literal target
# path is defined further below, alongside GENERATED_DATA_MODERN_OVERRIDE_RULES.
ifneq ($(strip $(GENERATED_DATA_CH2_UNITS_OBJECT)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/events_u-ch2units.o
endif

# Issue #5 Batch 3b: $(GENERATED_DATA_CH2_TRAPS_OBJECT) (generated_data.mk)
# is the same kind of additive object as the units one just above --
# src/events_trapdata.c has no "original hand path" to reuse (it stays
# fully linked, only its two non-adjacent Ch2 blocks are guarded out).
# Unlike units, this generated object itself defines its two symbols in
# two different sections (.data for TrapData_Event_Ch2, .data.trapch2hard
# for TrapData_Event_Ch2Hard) so legacy's ldscript.txt can place each at
# its own exact original address -- but modern's build links whole
# objects (not per-input-section) and only needs a single, deterministic,
# adjacency-preserving sort slot, so one synthetic path suffices here,
# chosen so it sorts immediately before src/events_trapdata.o (same
# "-" < any alnum trick as the units slot above) and therefore doesn't
# shift any other object's relative order. A safe no-op when
# GENERATED_DATA_CH2_TRAPS_OBJECT is undefined (modern.mk included
# standalone). An explicit (non-pattern) rule for this literal target
# path is defined further below, alongside GENERATED_DATA_MODERN_OVERRIDE_RULES.
ifneq ($(strip $(GENERATED_DATA_CH2_TRAPS_OBJECT)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/events_t-ch2traps.o
endif

# Issue #5 Batch 3c: $(GENERATED_DATA_CH2_SHOPS_OBJECT) (generated_data.mk)
# is the same kind of additive object as units/traps just above --
# src/events_shoplist.c has no "original hand path" to reuse (it stays
# fully linked, only its single ShopList_Event_Ch2Armory array is guarded
# out). A single synthetic path suffices here, chosen so it sorts
# immediately before src/events_shoplist.o (same "-" < any alnum trick as
# the units/traps slots above) and therefore doesn't shift any other
# object's relative order. A safe no-op when GENERATED_DATA_CH2_SHOPS_OBJECT
# is undefined (modern.mk included standalone). An explicit (non-pattern)
# rule for this literal target path is defined further below, alongside
# GENERATED_DATA_MODERN_OVERRIDE_RULES.
ifneq ($(strip $(GENERATED_DATA_CH2_SHOPS_OBJECT)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/events_sh-ch2shops.o
endif

# Issue #5 Batch 3d: $(GENERATED_DATA_CH2_EVENTLISTS_OBJECT)
# (generated_data.mk) is the same kind of additive object as units/
# traps/shops just above -- src/events_info.c has no "original hand
# path" to reuse (it stays fully linked, only its guarded
# "events/ch2-eventinfo.h" include is excluded). A single synthetic path
# suffices here, chosen so it sorts immediately before src/events_info.o
# (same "-" < any alnum trick as the units/traps/shops slots above,
# using "events_i-" so it still sorts ahead of "events_info") and
# therefore doesn't shift any other object's relative order. A safe
# no-op when GENERATED_DATA_CH2_EVENTLISTS_OBJECT is undefined (modern.mk
# included standalone). An explicit (non-pattern) rule for this literal
# target path is defined further below, alongside
# GENERATED_DATA_MODERN_OVERRIDE_RULES.
ifneq ($(strip $(GENERATED_DATA_CH2_EVENTLISTS_OBJECT)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/events_i-ch2eventlists.o
endif

ifneq ($(strip $(GENERATED_DATA_CHAPTEROBJECTIVES_C)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/expansion_chapter_objectives-data.o
endif

ifneq ($(strip $(GENERATED_DATA_AUTOPLAYSTRATEGIES_C)),)
ifneq ($(MODERN_INTERNAL_AUTOPLAY_STRATEGY_ROUTER_ABSENT),1)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/expansion_autoplay_strategies-data.o
endif
endif

# Issue #5 Batch 1 (mechanics): $(GENERATED_DATA_TERRAINSTATS_OBJECT)
# (generated_data.mk) is the same kind of additive object as units/
# traps/shops/eventlists just above -- src/data_terrains.c has no
# "original hand path" to reuse (it stays fully linked, only its two
# non-adjacent groups of 8 terrain combat/heal stat arrays are guarded
# out). Unlike units, this generated object itself defines its symbols
# in two different sections (.data for the 6 Avo/Def/Res arrays,
# .data.terrainheal for HealAmount/HealsStatus) so legacy's ldscript.txt
# can place each group at its own exact original address -- but modern's
# build links whole objects (not per-input-section) and only needs a
# single, deterministic, adjacency-preserving sort slot, so one synthetic
# path suffices here, chosen so it sorts immediately before
# src/data_terrains.o (same "-" < any alnum trick as the units/traps/
# shops/eventlists slots above) and therefore doesn't shift any other
# object's relative order. A safe no-op when
# GENERATED_DATA_TERRAINSTATS_OBJECT is undefined (modern.mk included
# standalone). An explicit (non-pattern) rule for this literal target
# path is defined further below, alongside
# GENERATED_DATA_MODERN_OVERRIDE_RULES.
ifneq ($(strip $(GENERATED_DATA_TERRAINSTATS_OBJECT)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/data_t-terrainstats.o
endif

# Issue #5 Batch 2 (mechanics): $(GENERATED_DATA_MOVECOST_OBJECT)
# (generated_data.mk) is the same kind of additive object, sharing
# src/data_terrains.c with terrainstats just above -- its two generated
# sections (.data for the 32 Normal/DemonKing/Ballista/Rain arrays,
# .data.movecostsnow for the 15 Snow arrays) collapse to a single
# synthetic sort slot here, same as terrainstats' own slot. Chosen as
# "data_t-movecost.o" so it sorts immediately before
# "data_t-terrainstats.o" (both share the "data_t-" prefix; 'm' < 't'),
# which itself already sorts immediately before src/data_terrains.o --
# forming a stable three-in-a-row cluster (movecost, terrainstats,
# terrains) that doesn't shift any other object's relative order. A safe
# no-op when GENERATED_DATA_MOVECOST_OBJECT is undefined (modern.mk
# included standalone). An explicit (non-pattern) rule for this literal
# target path is defined further below, alongside
# GENERATED_DATA_MODERN_OVERRIDE_RULES.
ifneq ($(strip $(GENERATED_DATA_MOVECOST_OBJECT)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/data_t-movecost.o
endif

# Issue #5 Batch 3 (mechanics): $(GENERATED_DATA_WEAPONTRIANGLE_OBJECT)
# (generated_data.mk) is the same kind of additive object as
# terrainstats/movecost above -- src/bmbattle.c has no "original hand
# path" to reuse (it stays fully linked, only its single
# sWeaponTriangleRules[] table is guarded out). Unlike terrainstats/
# movecost, this generated object defines just one symbol in a single
# section, so one synthetic sort slot suffices, chosen as
# "src/bmb-weapontriangle.o" so it sorts immediately before
# src/bmbattle.o (the only other src/bmb*.o object; "-" < any alnum, so
# "bmb-" sorts ahead of "bmbattle") and therefore doesn't shift any
# other object's relative order. A safe no-op when
# GENERATED_DATA_WEAPONTRIANGLE_OBJECT is undefined (modern.mk included
# standalone). An explicit (non-pattern) rule for this literal target
# path is defined further below, alongside
# GENERATED_DATA_MODERN_OVERRIDE_RULES.
ifneq ($(strip $(GENERATED_DATA_WEAPONTRIANGLE_OBJECT)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/bmb-weapontriangle.o
endif

# Issue #18 sprint 1: the generated locale catalog .c
# ($(MODERN_LOCALIZATION_CATALOG_C), under $(MODERN_BUILD_ROOT)/expansion-localization/
# generated/ -- never a committed source directory) has no "original hand
# path" to reuse (there is no hand-written predecessor; it is brand new
# this sprint, defining the `extern const` data
# include/expansion_locale.h declares). A synthetic path is registered
# instead, chosen to sort immediately before src/expansion_locale.o (the
# hand-written resolver, itself already picked up by the ordinary
# MODERN_ALL_C_SOURCES wildcard above -- "-" < "." so
# "expansion_locale-catalog.o" sorts ahead of "expansion_locale.o") purely
# for readability; unlike the Issue #5 slots above, there is no
# pre-existing legacy layout this needs to avoid shifting; since this
# object is entirely new content, some shift in later objects' addresses
# relative to a build that predates issue #18 is expected and harmless
# (this sprint does not yet link into any address-sensitive checkpoint
# fixture -- see this sprint's own DONE criteria). A safe no-op when
# MODERN_LOCALIZATION_AVAILABLE is empty (modern.mk included standalone,
# or a fixture tree missing scripts/localization or texts/expansion). An
# explicit (non-pattern) compile rule for this literal target path is
# defined further below, alongside the generation stamp.
ifneq ($(strip $(MODERN_LOCALIZATION_AVAILABLE)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/expansion_locale-catalog.o
endif

ifneq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/localized_game_text-catalog.o
endif

# Issue #43: the validated chapter/screen presentation manifest is generated
# under build/ and linked as an additive object. Its fallback-only records
# preserve the existing static title graphics unless a future project
# supplies an explicitly validated optional asset. Keep this conditional so
# standalone modern.mk test fixtures without the presentation data do not
# acquire an unreachable generated prerequisite.
MODERN_UI_PRESENTATION_MANIFEST_C := $(GENERATED_DATA_OUT_DIR)/expansion_ui_presentation_manifest.c
MODERN_UI_PRESENTATION_AVAILABLE := $(and \
	$(wildcard src/data/ui_presentation.json),\
	$(wildcard scripts/generated_data/ui_presentation/schema.py))
ifneq ($(strip $(MODERN_UI_PRESENTATION_AVAILABLE)),)
MODERN_ALL_C_OBJECTS += $(MODERN_OUTPUT_DIR)/src/expansion_ui_presentation_manifest.o
endif

MODERN_ALL_DATA_PRE := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_ALL_DATA_C_SOURCES:.c=.pre.c))
MODERN_ALL_DATA_OBJECTS := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_ALL_DATA_C_SOURCES:.c=.o))
MODERN_ALL_ASM_OBJECTS := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_ALL_ASM_SOURCES:.s=.o))
MODERN_ALL_OBJECTS := $(MODERN_ALL_C_OBJECTS) $(MODERN_ALL_DATA_OBJECTS) $(MODERN_ALL_ASM_OBJECTS)
MODERN_ALL_DEPS := $(MODERN_ALL_C_OBJECTS:.o=.d) $(MODERN_ALL_DATA_OBJECTS:.o=.d) $(MODERN_ALL_ASM_OBJECTS:.o=.d)

# One deterministic, scaninc-derived asset dependency file per data C
# source (mirroring the .pre.c/.o naming), generated and `include`d (see
# the asset dependency bootstrap section below the .pre.c/.o rules) before
# any .pre.c/.o recipe is ever considered, so missing INCBIN graphics/
# binary assets become ordinary prerequisites on the very first
# invocation instead of surfacing only after a failed build.
MODERN_ALL_DATA_ASSET_DEPS := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_ALL_DATA_C_SOURCES:.c=.assets.d))

# A related but distinct first-invocation gap: ordinary (non-data)
# MODERN_ALL_C_SOURCES files can #include a *generated* header that is not
# an INCBIN asset (e.g. src/chapterdata.c includes the JSON-generated
# src/data/chapter_settings.h from json_data_rules.mk). scaninc cannot
# discover this: it silently drops any #include it cannot fopen() on disk
# (see tools/scaninc/scaninc.cpp), so it never reports a not-yet-generated
# header at all. GCC/cpp's own "-MM -MG" ("assume missing headers are
# generated") is the correct tool here instead -- it is what the legacy
# Makefile's own $(MAKEDEP)/-MG step already relies on for exactly this
# case. One dependency file per normal C source, targeting its .o directly
# (there is no .pre.c stage for these sources).
MODERN_ALL_C_HEADER_DEPS := $(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_ALL_C_SOURCES:.c=.headers.d))

MODERN_PROJECT_DATA_TARGETS := \
	$(GENERATED_DATA_LINKED_C) $(GENERATED_DATA_CH2_UNITS_C) $(GENERATED_DATA_CH2_TRAPS_C) \
	$(GENERATED_DATA_CH2_SHOPS_C) $(GENERATED_DATA_CH2_EVENTLISTS_VALIDATED_STAMP) \
	$(GENERATED_DATA_TERRAINSTATS_C) $(GENERATED_DATA_MOVECOST_C) \
	$(GENERATED_DATA_WEAPONTRIANGLE_C) $(GENERATED_DATA_CHAPTEROBJECTIVES_C) \
	$(GENERATED_DATA_AUTOPLAYSTRATEGIES_C) $(GENERATED_DATA_ITEM_CAP_STAMP) \
	$(GENERATED_DATA_ACTIVE_OUTPUTS) $(GENERATED_DATA_CONTENT_TEXT_HEADER) \
	$(MODERN_UI_PRESENTATION_MANIFEST_C)
ifneq ($(filter-out default,$(FE8_PROJECT)),)
$(MODERN_ALL_OBJECTS) $(MODERN_COHORT_C_OBJECTS) $(MODERN_ALL_DATA_PRE) \
$(MODERN_ALL_C_HEADER_DEPS) $(MODERN_ALL_DATA_ASSET_DEPS) \
$(MODERN_PROJECT_DATA_TARGETS): $(FE8_PROJECT_DECLARATION)
$(MODERN_PROJECT_DATA_TARGETS): $(FE8_PROJECT_DATA_INPUTS) $(FE8_PROJECT_UI_INPUTS)
endif

ifneq ($(strip $(MODERN_PROJECT_MSG_HEADER)),)
$(MODERN_ALL_C_OBJECTS) $(MODERN_ALL_DATA_OBJECTS) $(MODERN_COHORT_C_OBJECTS): $(MODERN_PROJECT_MSG_HEADER)
# Order-only on included .headers.d files so FORCE_MODERN_PROJECT_TEXT (&:)
# cannot trigger an infinite remake-restart loop on GNU Make 4.3 when msg.h
# is content-stable; msg.h only defines numeric macros and never #includes
# headers, while all .o targets above keep the normal prerequisite.
$(MODERN_ALL_C_HEADER_DEPS): | $(MODERN_PROJECT_MSG_HEADER)
$(MODERN_PROJECT_DATA_TARGETS): $(MODERN_PROJECT_MSG_HEADER)
generated-data-validate generated-data-generate generated-data-manifest \
generated-data-manifest-check generated-data-idspace-active \
generated-data-idspace-active-check: $(MODERN_PROJECT_MSG_HEADER)
ifeq ($(EXPANSION_STARTER_CONTENT),1)
generated-data-content-text: $(MODERN_PROJECT_MSG_HEADER)
endif
game-localization-validate game-localization-generate game-localization-budget \
game-localization-width-check game-localization-leakage-audit \
game-localization-leakage-check: $(MODERN_PROJECT_MSG_HEADER)
endif

# Only these goals ever touch the full data/normal C source lists;
# expansion-modern-cohort, expansion-modern-toolchain-check, and
# expansion-modern-clean must stay untouched by (and not pay the cost of)
# scanning sources they do not build.
MODERN_ALL_SOURCE_GOALS := \
	expansion-modern-all \
	expansion-modern-elf \
	expansion-modern-rom \
	expansion-modern-boot-check \
	expansion-modern-savefmt-check \
	expansion-modern-itemexpansion-check \
	expansion-modern-custom-spell-check \
	expansion-modern-title-check \
	expansion-modern-debugtools-check \
	expansion-modern-debugtools-timer-check \
	expansion-modern-debugtools-map-check \
	expansion-modern-debugtools-music-check \
	expansion-modern-debugtools-face-check \
	expansion-modern-debugtools-win-check \
	expansion-modern-debugtools-tools-check \
	expansion-modern-debug-save-fixture-check \
	expansion-modern-debugtools-phase-control-check \
	expansion-modern-debugtools-diagnostics-check \
	expansion-modern-debugtools-prep-check \
	expansion-modern-debugtools-ch4prep-check \
	expansion-modern-debugtools-selector-check \
	expansion-modern-newgame-check \
	expansion-modern-combat-check \
	expansion-modern-saveload-check \
	expansion-modern-aoe-check \
	expansion-modern-budget \
	expansion-modern-budget-check \
	expansion-modern-relocs \
	expansion-modern-overlay-audit \
	expansion-modern-shifted-check \
	expansion-modern-linker-check

CLEAN_DIRS += $(MODERN_SELECTED_BUILD_ROOT)

.PHONY: $(MODERN_GOALS)

expansion-modern-toolchain-check:
	@set -eu; \
	cc='$(MODERN_CC)'; \
	cc_path=$$(command -v "$$cc" 2>/dev/null || true); \
	if [ -z "$$cc_path" ] || [ ! -x "$$cc_path" ]; then \
		printf '%s\n' "error: modern compiler not found: $$cc" >&2; \
		printf '%s\n' "Install gcc-arm-none-eabi or set MODERN_TOOLCHAIN_ROOT/MODERN_CC." >&2; \
		exit 1; \
	fi; \
	version=$$("$$cc" $(MODERN_BINUTILS_FLAG) --version 2>&1) || { \
		printf '%s\n' "error: failed to run modern compiler: $$cc" >&2; \
		exit 1; \
	}; \
	printf 'Modern compiler: %s\n' "$$(printf '%s\n' "$$version" | sed -n '1p')"; \
	target=$$("$$cc" $(MODERN_BINUTILS_FLAG) -dumpmachine 2>&1) || { \
		printf '%s\n' "error: could not query modern compiler target: $$cc" >&2; \
		exit 1; \
	}; \
	if [ "$$target" != arm-none-eabi ]; then \
		printf "error: modern compiler targets '%s'; expected 'arm-none-eabi'\n" "$$target" >&2; \
		exit 1; \
	fi; \
	printf 'Modern target: %s\n' "$$target"; \
	assembler=$$("$$cc" $(MODERN_BINUTILS_FLAG) -print-prog-name=as 2>&1) || { \
		printf '%s\n' "error: could not resolve the assembler used by modern GCC" >&2; \
		exit 1; \
	}; \
	case "$$assembler" in \
		/*) resolved_as="$$assembler" ;; \
		*) resolved_as=$$(command -v "$$assembler" 2>/dev/null || true) ;; \
	esac; \
	if [ -z "$$resolved_as" ] || [ ! -x "$$resolved_as" ]; then \
		printf "error: modern GCC resolved assembler '%s', but it is not executable\n" "$$assembler" >&2; \
		printf '%s\n' "Install binutils-arm-none-eabi or set MODERN_BINUTILS_DIR." >&2; \
		exit 1; \
	fi; \
	printf 'Modern assembler: %s\n' "$$resolved_as"; \
	if ! printf '%s\n' '#include "global.h"' | \
		"$$cc" $(MODERN_DRIVER_FLAGS) $(MODERN_ARCH_FLAGS) $(MODERN_LANGUAGE_FLAGS) \
		$(MODERN_DEFINE_FLAGS) $(MODERN_INCLUDE_FLAGS) -fsyntax-only -x c -; then \
		printf '%s\n' "error: modern GCC cannot parse include/global.h and its standard headers." >&2; \
		printf '%s\n' "Install newlib headers (Ubuntu: libnewlib-arm-none-eabi) or set MODERN_NEWLIB_INCLUDE." >&2; \
		exit 1; \
	fi; \
	if ! printf '%s\n' 'void modern_arm7tdmi_thumb_probe(void) {}' | \
		"$$cc" $(MODERN_DRIVER_FLAGS) $(MODERN_ARCH_FLAGS) $(MODERN_ABI_FLAGS) \
		-ffreestanding -fno-pic -fno-pie -c -x c -o /dev/null -; then \
		printf '%s\n' "error: ARM7TDMI Thumb/interwork compile probe failed." >&2; \
		printf '%s\n' "Check the GCC/binutils pairing and MODERN_BINUTILS_DIR." >&2; \
		exit 1; \
	fi; \
	printf 'Modern flags: ARM7TDMI Thumb/interwork; config=%s; ABI=%s\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'

expansion-modern-cohort: expansion-modern-toolchain-check $(MODERN_COHORT_OBJECTS)
	@printf 'Built %s modern relocatable objects in %s\n' \
		'$(words $(MODERN_COHORT_OBJECTS))' '$(MODERN_OUTPUT_DIR)'

$(MODERN_COHORT_OBJECTS): | expansion-modern-toolchain-check

# Full-source cohort target. Builds every currently supported C translation
# unit (normal + preprocessed data) and the three supported handwritten
# assembly files to relocatable objects only. This does not link, boot, or
# claim runtime readiness, and it does not replace expansion-modern-cohort,
# which remains the fast/default migration target.
expansion-modern-all: expansion-modern-toolchain-check \
	expansion-modern-bgm-registry-check $(MODERN_ALL_OBJECTS)
	@printf 'Built %s modern relocatable objects in %s\n' \
		'$(words $(MODERN_ALL_OBJECTS))' '$(MODERN_OUTPUT_DIR)'

$(MODERN_ALL_OBJECTS): | expansion-modern-toolchain-check

.SECONDEXPANSION:
modern_empty :=
modern_space := $(modern_empty) $(modern_empty)
modern_tool_prerequisite = $(if $(filter 1,$(MODERN_DRY_RUN)),,$(subst $(modern_space),\$(modern_space),$(1)))
MODERN_TEXT_NATIVE_MAKE := $(MAKE)
MODERN_TEXT_NATIVE_MAKEFILES := $(MODERN_TEXT_COMPILE_CONTEXT).makefiles
# Keep C target scopes, but do not enter recursive non-C/link preparation.
modern_text_native_plan = $(MODERN_TEXT_NATIVE_MAKE) --no-print-directory -r -n -B \
	NODEP=1 MODERN_DRY_RUN=1 \
	-o expansion-modern-toolchain-check -o expansion-modern-link-prepare \
	-o "$(MODERN_MGFEMBP_PAYLOAD)" \
	-o "$(GENERATED_DATA_CH2_EVENTLISTS_C)" \
	-o "$(MODERN_TEXT_COMPILE_CONTEXT)" expansion-modern-toolchain-check
.PHONY: expansion-modern-text-inputs _expansion-modern-text-object-plan
expansion-modern-text-inputs: $(MODERN_TEXT_COMPILE_CONTEXT)

$(dir $(MODERN_TEXT_COMPILE_CONTEXT)):
	@mkdir -p "$(@D)"

$(MODERN_TEXT_COMPILE_CONTEXT): FORCE | $(dir $(MODERN_TEXT_COMPILE_CONTEXT))
	$(if $(findstring n,$(filter-out -%,$(firstword $(MAKEFLAGS)))),,$(file >$(MODERN_TEXT_NATIVE_MAKEFILES),$(MAKEFILE_LIST)))
	@$(PYTHON) -m scripts.localization.game_catalog describe-make-context \
		--output "$@" \
		--makefile-list-file "$(MODERN_TEXT_NATIVE_MAKEFILES)" \
		--invoker-pid "$(shell echo $$PPID)" \
		--invoker-goals "$(MAKECMDGOALS)" \
		--invoker-level "$(MAKELEVEL)" \
		-- $(modern_text_native_plan) _expansion-modern-text-object-plan; \
		status=$$?; rm -f "$(MODERN_TEXT_NATIVE_MAKEFILES)"; exit $$status

_expansion-modern-text-object-plan: $$(filter-out expansion-modern-text-inputs $$(MODERN_TEXT_COMPILE_CONTEXT) _expansion-modern-text-object-plan,$$(or $$(MAKECMDGOALS),$$(.DEFAULT_GOAL))) \
	$$(MODERN_ALL_C_OBJECTS) $$(MODERN_ALL_DATA_OBJECTS)
	@: fe8-selected-text-objects "$(MODERN_OUTPUT_DIR)" $(foreach object,$(MODERN_ALL_C_OBJECTS) $(MODERN_ALL_DATA_OBJECTS),"$(object)")
	@: fe8-selected-text-data $(foreach object,$(MODERN_ALL_DATA_OBJECTS),"$(object)")
	@: fe8-selected-text-assembly $(foreach object,$(sort $(MODERN_ALL_ASM_OBJECTS) $(MODERN_ELF_EXTRA_ASM_OBJECTS) $(MODERN_FE6SIO_OBJ)),"$(object)")
	@: fe8-selected-text-linker-default "$(MODERN_LD)"

MODERN_DEFAULT_CC_NAME := $(PREFIX)gcc$(EXE)
MODERN_DEFAULT_CC_PATH := $(shell command -v "$(MODERN_DEFAULT_CC_NAME)" 2>/dev/null)
ifeq ($(origin MODERN_CC_LAUNCHER),undefined)
  MODERN_DETECTED_CCACHE := $(shell command -v ccache 2>/dev/null)
  MODERN_CC_LAUNCHER = $(if $(and $(MODERN_DETECTED_CCACHE),$(if $(strip $(MODERN_DRY_RUN)),,1),$(filter $(MODERN_DEFAULT_CC_NAME) /usr/bin/$(MODERN_DEFAULT_CC_NAME) /bin/$(MODERN_DEFAULT_CC_NAME),$(MODERN_CC)),$(if $(strip $(MODERN_BINUTILS_DIR)),,1),$(filter /usr/bin/$(MODERN_DEFAULT_CC_NAME) /bin/$(MODERN_DEFAULT_CC_NAME),$(MODERN_DEFAULT_CC_PATH))),$(MODERN_DETECTED_CCACHE),)
endif

MODERN_CCACHE_ENV := CCACHE_NOHASHDIR=1 CCACHE_NOCPP2=1 CCACHE_SLOPPINESS=include_file_mtime,include_file_ctime CCACHE_COMPILERCHECK=content

define modern_compile_c
@set -e
$(if $(and $(strip $(MODERN_CC_LAUNCHER)),$(if $(strip $(MODERN_DRY_RUN)),,1)),$(MODERN_CCACHE_ENV) "$(MODERN_CC_LAUNCHER)",) "$(MODERN_CC)" $(MODERN_CFLAGS) -MMD -MP -MF "$(@:.o=.d).tmp" -MQ "$@" -c "$<" -o "$@"
@mv -f "$(@:.o=.d).tmp" "$(@:.o=.d)"
endef

define modern_compile_asm
@set -e
"$(MODERN_CC)" $(MODERN_ASFLAGS) -Wa,--MD,"$(@:.o=.d).tmp" -c "$<" -o "$@"
@mv -f "$(@:.o=.d).tmp" "$(@:.o=.d)"
endef

$(MODERN_OUTPUT_DIR)/%.o: $$(call modern_c_source,$$*.c)
	@mkdir -p "$(@D)"
	$(modern_compile_c)

ifneq ($(strip $(MODERN_UI_PRESENTATION_AVAILABLE)),)
$(MODERN_OUTPUT_DIR)/src/expansion_ui_presentation_manifest.o: $(MODERN_UI_PRESENTATION_MANIFEST_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

$(MODERN_UI_PRESENTATION_MANIFEST_C): $(or $(call generated_data_source,ui_presentation,src/data/ui_presentation.json),src/data/ui_presentation.json) \
	scripts/generated_data/ui_presentation/schema.py \
	scripts/generated_data/registry.py \
	texts/expansion/registry.json $(wildcard texts/expansion/catalog.*.json)
	$(or $(GENERATED_DATA_CLI),$(PYTHON) -m scripts.generated_data) generate --table ui_presentation --out-dir $(GENERATED_DATA_OUT_DIR)
endif

ifneq ($(strip $(MODERN_BGM_REGISTRY_AVAILABLE)),)
$(MODERN_BGM_REGISTRY_C): $(MODERN_BGM_REGISTRY_JSON) \
	$(MODERN_BGM_REGISTRY_SCRIPT) include/expansion_bgm.h \
	include/constants/songs.h include/id_space.h src/eventinfo.c
	$(PYTHON) $(MODERN_BGM_REGISTRY_SCRIPT) generate

$(MODERN_OUTPUT_DIR)/src/expansion_bgm_data.o: $(call modern_c_source,$(MODERN_BGM_REGISTRY_C)) \
	$(if $(filter $(MODERN_BGM_REGISTRY_C),$(call modern_c_source,$(MODERN_BGM_REGISTRY_C))),expansion-modern-bgm-registry-check)
	@mkdir -p "$(@D)"
	$(modern_compile_c)

expansion-modern-bgm-registry-check: $(MODERN_BGM_REGISTRY_C)
	$(PYTHON) $(MODERN_BGM_REGISTRY_SCRIPT) check
else
expansion-modern-bgm-registry-check:
	@:
endif

.PHONY: expansion-modern-bgm-registry-check bgm-registry-validate \
	bgm-registry-generate bgm-registry-check

bgm-registry-validate:
	$(PYTHON) scripts/modernize/bgm_registry.py validate

bgm-registry-generate:
	$(PYTHON) scripts/modernize/bgm_registry.py generate

bgm-registry-check:
	$(PYTHON) scripts/modernize/bgm_registry.py check

# Issue #5 Batch 2c-1: explicit (non-pattern) compile rule for each linked
# table's reinstated object (see the MODERN_ALL_C_OBJECTS += comment
# above for why its target path is the *original* hand-source object path,
# e.g. $(MODERN_OUTPUT_DIR)/src/data_classes.o, not one under
# $(GENERATED_DATA_OUT_DIR)). GNU Make always prefers an explicit rule
# over the generic `$(MODERN_OUTPUT_DIR)/%.o: %.c` pattern rule above for
# the same target, so this compiles from the generated .c unconditionally
# -- it is never satisfied by falling back to the pattern rule against the
# real, on-disk (and no longer even source-listed) hand file. Reuses the
# `src/data_<table>.c`/`data_<table>.c` naming convention already relied
# on elsewhere in generated_data.mk, so this generalizes to any future
# linked table without needing to pair up two parallel lists positionally.
define GENERATED_DATA_MODERN_OVERRIDE_RULES
$(MODERN_OUTPUT_DIR)/src/data_$(1).o: $(GENERATED_DATA_OUT_DIR)/data_$(1).c
	@mkdir -p $$(@D)
	$$(modern_compile_c)
endef

$(foreach t,$(GENERATED_DATA_LINKED_TABLES),$(eval $(call GENERATED_DATA_MODERN_OVERRIDE_RULES,$(t))))

# Issue #6: in the content profile the bundled content module compiles the
# BUILD-LOCAL generated authored-text header, so make it an explicit
# prerequisite -- the generic -MM -MG header scan only learns about it after
# a first successful compile, and this must work on a clean tree too. Only
# declared when the flag is on: a default build neither generates nor
# consumes that header.
ifeq ($(EXPANSION_STARTER_CONTENT),1)
$(MODERN_OUTPUT_DIR)/src/expansion_starter_content.o: $(GENERATED_DATA_CONTENT_TEXT_HEADER)
# A clean generated-header scan can record the literal include spelling
# before GCC can resolve the profile-specific -I directory. Keep that bare
# token as an alias of the real build-local output so any included dependency
# file remains resolvable across Make's remake/restart cycle.
$(notdir $(GENERATED_DATA_CONTENT_TEXT_HEADER)): $(GENERATED_DATA_CONTENT_TEXT_HEADER) ;
endif

# Issue #5 Batch 3a: explicit (non-pattern) compile rule for the `units`
# table's synthetic slot object (see the MODERN_ALL_C_OBJECTS +=
# comment above for why this target's path is a synthetic
# adjacency-preserving slot, not $(GENERATED_DATA_OUT_DIR)/data_ch2_units.o
# reinstated at some "original" path -- there is no original path, since
# this object is additive). GNU Make always prefers this explicit rule
# over the generic `$(MODERN_OUTPUT_DIR)/%.o: %.c` pattern rule above for
# the same target, so it compiles the real generated .c unconditionally
# -- there is no on-disk src/events_u-ch2units.c for it to ever fall back
# to. A safe no-op target when GENERATED_DATA_CH2_UNITS_C is undefined
# (modern.mk included standalone): the rule is simply never reachable,
# since nothing adds this path to MODERN_ALL_C_OBJECTS in that case.
$(MODERN_OUTPUT_DIR)/src/events_u-ch2units.o: $(GENERATED_DATA_CH2_UNITS_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

# Issue #5 Batch 3b: same reasoning as the units synthetic-slot rule just
# above, for the traps table's synthetic slot object. A safe no-op target
# when GENERATED_DATA_CH2_TRAPS_C is undefined (modern.mk included
# standalone): the rule is simply never reachable, since nothing adds
# this path to MODERN_ALL_C_OBJECTS in that case.
$(MODERN_OUTPUT_DIR)/src/events_t-ch2traps.o: $(GENERATED_DATA_CH2_TRAPS_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

# Issue #5 Batch 3c: same reasoning as the units/traps synthetic-slot
# rules above, for the shops table's synthetic slot object. A safe no-op
# target when GENERATED_DATA_CH2_SHOPS_C is undefined (modern.mk included
# standalone): the rule is simply never reachable, since nothing adds
# this path to MODERN_ALL_C_OBJECTS in that case.
$(MODERN_OUTPUT_DIR)/src/events_sh-ch2shops.o: $(GENERATED_DATA_CH2_SHOPS_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

# Issue #5 Batch 3d: same reasoning as the units/traps/shops
# synthetic-slot rules above, for the eventlists table's synthetic slot
# object. A safe no-op target when GENERATED_DATA_CH2_EVENTLISTS_C is
# undefined (modern.mk included standalone): the rule is simply never
# reachable, since nothing adds this path to MODERN_ALL_C_OBJECTS in that
# case.
$(MODERN_OUTPUT_DIR)/src/events_i-ch2eventlists.o: $(GENERATED_DATA_CH2_EVENTLISTS_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

$(MODERN_OUTPUT_DIR)/src/expansion_chapter_objectives-data.o: $(GENERATED_DATA_CHAPTEROBJECTIVES_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

$(MODERN_OUTPUT_DIR)/src/expansion_autoplay_strategies-data.o: $(GENERATED_DATA_AUTOPLAYSTRATEGIES_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

.PHONY: expansion-modern-autoplay-strategies-objects
expansion-modern-autoplay-strategies-objects: \
	$(MODERN_OUTPUT_DIR)/src/expansion_autoplay_strategies.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_chapter_objectives.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_autoplay.o \
	$(MODERN_OUTPUT_DIR)/src/cp_decide.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_autoplay_strategies-data.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_chapter_objectives-data.o
	@printf 'Modern autoplay strategy objects built (config=%s abi=%s profiles=%s)\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)' '$(EXPANSION_AUTOPLAY_STRATEGIES)'

MODERN_AUTOPLAY_PLANNER_ROOT := $(call fe8_project_aux_root,autoplay-planner,build/expansion-modern-autoplay-planner)
MODERN_AUTOPLAY_PLANNER_DISABLED_ROOT := $(call fe8_project_aux_root,autoplay-planner-disabled,build/expansion-modern-autoplay-planner-disabled)
MODERN_AUTOPLAY_PLANNER_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_AUTOPLAY_PLANNER_ROOT),debug,aapcs)
MODERN_AUTOPLAY_PLANNER_DISABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_AUTOPLAY_PLANNER_DISABLED_ROOT),debug,aapcs)
MODERN_AUTOPLAY_PLANNER_ROM := \
	$(MODERN_AUTOPLAY_PLANNER_OUTPUT_DIR)/fireemblem8.gba
MODERN_AUTOPLAY_PLANNER_ELF := \
	$(MODERN_AUTOPLAY_PLANNER_OUTPUT_DIR)/fireemblem8.elf
MODERN_AUTOPLAY_PLANNER_MAP := \
	$(MODERN_AUTOPLAY_PLANNER_OUTPUT_DIR)/fireemblem8.map
MODERN_AUTOPLAY_PLANNER_ENABLED_BUDGET := \
	$(MODERN_AUTOPLAY_PLANNER_OUTPUT_DIR)/linker-budget.json
MODERN_AUTOPLAY_PLANNER_DISABLED_ELF := \
	$(MODERN_AUTOPLAY_PLANNER_DISABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_AUTOPLAY_PLANNER_DISABLED_MAP := \
	$(MODERN_AUTOPLAY_PLANNER_DISABLED_OUTPUT_DIR)/fireemblem8.map
MODERN_AUTOPLAY_PLANNER_DISABLED_BUDGET := \
	$(MODERN_AUTOPLAY_PLANNER_DISABLED_OUTPUT_DIR)/linker-budget.json
MODERN_AUTOPLAY_PLANNER_LINKED_BUDGET := \
	$(MODERN_AUTOPLAY_PLANNER_OUTPUT_DIR)/planner-linked-budget.json
CLEAN_DIRS += $(MODERN_AUTOPLAY_PLANNER_ROOT) $(MODERN_AUTOPLAY_PLANNER_DISABLED_ROOT)

.PHONY: expansion-modern-autoplay-planner-objects \
	expansion-modern-autoplay-planner-profile-rom \
	expansion-modern-autoplay-planner-disabled-profile-rom
expansion-modern-autoplay-planner-objects: \
	$(MODERN_OUTPUT_DIR)/src/action_semantics.o \
	$(MODERN_OUTPUT_DIR)/src/bmtarget.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_autoplay_planner.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_autoplay.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_autoplay_strategies.o \
	$(MODERN_OUTPUT_DIR)/src/expansion_chapter_objectives.o \
	$(MODERN_OUTPUT_DIR)/src/cp_decide.o \
	$(MODERN_OUTPUT_DIR)/src/playerphase.o \
	$(MODERN_OUTPUT_DIR)/src/rng.o
	@printf 'Modern local autoplay planner objects built (config=%s abi=%s planner=%s)\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)' '$(EXPANSION_AUTOPLAY_PLANNER)'

expansion-modern-autoplay-planner-profile-rom:
	+$(modern_recursive_make) expansion-modern-rom expansion-modern-budget \
		MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_BUILD_ROOT=$(MODERN_AUTOPLAY_PLANNER_ROOT) \
		MODERN_BUDGET_REPORT=$(MODERN_AUTOPLAY_PLANNER_ENABLED_BUDGET) \
		EXPANSION_AUTOPLAY_PLANNER=1

expansion-modern-autoplay-planner-disabled-profile-rom: \
	expansion-modern-autoplay-planner-profile-rom
	+$(modern_recursive_make) expansion-modern-rom expansion-modern-budget \
		MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_BUILD_ROOT=$(MODERN_AUTOPLAY_PLANNER_DISABLED_ROOT) \
		MODERN_BUDGET_REPORT=$(MODERN_AUTOPLAY_PLANNER_DISABLED_BUDGET) \
		EXPANSION_AUTOPLAY_PLANNER=0

.PHONY: expansion-modern-autoplay-planner-check
expansion-modern-autoplay-planner-check: expansion-modern-autoplay-planner-profile-rom \
	expansion-modern-autoplay-planner-disabled-profile-rom
	"$(PYTHON)" scripts/linker_report/autoplay_planner_budget.py \
		--enabled-report "$(MODERN_AUTOPLAY_PLANNER_ENABLED_BUDGET)" \
		--disabled-report "$(MODERN_AUTOPLAY_PLANNER_DISABLED_BUDGET)" \
		--enabled-map "$(MODERN_AUTOPLAY_PLANNER_MAP)" \
		--disabled-map "$(MODERN_AUTOPLAY_PLANNER_DISABLED_MAP)" \
		--enabled-elf "$(MODERN_AUTOPLAY_PLANNER_ELF)" \
		--disabled-elf "$(MODERN_AUTOPLAY_PLANNER_DISABLED_ELF)" \
		--nm "$(MODERN_NM)" --objdump "$(MODERN_OBJDUMP)" --limit 12288 \
		--output "$(MODERN_AUTOPLAY_PLANNER_LINKED_BUDGET)"
	+$(modern_recursive_make) expansion-modern-autoplay-planner-objects \
		MODERN_CONFIG=debug MODERN_ABI=aapcs EXPANSION_AUTOPLAY_PLANNER=1
	PLANNER_PRODUCTION_ROM="$(MODERN_AUTOPLAY_PLANNER_ROM)" \
		PLANNER_PRODUCTION_ELF="$(MODERN_AUTOPLAY_PLANNER_ELF)" \
		"$(PYTHON)" -m unittest \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerBridgeTests \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_host_driven_production_mailbox_replays_multiple_chapters \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_clean_transport_replays_rejection_and_cancel \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_world_map_transition_records_settled_checkpoint \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_no_save_transition_records_and_rearms_checkpoint \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_exhausted_runs_restore_without_fallback_or_reentry \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_available_zero_digests_round_trip_live_transport \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_live_commit_rejects_stale_selected_item_before_execution \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_new_action_pages_replay_live_transport \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_flag_checkpoint_bounds_on_arm_transport \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_commit_waits_beyond_legacy_120_frame_window \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_acknowledged_commit_timeout_never_emits_stale_observation \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_unacknowledged_command_returns_typed_timeout \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_backend_requires_exact_ready_before_stdin \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_invalid_ack_is_rejected_before_ack_or_observation \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_restricted_backend_rejects_frame_and_key_controls \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_production_transcript_capacity_rejects_before_mailbox_write \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_wall_time_deadline_drives_silent_and_noisy_timeouts \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_host_driven_transport_rejects_and_times_out \
		tools.gba-playtest.tests.test_autoplay_planner.PlannerLibmGBAIntegrationTests.test_enabled_production_rom_executes_host_selected_action

# Issue #5 Batch 1 (mechanics): same reasoning as the units/traps/shops/
# eventlists synthetic-slot rules above, for the terrainstats table's
# synthetic slot object. A safe no-op target when
# GENERATED_DATA_TERRAINSTATS_C is undefined (modern.mk included
# standalone): the rule is simply never reachable, since nothing adds
# this path to MODERN_ALL_C_OBJECTS in that case.
$(MODERN_OUTPUT_DIR)/src/data_t-terrainstats.o: $(GENERATED_DATA_TERRAINSTATS_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

# Issue #5 Batch 2 (mechanics): same reasoning as the terrainstats
# synthetic-slot rule above, for the movecost table's synthetic slot
# object. A safe no-op target when GENERATED_DATA_MOVECOST_C is
# undefined (modern.mk included standalone): the rule is simply never
# reachable, since nothing adds this path to MODERN_ALL_C_OBJECTS in
# that case.
$(MODERN_OUTPUT_DIR)/src/data_t-movecost.o: $(GENERATED_DATA_MOVECOST_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

# Issue #5 Batch 3 (mechanics): same reasoning as the terrainstats/
# movecost synthetic-slot rules above, for the weapontriangle table's
# synthetic slot object. A safe no-op target when
# GENERATED_DATA_WEAPONTRIANGLE_C is undefined (modern.mk included
# standalone): the rule is simply never reachable, since nothing adds
# this path to MODERN_ALL_C_OBJECTS in that case.
$(MODERN_OUTPUT_DIR)/src/bmb-weapontriangle.o: $(GENERATED_DATA_WEAPONTRIANGLE_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

# IWRAM-placed symbols need per-symbol BSS sections. agb_sram.c additionally
# subtracts adjacent function addresses when copying routines into IWRAM.
$(MODERN_OUTPUT_DIR)/src/agb_sram.o: MODERN_CFLAGS += -fdata-sections -fno-toplevel-reorder -fno-reorder-functions
$(MODERN_OUTPUT_DIR)/src/action_semantics.o \
$(MODERN_OUTPUT_DIR)/src/expansion_autoplay_planner.o: MODERN_CFLAGS += -Os
$(MODERN_OUTPUT_DIR)/src/m4a.o: MODERN_CFLAGS += -fdata-sections
$(MODERN_OUTPUT_DIR)/src/bmshop.o: MODERN_CFLAGS += -fdata-sections
$(MODERN_ALL_DATA_OBJECTS): MODERN_CFLAGS += $(MODERN_DATA_LAYOUT_FLAGS)
$(MODERN_OUTPUT_DIR)/src/banim-ekrbattle.o: MODERN_CFLAGS += $(MODERN_BANIM_OVERLAY_LAYOUT_FLAGS)

# GAS's own --MD tracks uppercase .INCLUDE directives (e.g. macro.inc,
# gba.inc), so no cpp preprocessing or scaninc invocation is needed here.
$(MODERN_OUTPUT_DIR)/%.o: %.s
	@mkdir -p "$(@D)"
	$(modern_compile_asm)

# Data C sources embed INCBIN_U8/INCBIN_U16 binary/graphics assets and cannot
# be handed to modern GCC directly. This explicit static pattern rule (bound
# to the exact MODERN_ALL_DATA_PRE/MODERN_ALL_DATA_OBJECTS target lists) takes
# precedence over the generic $(MODERN_OUTPUT_DIR)/%.o: %.c rule above for
# these same target names, so data files never reach the modern C compiler
# unpreprocessed.
#
# Every data source's INCBIN/graphics asset prerequisites are declared as
# real prerequisites of its .pre.c target by the generated
# $(MODERN_OUTPUT_DIR)/%.assets.d file `include`d below (see the asset
# dependency bootstrap section), so a missing asset is resolved by the
# top-level Makefile's own generation rules (e.g. %.4bpp: %.png) before
# preproc is ever invoked, on the very first invocation -- rather than
# preproc failing hard on the first unresolved INCBIN it hits.
$(MODERN_ALL_DATA_PRE): $(MODERN_OUTPUT_DIR)/%.pre.c: $$(call modern_c_source,$$*.c) $$(call modern_tool_prerequisite,$$(MODERN_PREPROC))
	@mkdir -p "$(@D)"
	@if [ ! -x "$(MODERN_PREPROC)" ]; then \
		printf '%s\n' "error: modern preprocessor not found or not executable: $(MODERN_PREPROC)" >&2; \
		exit 1; \
	fi
	"$(MODERN_PREPROC)" $(MODERN_PREPROC_FLAGS) "$<" > "$@" || { rm -f "$@"; exit 1; }

$(MODERN_ALL_DATA_OBJECTS): $(MODERN_OUTPUT_DIR)/%.o: $(MODERN_OUTPUT_DIR)/%.pre.c
	@mkdir -p "$(@D)"
	$(modern_compile_c)

# ---------------------------------------------------------------------------
# Asset dependency bootstrap (issue #3): first-invocation INCBIN readiness
#
# Generates one deterministic dependency file per data C source (mirroring
# the .pre.c/.o naming), scanning the raw, un-preprocessed source with
# scaninc for every INCBIN_* asset path (and #include) it references, and
# declaring them as prerequisites of that source's .pre.c target above.
#
# These files are `include`d directly below with no $(wildcard ...)
# filtering (unlike the plain "-include $(wildcard ...)" of MODERN_ALL_DEPS
# at the bottom of this file), so a missing or stale .assets.d is itself a
# real prerequisite that GNU Make remakes using the rule below, then
# restarts and re-reads all makefiles -- the standard "remake included
# makefiles" behavior described in the GNU Make manual's "Generating
# Prerequisites Automatically" section. The practical effect: the very
# first `make expansion-modern-all/-elf/-rom/-boot-check` invocation
# already resolves missing graphics/binary assets as ordinary
# prerequisites (built via the top-level Makefile's existing asset rules)
# before any .pre.c/.o recipe is attempted, instead of only self-healing
# one build later.
#
# Deliberately not gated on NODEP, for the same reason this scaninc-based
# tracking never was: an all-safe pure modern request still inherits the
# implicit NODEP=1 suppression from archival_dependencies.mk, so gating
# this on NODEP would permanently disable INCBIN readiness tracking for
# those modern builds. A mixed request that also names a direct legacy
# non-C object deliberately keeps scaninc freshness on that object instead.
# A data source whose INCBIN references no derivable
# source (no matching .png/.bin and no rule to build one) fails with GNU
# Make's own actionable "No rule to make target '<asset>', needed by
# '<pre.c>'" error, naming both the missing asset and the .pre.c that
# needed it.
#
# Old-style FETSATOOL rules in graphics_file_rules.mk produce a raw
# "<name>.feimgN.bin"/"<name>.fetsaN.bin" (N=1..4) pair from a single
# recipe invocation, using a multi-target explicit rule (not GNU Make 4.3+
# grouped "&:" targets). GNU Make treats each target of such a rule as an
# independent goal with its own copy of the recipe: if two different data
# sources' .assets.d files each list only one sibling of the pair (one
# lists the feimg, another the fetsa) as an independent prerequisite
# elsewhere in the graph, Make can decide both need building and invoke
# the same recipe twice in one run, instead of once. Since neither
# graphics_file_rules.mk nor GNU Make's grouped-target syntax may be
# touched here, every raw/.lz "fetsaN.bin" asset scaninc reports below is
# also given an explicit "<raw fetsaN.bin>: <sibling raw feimgN.bin>"
# ordering edge (deduplicated and sorted for determinism), so a sequential
# (-j1) build always resolves the feimg half of the pair first.
#
# That ordering edge alone is *not* sufficient once a parallel (-j>1)
# build is in play, confirmed with an isolated GNU Make 4.3 reproduction:
# when both siblings are still missing, Make's scheduler evaluates the
# fetsa target's own staleness (file absent) and can dispatch its copy of
# the shared recipe as soon as the feimg build job is merely "already
# being made" (pruned from re-traversal), not once it has actually
# finished writing output -- so both copies of the recipe can still run
# concurrently even with the edge present. Since the shared recipe itself
# (in graphics_file_rules.mk) can't be touched, FETSATOOL is redefined
# below -- only for modern goals, so the legacy agbcc build is untouched
# -- as a small idempotent wrapper: it takes a portable mkdir-based
# advisory lock keyed by the pair's own feimg output path, so whichever
# invocation loses the race blocks until the winner's real generation
# finishes, then finds both outputs already newer than the source and
# skips re-running the real tool. The ordering edge above still forces
# sequential builds to resolve deterministically without ever taking the
# lock, and remains useful documentation of the intended feimg-first
# generation order; the wrapper is what actually makes -j builds safe.
#
# Stale-lock recovery is PID-liveness-based, not mtime-based: the lock
# holder writes its own shell PID into "<lockdir>/pid" immediately after
# the mkdir succeeds, and stays alive (blocked on the real tool) for as
# long as it holds the lock. A waiter that finds the lock already taken
# reads that PID and checks it with "kill -0": if the PID is still alive,
# the waiter just sleeps and rechecks, *regardless of how old the lock
# directory is* -- a slow real generation must never have its lock stolen
# out from under it. Only once "kill -0" confirms the PID is dead does a
# waiter reclaim the lock (immediately, no extra age wait, since a dead
# PID is unambiguous evidence the holder crashed mid-generation). The one
# case a PID can't resolve liveness is the brief window between mkdir
# succeeding and the pid file actually being written (or a holder killed
# in exactly that window, leaving no pid file at all): a missing or
# unparsable pid file falls back to the previous conservative mtime
# threshold (only reclaim once the lock directory itself is older than a
# couple of minutes), so a genuinely fresh lock is never mistaken for an
# abandoned one just because its pid file hasn't landed yet. The holder
# also traps EXIT/INT/TERM to remove its own lock directory and pid file
# on any of its own exit paths (skip-if-fresh, tool success, or tool
# failure), leaving PID-liveness/mtime reclamation only for the crash
# case an uncatchable SIGKILL can still produce.
#
# NOTE: a clean build already logs "make: Circular X <- X dependency
# dropped" lines for some of these old-style multi-target rules' outputs.
# This is pre-existing GNU Make behavior from graphics_file_rules.mk's/
# Makefile's own multi-target recipes (confirmed unchanged in count and
# content on baseline commit 9e938633, i.e. with neither the ordering
# edge above nor the FETSATOOL wrapper present) and is not introduced or
# affected by either mechanism here; Make drops the spurious self-edge
# and proceeds, so it does not affect build correctness.
#
# A related but distinct GNU Make limitation affects the generic
# "%.lz: %" compression rule (Makefile) whenever its raw prerequisite is
# itself one half of an old-style multi-target FETSATOOL pair that is
# still missing on a clean build: reproduced and isolated with GNU Make
# 4.3 "--debug=v" tracing, Make's prerequisite check for the ".lz"
# target evaluates its raw prerequisite as a bare file-existence test
# rather than recursively resolving it through the multi-target rule
# that would actually build it, concludes "does not exist" / "No need to
# remake" for the ".lz" target on the spot, and never revisits that
# verdict later in the same invocation even after the multi-target rule
# successfully creates the raw file moments afterward -- so a fresh
# ".lz" recompression is deferred to the *next* invocation instead of
# happening in the same pass. This reproduces regardless of whether the
# raw pair's rule is the generic pattern or an explicit per-file rule,
# and regardless of prerequisite ordering *within* the existing ".pre.c"
# dependency line below, so it cannot be fixed by reordering that single
# line or by giving ".lz" its own explicit rule -- nor by attaching an
# order-only prerequisite to the ".assets.d" file itself: that file is
# only ever consumed as an *included makefile* (never as a normal graph
# node any other target depends on), so Make's "remake included
# makefiles" pass regenerates its *content* but never walks prerequisites
# declared *inside* that freshly-generated content until the later main
# graph walk begins -- by which point the same buggy ".lz" verdict above
# has already been cached. What *does* work: giving ".pre.c" itself (a
# real, normally-walked graph node) a *separate, earlier* order-only
# prerequisite line -- listed as its own "TARGET: | deps" line placed
# *before* the existing "TARGET: normal-deps..." line in the generated
# file -- naming every compressed asset's raw (uncompressed) sibling.
# Make concatenates multiple prerequisite lines for the same target in
# the order they are read, so this earlier order-only line is considered,
# and its raw sibling built via the multi-target rule if missing, before
# ".lz" is ever reached later in the same combined prerequisite list.
ifneq (,$(filter $(MODERN_GOALS),$(MAKECMDGOALS)))
  MODERN_FETSATOOL_REAL := $(FETSATOOL)
  # $0 is "_"; $1 is the tool; $2 is the recipe's normal prerequisites;
  # $3.. are the tool's own args
  # (src, feimg-out, fetsa-out, then any recipe-specific extra flags).
  MODERN_FETSATOOL_LOCK := sh -c '\
		real="$$1"; inputs="$$2"; shift 2; \
		src="$$1"; out1="$$2"; out2="$$3"; \
		lockdir="$$out1.fetsalock.d"; \
		pidfile="$$lockdir/pid"; \
		while :; do \
			if mkdir "$$lockdir" 2>/dev/null; then \
				break; \
			fi; \
			lockpid=""; \
			if [ -f "$$pidfile" ]; then \
				lockpid=$$(cat "$$pidfile" 2>/dev/null); \
				case "$$lockpid" in \
					""|*[!0-9]*) lockpid="" ;; \
				esac; \
			fi; \
			if [ -n "$$lockpid" ]; then \
				if kill -0 "$$lockpid" 2>/dev/null; then \
					sleep 1; \
					continue; \
				fi; \
				rm -f "$$pidfile" 2>/dev/null; \
				rmdir "$$lockdir" 2>/dev/null; \
				continue; \
			fi; \
			stale=$$(find "$$lockdir" -maxdepth 0 -mmin +2 2>/dev/null); \
			if [ -n "$$stale" ]; then \
				rm -f "$$pidfile" 2>/dev/null; \
				rmdir "$$lockdir" 2>/dev/null; \
				continue; \
			fi; \
			sleep 1; \
		done; \
		printf "%s\n" "$$$$" > "$$pidfile"; \
		trap "rm -f \"$$pidfile\"; rmdir \"$$lockdir\" 2>/dev/null" EXIT INT TERM; \
		fresh=1; \
		set -f; \
		for input in "$$src" $$inputs; do \
			case "$$input" in "$$out1"|"$$out2") continue ;; esac; \
			if [ ! -e "$$input" ] || [ ! "$$out1" -nt "$$input" ] || [ ! "$$out2" -nt "$$input" ]; then \
				fresh=0; break; \
			fi; \
		done; \
		if [ "$$fresh" = 1 ]; then \
			exit 0; \
		fi; \
		"$$real" "$$@"; \
		exit $$? \
	' _
  FETSATOOL = $(MODERN_FETSATOOL_LOCK) $(MODERN_FETSATOOL_REAL) "$(strip $^)"
endif
$(MODERN_ALL_DATA_ASSET_DEPS): $(MODERN_OUTPUT_DIR)/%.assets.d: $$(call modern_c_source,$$*.c) $$(call modern_tool_prerequisite,$$(MODERN_SCANINC))
	@mkdir -p "$(@D)"
	@if [ ! -x "$(MODERN_SCANINC)" ]; then \
		printf '%s\n' "error: modern scaninc not found or not executable: $(MODERN_SCANINC)" >&2; \
		exit 1; \
	fi
	@assets=$$("$(MODERN_SCANINC)" -I include -I "" "$<") || { \
		printf '%s\n' "error: scaninc failed while scanning $< for INCBIN assets" >&2; \
		exit 1; \
	}; \
	fetsa_pairs=$$(printf '%s\n' "$$assets" | while IFS= read -r asset; do \
	    [ -n "$$asset" ] || continue; \
	    case "$$asset" in \
	      *.fetsa[1-9]*.bin|*.fetsa[1-9]*.bin.lz) ;; \
	      *) continue ;; \
	    esac; \
	    match=$$(printf '%s\n' "$$asset" | sed -n -E 's/^(.*)\.fetsa([1-4])\.bin(\.lz)?$$/\1|\2/p'); \
	    if [ -z "$$match" ]; then \
	      printf '%s\n' "error: malformed FETSA asset pair name: $$asset" >&2; \
	      exit 1; \
	    fi; \
	    prefix=$${match%|*}; \
	    n=$${match#*|}; \
	    printf '%s:%s\n' "$${prefix}.fetsa$${n}.bin" "$${prefix}.feimg$${n}.bin"; \
	  done) || exit 1; \
	lz_raw_siblings=$$(printf '%s\n' "$$assets" | while IFS= read -r asset; do \
	    [ -n "$$asset" ] || continue; \
	    case "$$asset" in \
	      *.feimg[1-9]*.bin.lz|*.fetsa[1-9]*.bin.lz) ;; \
	      *) continue ;; \
	    esac; \
	    match=$$(printf '%s\n' "$$asset" | sed -n -E 's/^(.*\.(feimg|fetsa)[1-4]\.bin)\.lz$$/\1/p'); \
	    if [ -z "$$match" ]; then \
	      printf '%s\n' "error: malformed compressed FEIMG/FETSA asset name: $$asset" >&2; \
	      exit 1; \
	    fi; \
	    printf '%s\n' "$$match"; \
	  done | sort -u) || exit 1; \
	{ if [ -n "$$lz_raw_siblings" ]; then \
	    printf '%s: |' "$(MODERN_OUTPUT_DIR)/$*.pre.c"; \
	    printf '%s\n' "$$lz_raw_siblings" | while IFS= read -r raw; do \
	      [ -n "$$raw" ] || continue; \
	      escaped_raw=$$(printf '%s' "$$raw" | sed -e 's/\\/\\\\/g' -e 's/ /\\ /g'); \
	      printf ' %s' "$$escaped_raw"; \
	    done; \
	    printf '\n'; \
	  fi; \
	  printf '%s: %s' "$(MODERN_OUTPUT_DIR)/$*.pre.c" "$<"; \
	  printf '%s\n' "$$assets" | while IFS= read -r asset; do \
	    [ -n "$$asset" ] || continue; \
	    escaped=$$(printf '%s' "$$asset" | sed -e 's/\\/\\\\/g' -e 's/ /\\ /g'); \
	    printf ' %s' "$$escaped"; \
	  done; \
	  printf '\n'; \
	  printf '%s\n' "$$fetsa_pairs" | sort -u | while IFS=: read -r fetsa_raw feimg_raw; do \
	    [ -n "$$fetsa_raw" ] || continue; \
	    escaped_fetsa=$$(printf '%s' "$$fetsa_raw" | sed -e 's/\\/\\\\/g' -e 's/ /\\ /g'); \
	    escaped_feimg=$$(printf '%s' "$$feimg_raw" | sed -e 's/\\/\\\\/g' -e 's/ /\\ /g'); \
	    printf '%s: %s\n' "$$escaped_fetsa" "$$escaped_feimg"; \
	  done; \
	} > "$@.tmp"
	@mv -f "$@.tmp" "$@"

# Included makefiles are otherwise remade even under GNU Make's -n.
# A leading-dash word contains an option argument, not the short flag letters.
MODERN_DRY_RUN := $(findstring n,$(filter-out -%,$(firstword $(MAKEFLAGS))))
MODERN_CLEAN_GOALS := clean clean_fast clean_tools distclean expansion-modern-clean assets-clean
MODERN_TEXT_NONCONSUMER_GOALS := $(MODERN_CLEAN_GOALS) expansion-modern-toolchain-check \
	expansion-modern-text-inputs $(MODERN_TEXT_COMPILE_CONTEXT) \
	expansion-modern-text-observations \
	expansion-modern-game-localization-declarations $(MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER) \
	game_localization_declarations.h $(ARCHIVAL_KNOWN_GOALS) $(ALL_OBJECTS)
# Replay target scopes without starting recursive profile builds.
modern_recursive_make = $(if $(filter 1,$(MODERN_DRY_RUN)),:,$(MAKE))
ifeq ($(MODERN_DRY_RUN),)
ifneq (,$(filter-out $(MODERN_TEXT_NONCONSUMER_GOALS),$(or $(MAKECMDGOALS),$(.DEFAULT_GOAL))))
ifneq (,$(wildcard $(MODERN_TEXT_FONT_OBJECTS:.o=.d) $(MODERN_TEXT_FONT_OBJECTS:.o=.headers.d)))
MODERN_TEXT_DEPENDENCY_MIGRATION := $(shell $(PYTHON) -m scripts.localization.game_catalog \
	prune-native-font-dependencies --objects $(foreach object,$(MODERN_TEXT_FONT_OBJECTS),"$(object)"))
ifneq ($(.SHELLSTATUS),0)
$(error Native font dependency migration failed)
endif
endif
endif
endif
ifeq ($(MODERN_DRY_RUN),)
ifneq (,$(filter $(MODERN_ALL_SOURCE_GOALS) expansion-modern-text-admit $(MODERN_TEXT_ADMISSION_REPORT),$(MAKECMDGOALS)))
include $(MODERN_ALL_DATA_ASSET_DEPS)
else
ifneq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
ifneq (,$(filter-out $(MODERN_TEXT_NONCONSUMER_GOALS),$(or $(MAKECMDGOALS),$(.DEFAULT_GOAL))))
include $(MODERN_ALL_DATA_ASSET_DEPS)
endif
endif
endif
endif

# Generated-header bootstrap for ordinary (non-data) C sources: see the
# MODERN_ALL_C_HEADER_DEPS comment above for why GCC's own "-MM -MG" is
# used here instead of scaninc. Same `include`d-for-real-remake-restart
# wiring, gated by the same goal set, and equally exempt from NODEP for
# the same first-invocation reason.
#
# GNU Make remakes stale/missing `include`d makefiles (this rule's own
# targets) before it ever evaluates expansion-modern-all's own
# "expansion-modern-toolchain-check" prerequisite -- that check runs far
# too late to help here. Without this order-only prerequisite, a missing
# or misconfigured MODERN_CC would instead surface as a raw
# "$(MODERN_CC): not found"-style shell error from this recipe. Adding
# expansion-modern-toolchain-check as an order-only prerequisite makes
# its own actionable diagnostic run first every time any .headers.d needs
# remaking. Being .PHONY, it always runs when it's a goal or prerequisite
# in the makefile currently being read; on a clean/first invocation this
# means it runs *twice* -- once here during the pre-restart remake of the
# stale .headers.d files, then again after Make's remake-restart re-reads
# the (now up to date) makefiles and reaches expansion-modern-all's own
# explicit prerequisite on it -- confirmed empirically (two "Modern
# compiler: ..." lines on a clean build, one on a rebuild where no
# .headers.d needs remaking and no restart occurs). This is a harmless,
# cheap diagnostic re-run, not a correctness issue, so it is left as-is
# rather than adding a persistent "already checked" stamp file, which
# would risk hiding a real toolchain change made between the two runs.
$(MODERN_ALL_C_HEADER_DEPS): | expansion-modern-toolchain-check

# Issue #18 sprint 3 clean-build fix: expansion_msg_ids.h is
# #include "expansion_msg_ids.h"'d bare (no directory) by several
# modern-only C sources (src/uiconfig.c, src/save_compat_menu.c,
# src/debugtools_registry.c, src/expansion_language_menu.c -- all gated
# `#ifdef MODERN`) and is only ever resolved through this Makefile's own
# -I$(MODERN_LOCALIZATION_GENERATED_DIR) (added above, guarded by
# MODERN_LOCALIZATION_AVAILABLE) -- never through a same-directory or
# repo-root-relative #include path the way json_data_rules.mk's
# src/data/chapter_settings.h is (see the MODERN_ALL_C_HEADER_DEPS comment
# above for why that legitimately-relative case works with plain "-MM
# -MG"). On a cold/clean build the header does not exist on disk yet, so
# GCC cannot resolve it through that extra -I search path at all: per
# GCC's documented -MG behavior, a header it cannot find is recorded using
# exactly the string written in the #include directive, with no directory
# prepended -- i.e. the bare "expansion_msg_ids.h", never this generated
# directory's real path. That bare name has no matching rule anywhere in
# this Makefile (only $(MODERN_LOCALIZATION_MSG_IDS_H)'s real path does),
# so once this recipe's output is `include`d below, GNU Make fails the
# *entire* clean parallel build with "No rule to make target
# 'expansion_msg_ids.h'" -- intermittently only, depending on whether some
# unrelated earlier target already caused the real header to exist on
# disk before this scan ran (e.g. a leftover build/ directory from a
# previous invocation), which is exactly why this surfaced as a flaky
# "passes if the cache happens to exist" clean-build regression rather
# than a deterministic failure.
#
# The fix is to strip just that one unresolvable bare token from this
# recipe's own freshly generated dependency file before it is ever
# `include`d -- not to weaken/relax any #include directive (none are
# touched) and not to commit the generated header. This loses no real
# dependency tracking: this header's build ordering is already
# independently and unconditionally guaranteed further below by
# `$(MODERN_ALL_C_OBJECTS) $(MODERN_ALL_DATA_OBJECTS):
# $(MODERN_LOCALIZATION_MSG_IDS_H)` (the header's real, rule-backed path),
# so every modern object -- not just the four direct consumers above --
# already waits for generation first; this just removes the duplicate,
# unresolvable alias GCC's -MG happens to also emit.
MODERN_LOCALIZATION_MSG_IDS_H_BASENAME := $(notdir $(MODERN_LOCALIZATION_MSG_IDS_H))
MODERN_CONTENT_TEXT_H_BASENAME := $(notdir $(GENERATED_DATA_CONTENT_TEXT_HEADER))
MODERN_GENERATED_HEADER_BASENAME_RE := $(subst .,\.,$(MODERN_LOCALIZATION_MSG_IDS_H_BASENAME))|$(subst .,\.,$(MODERN_CONTENT_TEXT_H_BASENAME))

# Portability note: this filter deliberately never uses `sed -i` (in-place
# editing). GNU sed's `-i` takes an *optional* backup-suffix argument (no
# argument at all means "no backup"), while BSD/macOS sed's `-i` takes a
# *mandatory* one (an explicit empty string, `-i ''`, is required for "no
# backup") -- the two are not command-line compatible, and macOS is a
# supported host (see this Makefile's own Darwin-conditional $(SED)
# definition). A bare `sed -E -i 's/.../' file` therefore either corrupts
# the very first regex group as the "suffix" on macOS (BSD sed would
# consume the script text as the backup suffix and then fail for a
# missing operand) or silently does the wrong thing depending on the host
# -- so this recipe instead redirects the filtered stream to a second,
# equally per-target-unique temp file and atomically renames it over the
# real target, exactly like the pre-scan step immediately above it. Plain
# `sed -E 's/.../' in > out` (no `-i` at all) is one of the few sed
# invocations that *is* command-line identical on GNU and BSD/macOS sed
# (both accept `-E` for extended regexes), so no $(SED)/uname branch is
# needed here at all. No backup file is ever created either way.
$(MODERN_ALL_C_HEADER_DEPS): $(MODERN_OUTPUT_DIR)/%.headers.d: $$(call modern_c_source,$$*.c)
	@mkdir -p "$(@D)"
	@"$(MODERN_CC)" $(MODERN_CFLAGS) -MM -MG -MT "$(MODERN_OUTPUT_DIR)/$*.o" "$<" > "$@.tmp" || { \
		rm -f "$@.tmp"; \
		printf '%s\n' "error: failed to pre-scan $< for generated header dependencies" >&2; \
		exit 1; \
	}
	@sed -E 's/(^|[[:space:]])($(MODERN_GENERATED_HEADER_BASENAME_RE))([[:space:]]|$$)/\1\3/g' "$@.tmp" > "$@.tmp2" || { \
		rm -f "$@.tmp" "$@.tmp2"; \
		printf '%s\n' "error: failed to filter generated header dependencies for $<" >&2; \
		exit 1; \
	}
	@rm -f "$@.tmp"
	@mv -f "$@.tmp2" "$@"

ifeq ($(MODERN_DRY_RUN),)
ifneq (,$(filter $(MODERN_ALL_SOURCE_GOALS) expansion-modern-text-admit $(MODERN_TEXT_ADMISSION_REPORT),$(MAKECMDGOALS)))
include $(MODERN_ALL_C_HEADER_DEPS)
endif
endif

expansion-modern-clean:
	$(RM) -r "$(MODERN_SELECTED_BUILD_ROOT)"

# ---------------------------------------------------------------------------
# Transitional modern ELF target (issue #3)
#
# Links a full modern ELF using the reviewed prepare_modern_link.py
# generator, modern runtime libraries (-lc -lnosys -lgcc), and no
# tools/agbcc libraries.  AAPCS is the selected supported ABI for
# linked outputs; APCS-GNU remains available for compile-only layout
# comparison via expansion-modern-cohort/all but is incompatible with
# the EABI5 runtime libraries.
#
# asm/fe6sio.o is assembled by the modern build from a generated
# FE6 SIO payload built from the mgfembp submodule with modern GCC.
# ---------------------------------------------------------------------------

# Enforce AAPCS for linked outputs. expansion-modern-elf is the only target
# that actually links, but expansion-modern-rom/-boot-check both transitively
# depend on it (via $(MODERN_ELF)) without naming "expansion-modern-elf"
# literally in MAKECMDGOALS themselves, so the guard must recognize the
# whole linked-output goal set, not just the elf target, or a direct
# `make expansion-modern-rom MODERN_ABI=apcs-gnu` would silently slip past
# this check and proceed toward an incompatible EABI link.
MODERN_LINKED_GOALS := \
	expansion-modern-elf \
	expansion-modern-rom \
	expansion-modern-boot-check \
	expansion-modern-savefmt-check \
	expansion-modern-itemexpansion-check \
	expansion-modern-custom-spell-check \
	expansion-modern-title-check \
	expansion-modern-debugtools-check \
	expansion-modern-debugtools-timer-check \
	expansion-modern-debugtools-map-check \
	expansion-modern-debugtools-music-check \
	expansion-modern-debugtools-face-check \
	expansion-modern-debugtools-win-check \
	expansion-modern-debugtools-tools-check \
	expansion-modern-debug-save-fixture-check \
	expansion-modern-debugtools-phase-control-check \
	expansion-modern-debugtools-diagnostics-check \
	expansion-modern-debugtools-prep-check \
	expansion-modern-debugtools-ch4prep-check \
	expansion-modern-debugtools-selector-check \
	expansion-modern-newgame-check \
	expansion-modern-combat-check \
	expansion-modern-saveload-check \
	expansion-modern-autoplay-check \
	expansion-modern-hq-mixer-check \
	expansion-modern-flashcart-enabled-rom \
	expansion-modern-flashcart-disabled-rom \
	expansion-modern-flashcart-unit-stat-bundle-rom \
	expansion-modern-flashcart-check \
	expansion-modern-unit-stat-debug-menu-enabled-rom \
	expansion-modern-unit-stat-debug-menu-disabled-rom \
	expansion-modern-unit-stat-debug-menu-check \
	expansion-modern-story-autoplay-enabled-rom \
	expansion-modern-story-autoplay-disabled-rom \
	expansion-modern-story-autoplay-check \
	expansion-modern-udf-check \
	expansion-modern-blue-phase-delegate-profile-rom \
	expansion-modern-blue-phase-delegate-check \
	expansion-modern-debugtools-phase-control-profile-rom \
	expansion-modern-debugtools-phase-control-check \
	expansion-modern-autoplay-bounds-check \
	expansion-modern-chapter-objectives-check \
	expansion-modern-debug-probe-bundle-rom \
	expansion-modern-autoplay-accelerated-fidelity-check \
	expansion-modern-aoe-profile-rom \
	expansion-modern-aoe-check \
	expansion-modern-budget \
	expansion-modern-budget-check \
	expansion-modern-relocs \
	expansion-modern-overlay-audit \
	expansion-modern-shifted-check \
	expansion-modern-linker-check
MODERN_REQUESTED_LINKED_GOALS := $(filter $(MODERN_LINKED_GOALS),$(MAKECMDGOALS))
ifneq (,$(MODERN_REQUESTED_LINKED_GOALS))
  ifneq ($(MODERN_ABI),aapcs)
    $(error $(MODERN_REQUESTED_LINKED_GOALS) requires MODERN_ABI=aapcs; \
      all modern linked outputs (expansion-modern-elf, expansion-modern-rom, \
      expansion-modern-boot-check) require AAPCS -- apcs-gnu objects are \
      incompatible with EABI5 newlib/libgcc)
  endif
endif

# Link-only assembly objects not in expansion-modern-all.
MODERN_ELF_EXTRA_ASM_SOURCES := src/rom_header.s src/crt0.s src/m4a_1.s
ifeq ($(EXPANSION_HQ_MIXER),1)
MODERN_ELF_EXTRA_ASM_SOURCES += src/m4a_hq_mixer.s
endif
MODERN_ELF_EXTRA_ASM_OBJECTS := \
	$(addprefix $(MODERN_OUTPUT_DIR)/,$(MODERN_ELF_EXTRA_ASM_SOURCES:.s=.o))

# Modern FE6 SIO payload build.
MODERN_MGFEMBP_DIR := $(MODERN_OUTPUT_DIR)/mgfembp
MODERN_MGFEMBP_PAYLOAD := $(MODERN_MGFEMBP_DIR)/fe6sio_payload.bin.lz
MODERN_FE6SIO_OBJ := $(MODERN_OUTPUT_DIR)/asm/fe6sio.o
MODERN_MGFEMBP_BUILDER := $(PYTHON) scripts/modernize/build_mgfembp.py

# All assembly sources replaced by modern objects (source-relative names).
MODERN_ELF_REPLACED_ASM := \
	$(MODERN_ALL_ASM_SOURCES:.s=.o) $(MODERN_ELF_EXTRA_ASM_SOURCES:.s=.o) \
	$(MODERN_FE6SIO_OBJ:$(MODERN_OUTPUT_DIR)/%=%)

MODERN_ELF_FE6SIO := $(MODERN_FE6SIO_OBJ)

# Non-C assembled objects from the legacy pipeline (sound, data asm, midi).
# Filter out every C object, every modern-replaced assembly, and prebuilts.
MODERN_ELF_LEGACY_ASM := $(filter-out \
	$(C_OBJECTS) $(DATA_SRC_C_OBJECTS) \
	$(MODERN_ELF_FE6SIO) $(BANIM_OBJECT) \
	$(MODERN_ELF_REPLACED_ASM), \
	$(ASM_OBJECTS))
MODERN_ELF_LEGACY_MIDI := $(MID_OBJECTS)

MODERN_ELF_LINK_DIR := $(MODERN_OUTPUT_DIR)/link
MODERN_ELF_MANIFEST := $(MODERN_ELF_LINK_DIR)/manifest.txt
MODERN_ELF_OBJECTS_LST := $(MODERN_ELF_LINK_DIR)/objects.lst
MODERN_ELF_LINK_SETTINGS := $(MODERN_ELF_LINK_DIR)/settings.txt
MODERN_ELF := $(MODERN_OUTPUT_DIR)/fireemblem8.elf
MODERN_MAP := $(MODERN_OUTPUT_DIR)/fireemblem8.map
MODERN_ELF_BANIM_SYM := $(BANIM_OBJECT).sym.o

# Clean linker script (issue #4/#16) — replaces the transitional generator.
MODERN_CLEAN_LDSCRIPT := linker/expansion.ld
MODERN_CLEAN_IWRAM := linker/iwram.ld
$(MODERN_CLEAN_LDSCRIPT) $(MODERN_CLEAN_IWRAM): ;

# ROM size configuration: 16M (English/pseudo default) or 32M. Production
# profiles enabling ja or zh-Hans are validated below as 32M-only; the upper
# locale bank carries their full-game catalog and localized font data.
MODERN_ROM_SIZE ?= 16M
ifeq ($(MODERN_ROM_SIZE),16M)
  MODERN_ROM_SIZE_BYTES := 0x01000000
  MODERN_PAD_TO := 0x09000000
else ifeq ($(MODERN_ROM_SIZE),32M)
  MODERN_ROM_SIZE_BYTES := 0x02000000
  MODERN_PAD_TO := 0x0A000000
else
  $(error Unsupported MODERN_ROM_SIZE '$(MODERN_ROM_SIZE)'; expected 16M or 32M)
endif

# --- Framework configuration and ROM identity (issue #8) --------------------
# Validates config.mk plus MODERN_CONFIG/MODERN_ABI/MODERN_ROM_SIZE/
# MODERN_TEXT_SHIFT before any modern C/assembly compilation or linking is
# attempted, resolves the deterministic build commit and config identity
# fingerprint, and feeds both into modern C sources (via MODERN_CFLAGS -D
# defines, consumed by include/expansion_config.h) and into the embedded
# ExpansionMetadata record (include/expansion_metadata.h,
# src/expansion_metadata.c).
MODERN_EXPANSION_CONFIG_TOOL := scripts/modernize/expansion_config.py
MODERN_EXPANSION_CONFIG_RUNNER := python3 "$(MODERN_EXPANSION_CONFIG_TOOL)"

# Whether this checkout actually has the issue #8 framework files (config.mk
# plus the tool itself). True for the real repository always (both are
# committed); false only for the minimal synthetic modern.mk-only fixture
# trees some existing tests build to exercise unrelated cohort/all/elf/
# fetsatool-lock/budget behavior in isolation (they intentionally copy just
# modern.mk plus a throwaway Makefile, not config.mk or scripts/). Resolution
# below is skipped gracefully in that case -- compiled C still gets
# expansion_config.h's own #ifndef fallback macros, just not this build's
# live-resolved version/commit/fingerprint -- rather than hard-failing a
# fixture that was never exercising issue #8 in the first place. A real
# build (this repository) always has both files, so this never masks an
# actually-missing/misconfigured config.mk there.
MODERN_EXPANSION_CONFIG_AVAILABLE := $(and $(wildcard config.mk),$(wildcard $(MODERN_EXPANSION_CONFIG_TOOL)))

# Deterministic per-build metadata (issue #8 deliverable 3), generated under
# the build tree -- never a committed source directory -- and kept in sync
# via the same write-if-unchanged + FORCE idiom as MODERN_ELF_LINK_SETTINGS
# above. Declared unconditionally (like MODERN_ROM_SIZE/MODERN_PAD_TO above,
# not gated behind MODERN_GOALS): $(MODERN_ROM) unconditionally depends on
# this target, and tests/callers may legitimately invoke $(MODERN_ROM) (or
# any literal path matching it) directly without MAKECMDGOALS containing a
# MODERN_GOALS name. Because the target is unconditional, its recipe body
# (not an outer goal-based gate, which a direct-path invocation would
# bypass entirely) is what must branch on MODERN_EXPANSION_CONFIG_AVAILABLE:
# a real build with config.mk + the tool present shells out to Python exactly
# as before; a config-less synthetic fixture (see MODERN_EXPANSION_CONFIG_AVAILABLE
# above) instead writes an inert placeholder JSON with no Python/tooling
# invocation at all, so reaching this file's path in such a fixture no longer
# hard-fails on missing config.mk/scripts/modernize -- while any build with
# the framework files present still always requires and verifies the real
# generated metadata. Uses a hardcoded `python3` (not $(PYTHON)) since this
# may be pulled in by a minimal including Makefile that never defines
# $(PYTHON) -- matching the existing MODERN_TEXT_SHIFT validation's own
# convention just above.
MODERN_GENERATED_DIR := $(MODERN_OUTPUT_DIR)/generated
MODERN_BUILD_METADATA_JSON := $(MODERN_GENERATED_DIR)/expansion_build_metadata.json

.PHONY: FORCE_MODERN_BUILD_METADATA
FORCE_MODERN_BUILD_METADATA:

MODERN_EXPLICIT_ORIGIN = command line environment environment override
MODERN_EXPLICIT_ROM_TITLE_FLAG = $(if $(filter $(MODERN_EXPLICIT_ORIGIN),$(origin EXPANSION_ROM_TITLE)),1,0)
MODERN_EXPLICIT_ROM_GAME_CODE_FLAG = $(if $(filter $(MODERN_EXPLICIT_ORIGIN),$(origin EXPANSION_ROM_GAME_CODE)),1,0)
MODERN_EXPLICIT_DISABLE_AUTOSAVE_FLAG = $(if $(or $(filter 1,$(FE8_AUTOTOOLS_DISABLE_AUTOSAVE_EXPLICIT)),$(filter $(MODERN_EXPLICIT_ORIGIN),$(origin EXPANSION_DISABLE_AUTOSAVE))),1,0)
MODERN_EXPLICIT_FLASHCART_SAFE_HEADER_FLAG = $(if $(or $(filter 1,$(FE8_AUTOTOOLS_FLASHCART_SAFE_HEADER_EXPLICIT)),$(filter $(MODERN_EXPLICIT_ORIGIN),$(origin EXPANSION_FLASHCART_SAFE_HEADER))),1,0)
MODERN_EXPLICIT_UNIT_STAT_DEBUG_MENU_FLAG = $(if $(or $(filter 1,$(FE8_AUTOTOOLS_UNIT_STAT_DEBUG_MENU_EXPLICIT)),$(filter $(MODERN_EXPLICIT_ORIGIN),$(origin EXPANSION_UNIT_STAT_DEBUG_MENU))),1,0)

$(MODERN_BUILD_METADATA_JSON): FORCE_MODERN_BUILD_METADATA
	@mkdir -p "$(MODERN_GENERATED_DIR)"
ifneq (,$(MODERN_EXPANSION_CONFIG_AVAILABLE))
	@$(MODERN_EXPANSION_CONFIG_RUNNER) generate \
		--project "$(or $(FE8_PROJECT),default)" \
		--project-profile "$(or $(FE8_PROJECT_PROFILE),default)" \
		--config-mk config.mk \
		--config "$(MODERN_CONFIG)" \
		--abi "$(MODERN_ABI)" \
		--rom-size "$(MODERN_ROM_SIZE)" \
		--text-shift "$(MODERN_TEXT_SHIFT)" \
		--build-id "$(EXPANSION_BUILD_ID)" \
		--version-major "$(EXPANSION_VERSION_MAJOR)" \
		--version-minor "$(EXPANSION_VERSION_MINOR)" \
		--version-patch "$(EXPANSION_VERSION_PATCH)" \
		--title "$(EXPANSION_ROM_TITLE)" \
		--game-code "$(EXPANSION_ROM_GAME_CODE)" \
		--maker-code "$(EXPANSION_ROM_MAKER_CODE)" \
		--revision "$(EXPANSION_ROM_REVISION)" \
		--enabled-locales "$(EXPANSION_ENABLED_LOCALES)" \
		--default-locale "$(EXPANSION_DEFAULT_LOCALE)" \
		--pseudo-locale "$(EXPANSION_PSEUDO_LOCALE)" \
		--mechanics-hooks "$(EXPANSION_MECHANICS_HOOKS)" \
		--mechanics-sample "$(EXPANSION_MECHANICS_SAMPLE)" \
		--danger-overlay-menu "$(EXPANSION_DANGER_OVERLAY_MENU)" \
		--blue-phase-delegate "$(EXPANSION_BLUE_PHASE_DELEGATE)" \
		--starter-content "$(EXPANSION_STARTER_CONTENT)" \
		--aoe-reference "$(EXPANSION_AOE_REFERENCE)" \
		--custom-spell-effects "$(EXPANSION_CUSTOM_SPELL_EFFECTS)" \
		--asset-manifest "$(ASSET_MANIFEST)" \
		--localized-text-auto-wrap "$(EXPANSION_LOCALIZED_TEXT_AUTO_WRAP)" \
		--casual-mode "$(EXPANSION_CASUAL_MODE)" \
		--hq-mixer "$(EXPANSION_HQ_MIXER)" \
		--autoplay-strategies "$(EXPANSION_AUTOPLAY_STRATEGIES)" \
		--autoplay-planner "$(EXPANSION_AUTOPLAY_PLANNER)" \
		--disable-autosave "$(EXPANSION_DISABLE_AUTOSAVE)" \
		--flashcart-safe-header "$(EXPANSION_FLASHCART_SAFE_HEADER)" \
		--ezflash-omega "$(EXPANSION_EZFLASH_OMEGA)" \
		--unit-stat-debug-menu "$(EXPANSION_UNIT_STAT_DEBUG_MENU)" \
		--muzaipixel-fallback "$(EXPANSION_MUZAIPIXEL_FALLBACK)" \
		--story-autoplay "$(EXPANSION_STORY_AUTOPLAY)" \
		--explicit-rom-title "$(MODERN_EXPLICIT_ROM_TITLE_FLAG)" \
		--explicit-rom-game-code "$(MODERN_EXPLICIT_ROM_GAME_CODE_FLAG)" \
		--explicit-disable-autosave "$(MODERN_EXPLICIT_DISABLE_AUTOSAVE_FLAG)" \
		--explicit-flashcart-safe-header "$(MODERN_EXPLICIT_FLASHCART_SAFE_HEADER_FLAG)" \
		--explicit-unit-stat-debug-menu "$(MODERN_EXPLICIT_UNIT_STAT_DEBUG_MENU_FLAG)" \
		--bgm-continuation-policy "$(EXPANSION_BGM_CONTINUATION_POLICY)" \
		--item-id-cap "$(FE8_ITEM_ID_CAP)" \
		--output-dir "$(MODERN_GENERATED_DIR)"
else
	@printf '%s\n' '{"expansion_config_available": false}' > "$@"
endif

# Resolve once when flags or identity consumers need configuration, including
# arbitrary inherited parents. Public goals retain their early validation.
MODERN_PROJECT_CONFIG_REQUESTED := $(if $(filter-out default,$(FE8_PROJECT)),$(if $(strip $(MAKECMDGOALS)),$(filter-out $(MODERN_CLEAN_GOALS),$(MAKECMDGOALS)),default))
MODERN_EXPANSION_DEFINES_ACTIVE := $(if $(MODERN_EXPANSION_CONFIG_AVAILABLE),1)
ifneq (,$(MODERN_EXPANSION_CONFIG_AVAILABLE))
MODERN_EXPANSION_BASE_CFLAGS := $(MODERN_CFLAGS)
define modern_resolve_config
$(if $(MODERN_EXPANSION_CONFIG_RESOLVED),,\
  $(eval MODERN_EXPANSION_CONFIG_RESOLVE := $(shell $(MODERN_EXPANSION_CONFIG_RUNNER) resolve \
	--project "$(or $(FE8_PROJECT),default)" \
	--project-profile "$(or $(FE8_PROJECT_PROFILE),default)" \
	--config-mk config.mk \
	--config "$(MODERN_CONFIG)" \
	--abi "$(MODERN_ABI)" \
	--rom-size "$(MODERN_ROM_SIZE)" \
	--text-shift "$(MODERN_TEXT_SHIFT)" \
	--build-id "$(EXPANSION_BUILD_ID)" \
	--version-major "$(EXPANSION_VERSION_MAJOR)" \
	--version-minor "$(EXPANSION_VERSION_MINOR)" \
	--version-patch "$(EXPANSION_VERSION_PATCH)" \
	--title "$(EXPANSION_ROM_TITLE)" \
	--game-code "$(EXPANSION_ROM_GAME_CODE)" \
	--maker-code "$(EXPANSION_ROM_MAKER_CODE)" \
	--revision "$(EXPANSION_ROM_REVISION)" \
	--enabled-locales "$(EXPANSION_ENABLED_LOCALES)" \
	--default-locale "$(EXPANSION_DEFAULT_LOCALE)" \
	--pseudo-locale "$(EXPANSION_PSEUDO_LOCALE)" \
	--mechanics-hooks "$(EXPANSION_MECHANICS_HOOKS)" \
	--mechanics-sample "$(EXPANSION_MECHANICS_SAMPLE)" \
	--danger-overlay-menu "$(EXPANSION_DANGER_OVERLAY_MENU)" \
	--blue-phase-delegate "$(EXPANSION_BLUE_PHASE_DELEGATE)" \
	--starter-content "$(EXPANSION_STARTER_CONTENT)" \
	--aoe-reference "$(EXPANSION_AOE_REFERENCE)" \
	--custom-spell-effects "$(EXPANSION_CUSTOM_SPELL_EFFECTS)" \
	--asset-manifest "$(ASSET_MANIFEST)" \
	--localized-text-auto-wrap "$(EXPANSION_LOCALIZED_TEXT_AUTO_WRAP)" \
	--casual-mode "$(EXPANSION_CASUAL_MODE)" \
	--hq-mixer "$(EXPANSION_HQ_MIXER)" \
	--autoplay-strategies "$(EXPANSION_AUTOPLAY_STRATEGIES)" \
	--autoplay-planner "$(EXPANSION_AUTOPLAY_PLANNER)" \
	--disable-autosave "$(EXPANSION_DISABLE_AUTOSAVE)" \
	--flashcart-safe-header "$(EXPANSION_FLASHCART_SAFE_HEADER)" \
	--ezflash-omega "$(EXPANSION_EZFLASH_OMEGA)" \
	--unit-stat-debug-menu "$(EXPANSION_UNIT_STAT_DEBUG_MENU)" \
	--muzaipixel-fallback "$(EXPANSION_MUZAIPIXEL_FALLBACK)" \
	--story-autoplay "$(EXPANSION_STORY_AUTOPLAY)" \
	--explicit-rom-title "$(MODERN_EXPLICIT_ROM_TITLE_FLAG)" \
	--explicit-rom-game-code "$(MODERN_EXPLICIT_ROM_GAME_CODE_FLAG)" \
	--explicit-disable-autosave "$(MODERN_EXPLICIT_DISABLE_AUTOSAVE_FLAG)" \
	--explicit-flashcart-safe-header "$(MODERN_EXPLICIT_FLASHCART_SAFE_HEADER_FLAG)" \
	--explicit-unit-stat-debug-menu "$(MODERN_EXPLICIT_UNIT_STAT_DEBUG_MENU_FLAG)" \
	--bgm-continuation-policy "$(EXPANSION_BGM_CONTINUATION_POLICY)" \
	--item-id-cap "$(FE8_ITEM_ID_CAP)" \
	--save-compat-epoch "$(EXPANSION_SAVE_COMPAT_EPOCH)" 2>&1))\
  $(eval MODERN_EXPANSION_CONFIG_STATUS := $(.SHELLSTATUS))\
  $(if $(filter 0,$(MODERN_EXPANSION_CONFIG_STATUS)),,$(error $(MODERN_EXPANSION_CONFIG_RESOLVE)))\
  $(if $(filter error:%,$(MODERN_EXPANSION_CONFIG_RESOLVE)),$(error $(MODERN_EXPANSION_CONFIG_RESOLVE)))\
  $(foreach name,MODERN_BUILD_COMMIT MODERN_SAVE_COMPAT_EPOCH MODERN_EXPANSION_ENABLED_LOCALE_MASK,\
    $(if $(filter $(name)=%,$(MODERN_EXPANSION_CONFIG_RESOLVE)),,\
      $(error modern.mk: failed to resolve $(name) from '$(MODERN_EXPANSION_CONFIG_TOOL) resolve'; got: $(MODERN_EXPANSION_CONFIG_RESOLVE))))\
  $(eval MODERN_EXPANSION_CONFIG_RESOLVED := 1))
endef
modern_config_value = $(strip $(call modern_resolve_config)$(patsubst $(1)=%,%,$(filter $(1)=%,$(MODERN_EXPANSION_CONFIG_RESOLVE))))
  MODERN_BUILD_COMMIT = $(call modern_config_value,MODERN_BUILD_COMMIT)
  MODERN_CONFIG_FINGERPRINT = $(call modern_config_value,MODERN_CONFIG_FINGERPRINT)
  MODERN_VERSION_PACKED = $(call modern_config_value,MODERN_VERSION_PACKED)
  MODERN_VERSION_STRING = $(call modern_config_value,MODERN_VERSION_STRING)
  # Issue #2 slice 1 (review fix #4): the save-compatibility epoch is a
  # separate compatibility gate from the #8 fingerprint above (see
  # docs/config_identity.md) -- resolved the exact same way (config.mk
  # default, or a command-line/environment override) so
  # `make ... EXPANSION_SAVE_COMPAT_EPOCH=2` changes the
  # embedded ROM metadata without requiring `make clean` first.
  MODERN_SAVE_COMPAT_EPOCH = $(call modern_config_value,MODERN_SAVE_COMPAT_EPOCH)
  # Issue #18 sprint 1: locale identity tokens, resolved and validated the
  # exact same way (config.mk default, or a command-line/environment
  # override) as every other identity field
  # above -- see scripts/modernize/expansion_config.py's
  # validate_enabled_locales/validate_default_locale/validate_pseudo_locale
  # (an invalid or inconsistent combination already made
  # MODERN_EXPANSION_CONFIG_RESOLVE start with "error:" above, which the
  # $(error ...) a few lines up already caught).
  MODERN_EXPANSION_ENABLED_LOCALE_MASK = $(call modern_config_value,MODERN_EXPANSION_ENABLED_LOCALE_MASK)
  MODERN_EXPANSION_DEFAULT_LOCALE_ID = $(call modern_config_value,MODERN_EXPANSION_DEFAULT_LOCALE_ID)
  MODERN_EXPANSION_PSEUDO_LOCALE_ENABLED = $(call modern_config_value,MODERN_EXPANSION_PSEUDO_LOCALE_ENABLED)
  MODERN_EXPANSION_AOE_REFERENCE = $(call modern_config_value,MODERN_EXPANSION_AOE_REFERENCE)
  MODERN_EXPANSION_CUSTOM_SPELL_EFFECTS = $(call modern_config_value,MODERN_EXPANSION_CUSTOM_SPELL_EFFECTS)
  MODERN_EXPANSION_CASUAL_MODE = $(call modern_config_value,MODERN_EXPANSION_CASUAL_MODE)
  MODERN_EXPANSION_HQ_MIXER = $(call modern_config_value,MODERN_EXPANSION_HQ_MIXER)
  MODERN_EXPANSION_AUTOPLAY_STRATEGIES = $(call modern_config_value,MODERN_EXPANSION_AUTOPLAY_STRATEGIES)
  MODERN_EXPANSION_AUTOPLAY_PLANNER = $(call modern_config_value,MODERN_EXPANSION_AUTOPLAY_PLANNER)
  MODERN_EXPANSION_DISABLE_AUTOSAVE = $(call modern_config_value,MODERN_EXPANSION_DISABLE_AUTOSAVE)
  MODERN_EXPANSION_FLASHCART_SAFE_HEADER = $(call modern_config_value,MODERN_EXPANSION_FLASHCART_SAFE_HEADER)
  MODERN_EXPANSION_EZFLASH_OMEGA = $(call modern_config_value,MODERN_EXPANSION_EZFLASH_OMEGA)
  MODERN_EXPANSION_UNIT_STAT_DEBUG_MENU = $(call modern_config_value,MODERN_EXPANSION_UNIT_STAT_DEBUG_MENU)
  MODERN_EXPANSION_MUZAIPIXEL_FALLBACK = $(call modern_config_value,MODERN_EXPANSION_MUZAIPIXEL_FALLBACK)
  MODERN_EXPANSION_STORY_AUTOPLAY = $(call modern_config_value,MODERN_EXPANSION_STORY_AUTOPLAY)
  MODERN_EXPANSION_ROM_TITLE_MASKED = $(call modern_config_value,MODERN_EXPANSION_ROM_TITLE_MASKED)
  MODERN_EXPANSION_ROM_GAME_CODE_MASKED = $(call modern_config_value,MODERN_EXPANSION_ROM_GAME_CODE_MASKED)
  MODERN_EXPANSION_ROM_TITLE = $(if $(filter 1,$(MODERN_EXPANSION_ROM_TITLE_MASKED)),FE8EXPANSION,$(EXPANSION_ROM_TITLE))
  MODERN_EXPANSION_ROM_GAME_CODE = $(if $(filter 1,$(MODERN_EXPANSION_ROM_GAME_CODE_MASKED)),BE8X,$(EXPANSION_ROM_GAME_CODE))
  MODERN_EXPANSION_BGM_CONTINUATION_POLICY = $(call modern_config_value,MODERN_EXPANSION_BGM_CONTINUATION_POLICY)
  MODERN_EXPANSION_BGM_CONTINUATION_POLICY_ID = $(if $(filter preserve,$(MODERN_EXPANSION_BGM_CONTINUATION_POLICY)),0,$(if $(filter resume,$(MODERN_EXPANSION_BGM_CONTINUATION_POLICY)),1,$(if $(filter restart,$(MODERN_EXPANSION_BGM_CONTINUATION_POLICY)),2,$(error modern.mk: unresolved BGM continuation policy '$(MODERN_EXPANSION_BGM_CONTINUATION_POLICY)'))))

  MODERN_COMPILED_ENABLED_LOCALE_MASK = $(MODERN_EXPANSION_ENABLED_LOCALE_MASK)

  # Modern-only compiler defines feeding include/expansion_config.h. These
  # are never added to the legacy Makefile's CFLAGS, so the legacy build
  # keeps that header's hardcoded #ifndef fallbacks (today's exact ROM
  # identity) unchanged.
  MODERN_EXPANSION_CPPFLAGS = \
	-DFE8_EXPANSION_VERSION_MAJOR=$(EXPANSION_VERSION_MAJOR) \
	-DFE8_EXPANSION_VERSION_MINOR=$(EXPANSION_VERSION_MINOR) \
	-DFE8_EXPANSION_VERSION_PATCH=$(EXPANSION_VERSION_PATCH) \
	-DFE8_EXPANSION_VERSION_STRING='"$(MODERN_VERSION_STRING)"' \
	-DFE8_EXPANSION_BUILD_COMMIT='"$(MODERN_BUILD_COMMIT)"' \
	-DFE8_EXPANSION_CONFIG_FINGERPRINT='"$(MODERN_CONFIG_FINGERPRINT)"' \
	-DFE8_EXPANSION_CONFIG_PRESET='"$(MODERN_CONFIG)"' \
	-DFE8_EXPANSION_ABI='"$(MODERN_ABI)"' \
	-DFE8_EXPANSION_ROM_TITLE='"$(MODERN_EXPANSION_ROM_TITLE)"' \
	-DFE8_EXPANSION_ROM_GAME_CODE='"$(MODERN_EXPANSION_ROM_GAME_CODE)"' \
	-DFE8_EXPANSION_ROM_MAKER_CODE='"$(EXPANSION_ROM_MAKER_CODE)"' \
	-DFE8_EXPANSION_ROM_REVISION=$(EXPANSION_ROM_REVISION) \
	-DFE8_EXPANSION_ROM_SIZE_BYTES=$(MODERN_ROM_SIZE_BYTES) \
	-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=$(MODERN_SAVE_COMPAT_EPOCH) \
	-DFE8_EXPANSION_ENABLED_LOCALE_MASK=$(MODERN_COMPILED_ENABLED_LOCALE_MASK)u \
	-DFE8_EXPANSION_DEFAULT_LOCALE_ID=$(MODERN_EXPANSION_DEFAULT_LOCALE_ID) \
	-DFE8_EXPANSION_PSEUDO_LOCALE_ENABLED=$(MODERN_EXPANSION_PSEUDO_LOCALE_ENABLED) \
	-DFE8_EXPANSION_MECHANICS_HOOKS=$(EXPANSION_MECHANICS_HOOKS) \
	-DFE8_EXPANSION_MECHANICS_SAMPLE=$(EXPANSION_MECHANICS_SAMPLE) \
	-DFE8_EXPANSION_DANGER_OVERLAY_MENU=$(EXPANSION_DANGER_OVERLAY_MENU) \
	-DFE8_EXPANSION_BLUE_PHASE_DELEGATE=$(EXPANSION_BLUE_PHASE_DELEGATE) \
	-DFE8_EXPANSION_STARTER_CONTENT=$(EXPANSION_STARTER_CONTENT) \
	-DFE8_EXPANSION_AOE_REFERENCE=$(EXPANSION_AOE_REFERENCE) \
	-DFE8_EXPANSION_CUSTOM_SPELL_EFFECTS=$(EXPANSION_CUSTOM_SPELL_EFFECTS) \
	-DFE8_EXPANSION_LOCALIZED_TEXT_AUTO_WRAP=$(EXPANSION_LOCALIZED_TEXT_AUTO_WRAP) \
	-DFE8_EXPANSION_CASUAL_MODE=$(EXPANSION_CASUAL_MODE) \
	-DFE8_EXPANSION_HQ_MIXER=$(EXPANSION_HQ_MIXER) \
	-DFE8_EXPANSION_AUTOPLAY_STRATEGIES=$(EXPANSION_AUTOPLAY_STRATEGIES) \
	-DFE8_EXPANSION_AUTOPLAY_PLANNER=$(EXPANSION_AUTOPLAY_PLANNER) \
	-DFE8_EXPANSION_AUTOPLAY_PLANNER_SCENARIO_ID=$(EXPANSION_AUTOPLAY_PLANNER_SCENARIO_ID) \
	-DFE8_EXPANSION_DISABLE_AUTOSAVE=$(MODERN_EXPANSION_DISABLE_AUTOSAVE) \
	-DFE8_EXPANSION_FLASHCART_SAFE_HEADER=$(MODERN_EXPANSION_FLASHCART_SAFE_HEADER) \
	-DFE8_EXPANSION_EZFLASH_OMEGA=$(MODERN_EXPANSION_EZFLASH_OMEGA) \
	-DFE8_EXPANSION_UNIT_STAT_DEBUG_MENU=$(MODERN_EXPANSION_UNIT_STAT_DEBUG_MENU) \
	-DFE8_EXPANSION_MUZAIPIXEL_FALLBACK=$(MODERN_EXPANSION_MUZAIPIXEL_FALLBACK) \
	-DFE8_EXPANSION_STORY_AUTOPLAY=$(MODERN_EXPANSION_STORY_AUTOPLAY) \
	-DFE8_EXPANSION_BGM_CONTINUATION_POLICY=$(MODERN_EXPANSION_BGM_CONTINUATION_POLICY_ID)
  MODERN_CFLAGS = $(MODERN_EXPANSION_BASE_CFLAGS) $(MODERN_EXPANSION_CPPFLAGS)

  # Internal modern-build provenance discriminator (NOT a user feature flag,
  # NOT folded into MODERN_CONFIG_FINGERPRINT / save identity): defined for
  # every modern translation unit so always-linked negative-control state
  # (e.g. the issue #6 danger/range overlay probe in src/playerphase.c) stays
  # present in every modern build, while the legacy build keeps
  # include/expansion_config.h's 0 fallback and emits no orphan ewram_data.
  MODERN_CFLAGS += -DFE8_EXPANSION_MODERN_BUILD=1
ifneq (,$(filter-out expansion-modern-clean,$(filter $(MODERN_GOALS),$(MAKECMDGOALS)))$(filter $(MODERN_CONFIG_RESOLVE_GOALS),$(MAKECMDGOALS))$(MODERN_PROJECT_CONFIG_REQUESTED))
  $(call modern_resolve_config)
  MODERN_CFLAGS := $(MODERN_CFLAGS)
endif
endif

.PHONY: expansion-modern-game-localization-config-check
expansion-modern-game-localization-config-check: $(MODERN_BUILD_METADATA_JSON)
	@python3 -c 'import json, pathlib, sys; from scripts.localization import schema; data = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")); requested = set(sys.argv[4].split(",")); expected_locales = [name for name in schema.LOCALE_IDS if name in requested]; assert data["config_fingerprint"] == sys.argv[2], (data["config_fingerprint"], sys.argv[2]); assert data["enabled_locale_mask"] == int(sys.argv[3], 0), (data["enabled_locale_mask"], sys.argv[3]); assert data["enabled_locales"] == expected_locales, (data["enabled_locales"], expected_locales); print("game-localization identity: fingerprint={} mask={} locales={}".format(sys.argv[2], sys.argv[3], ",".join(expected_locales)))' \
		"$(MODERN_BUILD_METADATA_JSON)" "$(MODERN_CONFIG_FINGERPRINT)" \
		"$(MODERN_COMPILED_ENABLED_LOCALE_MASK)" "$(EXPANSION_ENABLED_LOCALES)"

# Named production CJK profiles. Each uses a private build root so callers can
# build/compare profiles without cleaning or cross-contaminating generated
# catalogs, metadata, fonts, or objects. MODERN_CONFIG remains caller-selectable
# (debug by default); all profiles keep English as the mandatory fallback.
MODERN_LOCALE_PROFILE_EN_JA_ROOT := $(call fe8_project_aux_root,locale-en-ja,$(MODERN_BUILD_ROOT)-locale-en-ja)
MODERN_LOCALE_PROFILE_EN_ZH_HANS_ROOT := $(call fe8_project_aux_root,locale-en-zh-hans,$(MODERN_BUILD_ROOT)-locale-en-zh-hans)
MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_ROOT := $(call fe8_project_aux_root,locale-en-ja-zh-hans,$(MODERN_BUILD_ROOT)-locale-en-ja-zh-hans)
MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_QPS_ROOT := \
	$(call fe8_project_aux_root,locale-en-ja-zh-hans-qps,$(MODERN_BUILD_ROOT)-locale-en-ja-zh-hans-qps)
MODERN_LOCALE_PROFILE_EN_EU_ROOT := $(call fe8_project_aux_root,locale-en-fr-de-es-it,$(MODERN_BUILD_ROOT)-locale-en-fr-de-es-it)
MODERN_LOCALE_PROFILE_ALL_ROOT := $(call fe8_project_aux_root,locale-all,$(MODERN_BUILD_ROOT)-locale-all)
MODERN_LOCALE_PROFILE_EN_JA_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_LOCALE_PROFILE_EN_JA_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_LOCALE_PROFILE_EN_ZH_HANS_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_LOCALE_PROFILE_EN_ZH_HANS_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_QPS_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_QPS_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_LOCALE_PROFILE_EN_EU_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_LOCALE_PROFILE_EN_EU_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_LOCALE_PROFILE_ALL_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_LOCALE_PROFILE_ALL_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))

# Issue #49's production patch profile is intentionally a distinct root,
# including generated data, so it cannot reuse or contaminate a default or
# localization-only build. It is a named composition of existing validated
# switches, not another user-configurable feature surface.
MODERN_PATCH_RELEASE_ROOT := $(call fe8_project_aux_root,all-locales-all-features,build/expansion-modern-all-locales-all-features)
MODERN_PATCH_RELEASE_GENERATED_DATA_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_PATCH_RELEASE_ROOT),release,aapcs)/generated/data,$(MODERN_PATCH_RELEASE_ROOT)/generated-data)
MODERN_PATCH_RELEASE_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_PATCH_RELEASE_ROOT),release,aapcs)
MODERN_PATCH_RELEASE_METADATA := \
	$(MODERN_PATCH_RELEASE_OUTPUT_DIR)/generated/expansion_build_metadata.json
MODERN_PATCH_RELEASE_ROM := $(MODERN_PATCH_RELEASE_OUTPUT_DIR)/fireemblem8.gba
MODERN_PATCH_RELEASE_ARTIFACT_DIR := $(call fe8_project_aux_output_dir,$(MODERN_PATCH_RELEASE_ROOT),release,aapcs)/patch-artifact
MODERN_PATCH_RELEASE_BUDGET := $(MODERN_PATCH_RELEASE_OUTPUT_DIR)/linker-budget.json
MODERN_PATCH_RELEASE_LOCALIZATION_BUDGET := \
	$(MODERN_PATCH_RELEASE_OUTPUT_DIR)/localization-budget.json
MODERN_PATCH_RELEASE_FLAGS := \
	MODERN_CONFIG=release \
	MODERN_ABI=aapcs \
	MODERN_ROM_SIZE=32M \
	MODERN_BUILD_ROOT=$(MODERN_PATCH_RELEASE_ROOT) \
	$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_PATCH_RELEASE_GENERATED_DATA_DIR)) \
	EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans,fr,de,es,it \
	EXPANSION_DEFAULT_LOCALE=en \
	EXPANSION_PSEUDO_LOCALE=0 \
	EXPANSION_MECHANICS_HOOKS=1 \
	EXPANSION_MECHANICS_SAMPLE=1 \
	EXPANSION_DANGER_OVERLAY_MENU=1 \
	EXPANSION_BLUE_PHASE_DELEGATE=1 \
	EXPANSION_STARTER_CONTENT=1 \
	EXPANSION_AOE_REFERENCE=1 \
	EXPANSION_LOCALIZED_TEXT_AUTO_WRAP=1 \
	EXPANSION_MUZAIPIXEL_FALLBACK=1 \
	EXPANSION_STORY_AUTOPLAY=1 \
	EXPANSION_CASUAL_MODE=1 \
	EXPANSION_BGM_CONTINUATION_POLICY=preserve \
	FE8_ITEM_ID_CAP=0xCE

# Issue #592: when top-level expansion-modern-linker-check runs under -jN,
# finish the primary default expansion-modern-rom first so ccache, the battle-
# animation packing cache, and the English catalog admission cache are warm
# before fanning out auxiliary profile ROMs. Standalone profile/check targets
# keep this variable empty so they never build an unrequested default ROM.
MODERN_LINKER_CHECK_ROM_WARMUP := \
	$(if $(filter expansion-modern-linker-check,$(MAKECMDGOALS)),expansion-modern-rom)

expansion-modern-localization-profile-en-ja:
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_ROM_SIZE=32M MODERN_BUILD_ROOT=$(MODERN_LOCALE_PROFILE_EN_JA_ROOT) \
		EXPANSION_ENABLED_LOCALES=en,ja

expansion-modern-localization-profile-en-zh-hans:
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_ROM_SIZE=32M MODERN_BUILD_ROOT=$(MODERN_LOCALE_PROFILE_EN_ZH_HANS_ROOT) \
		EXPANSION_ENABLED_LOCALES=en,zh-Hans

expansion-modern-localization-profile-en-ja-zh-hans:
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_ROM_SIZE=32M MODERN_BUILD_ROOT=$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_ROOT) \
		EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans

expansion-modern-localization-profile-en-ja-zh-hans-qps:
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_ROM_SIZE=32M \
		MODERN_BUILD_ROOT=$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_QPS_ROOT) \
		EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans,qps-ploc \
		EXPANSION_PSEUDO_LOCALE=1

expansion-modern-localization-profile-en-fr-de-es-it:
	+$(modern_recursive_make) expansion-modern-rom expansion-modern-game-localization-config-check \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_ROM_SIZE=32M MODERN_BUILD_ROOT=$(MODERN_LOCALE_PROFILE_EN_EU_ROOT) \
		EXPANSION_ENABLED_LOCALES=en,fr,de,es,it

expansion-modern-localization-profile-all:
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_ROM_SIZE=32M MODERN_BUILD_ROOT=$(MODERN_LOCALE_PROFILE_ALL_ROOT) \
		EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans,fr,de,es,it

expansion-modern-all-locales-all-features-check:
	+$(modern_recursive_make) expansion-modern-boot-check expansion-modern-overlay-audit \
		expansion-modern-relocs expansion-modern-localization-budget-check \
		expansion-modern-game-localization-config-check $(MODERN_PATCH_RELEASE_FLAGS) \
		MODERN_BUDGET_REPORT=$(MODERN_PATCH_RELEASE_BUDGET) \
		MODERN_LOCALIZATION_BUDGET_REPORT=$(MODERN_PATCH_RELEASE_LOCALIZATION_BUDGET)
	READELF="$(MODERN_READELF)" "$(PYTHON)" "$(MODERN_BUDGET_SCRIPT)" \
		--map "$(MODERN_PATCH_RELEASE_OUTPUT_DIR)/fireemblem8.map" \
		--elf "$(MODERN_PATCH_RELEASE_OUTPUT_DIR)/fireemblem8.elf" \
		--output "$(MODERN_PATCH_RELEASE_BUDGET)" --validate-elf \
		--require-positive-headroom ewram --require-positive-headroom iwram
	@$(PYTHON) -c 'import json, pathlib; from scripts.modernize import patch_release; metadata = json.loads(pathlib.Path("$(MODERN_PATCH_RELEASE_METADATA)").read_text(encoding="utf-8")); patch_release.validate_profile_metadata(metadata, metadata["build_commit"]); print("all-locales/all-features profile identity validated")'

MODERN_MAP_MENU_PRESENTATION_SCRIPT := \
	tools/gba-playtest/run_map_menu_presentation_checks.py
MODERN_MAP_MENU_PRESENTATION_OUTDIR := \
	$(MODERN_PATCH_RELEASE_OUTPUT_DIR)/map-menu-presentation-check
MODERN_MAP_MENU_NINE_ROW_ROOT := $(call fe8_project_aux_root,map-menu-nine-row,build/expansion-modern-map-menu-nine-row)
MODERN_MAP_MENU_NINE_ROW_GENERATED_DATA_DIR := \
	$(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_MAP_MENU_NINE_ROW_ROOT),debug,aapcs)/generated/data,$(MODERN_MAP_MENU_NINE_ROW_ROOT)/generated-data)
MODERN_MAP_MENU_NINE_ROW_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_MAP_MENU_NINE_ROW_ROOT),debug,aapcs)
MODERN_MAP_MENU_NINE_ROW_ROM := \
	$(MODERN_MAP_MENU_NINE_ROW_OUTPUT_DIR)/fireemblem8.gba
MODERN_MAP_MENU_NINE_ROW_ELF := \
	$(MODERN_MAP_MENU_NINE_ROW_OUTPUT_DIR)/fireemblem8.elf
MODERN_MAP_MENU_NINE_ROW_SRAM := \
	$(MODERN_MAP_MENU_NINE_ROW_OUTPUT_DIR)/map-menu-presentation-check/debugtools-current.sav

CLEAN_DIRS += $(MODERN_MAP_MENU_NINE_ROW_ROOT)

expansion-modern-map-menu-presentation-check: \
		expansion-modern-all-locales-all-features-check
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_BUILD_ROOT=$(MODERN_MAP_MENU_NINE_ROW_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_MAP_MENU_NINE_ROW_GENERATED_DATA_DIR)) \
		EXPANSION_DANGER_OVERLAY_MENU=1 \
		EXPANSION_BLUE_PHASE_DELEGATE=1 \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_MAP_MENU_GEOMETRY_RUNTIME_TEST=1
	@mkdir -p "$(MODERN_MAP_MENU_PRESENTATION_OUTDIR)/tmp"
	@mkdir -p "$(dir $(MODERN_MAP_MENU_NINE_ROW_SRAM))"
	"$(PYTHON)" tools/gba-playtest/tests/sram_fixture.py \
		write-deterministic-current "$(MODERN_MAP_MENU_NINE_ROW_SRAM)"
	TMPDIR="$(abspath $(MODERN_MAP_MENU_PRESENTATION_OUTDIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_MAP_MENU_PRESENTATION_SCRIPT)" \
		--rom "$(MODERN_PATCH_RELEASE_ROM)" \
		--elf "$(MODERN_PATCH_RELEASE_OUTPUT_DIR)/fireemblem8.elf" \
		--nine-row-rom "$(MODERN_MAP_MENU_NINE_ROW_ROM)" \
		--nine-row-elf "$(MODERN_MAP_MENU_NINE_ROW_ELF)" \
		--sram-image "$(MODERN_MAP_MENU_NINE_ROW_SRAM)" \
		--out-dir "$(MODERN_MAP_MENU_PRESENTATION_OUTDIR)"

# PATCH_BASE_ROM is deliberately a local/trusted input only. It is never
# downloaded here, never a default, and never appears in artifact metadata.
expansion-modern-all-locales-all-features-patch-check: \
		expansion-modern-all-locales-all-features-check
	@if [ -z "$(PATCH_BASE_ROM)" ]; then \
		echo "error: PATCH_BASE_ROM must name a locally obtained legal FE8U revision-0 image" >&2; \
		exit 1; \
	fi
	@rm -rf "$(MODERN_PATCH_RELEASE_ARTIFACT_DIR)"
	@$(PYTHON) -m scripts.modernize.patch_release create \
		--base "$(PATCH_BASE_ROM)" \
		--target "$(MODERN_PATCH_RELEASE_ROM)" \
		--metadata "$(MODERN_PATCH_RELEASE_METADATA)" \
		--output-dir "$(MODERN_PATCH_RELEASE_ARTIFACT_DIR)" \
		--commit "$$(git rev-parse HEAD)"
	@$(PYTHON) -m scripts.modernize.patch_release verify \
		--base "$(PATCH_BASE_ROM)" \
		--artifact-dir "$(MODERN_PATCH_RELEASE_ARTIFACT_DIR)"

# Build the product profiles serially: every private modern build root still
# shares the generated battle-animation sidecar, so parallel recursive profile
# builds would race that one legacy asset. Each real linked map/ELF pair must
# agree on every non-empty allocatable output section's name, VMA, and size.
# They must also retain positive EWRAM headroom and the linker's minimum
# user-stack margin below __sp_usr; neither gate can be satisfied by a
# source-only aggregate budget or by physical IWRAM space reserved for stacks.
expansion-modern-localization-profile-headroom-check: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-localization-profile-en-ja \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI)
	READELF="$(MODERN_READELF)" "$(PYTHON)" scripts/linker_report/budget.py \
		--map "$(MODERN_LOCALE_PROFILE_EN_JA_OUTPUT_DIR)/fireemblem8.map" \
		--elf "$(MODERN_LOCALE_PROFILE_EN_JA_OUTPUT_DIR)/fireemblem8.elf" \
		--output "$(MODERN_LOCALE_PROFILE_EN_JA_OUTPUT_DIR)/linker-budget.json" \
		--validate-elf --require-positive-headroom ewram \
		--require-positive-headroom iwram
	+$(modern_recursive_make) expansion-modern-localization-profile-en-zh-hans \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI)
	READELF="$(MODERN_READELF)" "$(PYTHON)" scripts/linker_report/budget.py \
		--map "$(MODERN_LOCALE_PROFILE_EN_ZH_HANS_OUTPUT_DIR)/fireemblem8.map" \
		--elf "$(MODERN_LOCALE_PROFILE_EN_ZH_HANS_OUTPUT_DIR)/fireemblem8.elf" \
		--output "$(MODERN_LOCALE_PROFILE_EN_ZH_HANS_OUTPUT_DIR)/linker-budget.json" \
		--validate-elf --require-positive-headroom ewram \
		--require-positive-headroom iwram
	+$(modern_recursive_make) expansion-modern-localization-profile-en-ja-zh-hans \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI)
	READELF="$(MODERN_READELF)" "$(PYTHON)" scripts/linker_report/budget.py \
		--map "$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_OUTPUT_DIR)/fireemblem8.map" \
		--elf "$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_OUTPUT_DIR)/fireemblem8.elf" \
		--output "$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_OUTPUT_DIR)/linker-budget.json" \
		--validate-elf --require-positive-headroom ewram \
		--require-positive-headroom iwram
	+$(modern_recursive_make) expansion-modern-localization-profile-en-ja-zh-hans-qps \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI)
	READELF="$(MODERN_READELF)" "$(PYTHON)" scripts/linker_report/budget.py \
		--map "$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_QPS_OUTPUT_DIR)/fireemblem8.map" \
		--elf "$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_QPS_OUTPUT_DIR)/fireemblem8.elf" \
		--output "$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_QPS_OUTPUT_DIR)/linker-budget.json" \
		--validate-elf --require-positive-headroom ewram \
		--require-positive-headroom iwram
	@printf 'Modern localization profile headroom checks passed (config=%s abi=%s)\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'

.PHONY: \
	expansion-modern-localization-profile-en-ja \
	expansion-modern-localization-profile-en-zh-hans \
	expansion-modern-localization-profile-en-ja-zh-hans \
	expansion-modern-localization-profile-en-ja-zh-hans-qps \
	expansion-modern-localization-profile-en-fr-de-es-it \
	expansion-modern-localization-profile-all \
	expansion-modern-localization-profile-headroom-check \
	expansion-modern-all-locales-all-features-check \
	expansion-modern-all-locales-all-features-patch-check

# Compile-settings stamp: a content-addressed prerequisite of every modern
# C/data object that can observe include/expansion_config.h (global.h
# includes it unconditionally, and every MODERN_ALL_C_SOURCES/
# MODERN_ALL_DATA_C_SOURCES file starts with #include "global.h" per this
# repository's include-order convention -- see MODERN_ALL_C_OBJECTS/
# MODERN_ALL_DATA_OBJECTS below), following the exact same
# write-if-unchanged + FORCE idiom as MODERN_ELF_LINK_SETTINGS above.
#
# Without this, changing a config.mk/EXPANSION_* value (title, version,
# build id, fingerprint, ROM size, save-compat epoch, ...) between two
# builds sharing the same MODERN_OUTPUT_DIR only changes MODERN_CFLAGS's
# -D flag *content* -- never
# a *file* GNU Make's dependency graph tracks -- so src/expansion_metadata.c
# (and any other translation unit reading FE8_EXPANSION_* macros) is not
# considered stale and keeps its previously-compiled object, silently
# embedding the *old* values in the next ROM and failing verify_rom_header.py
# against the freshly regenerated (and now mismatched) metadata JSON/header.
#
# Content mirrors MODERN_EXPANSION_DEFINES_ACTIVE's resolved defines plus the
# layout flags whose semantics are part of the modern runtime contract. This
# makes a layout-flag change rebuild an existing real modern tree without a
# manual clean. Config-less fixtures still use the stable "unsupported"
# placeholder below.
MODERN_COMPILE_SETTINGS := $(MODERN_GENERATED_DIR)/compile_settings.txt

.PHONY: FORCE_MODERN_COMPILE_SETTINGS
FORCE_MODERN_COMPILE_SETTINGS:

$(MODERN_COMPILE_SETTINGS): FORCE_MODERN_COMPILE_SETTINGS
	@mkdir -p "$(@D)"
ifneq (,$(MODERN_EXPANSION_DEFINES_ACTIVE))
	@{ \
		printf '%s\n' 'version_major=$(EXPANSION_VERSION_MAJOR)'; \
		printf '%s\n' 'version_minor=$(EXPANSION_VERSION_MINOR)'; \
		printf '%s\n' 'version_patch=$(EXPANSION_VERSION_PATCH)'; \
		printf '%s\n' 'version_string=$(MODERN_VERSION_STRING)'; \
		printf '%s\n' 'build_commit=$(MODERN_BUILD_COMMIT)'; \
		printf '%s\n' 'config_fingerprint=$(MODERN_CONFIG_FINGERPRINT)'; \
		printf '%s\n' 'config_preset=$(MODERN_CONFIG)'; \
		printf '%s\n' 'abi=$(MODERN_ABI)'; \
		printf '%s\n' 'rom_title=$(MODERN_EXPANSION_ROM_TITLE)'; \
		printf '%s\n' 'rom_game_code=$(MODERN_EXPANSION_ROM_GAME_CODE)'; \
		printf '%s\n' 'rom_maker_code=$(EXPANSION_ROM_MAKER_CODE)'; \
		printf '%s\n' 'rom_revision=$(EXPANSION_ROM_REVISION)'; \
		printf '%s\n' 'rom_size_bytes=$(MODERN_ROM_SIZE_BYTES)'; \
		printf '%s\n' 'save_compat_epoch=$(MODERN_SAVE_COMPAT_EPOCH)'; \
		printf '%s\n' 'enabled_locale_mask=$(MODERN_COMPILED_ENABLED_LOCALE_MASK)'; \
		printf '%s\n' 'game_localization_catalog_locales=$(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)'; \
		printf '%s\n' 'default_locale_id=$(MODERN_EXPANSION_DEFAULT_LOCALE_ID)'; \
		printf '%s\n' 'pseudo_locale_enabled=$(MODERN_EXPANSION_PSEUDO_LOCALE_ENABLED)'; \
		printf '%s\n' 'mechanics_hooks=$(EXPANSION_MECHANICS_HOOKS)'; \
		printf '%s\n' 'mechanics_sample=$(EXPANSION_MECHANICS_SAMPLE)'; \
		printf '%s\n' 'danger_overlay_menu=$(EXPANSION_DANGER_OVERLAY_MENU)'; \
		printf '%s\n' 'blue_phase_delegate=$(EXPANSION_BLUE_PHASE_DELEGATE)'; \
		printf '%s\n' 'starter_content=$(EXPANSION_STARTER_CONTENT)'; \
		printf '%s\n' 'aoe_reference=$(EXPANSION_AOE_REFERENCE)'; \
		printf '%s\n' 'custom_spell_effects=$(EXPANSION_CUSTOM_SPELL_EFFECTS)'; \
		printf '%s\n' 'casual_mode=$(EXPANSION_CASUAL_MODE)'; \
		printf '%s\n' 'hq_mixer=$(EXPANSION_HQ_MIXER)'; \
		printf '%s\n' 'autoplay_strategies=$(EXPANSION_AUTOPLAY_STRATEGIES)'; \
		printf '%s\n' 'disable_autosave=$(MODERN_EXPANSION_DISABLE_AUTOSAVE)'; \
		printf '%s\n' 'flashcart_safe_header=$(MODERN_EXPANSION_FLASHCART_SAFE_HEADER)'; \
		printf '%s\n' 'ezflash_omega=$(MODERN_EXPANSION_EZFLASH_OMEGA)'; \
		printf '%s\n' 'unit_stat_debug_menu=$(MODERN_EXPANSION_UNIT_STAT_DEBUG_MENU)'; \
		printf '%s\n' 'muzaipixel_fallback=$(MODERN_EXPANSION_MUZAIPIXEL_FALLBACK)'; \
		printf '%s\n' 'story_autoplay=$(MODERN_EXPANSION_STORY_AUTOPLAY)'; \
		printf '%s\n' 'internal_test_defines=$(MODERN_INTERNAL_TEST_DEFINES)'; \
		printf '%s\n' 'bgm_continuation_policy=$(MODERN_EXPANSION_BGM_CONTINUATION_POLICY)'; \
		printf '%s\n' 'modern_build=1'; \
		printf '%s\n' 'item_id_cap=$(FE8_ITEM_ID_CAP)'; \
		printf '%s\n' 'item_expansion_itemtest=$(FE8_EXPANSION_ITEMTEST)'; \
		printf '%s\n' 'custom_spell_test=$(FE8_EXPANSION_CUSTOM_SPELL_TEST)'; \
		printf '%s\n' 'chapter_objectives_enabled=$(GENERATED_DATA_CHAPTEROBJECTIVES_ENABLED)'; \
		printf '%s\n' 'layout_flags=$(MODERN_LAYOUT_FLAGS)'; \
		printf '%s\n' 'data_layout_flags=$(MODERN_DATA_LAYOUT_FLAGS)'; \
		printf '%s\n' 'banim_overlay_layout_flags=$(MODERN_BANIM_OVERLAY_LAYOUT_FLAGS)'; \
	} > "$@.tmp"
else
	@printf '%s\n' 'unsupported' > "$@.tmp"
endif
	@if [ ! -f "$@" ] || ! cmp -s "$@.tmp" "$@"; then \
		mv -f "$@.tmp" "$@"; \
	else \
		rm -f "$@.tmp"; \
	fi

# Every modern C/data object depends on the stamp above as a normal (not
# order-only) prerequisite, so a real content change bumps the object stale
# and forces a recompile; a no-op rebuild leaves the stamp's mtime (and
# therefore the object) untouched. Assembly objects (MODERN_ALL_ASM_OBJECTS)
# and the self-contained mgfembp sources are intentionally excluded: neither
# includes global.h, so neither can observe expansion_config.h.
$(MODERN_ALL_C_OBJECTS) $(MODERN_ALL_DATA_OBJECTS): $(MODERN_COMPILE_SETTINGS)

# src/m4a_1.s selects its stock SoundMainRAM body through the assembler
# FE8_EXPANSION_HQ_MIXER symbol. It does not include global.h, so the general
# C/data compile-settings dependency above cannot invalidate it when the
# feature changes in a reused build root. Reuse that content-addressed stamp
# explicitly so enabled and disabled links never reuse the other mixer's
# object.
$(MODERN_OUTPUT_DIR)/src/m4a_1.o $(MODERN_OUTPUT_DIR)/src/m4a_hq_mixer.o: \
	$(MODERN_COMPILE_SETTINGS)

# --- Localization catalog generation (issue #18 sprint 1) -------------------
# Regenerates $(MODERN_BUILD_ROOT)/expansion-localization/generated/{expansion_locale_catalog.c,
# expansion_msg_ids.h,budget.json} from texts/expansion/registry.json +
# the authored locale catalogs via scripts/localization/generate.py (invoked through its
# CLI, scripts/localization/cli.py -- see also localization.mk's own
# standalone, toolchain-independent localization-* targets for the same
# generator run outside of any modern build). Uses the same FORCE +
# write-if-unchanged idiom as MODERN_BUILD_METADATA_JSON above (the
# generator itself only rewrites a file whose content actually changed),
# so an unrelated rebuild does not touch these files' mtimes and therefore
# does not spuriously invalidate $(MODERN_OUTPUT_DIR)/src/
# expansion_locale-catalog.o. This recipe is reachable only when something
# depends on $(MODERN_LOCALIZATION_CATALOG_C) -- which only happens when
# MODERN_LOCALIZATION_AVAILABLE gated that object into MODERN_ALL_C_OBJECTS
# above -- so no separate availability branch is needed here, unlike
# MODERN_BUILD_METADATA_JSON (which is unconditionally a $(MODERN_ROM)
# prerequisite and so needs its own placeholder fallback). Running
# scripts/localization/cli.py performs the full validation contract
# (duplicate/sparse/out-of-order/invalid/reused-tombstone ids, ASCII/
# width/byte-budget, placeholder/control-token parity, ...) before writing
# anything, so an invalid registry/catalog fails this recipe -- and
# therefore the modern build -- with an actionable message, exactly like
# an invalid config.mk value fails MODERN_BUILD_METADATA_JSON's own
# recipe.
#
# Parallel-build safety: this recipe's three outputs used to be a plain
# (non-grouped) multi-target rule, "$(A) $(B) $(C): FORCE_MODERN_LOCALIZATION
# \n\trecipe". Sprint 3 now has real, independent consumers of two
# *different* outputs of that same rule at once -- every ordinary modern
# object depends on $(MODERN_LOCALIZATION_MSG_IDS_H) (below), while the
# generated-catalog object depends on $(MODERN_LOCALIZATION_CATALOG_C) --
# so a real "-j>1" build now schedules both as independent goals in the
# same invocation. GNU Make treats each target of a plain multi-target
# rule as an independent goal with its *own copy* of the recipe (the same
# hazard already documented and fixed for FETSATOOL's feimg/fetsa pairs
# above, via a portable mkdir-lock wrapper because neither
# graphics_file_rules.mk nor grouped targets could be touched there);
# confirmed empirically here too (instrumented recipe run under "-j16":
# two distinct PIDs both entered the recipe body before either finished).
# Concurrent invocations both eventually write the exact same, correct
# content -- scripts/localization/cli.py's generation is deterministic --
# but scripts/localization/generate.py's own write-if-unchanged helper
# writes each output file in place (no atomic temp-file-plus-rename), so
# two concurrent writers really can interleave partial writes to the same
# file, and a third process (the compiler, reading the header mid-write)
# could observe a torn/partial file. Unlike the FETSATOOL case, this
# recipe and both files it lives in (modern.mk, scripts/localization/
# generate.py) are not off-limits, and this repository already requires
# GNU Make 4.3 (see the FETSATOOL comment above's own "isolated GNU Make
# 4.3 reproduction"), so grouped "&:" targets -- introduced in GNU Make
# 4.3 specifically to guarantee a multi-output recipe runs at most once
# per invocation regardless of how many of its outputs are needed -- are
# the correct, minimal fix here: no lock file, no wrapper script, no
# change to scripts/localization/generate.py's own write behavior needed.
.PHONY: FORCE_MODERN_LOCALIZATION
FORCE_MODERN_LOCALIZATION:

$(MODERN_LOCALIZATION_CATALOG_C) $(MODERN_LOCALIZATION_MSG_IDS_H) $(MODERN_LOCALIZATION_BUDGET_JSON) &: FORCE_MODERN_LOCALIZATION $(FE8_PROJECT_UI_INPUTS) $(FE8_PROJECT_DECLARATION)
	@mkdir -p "$(MODERN_LOCALIZATION_GENERATED_DIR)"
	@python3 -m scripts.localization.cli generate \
		$(FE8_PROJECT_UI_ARGS) \
		--out-dir "$(MODERN_LOCALIZATION_GENERATED_DIR)" \
		--emission-profile "$(MODERN_LOCALIZATION_EMISSION_PROFILE)"

# Old compiler dependency files can name the former shared header path. Build
# this invocation's private profile output first, then publish only the stable
# header. The unique temporary path plus compare-and-rename avoids torn reads
# or profile contamination when stale debug/release dependency files rebuild
# concurrently in separate Make processes.
$(MODERN_LOCALIZATION_LEGACY_MSG_IDS_H): $(MODERN_LOCALIZATION_MSG_IDS_H)
	@set -eu; \
	mkdir -p "$(MODERN_LOCALIZATION_LEGACY_GENERATED_DIR)"; \
	tmp="$(MODERN_LOCALIZATION_LEGACY_MSG_IDS_H).tmp.$$$$"; \
	trap 'rm -f "$$tmp"' EXIT HUP INT TERM; \
	if test -f "$(MODERN_LOCALIZATION_LEGACY_MSG_IDS_H)" \
		&& cmp -s "$(MODERN_LOCALIZATION_MSG_IDS_H)" "$(MODERN_LOCALIZATION_LEGACY_MSG_IDS_H)"; then \
		:; \
	else \
		cp "$(MODERN_LOCALIZATION_MSG_IDS_H)" "$$tmp"; \
		mv -f "$$tmp" "$(MODERN_LOCALIZATION_LEGACY_MSG_IDS_H)"; \
	fi

# Issue #18 sprint 3: ordinary compiles are not otherwise made to wait for
# expansion_msg_ids.h -- only the synthetic expansion_locale-catalog.o
# object above has its own explicit prerequisite on the generated catalog
# .c. Sprint 3 adds several new `#ifdef MODERN` call sites (src/uiconfig.c,
# src/save_compat_menu.c, src/debugtools_registry.c,
# src/expansion_language_menu.c) that #include expansion_msg_ids.h
# directly, so every modern C object now needs this same generate-first
# guarantee, not just the catalog object -- otherwise a clean build can
# race a real compiler error ("expansion_msg_ids.h: No such file or
# directory") depending on unrelated build parallelism/ordering. Guarded
# by MODERN_LOCALIZATION_AVAILABLE exactly like every other localization
# prerequisite in this section (a no-op, unreachable line when modern.mk
# is included standalone without the localization toolchain present).
ifneq ($(strip $(MODERN_LOCALIZATION_AVAILABLE)),)
$(MODERN_ALL_C_OBJECTS) $(MODERN_ALL_DATA_OBJECTS): $(MODERN_LOCALIZATION_MSG_IDS_H)
endif

# Explicit (non-pattern) compile rule for the generated catalog's synthetic
# slot object (see the MODERN_ALL_C_OBJECTS += comment above for why this
# path is synthetic, not a reinstated "original" one). GNU Make always
# prefers this explicit rule over the generic `$(MODERN_OUTPUT_DIR)/%.o: %.c`
# pattern rule for the same target, so it always compiles the real
# generated .c -- there is no on-disk src/expansion_locale-catalog.c for it
# to ever fall back to. A safe no-op target when MODERN_LOCALIZATION_AVAILABLE
# is empty (modern.mk included standalone): the rule is simply never
# reachable, since nothing adds this path to MODERN_ALL_C_OBJECTS in that
# case.
$(MODERN_OUTPUT_DIR)/src/expansion_locale-catalog.o: $(MODERN_LOCALIZATION_CATALOG_C)
	@mkdir -p $(@D)
	$(modern_compile_c)

# The full-game CJK catalog plus its single shared modern English bundle are
# generated and linked only when the production profile enables real CJK.
# Grouped outputs prevent parallel compiles from racing the deterministic
# writer when the runtime headers and generated source are requested together.
$(MODERN_OUTPUT_DIR)/src/fontgrp.o: graphics/debug_font.4bpp.h

$(MODERN_TEXT_FONT_OBJECTS) $(MODERN_OUTPUT_DIR)/src/data/localized_font_data.pre.c: $(MODERN_TEXT_COMPILE_CONTEXT)

.PHONY: expansion-modern-game-localization-declarations
expansion-modern-game-localization-declarations: $(MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER)

$(MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER): FORCE \
	$$(or $$(MODERN_PROJECT_MSG_HEADER),$$(TEXT_HEADER)) $(FE8_PROJECT_DECLARATION)
	$(call modern_resolve_config)
	@mkdir -p "$(@D)"
	$(PYTHON) -m scripts.localization.game_catalog declare --output "$@" \
		--target-header "$(or $(MODERN_PROJECT_MSG_HEADER),$(TEXT_HEADER))" \
		--enabled-locales "$(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)"

game_localization_declarations.h: $(MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER) ;

ifneq ($(strip $(MODERN_GAME_LOCALIZATION_AVAILABLE)),)
MODERN_TEXT_OBSERVED_OBJECTS := $(filter-out $(MODERN_OUTPUT_DIR)/src/localized_game_text-catalog.o,$(MODERN_ALL_C_OBJECTS) $(MODERN_ALL_DATA_OBJECTS))
MODERN_TEXT_OBSERVATION_FILES := $(MODERN_TEXT_OBSERVED_OBJECTS:.o=.textobs.json)
MODERN_TEXT_OBSERVATION_DEPS := $(MODERN_TEXT_OBSERVATION_FILES:.textobs.json=.textobs.d)
MODERN_TEXT_UNIT_SOURCE_src/expansion_locale-catalog.c := $(MODERN_LOCALIZATION_CATALOG_C)
MODERN_TEXT_UNIT_SOURCE_src/expansion_ui_presentation_manifest.c := $(MODERN_UI_PRESENTATION_MANIFEST_C)
MODERN_TEXT_UNIT_SOURCE_src/events_u-ch2units.c := $(GENERATED_DATA_CH2_UNITS_C)
MODERN_TEXT_UNIT_SOURCE_src/events_t-ch2traps.c := $(GENERATED_DATA_CH2_TRAPS_C)
MODERN_TEXT_UNIT_SOURCE_src/events_sh-ch2shops.c := $(GENERATED_DATA_CH2_SHOPS_C)
MODERN_TEXT_UNIT_SOURCE_src/events_i-ch2eventlists.c := $(GENERATED_DATA_CH2_EVENTLISTS_C)
MODERN_TEXT_UNIT_SOURCE_src/expansion_chapter_objectives-data.c := $(GENERATED_DATA_CHAPTEROBJECTIVES_C)
MODERN_TEXT_UNIT_SOURCE_src/expansion_autoplay_strategies-data.c := $(GENERATED_DATA_AUTOPLAYSTRATEGIES_C)
MODERN_TEXT_UNIT_SOURCE_src/data_t-terrainstats.c := $(GENERATED_DATA_TERRAINSTATS_C)
MODERN_TEXT_UNIT_SOURCE_src/data_t-movecost.c := $(GENERATED_DATA_MOVECOST_C)
MODERN_TEXT_UNIT_SOURCE_src/bmb-weapontriangle.c := $(GENERATED_DATA_WEAPONTRIANGLE_C)
$(foreach t,$(GENERATED_DATA_LINKED_TABLES),$(eval MODERN_TEXT_UNIT_SOURCE_src/data_$(t).c := $(GENERATED_DATA_OUT_DIR)/data_$(t).c))
modern_text_unit_source = $(or $(MODERN_TEXT_UNIT_SOURCE_$(1)),$(call modern_c_source,$(1)))

MODERN_TEXT_ADMISSION_TOOL_DEPS := $(sort $(wildcard \
	scripts/localization/game_catalog/*.py \
	scripts/localization/game_locales/*.py \
	scripts/texttools/*.py))

MODERN_TEXT_OBSERVATION_COMMON_PREREQS := \
	$(MODERN_TEXT_COMPILE_CONTEXT) \
	$(if $(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),$(MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER)) \
	$(GENERATED_DATA_ACTIVE_OUTPUTS) \
	$(if $(filter 1,$(EXPANSION_STARTER_CONTENT)),$(GENERATED_DATA_CONTENT_TEXT_HEADER)) \
	$(if $(MODERN_LOCALIZATION_AVAILABLE),$(MODERN_LOCALIZATION_MSG_IDS_H)) \
	graphics/debug_font.4bpp.h \
	scripts/localization/game_catalog/compiled_inputs.py \
	scripts/localization/game_catalog/control_streams.py \
	scripts/localization/game_catalog/model.py \
	scripts/localization/game_locales/coverage.py

MODERN_TEXT_DATA_OBSERVATION_FILES := $(MODERN_ALL_DATA_OBJECTS:.o=.textobs.json)
MODERN_TEXT_C_OBSERVATION_FILES := $(filter-out $(MODERN_TEXT_DATA_OBSERVATION_FILES),$(MODERN_TEXT_OBSERVATION_FILES))
MODERN_TEXT_OBSERVATION_STAMP := $(MODERN_OUTPUT_DIR)/selected-text-observations.stamp
MODERN_TEXT_OBSERVATION_STAMP_DEP := $(MODERN_OUTPUT_DIR)/selected-text-observations.d
MODERN_TEXT_SOURCE_OBSERVATION_STAMP := $(MODERN_OUTPUT_DIR)/selected-text-source-observations.stamp
MODERN_TEXT_SOURCE_OBSERVATION_STAMP_DEP := $(MODERN_OUTPUT_DIR)/selected-text-source-observations.d
MODERN_TEXT_DATA_PRE_FILES := $(MODERN_ALL_DATA_OBJECTS:.o=.pre.c)
MODERN_TEXT_C_LOGICAL_SOURCES := $(patsubst $(MODERN_OUTPUT_DIR)/%.o,%.c,$(filter-out $(MODERN_ALL_DATA_OBJECTS),$(MODERN_TEXT_OBSERVED_OBJECTS)))
MODERN_TEXT_C_SOURCE_FILES := $(sort $(foreach f,$(MODERN_TEXT_C_LOGICAL_SOURCES),$(call modern_text_unit_source,$(f))))

.PHONY: expansion-modern-text-observations
expansion-modern-text-observations: \
		$(MODERN_TEXT_OBSERVATION_COMMON_PREREQS) \
		$(MODERN_TEXT_C_SOURCE_FILES) \
		$(filter-out src/data/localized_font_data.c,$(MODERN_ALL_DATA_C_SOURCES)) \
		$$(or $$(MODERN_PROJECT_MSG_HEADER),$$(TEXT_HEADER)) \
		$$(AUTO_GEN_TARGETS) | expansion-modern-toolchain-check
	@mkdir -p "$(MODERN_OUTPUT_DIR)"
	@$(PYTHON) -m scripts.localization.game_catalog observe-all \
		--compile-context "$(MODERN_TEXT_COMPILE_CONTEXT)" \
		--exclude-logical-source src/data/localized_font_data.c \
		--stamp "$(MODERN_TEXT_SOURCE_OBSERVATION_STAMP)" \
		--depfile "$(MODERN_TEXT_SOURCE_OBSERVATION_STAMP_DEP)"

$(MODERN_TEXT_OBSERVATION_STAMP): \
		$(MODERN_TEXT_OBSERVATION_COMMON_PREREQS) \
		$(MODERN_TEXT_DATA_PRE_FILES) \
		$(MODERN_TEXT_C_SOURCE_FILES) \
		$$(or $$(MODERN_PROJECT_MSG_HEADER),$$(TEXT_HEADER)) \
		$$(AUTO_GEN_TARGETS) | expansion-modern-toolchain-check
	@mkdir -p "$(@D)"
	@$(PYTHON) -m scripts.localization.game_catalog observe-all \
		--compile-context "$(MODERN_TEXT_COMPILE_CONTEXT)" \
		--stamp "$@" \
		--depfile "$(MODERN_TEXT_OBSERVATION_STAMP_DEP)"

$(MODERN_TEXT_C_OBSERVATION_FILES): $(MODERN_OUTPUT_DIR)/%.textobs.json: $$(call modern_text_unit_source,$$*.c) \
		$(MODERN_TEXT_OBSERVATION_COMMON_PREREQS) \
		$$(or $$(MODERN_PROJECT_MSG_HEADER),$$(TEXT_HEADER)) \
		$$(AUTO_GEN_TARGETS) | expansion-modern-toolchain-check
	@mkdir -p "$(@D)"
	@$(PYTHON) -m scripts.localization.game_catalog observe-unit \
		--compile-context "$(MODERN_TEXT_COMPILE_CONTEXT)" \
		--logical-source "$*.c" \
		--output "$@" \
		--depfile "$(@:.textobs.json=.textobs.d)"

$(MODERN_TEXT_DATA_OBSERVATION_FILES): $(MODERN_OUTPUT_DIR)/%.textobs.json: $(MODERN_OUTPUT_DIR)/%.pre.c \
		$(MODERN_TEXT_OBSERVATION_COMMON_PREREQS) \
		$$(or $$(MODERN_PROJECT_MSG_HEADER),$$(TEXT_HEADER)) \
		$$(AUTO_GEN_TARGETS) | expansion-modern-toolchain-check
	@mkdir -p "$(@D)"
	@$(PYTHON) -m scripts.localization.game_catalog observe-unit \
		--compile-context "$(MODERN_TEXT_COMPILE_CONTEXT)" \
		--logical-source "$*.c" \
		--use-preprocessed \
		--output "$@" \
		--depfile "$(@:.textobs.json=.textobs.d)"
endif

ifneq ($(strip $(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)),)
$(MODERN_OUTPUT_DIR)/src/localized_game_text.o: $(MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER)
.PHONY: FORCE_MODERN_GAME_LOCALIZATION
FORCE_MODERN_GAME_LOCALIZATION:

$(MODERN_GAME_LOCALIZATION_CONFIG_H) $(MODERN_GAME_LOCALIZATION_HEADER) \
$(MODERN_GAME_LOCALIZATION_C) $(MODERN_GAME_LOCALIZATION_REPORT_JSON) \
$(MODERN_GAME_LOCALIZATION_BUDGET_JSON) &: FORCE_MODERN_GAME_LOCALIZATION \
	$(MODERN_GAME_LOCALIZATION_DECLARATIONS_HEADER) \
	$(MODERN_TEXT_COMPILE_CONTEXT) $(MODERN_TEXT_OBSERVATION_STAMP) \
	$(MODERN_TEXT_FONT_OBJECTS) graphics/debug_font.4bpp.h \
	$(FE8_PROJECT_GAME_INPUTS) $(MODERN_PROJECT_MSG_HEADER) $(FE8_PROJECT_DECLARATION)
	@mkdir -p "$(MODERN_GAME_LOCALIZATION_GENERATED_DIR)"
	@$(PYTHON) -m scripts.localization.game_catalog generate \
		$(FE8_PROJECT_GAME_ARGS) \
		--target-header "$(or $(MODERN_PROJECT_MSG_HEADER),$(TEXT_HEADER))" \
		--compile-context "$(MODERN_TEXT_COMPILE_CONTEXT)" \
		--out-dir "$(MODERN_GAME_LOCALIZATION_GENERATED_DIR)" \
		--enabled-locales "$(MODERN_GAME_LOCALIZATION_CATALOG_LOCALES)"

game_localization_catalog.h: $(MODERN_GAME_LOCALIZATION_HEADER) ;
localized_game_text_data.h: $(MODERN_GAME_LOCALIZATION_CONFIG_H) ;

$(MODERN_OUTPUT_DIR)/src/localized_game_text-catalog.o: $(MODERN_GAME_LOCALIZATION_C) \
	$(MODERN_GAME_LOCALIZATION_CONFIG_H) $(MODERN_GAME_LOCALIZATION_HEADER)
	@mkdir -p $(@D)
	$(modern_compile_c)
else
# EN/qps-only builds still run selected source, allocation, control, storage,
# and compiler-selected reference admission without requiring translated
# measured catalogs. These no-recipe targets only absorb full-path
# prerequisites retained in old CJK .d files until their objects rebuild.
game_localization_catalog.h: ;
localized_game_text_data.h: ;
$(MODERN_GAME_LOCALIZATION_CONFIG_H) $(MODERN_GAME_LOCALIZATION_HEADER) \
$(MODERN_GAME_LOCALIZATION_C) $(MODERN_GAME_LOCALIZATION_REPORT_JSON) \
$(MODERN_GAME_LOCALIZATION_BUDGET_JSON): ;

ifneq ($(strip $(MODERN_GAME_LOCALIZATION_AVAILABLE)),)
.PHONY: expansion-modern-text-admit
expansion-modern-text-admit: $(MODERN_TEXT_ADMISSION_REPORT)

$(MODERN_TEXT_ADMISSION_REPORT): \
		$(MODERN_TEXT_COMPILE_CONTEXT) \
		$(MODERN_TEXT_OBSERVATION_STAMP) \
		$(MODERN_TEXT_FONT_OBJECTS) \
		$(MODERN_TEXT_ADMISSION_TOOL_DEPS) \
		$$(or $$(FE8_PROJECT_TEXT_MAIN),$$(TEXT_MAIN) $$(TEXT_SRC)) \
		$$(or $$(FE8_PROJECT_TEXT_DEFS),$$(TEXT_DEFS)) \
		$$(or $$(MODERN_PROJECT_MSG_HEADER),$$(TEXT_HEADER)) \
		$(FE8_PROJECT_DECLARATION) \
		texts/locales/mapping/fe8j_to_fe8u_portrait_operands.json \
		$(call fe8_project_source,game-width-registry,texts/locales/mapping/text_width_contexts.json) \
		$(call fe8_project_source,game-fixed-width-aliases,texts/locales/fixed_width_display_aliases.json) \
		assets/portrait_registry.json
	@mkdir -p "$(@D)"
	@$(PYTHON) -m scripts.localization.game_catalog admit-english \
		--english-texts "$(or $(FE8_PROJECT_TEXT_MAIN),$(TEXT_MAIN))" \
		--english-definitions "$(or $(FE8_PROJECT_TEXT_DEFS),$(TEXT_DEFS))" \
		--target-header "$(or $(MODERN_PROJECT_MSG_HEADER),$(TEXT_HEADER))" \
		--width-registry "$(call fe8_project_source,game-width-registry,texts/locales/mapping/text_width_contexts.json)" \
		--fixed-width-aliases "$(call fe8_project_source,game-fixed-width-aliases,texts/locales/fixed_width_display_aliases.json)" \
		--compile-context "$(MODERN_TEXT_COMPILE_CONTEXT)" \
		--output "$@"

$(MODERN_ELF): $(MODERN_TEXT_ADMISSION_REPORT)
endif
endif


# Resolve modern LD consistently with the toolchain root.
ifeq ($(MODERN_TOOLCHAIN_ROOT),)
  MODERN_LD ?= $(PREFIX)ld$(EXE)
else
  MODERN_LD ?= $(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)ld$(EXE)
endif

# Resolve modern OBJCOPY consistently with the toolchain root, parallel to
# MODERN_OBJDUMP/MODERN_LD above.
ifeq ($(MODERN_TOOLCHAIN_ROOT),)
  MODERN_OBJCOPY ?= $(PREFIX)objcopy$(EXE)
  MODERN_READELF ?= $(PREFIX)readelf$(EXE)
  MODERN_NM ?= $(PREFIX)nm$(EXE)
  MODERN_SIZE ?= $(PREFIX)size$(EXE)
else
  MODERN_OBJCOPY ?= $(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)objcopy$(EXE)
  MODERN_READELF ?= $(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)readelf$(EXE)
  MODERN_NM ?= $(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)nm$(EXE)
  MODERN_SIZE ?= $(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)size$(EXE)
endif
export MODERN_NM
export MODERN_TOOLCHAIN_ROOT

# Library discovery at recipe time (space-safe, no xargs).
MODERN_LIBGCC_DIR = $(shell p=$$("$(MODERN_CC)" $(MODERN_BINUTILS_FLAG) \
	$(MODERN_ARCH_FLAGS) -print-libgcc-file-name 2>/dev/null) \
	&& dirname "$$p")
MODERN_NEWLIB_LIB ?=
ifeq ($(MODERN_NEWLIB_LIB),)
  MODERN_LIBC_DIR = $(shell p=$$("$(MODERN_CC)" $(MODERN_BINUTILS_FLAG) \
	$(MODERN_ARCH_FLAGS) -print-file-name=libc.a 2>/dev/null) \
	&& dirname "$$p")
else
  MODERN_LIBC_DIR = $(MODERN_NEWLIB_LIB)
endif

# Modern FE6 SIO payload: compile mgfembp submodule with modern GCC.
# Prerequisites are explicit file targets for correct incrementality.
MODERN_MGFEMBP_C_SRCS := $(sort $(wildcard mgfembp/src/*.c))
MODERN_MGFEMBP_S_SRCS := $(sort $(wildcard mgfembp/src/*.s))
MODERN_MGFEMBP_HEADERS := $(sort $(wildcard mgfembp/include/*.h))
MODERN_MGFEMBP_LDS := mgfembp/mgfembp.lds
MODERN_MGFEMBP_EMBED_ASSETS := \
	mgfembp/data/debug_font.png \
	mgfembp/data/message_gfx.png \
	mgfembp/data/message_tm_1.bin \
	mgfembp/data/message_tm_2.bin \
	mgfembp/data/message_tm_3.bin

$(MODERN_MGFEMBP_PAYLOAD): scripts/modernize/build_mgfembp.py \
		$(MODERN_MGFEMBP_LDS) $(MODERN_MGFEMBP_C_SRCS) \
		$(MODERN_MGFEMBP_S_SRCS) $(MODERN_MGFEMBP_HEADERS) \
		$(MODERN_MGFEMBP_EMBED_ASSETS) \
		$(GBAGFX) | expansion-modern-toolchain-check
	$(MODERN_MGFEMBP_BUILDER) \
		--submodule-root mgfembp \
		--output-dir "$(MODERN_MGFEMBP_DIR)" \
		--cc "$(MODERN_CC)" \
		--ld "$(MODERN_LD)" \
		--objcopy "$(MODERN_OBJCOPY)" \
		--gbagfx "$(GBAGFX)" \
		$(if $(MODERN_BINUTILS_DIR),--binutils-dir "$(MODERN_BINUTILS_DIR)") \
		$(if $(MODERN_NEWLIB_LIB),--newlib-lib "$(MODERN_NEWLIB_LIB)") \
		$(foreach a,$(MODERN_MGFEMBP_EMBED_ASSETS),--embed-asset "$a")

.PHONY: expansion-modern-mgfembp
expansion-modern-mgfembp: $(MODERN_MGFEMBP_PAYLOAD)

# Assemble fe6sio.s from the modern payload directory so
# .incbin "fe6sio_payload.bin.lz" resolves to the modern payload,
# not a potentially stale root artifact.  The compiler path is
# resolved before cd: absolute paths pass through; bare command
# names are resolved via PATH using command -v.
$(MODERN_FE6SIO_OBJ): asm/fe6sio.s $(MODERN_MGFEMBP_PAYLOAD)
	@mkdir -p "$(@D)"
	@set -eu; \
	cc="$(MODERN_CC)"; \
	case "$$cc" in /*) ;; */*) cc="$(CURDIR)/$$cc" ;; \
	*) cc=$$(command -v "$$cc" 2>/dev/null) || { \
		printf '%s\n' "error: cannot resolve modern CC: $(MODERN_CC)" >&2; \
		exit 1; } ;; esac; \
	(cd "$(abspath $(MODERN_MGFEMBP_DIR))" && \
	"$$cc" \
		$(MODERN_DRIVER_FLAGS) $(MODERN_ARCH_FLAGS) \
		-I"$(CURDIR)/include" -I"$(CURDIR)" \
		$(MODERN_ABI_FLAGS) \
		-Wa,--MD,"$(abspath $(@:.o=.d)).tmp" \
		-c "$(CURDIR)/$<" -o "$(abspath $@)")
	@$(MODERN_MGFEMBP_BUILDER) --filter-depfile "$(abspath $(@:.o=.d)).tmp"
	@mv -f "$(@:.o=.d).tmp" "$(@:.o=.d)"

# Manifest: source-relative paths of every modern-built object.
$(MODERN_ELF_MANIFEST): $(MODERN_ALL_OBJECTS) $(MODERN_ELF_EXTRA_ASM_OBJECTS) $(MODERN_ELF_FE6SIO)
	@mkdir -p "$(@D)"
	@printf '%s\n' $(sort \
		$(patsubst $(MODERN_OUTPUT_DIR)/%,%, \
			$(MODERN_ALL_OBJECTS) \
			$(MODERN_ELF_EXTRA_ASM_OBJECTS) \
			$(MODERN_ELF_FE6SIO))) > "$@"

# Link response file for the clean, section-oriented linker path.
$(MODERN_ELF_OBJECTS_LST): $(MODERN_ALL_OBJECTS) $(MODERN_ELF_EXTRA_ASM_OBJECTS) $(MODERN_ELF_FE6SIO)
	@mkdir -p "$(@D)"
	@printf '%s\n' $(sort \
		$(MODERN_ALL_OBJECTS) \
		$(MODERN_ELF_EXTRA_ASM_OBJECTS) \
		$(MODERN_ELF_FE6SIO) \
		$(MODERN_ELF_LEGACY_ASM) \
		$(MODERN_ELF_LEGACY_MIDI) \
		$(BANIM_OBJECT)) > "$@"

# Link-affecting command-line settings are a content-addressed prerequisite.
# The FORCE recipe runs every invocation, but preserves this file's timestamp
# when settings are unchanged, so only a real setting change relinks the ELF.
.PHONY: FORCE_MODERN_ELF_LINK_SETTINGS
FORCE_MODERN_ELF_LINK_SETTINGS:

$(MODERN_ELF_LINK_SETTINGS): FORCE_MODERN_ELF_LINK_SETTINGS
	@mkdir -p "$(@D)"
	@{ \
		printf '%s\n' 'rom_size=$(MODERN_ROM_SIZE_BYTES)'; \
		printf '%s\n' 'text_shift=$(MODERN_TEXT_SHIFT)'; \
		printf '%s\n' 'hq_mixer=$(EXPANSION_HQ_MIXER)'; \
		printf '%s\n' 'ld=$(MODERN_LD)'; \
		printf '%s\n' 'ldscript=$(MODERN_CLEAN_LDSCRIPT)'; \
	} > "$@.tmp"
	@if [ ! -f "$@" ] || ! cmp -s "$@.tmp" "$@"; then \
		mv -f "$@.tmp" "$@"; \
	else \
		rm -f "$@.tmp"; \
	fi

# Ensure legacy non-C objects are fresh with full scaninc tracking.
# A pure expansion-modern-elf request inherits implicit NODEP=1, which
# suppresses legacy scaninc in the outer invocation. This phony step invokes
# a single recursive Make with NODEP=0 to rebuild only non-C assembly and MIDI
# objects with proper asset dependency tracking. The shared recursive adapter
# preserves the jobserver but does not recurse during metadata capture.
.PHONY: expansion-modern-legacy-ready
expansion-modern-legacy-ready:
	+$(modern_recursive_make) NODEP=0 $(MODERN_ELF_LEGACY_ASM) $(MODERN_ELF_LEGACY_MIDI)

# Link preparation: FE6 SIO build output, banim via scheduler, legacy
# freshness, sidecar recovery, then the clean static linker inputs.
# $(BANIM_OBJECT) is a normal prerequisite so the main scheduler builds it
# once with no recursive-make race.
.PHONY: expansion-modern-link-prepare
expansion-modern-link-prepare: $(MODERN_ELF_FE6SIO) \
		expansion-modern-legacy-ready \
		$(MODERN_ELF_OBJECTS_LST) $(BANIM_OBJECT) \
		$(MODERN_CLEAN_LDSCRIPT) $(MODERN_CLEAN_IWRAM)
ifneq ($(MODERN_DRY_RUN),1)
	@if [ ! -f "$(MODERN_ELF_BANIM_SYM)" ]; then \
		printf '%s\n' \
			"Sidecar missing; forcing banim rebuild..." >&2; \
	fi
	@dry_run=0; \
	for flag in $(MAKEFLAGS); do \
		case "$$flag" in \
		--) break ;; \
		n|-n|--dry-run|--just-print|--recon) dry_run=1 ;; \
		--*) ;; \
		*n*) dry_run=1 ;; \
		esac; \
	done; \
	if [ ! -f "$(MODERN_ELF_BANIM_SYM)" ] && [ "$$dry_run" = 0 ]; then \
		$(MAKE) -B "$(BANIM_OBJECT)"; \
	fi
	@if [ ! -f "$(MODERN_ELF_BANIM_SYM)" ]; then \
		printf '%s\n' \
			"error: $(MODERN_ELF_BANIM_SYM) not produced" >&2; \
		exit 1; \
	fi
endif

# Link the modern ELF with the clean, section-oriented expansion linker.
# Legacy objects and banim are owned by expansion-modern-link-prepare.
#
# $(MODERN_ALL_OBJECTS)/$(MODERN_COMPILE_SETTINGS) are listed here as
# EXPLICIT, real (non-phony) prerequisites, in addition to
# expansion-modern-link-prepare above (which already transitively pulls
# them in via $(MODERN_ELF_OBJECTS_LST)). Diagnosed while investigating a
# reported intermittent "gItemExpansionProbe not found" failure at
# expansion-modern-itemexpansion-check-debug when it runs, in the same
# build root, right after expansion-modern-linker-check (which compiles
# without FE8_EXPANSION_ITEMTEST/FE8_ITEM_ID_CAP=0xCE): every C/data
# object already depends on $(MODERN_COMPILE_SETTINGS) (which folds in
# both flags -- see that stamp's own comment), so a real, isolated,
# repeated `-j2`/`-j16` reproduction of that exact gate order never
# reproduced a stale link locally. But this rule's ONLY prior link to
# "objects must be current" was implicit: expansion-modern-link-prepare
# is `.PHONY`, so GNU Make always reruns it and therefore always reruns
# THIS rule's own recipe too (relying on that "phony prerequisite forces
# the whole chain" side effect, not on a real file-staleness comparison
# against the objects/compile-settings themselves). That made the "no
# stale object ever reaches the linker" guarantee for this specific rule
# real but non-obvious -- easy to silently break by a future change that
# converts expansion-modern-link-prepare's aggregation into anything less
# than an always-rerun phony (e.g. trimming it for build-speed). Listing
# the objects and the compile-settings stamp directly here turns "the
# link must observe the current cap/itemtest/compile flags" into an
# ordinary, explicit, self-enforcing Make dependency edge instead of a
# side effect of another rule's phoniness -- a pure hardening (no
# observable behavior change: the link already always reruns; see
# docs/upstream-porting.md and this sprint's diagnosis report,
# reports/itemexpansion_gate_order_race_diagnosis.md, for the full
# reproduction log and regression coverage added alongside this).
$(MODERN_ELF): expansion-modern-link-prepare $(MODERN_ELF_LINK_SETTINGS) \
		$(MODERN_ALL_OBJECTS) $(MODERN_COMPILE_SETTINGS)
# Library discovery expands shell compiler queries even when Make prints recipes.
ifneq ($(MODERN_DRY_RUN),1)
	@set -eu; \
	libgcc_dir="$(MODERN_LIBGCC_DIR)"; \
	libc_dir="$(MODERN_LIBC_DIR)"; \
	if [ -z "$$libgcc_dir" ] || [ ! -d "$$libgcc_dir" ]; then \
		printf '%s\n' \
			"error: cannot discover modern libgcc directory" >&2; \
		printf '%s\n' \
			"Check MODERN_CC or set library paths explicitly." >&2; \
		exit 1; \
	fi; \
	if [ -z "$$libc_dir" ] || [ ! -d "$$libc_dir" ]; then \
		printf '%s\n' \
			"error: cannot discover modern libc directory" >&2; \
		printf '%s\n' \
			"Set MODERN_NEWLIB_LIB to the directory containing" \
			"libc.a." >&2; \
		exit 1; \
	fi; \
	"$(PYTHON)" scripts/arm_compressing_linker.py \
		--lock-output "$(BANIM_OBJECT)" -- "$(MODERN_LD)" \
		--orphan-handling=error \
		--defsym=__rom_size=$(MODERN_ROM_SIZE_BYTES) \
		--defsym=__text_shift=$(MODERN_TEXT_SHIFT) \
		--defsym=__hq_mixer_enabled=$(EXPANSION_HQ_MIXER) \
		-T "$(MODERN_CLEAN_LDSCRIPT)" \
		-Map "$(MODERN_MAP)" \
		@"$(MODERN_ELF_OBJECTS_LST)" \
		-R "$(MODERN_ELF_BANIM_SYM)" \
		-L "$$libgcc_dir" \
		-L "$$libc_dir" \
		-o "$@" \
		-lc -lnosys -lgcc
	@printf 'Linked modern ELF: %s\n' "$@"
else
	@: fe8-selected-text-linker "$(MODERN_LD)"
endif

expansion-modern-elf: expansion-modern-mgfembp expansion-modern-all \
		$(MODERN_ELF_EXTRA_ASM_OBJECTS) $(MODERN_ELF)
	@printf 'Modern ELF ready: %s\n' "$(MODERN_ELF)"

# ---------------------------------------------------------------------------
# Modern ROM and deterministic boot-check targets (issue #3)
#
# expansion-modern-rom converts the modern ELF to an isolated,
# header-verified GBA ROM using the same objcopy flags as the legacy
# %.gba rule (see Makefile). expansion-modern-boot-check runs the existing
# gba-playtest behavior-policy verifier against that ROM and the repository's
# boot scenario/fingerprint, proving deterministic runtime progress (not just
# a successful link) at frames 0/60/120. Neither target claims ROM byte
# identity with the legacy build.
# ---------------------------------------------------------------------------

MODERN_ROM := $(MODERN_OUTPUT_DIR)/fireemblem8.gba
MODERN_ROM_HEADER_VERIFIER := scripts/modernize/verify_rom_header.py
MODERN_ROM_HEADER_FINALIZER := scripts/modernize/finalize_rom_header.py
MODERN_BOOT_SCENARIO := tools/gba-playtest/scenarios/boot.json
MODERN_BOOT_FINGERPRINT := $(or $(FE8_PROJECT_BOOT_FINGERPRINT),tools/gba-playtest/fingerprints/boot.json)
MODERN_TITLE_SCENARIO := tools/gba-playtest/scenarios/title-progression.json
MODERN_TITLE_FINGERPRINT := $(or $(FE8_PROJECT_TITLE_FINGERPRINT_$(MODERN_CONFIG)),tools/gba-playtest/fingerprints/title-progression-modern-$(MODERN_CONFIG).json)
# Unlike MODERN_TITLE_SCENARIO above, the debugtools scenario path itself
# (not just the fingerprint) is $(MODERN_CONFIG)-suffixed: the release
# scenario probes gDebugToolsProbe expecting it to stay all-zero (issue #11
# slice 1 requirement 7's release fingerprint), while the debug scenario
# probes the same struct expecting the hub/launcher to actually run --
# these are different assertions, not just different link addresses, so a
# single shared scenario file would not correctly express both.
MODERN_DEBUGTOOLS_SCENARIO := tools/gba-playtest/scenarios/debugtools-hub-modern-$(MODERN_CONFIG).json
MODERN_DEBUGTOOLS_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-hub-modern-$(MODERN_CONFIG).json
# Issue #11 slice 2: the map-phase hub scenario also has both a debug (live,
# on the real interactive Chapter 2 map) and release (compiled-out mirror)
# variant, same $(MODERN_CONFIG)-suffixed-path rationale as
# MODERN_DEBUGTOOLS_SCENARIO above.
MODERN_DEBUGTOOLS_MAP_SCENARIO := tools/gba-playtest/scenarios/debugtools-map-hub-modern-$(MODERN_CONFIG).json
MODERN_DEBUGTOOLS_MAP_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-map-hub-modern-$(MODERN_CONFIG).json
MODERN_DEBUGTOOLS_MUSIC_SCENARIO := tools/gba-playtest/scenarios/debugtools-music-title-modern-$(MODERN_CONFIG).json
MODERN_DEBUGTOOLS_MUSIC_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-music-title-modern-$(MODERN_CONFIG).json
MODERN_PLAYTEST := tools/gba-playtest/gba_playtest.py

# Convert the linked ELF to a flat, padded ROM image, patch the configured
# ROM identity (title/game code/maker code/revision -- see config.mk
# EXPANSION_ROM_*) into the header and regenerate its checksum, then verify
# the result in-place: configured ROM size, title/game code/maker
# code/revision/fixed byte, the checksum byte at offset 0xBD recomputed over
# 0xA0..0xBC, and the embedded ExpansionMetadata record (issue #8). A failed
# verification deletes the ROM so a stale, invalid image is never left behind
# for expansion-modern-boot-check (or a caller) to pick up silently.
$(MODERN_ROM): $(MODERN_ELF) $(MODERN_BUILD_METADATA_JSON)
	@mkdir -p "$(@D)"
	"$(MODERN_OBJCOPY)" --strip-debug -O binary --pad-to $(MODERN_PAD_TO) --gap-fill=0xff "$<" "$@"
	@if ! "$(PYTHON)" "$(MODERN_ROM_HEADER_FINALIZER)" --metadata-json "$(MODERN_BUILD_METADATA_JSON)" "$@"; then \
		rm -f "$@"; \
		exit 1; \
	fi
	@if ! "$(PYTHON)" "$(MODERN_ROM_HEADER_VERIFIER)" --size "$(MODERN_ROM_SIZE)" --metadata-json "$(MODERN_BUILD_METADATA_JSON)" "$@"; then \
		rm -f "$@"; \
		exit 1; \
	fi

expansion-modern-rom: expansion-modern-elf $(MODERN_ROM)
	@printf 'Modern ROM ready: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

MODERN_GDB_SMOKE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_BUILD_ROOT),debug,aapcs)
MODERN_GDB_SMOKE := scripts/modernize/gdb_smoke.py

expansion-modern-gdb-smoke:
	+$(modern_recursive_make) --no-print-directory expansion-modern-rom \
		MODERN_BUILD_ROOT="$(MODERN_BUILD_ROOT)" MODERN_CONFIG=debug MODERN_ABI=aapcs
	"$(PYTHON)" "$(MODERN_GDB_SMOKE)" \
		--elf "$(MODERN_GDB_SMOKE_OUTPUT_DIR)/fireemblem8.elf" \
		--rom "$(MODERN_GDB_SMOKE_OUTPUT_DIR)/fireemblem8.gba"

MODERN_BANIM_PRESENTATION_RUNTIME_ROOT := $(call fe8_project_aux_root,banim-presentation-runtime,$(MODERN_BUILD_ROOT)-banim-presentation-runtime)
MODERN_BANIM_PRESENTATION_RUNTIME_STANDARD_ROOT := \
	$(MODERN_BANIM_PRESENTATION_RUNTIME_ROOT)/standard
MODERN_BANIM_PRESENTATION_RUNTIME_OFF_ROOT := \
	$(MODERN_BANIM_PRESENTATION_RUNTIME_ROOT)/off
MODERN_BANIM_PRESENTATION_RUNTIME_CHECK := \
	tools/gba-playtest/run_banim_presentation_checks.py
MODERN_BANIM_PRESENTATION_RUNTIME_OUTPUT := \
	$(call fe8_project_aux_output_dir,$(MODERN_BANIM_PRESENTATION_RUNTIME_ROOT),debug,aapcs)/captures

.PHONY: expansion-modern-banim-presentation-check
expansion-modern-banim-presentation-check: expansion-modern-boot-preflight
	+$(modern_recursive_make) --no-print-directory expansion-modern-rom \
		MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_BUILD_ROOT="$(MODERN_BANIM_PRESENTATION_RUNTIME_STANDARD_ROOT)" \
		MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY=0
	+$(modern_recursive_make) --no-print-directory expansion-modern-rom \
		MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_BUILD_ROOT="$(MODERN_BANIM_PRESENTATION_RUNTIME_OFF_ROOT)" \
		MODERN_BANIM_PRESENTATION_RUNTIME_PROBE_POLICY=3
	"$(PYTHON)" "$(MODERN_BANIM_PRESENTATION_RUNTIME_CHECK)" \
		--standard-rom "$(call fe8_project_output_dir,$(MODERN_BANIM_PRESENTATION_RUNTIME_STANDARD_ROOT),debug,aapcs)/fireemblem8.gba" \
		--standard-elf "$(call fe8_project_output_dir,$(MODERN_BANIM_PRESENTATION_RUNTIME_STANDARD_ROOT),debug,aapcs)/fireemblem8.elf" \
		--off-rom "$(call fe8_project_output_dir,$(MODERN_BANIM_PRESENTATION_RUNTIME_OFF_ROOT),debug,aapcs)/fireemblem8.gba" \
		--off-elf "$(call fe8_project_output_dir,$(MODERN_BANIM_PRESENTATION_RUNTIME_OFF_ROOT),debug,aapcs)/fireemblem8.elf" \
		--out-dir "$(MODERN_BANIM_PRESENTATION_RUNTIME_OUTPUT)"
	@printf 'Modern ROM battle-presentation runtime check passed (real Ch4 hit, standard + off): %s\n' \
		"$(MODERN_BANIM_PRESENTATION_RUNTIME_OUTPUT)"

# Preflight the libmGBA-backed playtest backend before spending time building
# the ROM, with an actionable error pointing at the same backend-check
# subcommand used by tools/gba-playtest's own tests.
.PHONY: expansion-modern-boot-preflight
expansion-modern-boot-preflight:
	@if [ ! -f "$(MODERN_BOOT_SCENARIO)" ] || \
		[ ! -f "$(MODERN_BOOT_FINGERPRINT)" ] || \
		[ ! -f "$(MODERN_TITLE_SCENARIO)" ] || \
		[ ! -f "$(MODERN_TITLE_FINGERPRINT)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_FINGERPRINT)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_MAP_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_MAP_FINGERPRINT)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_MUSIC_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_MUSIC_FINGERPRINT)" ]; then \
		printf '%s\n' \
			"error: missing boot scenario or fingerprint (including title progression and debugtools)" >&2; \
		printf '  boot scenario:        %s\n' "$(MODERN_BOOT_SCENARIO)" >&2; \
		printf '  boot fingerprint:     %s\n' "$(MODERN_BOOT_FINGERPRINT)" >&2; \
		printf '  title scenario:       %s\n' "$(MODERN_TITLE_SCENARIO)" >&2; \
		printf '  title fingerprint:    %s\n' "$(MODERN_TITLE_FINGERPRINT)" >&2; \
		printf '  debugtools scenario:  %s\n' "$(MODERN_DEBUGTOOLS_SCENARIO)" >&2; \
		printf '  debugtools fingerprint: %s\n' "$(MODERN_DEBUGTOOLS_FINGERPRINT)" >&2; \
		printf '  debugtools map scenario:  %s\n' "$(MODERN_DEBUGTOOLS_MAP_SCENARIO)" >&2; \
		printf '  debugtools map fingerprint: %s\n' "$(MODERN_DEBUGTOOLS_MAP_FINGERPRINT)" >&2; \
		printf '  debugtools music scenario: %s\n' "$(MODERN_DEBUGTOOLS_MUSIC_SCENARIO)" >&2; \
		printf '  debugtools music fingerprint: %s\n' "$(MODERN_DEBUGTOOLS_MUSIC_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	@if ! "$(PYTHON)" "$(MODERN_PLAYTEST)" backend-check; then \
		printf '%s\n' \
			"error: libmGBA playtest backend is unavailable" >&2; \
		printf '%s\n' \
			"Install a C compiler and libmgba-dev (or equivalent)," \
			"then rerun: $(PYTHON) $(MODERN_PLAYTEST) backend-check" >&2; \
		exit 1; \
	fi

# Full 3-checkpoint behavior-policy boot gate: proves the modern ROM reaches
# the same deterministic runtime state as the legacy ROM at frames 0/60/120
# (not merely that it links). --policy behavior is required here because the
# modern ROM is not byte-identical to the legacy baseline; only --policy
# exact-rom would additionally require ROM identity, which this target does
# not claim.
expansion-modern-boot-check: expansion-modern-boot-preflight expansion-modern-rom
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_BOOT_SCENARIO)" \
		--expected "$(MODERN_BOOT_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM boot-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

expansion-modern-debuglog-check: expansion-modern-boot-preflight expansion-modern-rom
	@mkdir -p "$(MODERN_OUTPUT_DIR)/debuglog-tmp"
	TMPDIR="$(abspath $(MODERN_OUTPUT_DIR)/debuglog-tmp)" \
		"$(PYTHON)" tools/gba-playtest/run_debuglog_checks.py \
			--rom "$(MODERN_ROM)" --elf "$(MODERN_ELF)" --config "$(MODERN_CONFIG)"
	@printf 'Modern ROM debuglog-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

expansion-modern-title-check: expansion-modern-boot-preflight expansion-modern-rom
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_TITLE_SCENARIO)" \
		--expected "$(MODERN_TITLE_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM title-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# CI follow-up (issue #11 slice 1): the debugtools-hub scenario's "pre-launch"
# and "chapter2-interactive-stable" checkpoints assert an EXACT
# (zero-exclusion-range) whole-SRAM `fnv1a64-sram` hash. Booting from
# genuinely blank SRAM makes ClassifySramSaveCompat() report
# SAVE_COMPAT_EMPTY, so EnsureGlobalSaveInfoLoaded() (src/bmsave-lib.c)
# calls InitGlobalSaveInfodata() -> BuildCurrentExpansionSaveMeta(), which
# stamps that build's live FE8_EXPANSION_BUILD_COMMIT (see modern.mk's
# MODERN_BUILD_COMMIT below) into ExpansionSaveMeta.buildCommitShort --
# changing on every commit and breaking the exact hash. Seeding SRAM with
# the fixed-diagnostics fixture below keeps SRAM already
# SAVE_COMPAT_CURRENT, so that wipe/stamp path is never taken and the exact
# hash stays invariant across commits. See tools/gba-playtest/tests/
# sram_fixture.py's build_deterministic_current_image() and
# docs/debugtools.md.
MODERN_DEBUGTOOLS_SRAM_FIXTURE_SCRIPT := tools/gba-playtest/tests/sram_fixture.py
MODERN_DEBUGTOOLS_SRAM_FIXTURE_DIR := $(MODERN_OUTPUT_DIR)/debugtools-fixtures
MODERN_DEBUGTOOLS_SRAM_FIXTURE := $(MODERN_DEBUGTOOLS_SRAM_FIXTURE_DIR)/debugtools-current.sav

# The fixture's actual generation logic is not confined to
# MODERN_DEBUGTOOLS_SRAM_FIXTURE_SCRIPT: sram_fixture.py's
# build_deterministic_current_image() is a thin shell that imports and
# calls scripts/modernize/save_format_tool.py's
# build_current_expansion_save_meta()/checksum logic (the byte-exact
# source of truth for the meta layout), which in turn imports
# scripts/modernize/expansion_config.py to parse config.mk's
# EXPANSION_VERSION_*/EXPANSION_SAVE_COMPAT_EPOCH values, and
# sram_fixture.py also imports scripts/modernize/tests/test_save_format_tool.py's
# make_header()/make_image()/make_meta() struct-packing helpers. All four
# are listed explicitly here (not just the entry-point script) so that
# editing any one of them invalidates and regenerates the cached fixture
# instead of silently reusing a stale build/ artifact.
MODERN_DEBUGTOOLS_SRAM_FIXTURE_DEPS := \
	$(MODERN_DEBUGTOOLS_SRAM_FIXTURE_SCRIPT) \
	scripts/modernize/save_format_tool.py \
	scripts/modernize/expansion_config.py \
	scripts/modernize/tests/test_save_format_tool.py \
	config.mk

$(MODERN_DEBUGTOOLS_SRAM_FIXTURE): $(MODERN_DEBUGTOOLS_SRAM_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE_SCRIPT)" write-deterministic-current "$@"

# Issue #11 slice 1: proves the title-screen SELECT+R hotkey, the debug hub,
# and its one built-in "Fast Boot: Prologue" launcher all behave as designed
# in a debug build (hub opens, action registers, launcher reaches a stable
# chapter/runtime checkpoint via gDebugToolsProbe), and that the identical
# frame-for-frame input has zero effect in a release build (hub/launcher
# compiled out, gDebugToolsProbe stays all-zero). See docs/debugtools.md.
expansion-modern-debugtools-check: expansion-modern-boot-preflight expansion-modern-rom \
		$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_DEBUGTOOLS_SCENARIO)" \
		--sram-image "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)" \
		--expected "$(MODERN_DEBUGTOOLS_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Issue #11 slice 2 / issue #583: proves the map-phase SELECT+R hotkey opens
# the same hub from PlayerPhase_MainIdle on the real, interactive Chapter 2
# map (debug build), lets Weather and Fog each be cycled through their bounded
# one-item submenus and returned from, and leaves the map interactive after
# the hub closes; and that the identical hotkey tail has zero effect on top
# of debugtools-hub-modern-release.json's own frame script in a release
# build. Unlike expansion-modern-debugtools-check, this scenario has no
# `sram_hash` checkpoints, so it is not seeded with
# MODERN_DEBUGTOOLS_SRAM_FIXTURE. See docs/debugtools.md.
expansion-modern-debugtools-map-check: expansion-modern-boot-preflight expansion-modern-rom
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--nm "$(MODERN_NM)" \
		--scenario "$(MODERN_DEBUGTOOLS_MAP_SCENARIO)" \
		--expected "$(MODERN_DEBUGTOOLS_MAP_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools-map-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Issue #126 / TC-DEBUGTOOLS-PROTOTYPE-004. The focused title fixture proves
# first/boundary/rapid preview and exact restoration against deterministic
# SRAM. The existing map gate is a dependency because its debug fixture also
# drives the same action from a live PlayerPhase map and proves post-close
# cursor interactivity; its release mirror retains the all-zero hotkey path.
expansion-modern-debugtools-music-check: expansion-modern-debugtools-map-check \
		$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--nm "$(MODERN_NM)" \
		--scenario "$(MODERN_DEBUGTOOLS_MUSIC_SCENARIO)" \
		--sram-image "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)" \
		--expected "$(MODERN_DEBUGTOOLS_MUSIC_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools-music-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Issue #635: proves Built-in Action #12 ("Face Viewer") renders live 96x80
# portraits through StartFace / FaceMouth / FaceBlink with real OBJ VRAM
# talking-mouth updates, distinct Open/Half/Closed/Wink eye rendering,
# horizontal flip, portrait stepping/wraparound, byte-for-byte PAL_OBJ(8)
# restoration, and zero SRAM mutation in debug builds, while remaining
# physically omitted from release builds.
MODERN_DEBUGTOOLS_FACE_EXPECTED_PORTRAIT_COUNT ?= 115

expansion-modern-debugtools-face-check: expansion-modern-boot-preflight expansion-modern-rom
	@mkdir -p "$(MODERN_OUTPUT_DIR)/debugtools-face-check"
	"$(PYTHON)" tools/gba-playtest/run_debugtools_face_checks.py \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--nm "$(MODERN_NM)" \
		--config "$(MODERN_CONFIG)" \
		--expected-portrait-count "$(MODERN_DEBUGTOOLS_FACE_EXPECTED_PORTRAIT_COUNT)" \
		--out-dir "$(MODERN_OUTPUT_DIR)/debugtools-face-check"
	@printf 'Modern ROM debugtools-face-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Issue #714: proves one-click debug chapter victory from both the Map Menu
# ("Clear") and Debug Tools Hub Built-in Action #13 ("Clear Chapter") sets
# EVFLAG_WIN, runs the chapter's real endingSceneEvents through CallEndEvent(),
# transitions cleanly out of the battle map, stays disabled on Title/Prep
# screens, and is physically omitted from release builds.
expansion-modern-debugtools-win-check: expansion-modern-boot-preflight expansion-modern-rom
	@mkdir -p "$(MODERN_OUTPUT_DIR)/debugtools-win-check"
	"$(PYTHON)" tools/gba-playtest/run_debugtools_win_checks.py \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--nm "$(MODERN_NM)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_OUTPUT_DIR)/debugtools-win-check"
	@printf 'Modern ROM debugtools-win-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Issues #11/#125: proves all five shipped bounded tools (Unit Inspect/Edit,
# Convoy Inspect/Edit, Flag/Chapter, RNG Inspect/Control, Save Compatibility/
# State Inspect) are driven LIVE from the real Chapter 2 map debug hub in a
# debug build -- each inspect samples semantic state, each mutating tool only
# mutates after its own explicit confirm submenu item (asserted via
# gDebugToolsProbe transaction counters and genuine convoy/flag/RNG pre/post
# deltas), the read-only Save inspector never writes, every submenu returns
# safely to the hub, and the map is still interactive after the hub closes.
# The issue #125 tail then applies cursor-unit HP 17->16, heals 16->17,
# rejects an empty tile, and proves metadata-normalized SRAM equality plus final map
# interactivity. The config-parametrized release scenario replays identical
# input with the established probe all-zero and editor symbols omitted. See
# docs/debugtools.md and docs/test-cases/debugtools.md.
MODERN_DEBUGTOOLS_TOOLS_SCENARIO := tools/gba-playtest/scenarios/debugtools-tools-modern-$(MODERN_CONFIG).json
MODERN_DEBUGTOOLS_TOOLS_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-tools-modern-$(MODERN_CONFIG).json

expansion-modern-debugtools-tools-check: expansion-modern-boot-preflight expansion-modern-rom
	@if [ ! -f "$(MODERN_DEBUGTOOLS_TOOLS_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_TOOLS_FINGERPRINT)" ]; then \
		printf '%s\n' "error: missing debugtools tools scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(MODERN_DEBUGTOOLS_TOOLS_SCENARIO)" >&2; \
		printf '  fingerprint: %s\n' "$(MODERN_DEBUGTOOLS_TOOLS_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_DEBUGTOOLS_TOOLS_SCENARIO)" \
		--expected "$(MODERN_DEBUGTOOLS_TOOLS_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools-tools-check passed (bounded tools + cursor unit editor live in debug, compiled-out all-zero in release): %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

MODERN_DEBUG_SAVE_FIXTURE_CHECK := \
	tools/gba-playtest/run_debug_save_fixture_checks.py
MODERN_DEBUG_SAVE_FIXTURE_DIR := \
	$(MODERN_OUTPUT_DIR)/debug-save-fixture

expansion-modern-debug-save-fixture-check: expansion-modern-boot-preflight expansion-modern-rom
	"$(PYTHON)" "$(MODERN_DEBUG_SAVE_FIXTURE_CHECK)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_DEBUG_SAVE_FIXTURE_DIR)"
	@printf 'Modern debug save-fixture check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'
# Issue #127: typed State/Engine diagnostics. The debug leg uses an isolated
# runtime-test build that drives title restoration, battle rejection, valid
# and empty cursor-unit captures, both views, explicit Refresh, and forced
# teardown. The release leg uses the ordinary release ROM and proves internal
# owner/probe omission plus semantic world-map progress. The runner resolves
# every address from the exact ELF and emits only scalar probes.
MODERN_DEBUGTOOLS_DIAGNOSTICS_SPEC := \
	tools/gba-playtest/specs/debugtools-diagnostics-modern-$(MODERN_CONFIG).json
MODERN_DEBUGTOOLS_DIAGNOSTICS_PREP_SPEC := \
	tools/gba-playtest/specs/debugtools-diagnostics-prep-modern-debug.json
MODERN_DEBUGTOOLS_DIAGNOSTICS_RUNNER := \
	tools/gba-playtest/run_debugtools_diagnostics_checks.py
MODERN_DEBUGTOOLS_DIAGNOSTICS_OUT := \
	$(MODERN_OUTPUT_DIR)/debugtools-diagnostics-runtime
MODERN_DEBUGTOOLS_DIAGNOSTICS_BUILD_ROOT := \
	$(call fe8_project_aux_root,debugtools-diagnostics-runtime,build/expansion-modern-debugtools-diagnostics-runtime)
MODERN_DEBUGTOOLS_DIAGNOSTICS_ROM := \
	$(call fe8_project_output_dir,$(MODERN_DEBUGTOOLS_DIAGNOSTICS_BUILD_ROOT),debug,aapcs)/fireemblem8.gba
MODERN_DEBUGTOOLS_DIAGNOSTICS_ELF := \
	$(call fe8_project_output_dir,$(MODERN_DEBUGTOOLS_DIAGNOSTICS_BUILD_ROOT),debug,aapcs)/fireemblem8.elf

MODERN_DEBUG_PROBE_BUNDLE_ROOT := \
	$(call fe8_project_aux_root,debug-probe-bundle,build/expansion-modern-debug-probe-bundle)
MODERN_DEBUG_PROBE_BUNDLE_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_DEBUG_PROBE_BUNDLE_ROOT),debug,$(MODERN_ABI))
MODERN_DEBUG_PROBE_BUNDLE_GENERATED_DIR := \
	$(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_DEBUG_PROBE_BUNDLE_OUTPUT_DIR)/generated/data,$(MODERN_DEBUG_PROBE_BUNDLE_ROOT)/generated-data)
MODERN_DEBUG_PROBE_BUNDLE_OBJECTIVES_INVENTORY := \
	$(call fe8_project_aux_output_dir,$(MODERN_DEBUG_PROBE_BUNDLE_ROOT),debug,$(MODERN_ABI))/generated_data_chapterobjectives_inventory.md
MODERN_DEBUG_PROBE_BUNDLE_STRATEGIES_INVENTORY := \
	$(call fe8_project_aux_output_dir,$(MODERN_DEBUG_PROBE_BUNDLE_ROOT),debug,$(MODERN_ABI))/generated_data_autoplaystrategies_inventory.md
MODERN_DEBUG_PROBE_BUNDLE_ROM := \
	$(MODERN_DEBUG_PROBE_BUNDLE_OUTPUT_DIR)/fireemblem8.gba
MODERN_DEBUG_PROBE_BUNDLE_ELF := \
	$(MODERN_DEBUG_PROBE_BUNDLE_OUTPUT_DIR)/fireemblem8.elf

CLEAN_DIRS += $(MODERN_DEBUG_PROBE_BUNDLE_ROOT)

expansion-modern-debug-probe-bundle-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=debug MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_DEBUG_PROBE_BUNDLE_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_DEBUG_PROBE_BUNDLE_GENERATED_DIR)) \
		GENERATED_DATA_CHAPTEROBJECTIVES_INVENTORY=$(MODERN_DEBUG_PROBE_BUNDLE_OBJECTIVES_INVENTORY) \
		GENERATED_DATA_AUTOPLAYSTRATEGIES_INVENTORY=$(MODERN_DEBUG_PROBE_BUNDLE_STRATEGIES_INVENTORY) \
		EXPANSION_AUTOPLAY_STRATEGIES=0 \
		MODERN_INTERNAL_TEST_DEFINES="-DFE8_AUTOPLAY_EVENT_TRACE_TEST=1 -DFE8_AUTOPLAY_STRATEGY_RUNTIME_TEST=1"

.PHONY: expansion-modern-debugtools-diagnostics-check
ifeq ($(MODERN_CONFIG),debug)
expansion-modern-debugtools-diagnostics-check: expansion-modern-boot-preflight \
		$(MODERN_DEBUGTOOLS_SRAM_FIXTURE) | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_BUILD_ROOT="$(MODERN_DEBUGTOOLS_DIAGNOSTICS_BUILD_ROOT)" \
		MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_INTERNAL_TEST_DEFINES="-DFE8_DEBUGTOOLS_DIAGNOSTICS_RUNTIME_TEST=1"
	"$(PYTHON)" "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_RUNNER)" \
		--rom "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_ROM)" \
		--elf "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_ELF)" \
		--config debug \
		--spec "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_SPEC)" \
		--out-dir "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_OUT)" \
		--sram-image "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)"
	"$(PYTHON)" "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_RUNNER)" \
		--rom "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_ROM)" \
		--elf "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_ELF)" \
		--config debug \
		--spec "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_PREP_SPEC)" \
		--out-dir "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_OUT)"
else
expansion-modern-debugtools-diagnostics-check: expansion-modern-boot-preflight \
		expansion-modern-rom
	"$(PYTHON)" "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_RUNNER)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--config release \
		--spec "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_SPEC)" \
		--out-dir "$(MODERN_DEBUGTOOLS_DIAGNOSTICS_OUT)"
endif

MODERN_PORTRAIT_PACKAGE_RUNTIME_BUILD_ROOT := \
	$(call fe8_project_aux_root,portrait-package-runtime,build/expansion-modern-portrait-package-runtime)

.PHONY: expansion-modern-portrait-package-runtime-check
expansion-modern-portrait-package-runtime-check:
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_BUILD_ROOT="$(MODERN_PORTRAIT_PACKAGE_RUNTIME_BUILD_ROOT)" \
		MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_INTERNAL_TEST_DEFINES="-DFE8_PORTRAIT_PACKAGE_RUNTIME_TEST=1"
	FE8_PORTRAIT_PACKAGE_RUNTIME_BUILD_ROOT="$(call fe8_project_build_root,$(MODERN_PORTRAIT_PACKAGE_RUNTIME_BUILD_ROOT))" \
		PYTHONPATH="tools/gba-playtest:tools/gba-playtest/tests" "$(PYTHON)" -c \
		'import unittest; from test_portrait_package_runtime import PortraitPackageRuntimeTests; unittest.main(defaultTest="PortraitPackageRuntimeTests.test_debug_unit_inspect_renders_eirika_minimug")'

# Issue #123 supersedes the standalone ID-4 Ch4 launcher with the bounded
# selector while retaining this target name as a build-script compatibility
# alias. The selector's default chapter target is Chapter 4 and its dedicated
# gate proves request/commit plus live prep arrival and no-save behavior.
expansion-modern-debugtools-ch4prep-check: expansion-modern-debugtools-selector-check
	@printf 'Modern ROM debugtools-ch4prep compatibility alias passed via selector gate\n'

# Issue #123: one bounded ID-4 Chapter/Skirmish selector. Debug runs both
# the title-origin chapter route and the live-map skirmish route against the
# same deterministic current-save fixture. Release replays the selector input
# and proves every selector/request probe remains zero. Symbolic probe
# expressions are resolved from the exact linked ELF.
MODERN_DEBUGTOOLS_SELECTOR_CHAPTER_SCENARIO := tools/gba-playtest/scenarios/debugtools-selector-chapter-modern-debug.json
MODERN_DEBUGTOOLS_SELECTOR_CHAPTER_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-selector-chapter-modern-debug.json
MODERN_DEBUGTOOLS_SELECTOR_SKIRMISH_SCENARIO := tools/gba-playtest/scenarios/debugtools-selector-skirmish-modern-debug.json
MODERN_DEBUGTOOLS_SELECTOR_SKIRMISH_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-selector-skirmish-modern-debug.json
MODERN_DEBUGTOOLS_SELECTOR_RELEASE_SCENARIO := tools/gba-playtest/scenarios/debugtools-selector-modern-release.json
MODERN_DEBUGTOOLS_SELECTOR_RELEASE_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-selector-modern-release.json

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-debugtools-selector-check: expansion-modern-boot-preflight expansion-modern-rom \
		$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)
	@for path in \
		"$(MODERN_DEBUGTOOLS_SELECTOR_CHAPTER_SCENARIO)" \
		"$(MODERN_DEBUGTOOLS_SELECTOR_CHAPTER_FINGERPRINT)" \
		"$(MODERN_DEBUGTOOLS_SELECTOR_SKIRMISH_SCENARIO)" \
		"$(MODERN_DEBUGTOOLS_SELECTOR_SKIRMISH_FINGERPRINT)"; do \
		if [ ! -f "$$path" ]; then \
			printf 'error: missing debugtools selector evidence: %s\n' "$$path" >&2; \
			exit 1; \
		fi; \
	done
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_DEBUGTOOLS_SELECTOR_CHAPTER_SCENARIO)" \
		--sram-image "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)" \
		--expected "$(MODERN_DEBUGTOOLS_SELECTOR_CHAPTER_FINGERPRINT)" \
		--policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_DEBUGTOOLS_SELECTOR_SKIRMISH_SCENARIO)" \
		--sram-image "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)" \
		--expected "$(MODERN_DEBUGTOOLS_SELECTOR_SKIRMISH_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools selector check passed: %s (chapter + live-map skirmish)\n' \
		"$(MODERN_ROM)"
else
expansion-modern-debugtools-selector-check: expansion-modern-boot-preflight expansion-modern-rom
	@if [ ! -f "$(MODERN_DEBUGTOOLS_SELECTOR_RELEASE_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_SELECTOR_RELEASE_FINGERPRINT)" ]; then \
		printf '%s\n' "error: missing release debugtools selector evidence" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_DEBUGTOOLS_SELECTOR_RELEASE_SCENARIO)" \
		--expected "$(MODERN_DEBUGTOOLS_SELECTOR_RELEASE_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools selector release-negative passed: %s\n' \
		"$(MODERN_ROM)"
endif

# Issue #11 prep-hotkey release negative.
MODERN_DEBUGTOOLS_PREP_RELEASE_SCENARIO := tools/gba-playtest/scenarios/debugtools-prep-hub-modern-release.json
MODERN_DEBUGTOOLS_PREP_RELEASE_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-prep-hub-modern-release.json
# The debug positive reaches Chapter 4 through issue #123's ID-4 selector,
# tests unified SELECT+R directly from the main Prep menu (PrepMenu_CtrlLoop)
# and then from Prep View-Map (PrepScreenProc_MapIdle).
# It proves prepScreenObservedCount increments, idempotent hub reentrancy, and
# safe return to prep. It boots from blank SRAM and therefore needs no fixture.
MODERN_DEBUGTOOLS_PREP_POSITIVE_SCENARIO := tools/gba-playtest/scenarios/debugtools-ch4-prep-positive-modern-debug.json
MODERN_DEBUGTOOLS_PREP_POSITIVE_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-ch4-prep-positive-modern-debug.json

ifeq ($(MODERN_CONFIG),release)
expansion-modern-debugtools-prep-check: expansion-modern-boot-preflight expansion-modern-rom
	@if [ ! -f "$(MODERN_DEBUGTOOLS_PREP_RELEASE_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_PREP_RELEASE_FINGERPRINT)" ]; then \
		printf '%s\n' \
			"error: missing debugtools prep-hub release scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(MODERN_DEBUGTOOLS_PREP_RELEASE_SCENARIO)" >&2; \
		printf '  fingerprint: %s\n' "$(MODERN_DEBUGTOOLS_PREP_RELEASE_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_DEBUGTOOLS_PREP_RELEASE_SCENARIO)" \
		--expected "$(MODERN_DEBUGTOOLS_PREP_RELEASE_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools-prep-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'
else
expansion-modern-debugtools-prep-check: expansion-modern-boot-preflight expansion-modern-rom
	@if [ ! -f "$(MODERN_DEBUGTOOLS_PREP_POSITIVE_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_PREP_POSITIVE_FINGERPRINT)" ]; then \
		printf '%s\n' \
			"error: missing debugtools prep-positive scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(MODERN_DEBUGTOOLS_PREP_POSITIVE_SCENARIO)" >&2; \
		printf '  fingerprint: %s\n' "$(MODERN_DEBUGTOOLS_PREP_POSITIVE_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_DEBUGTOOLS_PREP_POSITIVE_SCENARIO)" \
		--expected "$(MODERN_DEBUGTOOLS_PREP_POSITIVE_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools-prep-check passed (live prep main-menu + MapIdle SELECT+R hotkey): %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'
endif

# Issue #11 slice 1 review-fix regression check: proves proc->timer_idle
# (mirrored into gDebugToolsProbe.titleIdleTimerSample by
# DebugTools_RecordTitleIdleTimer, see Title_IDLE in src/titlescreen.c)
# freezes entirely while the debug hub is active -- holding it open across
# the vanilla `timer_idle == 815` attract-mode-transition threshold and
# proving the sampled value is byte-for-byte identical before and after
# that threshold -- then proving it resumes increasing once the hub is
# closed via a B press. A release build has no separate scenario file:
# DebugTools_IsHubActive() compiles out to a constant 0 there (see
# docs/debugtools.md), so the freeze branch in Title_IDLE is provably dead
# code, and debugtools-hub-modern-release.json already demonstrates
# gDebugToolsProbe stays all-zero across an identical-length input window.
# This target is therefore a documented no-op for MODERN_CONFIG=release
# rather than a missing check.
#
# Unlike expansion-modern-debugtools-check above, this scenario has no
# `sram_hash` checkpoints at all (every checkpoint is framebuffer/probe
# only) -- it never observes SRAM -- so it is deliberately NOT seeded with
# MODERN_DEBUGTOOLS_SRAM_FIXTURE: doing so would risk shifting this
# scenario's own frame-tied probe checkpoints (boot from blank SRAM takes a
# different, WipeSram()-driven code path with different timing) for zero
# benefit, since there is no exact-SRAM assertion here to stabilize.
ifeq ($(MODERN_CONFIG),debug)
MODERN_DEBUGTOOLS_TIMER_SCENARIO := tools/gba-playtest/scenarios/debugtools-timer-freeze-modern-debug.json
MODERN_DEBUGTOOLS_TIMER_FINGERPRINT := tools/gba-playtest/fingerprints/debugtools-timer-freeze-modern-debug.json

expansion-modern-debugtools-timer-check: expansion-modern-boot-preflight expansion-modern-rom
	@if [ ! -f "$(MODERN_DEBUGTOOLS_TIMER_SCENARIO)" ] || \
		[ ! -f "$(MODERN_DEBUGTOOLS_TIMER_FINGERPRINT)" ]; then \
		printf '%s\n' \
			"error: missing debugtools timer-freeze scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(MODERN_DEBUGTOOLS_TIMER_SCENARIO)" >&2; \
		printf '  fingerprint: %s\n' "$(MODERN_DEBUGTOOLS_TIMER_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_DEBUGTOOLS_TIMER_SCENARIO)" \
		--expected "$(MODERN_DEBUGTOOLS_TIMER_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM debugtools-timer-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'
else
expansion-modern-debugtools-timer-check:
	@printf 'Modern ROM debugtools-timer-check skipped: no release scenario needed (config=%s) -- DebugTools_IsHubActive() compiles out to 0, so the Title_IDLE freeze branch is dead code; see docs/debugtools.md\n' \
		'$(MODERN_CONFIG)'
endif

# Issue #13 closure: deterministic clean-boot "New Game" creation. Shares
# savecompat-current.json's own title/save-menu cadence (frames 0..900,
# reaching the ordinary top-level Save Menu with no dialog) and then
# replays three ordinary A confirmations -- New Game, Easy, first empty
# save slot -- never a raw memory write or scripted cursor move (each
# confirmed item is already the menu's own default highlight). Requires
# the same deterministic pre-seeded CURRENT-format SRAM fixture as
# expansion-modern-debugtools-check above (a genuinely blank chip takes
# the WipeSram-driven boot path instead, with different frame timing) --
# reused as-is, not regenerated, since it is exactly "a deterministic
# CURRENT-format SRAM image", with no debug-tools-specific content. See
# tools/gba-playtest/scenarios/new-game.json and
# reports/gba_playtest_issue13_closure.md.
MODERN_NEWGAME_SCENARIO := tools/gba-playtest/scenarios/new-game.json
MODERN_NEWGAME_FINGERPRINT := tools/gba-playtest/fingerprints/new-game-modern-$(MODERN_CONFIG).json

expansion-modern-newgame-check: expansion-modern-boot-preflight expansion-modern-rom \
		$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)
	@if [ ! -f "$(MODERN_NEWGAME_SCENARIO)" ] || \
		[ ! -f "$(MODERN_NEWGAME_FINGERPRINT)" ]; then \
		printf '%s\n' \
			"error: missing new-game scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(MODERN_NEWGAME_SCENARIO)" >&2; \
		printf '  fingerprint: %s\n' "$(MODERN_NEWGAME_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_NEWGAME_SCENARIO)" \
		--sram-image "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)" \
		--expected "$(MODERN_NEWGAME_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM newgame-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Global save-compatibility gate check (issue #2 slice 2, requirement 9).
# Generates synthetic SRAM fixtures at check time (never committed
# binaries), runs the host-side save-format migration checks
# (scripts/modernize/save_format_tool.py's own CLI), then verifies the
# committed savecompat-current/-dialog-back/-erase runtime scenarios
# against this modern ROM via --policy behavior, matched to the
# config-specific committed fingerprints. Runs all eight SaveCompatState
# values (SAVE_COMPAT_CURRENT/EMPTY plus all six non-CURRENT dialog
# states), confirmed erase, and the host-migrated v0->v1 load against
# whichever ROM is supplied (MODERN_ABI=aapcs here, or the legacy agbcc
# ROM when invoked directly) with no ABI carve-out: the persisted
# struct-layout divergence that previously required scoping this check
# has been root-caused and fixed (see
# scripts/modernize/tests/test_save_format_layout.py and
# include/bmdifficulty.h / include/bmsave.h), so
# tools/gba-playtest/run_save_compat_checks.py is fully ROM/ABI-agnostic.
MODERN_SAVEFMT_CHECKS := tools/gba-playtest/run_save_compat_checks.py
MODERN_SAVEFMT_FIXTURE_DIR := $(MODERN_OUTPUT_DIR)/savefmt-fixtures

# ---------------------------------------------------------------------------
# Issue #10: the ACTIVE id-space contract must be COMPILED, not just generated
# ---------------------------------------------------------------------------
# The generated item table (build/generated/data/data_items.c) includes the
# build-local ACTIVE header and compile-time asserts that the compiler cap
# (-DFE8_ITEM_ID_CAP / include/id_space.h default) and the generated record
# count are the same build input. This gate proves all three directions with
# the real modern toolchain:
#   * default    -> 0xCD / 206 records compiles;
#   * configured -> 0xCE / 207 records compiles with -DFE8_ITEM_ID_CAP=0xCE;
#   * mismatched -> the 0xCE table compiled WITHOUT the flag must fail, which
#     is exactly the silent 206-vs-207 divergence this contract exists to stop.
# Compile-only (no link/ROM), so it is fast and needs no emulator; it restores
# the default-cap generated table on the way out.
#
# Hermeticity (this gate must pass identically regardless of how the CALLER
# invoked it -- ambient shell environment unset, ambient FE8_ITEM_ID_CAP=0xCE,
# or a `make ... FE8_ITEM_ID_CAP=0xCE` command-line assignment on the gate
# itself): two independent leaks had to be closed, both stemming from the same
# root cause -- FE8_ITEM_ID_CAP is resolved ONCE per make process, not
# per-recipe-line, so a plain env-var prefix on a recipe command is not enough
# to force a particular state:
#   1. $(MODERN_CFLAGS) bakes in whatever FE8_ITEM_ID_CAP this gate's OWN
#      make process resolved at parse time (see MODERN_CFLAGS_NOCAP above).
#      Every compile below therefore uses $(MODERN_CFLAGS_NOCAP) plus its own
#      explicit -DFE8_ITEM_ID_CAP (or none), never the ambient $(MODERN_CFLAGS).
#   2. Each $(MAKE) recursion that regenerates $$C re-resolves FE8_ITEM_ID_CAP
#      for that CHILD process. A `FE8_ITEM_ID_CAP=... $(MAKE) ...` shell env
#      prefix is silently ignored by that child whenever the gate itself was
#      invoked with a `make ... FE8_ITEM_ID_CAP=...` command-line assignment,
#      because GNU Make auto-forwards command-line-origin variables to every
#      recursive $(MAKE) via MAKEFLAGS, and command-line origin outranks a
#      plain environment-variable prefix in the child too. The fix is GNU
#      Make's own documented escape hatch: pass FE8_ITEM_ID_CAP as an explicit
#      argument on the recursive make's OWN command line (`$(MAKE)
#      FE8_ITEM_ID_CAP=... $$C`, including the empty `FE8_ITEM_ID_CAP=` to
#      force the unset default) -- that always wins, in every ambient/CLI
#      combination, because it is that child's own command line.
.PHONY: expansion-modern-idspace-active-check
expansion-modern-idspace-active-check: expansion-modern-toolchain-check
ifneq ($(MODERN_DRY_RUN),1)
	@set -e; \
	OUT="$(MODERN_OUTPUT_DIR)/idspace-active-check"; mkdir -p "$$OUT"; \
	C=$(GENERATED_DATA_OUT_DIR)/data_items.c; H=$(GENERATED_DATA_ACTIVE_HEADER); \
	echo "--- default cap: generated table and ACTIVE header must both say 0xCD / 206 ---"; \
	$(MAKE) --no-print-directory FE8_ITEM_ID_CAP= $$C >/dev/null; \
	grep -q "ITEM_ID_ACTIVE_CONFIGURED_CAP 0xCD" $$H || { echo "FAIL: ACTIVE header is not at the default cap" >&2; exit 1; }; \
	grep -q "ITEM_ID_ACTIVE_RECORD_COUNT 206" $$H || { echo "FAIL: ACTIVE header record count is not 206" >&2; exit 1; }; \
	"$(MODERN_CC)" $(MODERN_CFLAGS_NOCAP) -c "$$C" -o "$$OUT/items_default.o"; \
	echo "OK: default-cap generated table compiles against the ACTIVE contract (0xCD / 206)"; \
	echo "--- configured cap: FE8_ITEM_ID_CAP=0xCE must move both to 0xCE / 207 ---"; \
	$(MAKE) --no-print-directory FE8_ITEM_ID_CAP=0xCE $$C >/dev/null; \
	grep -q "ITEM_ID_ACTIVE_CONFIGURED_CAP 0xCE" $$H || { echo "FAIL: ACTIVE header did not follow the configured cap" >&2; exit 1; }; \
	grep -q "ITEM_ID_ACTIVE_RECORD_COUNT 207" $$H || { echo "FAIL: ACTIVE header record count is not 207" >&2; exit 1; }; \
	"$(MODERN_CC)" $(MODERN_CFLAGS_NOCAP) -DFE8_ITEM_ID_CAP=0xCE -c "$$C" -o "$$OUT/items_active.o"; \
	echo "OK: configured generated table compiles against the ACTIVE contract (0xCE / 207)"; \
	echo "--- negative: the 0xCE table compiled without the cap flag must FAIL ---"; \
	if "$(MODERN_CC)" $(MODERN_CFLAGS_NOCAP) -c "$$C" -o "$$OUT/items_mismatch.o" >/dev/null 2>&1; then \
		echo "FAIL: a 207-record table compiled at the 0xCD compiler cap -- the contract assert is dead" >&2; exit 1; \
	fi; \
	echo "OK: cap/count divergence is a hard compile error, not a silent truncation"; \
	echo "--- desync recovery: a stale ACTIVE header left by an out-of-band, differently-capped generated-data-check must self-heal on the FIRST plain default build, before this consumer compiles ---"; \
	$(MAKE) --no-print-directory FE8_ITEM_ID_CAP= $$C >/dev/null; \
	FE8_ITEM_ID_CAP=0xCE $(GENERATED_DATA_PY).idspace active-check --out-dir $(GENERATED_DATA_OUT_DIR) >/dev/null; \
	grep -q "ITEM_ID_ACTIVE_CONFIGURED_CAP 0xCE" $$H || { echo "FAIL: could not stage the stale-0xCE ACTIVE header desync" >&2; exit 1; }; \
	grep -q "item_id_cap=0xCD" $(GENERATED_DATA_OUT_DIR)/.item_id_cap.stamp || { echo "FAIL: desync setup expected the cap stamp to still record the default cap" >&2; exit 1; }; \
	$(MAKE) --no-print-directory FE8_ITEM_ID_CAP= $$C >/dev/null; \
	grep -q "ITEM_ID_ACTIVE_CONFIGURED_CAP 0xCD" $$H || { echo "FAIL: the stale 0xCE ACTIVE header did not self-heal to the default cap on the first plain build" >&2; exit 1; }; \
	grep -q "ITEM_ID_ACTIVE_RECORD_COUNT 206" $$H || { echo "FAIL: the self-healed ACTIVE header record count is not 206" >&2; exit 1; }; \
	"$(MODERN_CC)" $(MODERN_CFLAGS_NOCAP) -c "$$C" -o "$$OUT/items_healed.o"; \
	echo "OK: a single plain default build healed the out-of-band stale ACTIVE header and the generated table compiles clean -- no manual generated-data-check, no negative static assert"; \
	$(MAKE) --no-print-directory FE8_ITEM_ID_CAP= $$C >/dev/null; \
	grep -q "ITEM_ID_ACTIVE_RECORD_COUNT 206" $$H || { echo "FAIL: default-cap state was not restored" >&2; exit 1; }; \
	echo "PASS: expansion-modern-idspace-active-check"
endif

expansion-modern-savefmt-check: expansion-modern-boot-preflight expansion-modern-rom
	"$(PYTHON)" "$(MODERN_SAVEFMT_CHECKS)" \
		--rom "$(MODERN_ROM)" \
		--config "$(MODERN_CONFIG)" \
		--fixture-dir "$(MODERN_SAVEFMT_FIXTURE_DIR)"
	@printf 'Modern ROM savefmt-check passed: %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Combat runtime scenario (issue #13 closure). Boots the debug-only "Fast
# Boot: Ch4 Prep" launcher, traverses the Chapter 4 world map, and captures
# the chapter's own scripted FIGHT(CHARACTER_ARTUR, ...) (EventScr_Ch4_
# BeginningScene, src/events/ch4-eventscript.h) resolved by the real battle
# engine (Event3F_ScriptBattle): the target enemy gUnitArrayRed[0]'s curHP
# transitions 15->0 at the SCRIPT_BATTLE opcode (before the following KILL),
# then the unit is removed -- exact pre/post HP plus death, proven by fixed
# EWRAM unit probes, never framebuffer/timing. Debug-only: depends on the
# debug-only launcher (compiled out of release). Blank-SRAM boot, no fixture.
# See reports/gba_playtest_issue13_closure.md "Combat".
MODERN_COMBAT_SCENARIO := tools/gba-playtest/scenarios/combat.json
MODERN_COMBAT_FINGERPRINT := tools/gba-playtest/fingerprints/combat-modern-debug.json

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-combat-check: expansion-modern-boot-preflight expansion-modern-rom
	@if [ ! -f "$(MODERN_COMBAT_SCENARIO)" ] || \
		[ ! -f "$(MODERN_COMBAT_FINGERPRINT)" ]; then \
		printf '%s\n' "error: missing combat scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(MODERN_COMBAT_SCENARIO)" >&2; \
		printf '  fingerprint: %s\n' "$(MODERN_COMBAT_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_COMBAT_SCENARIO)" \
		--expected "$(MODERN_COMBAT_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM combat-check passed (Ch4 scripted FIGHT enemy HP 15->0 + death): %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'
else
expansion-modern-combat-check:
	@printf 'Modern ROM combat-check skipped: the Ch4 scripted-FIGHT combat scenario boots via the debug-only selector (compiled out for config=%s); a debug-selector scenario is legitimately debug-only, and the release runtime matrix does not include a separate combat scenario -- see reports/gba_playtest_issue13_closure.md\n' \
		'$(MODERN_CONFIG)'
endif

.PHONY: expansion-modern-banim-package-runtime-check
MODERN_BANIM_PACKAGE_RUNTIME_ROOT := $(call fe8_project_aux_root,banim-package-runtime,build/banim-package-runtime)
MODERN_BANIM_PACKAGE_RUNTIME_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_BANIM_PACKAGE_RUNTIME_ROOT),debug,aapcs)
MODERN_BANIM_PACKAGE_RUNTIME_DEFS = $(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_BANIM_PACKAGE_RUNTIME_OUTPUT_DIR),$(MODERN_BANIM_PACKAGE_RUNTIME_ROOT))/generated/assets/$(ASSET_PROFILE_KEY)/banim/banim_runtime_test_defs.h
expansion-modern-banim-package-runtime-check:
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs \
		MODERN_BUILD_ROOT="$(MODERN_BANIM_PACKAGE_RUNTIME_ROOT)" FE8_BANIM_PACKAGE_RUNTIME_TEST=1
	"$(PYTHON)" tools/gba-playtest/run_banim_package_runtime_check.py \
		--rom "$(MODERN_BANIM_PACKAGE_RUNTIME_OUTPUT_DIR)/fireemblem8.gba" \
		--elf "$(MODERN_BANIM_PACKAGE_RUNTIME_OUTPUT_DIR)/fireemblem8.elf" \
		--out-dir "$(call fe8_project_aux_output_dir,$(MODERN_BANIM_PACKAGE_RUNTIME_ROOT),debug,aapcs)" \
		--banim-defs "$(MODERN_BANIM_PACKAGE_RUNTIME_DEFS)"
	"$(PYTHON)" tools/gba-playtest/run_transporter_runtime_checks.py \
		--rom "$(MODERN_BANIM_PACKAGE_RUNTIME_OUTPUT_DIR)/fireemblem8.gba" \
		--elf "$(MODERN_BANIM_PACKAGE_RUNTIME_OUTPUT_DIR)/fireemblem8.elf" \
		--map-combat-rom "$(call fe8_project_output_dir,$(MODERN_BUILD_ROOT),debug,aapcs)/fireemblem8.gba" \
		--map-combat-elf "$(call fe8_project_output_dir,$(MODERN_BUILD_ROOT),debug,aapcs)/fireemblem8.elf"
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		"$(PYTHON)" -m unittest \
		scripts.assets.tests.test_transporter_classes -v

# Issue #6 starter-foundation runtime gate. The positive scenarios need a ROM
# built with the starter features ON, so this gate builds ONE dedicated
# starter-foundation profile ROM per (config, abi) -- all EXPANSION_MECHANICS_*
# and EXPANSION_DANGER_OVERLAY_MENU on -- into its OWN build root, so it never
# overwrites the default flags-off baseline ROM the linker/budget gates check.
# That single profile ROM is then reused by every positive scenario below,
# while each default-disabled negative control runs against the ordinary
# MODERN_ROM: same route, opposite semantic probe outcomes. Reuses the issue
# #13 gba-playtest harness (no new framework).
MODERN_STARTER_PROFILE_ROOT := $(call fe8_project_aux_root,starter,build/expansion-modern-starter)
MODERN_STARTER_PROFILE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_STARTER_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_STARTER_PROFILE_ROM := $(MODERN_STARTER_PROFILE_OUTPUT_DIR)/fireemblem8.gba

# Mechanics-hook scenarios. The debug pair navigates Chapter 4 through the
# debug-only Fast Boot launcher (issue #13's proven combat route), so it is
# legitimately debug-only. The release pair instead uses the ORDINARY
# clean-boot Normal-difficulty route shared with the QoL scenarios: the
# Prologue's opening event contains a real scripted bout, so
# ComputeBattleUnitStats() genuinely runs with no launcher, no debug tools and
# no save fixture.
MODERN_STARTER_HOOK_SCENARIO := tools/gba-playtest/scenarios/starter-hook-modern-$(MODERN_CONFIG).json
MODERN_STARTER_HOOK_FINGERPRINT := tools/gba-playtest/fingerprints/starter-hook-modern-$(MODERN_CONFIG).json
MODERN_STARTER_HOOK_NEG_SCENARIO := tools/gba-playtest/scenarios/starter-hook-negative-modern-$(MODERN_CONFIG).json
MODERN_STARTER_HOOK_NEG_FINGERPRINT := tools/gba-playtest/fingerprints/starter-hook-negative-modern-$(MODERN_CONFIG).json
MODERN_STARTER_HOOK_CLEAN_SCENARIO := tools/gba-playtest/scenarios/starter-hook-clean-modern-$(MODERN_CONFIG).json
MODERN_STARTER_HOOK_CLEAN_FINGERPRINT := tools/gba-playtest/fingerprints/starter-hook-clean-modern-$(MODERN_CONFIG).json
MODERN_STARTER_HOOK_CLEAN_NEG_SCENARIO := tools/gba-playtest/scenarios/starter-hook-clean-negative-modern-$(MODERN_CONFIG).json
MODERN_STARTER_HOOK_CLEAN_NEG_FINGERPRINT := tools/gba-playtest/fingerprints/starter-hook-clean-negative-modern-$(MODERN_CONFIG).json

# Player QoL danger/range overlay scenarios. Both configs use the same
# ordinary clean-boot Normal-difficulty route to the real Prologue map.
MODERN_STARTER_QOL_SCENARIO := tools/gba-playtest/scenarios/starter-danger-overlay-modern-$(MODERN_CONFIG).json
MODERN_STARTER_QOL_FINGERPRINT := tools/gba-playtest/fingerprints/starter-danger-overlay-modern-$(MODERN_CONFIG).json
MODERN_STARTER_QOL_NEG_SCENARIO := tools/gba-playtest/scenarios/starter-danger-overlay-negative-modern-$(MODERN_CONFIG).json
MODERN_STARTER_QOL_NEG_FINGERPRINT := tools/gba-playtest/fingerprints/starter-danger-overlay-negative-modern-$(MODERN_CONFIG).json

expansion-modern-starter-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_STARTER_PROFILE_ROOT) \
		EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1 \
		EXPANSION_DANGER_OVERLAY_MENU=1

MODERN_STARTER_PROFILE_ELF := $(MODERN_STARTER_PROFILE_OUTPUT_DIR)/fireemblem8.elf

# sizeof(struct ItemData) (include/bmitem.h). Used only to turn the linked
# gItemData symbol size into a record count for the negative below; a future
# struct-layout change fails that check loudly instead of silently.
MODERN_ITEM_DATA_RECORD_BYTES := 36

# Issue #6 content-DISABLED artifact negative, run against the SAME starter
# profile ROM/ELF the scenarios above already built (no extra ROM build, no
# second harness). The starter profile is the strongest possible negative:
# every other issue #6 flag is ON (hooks, sample, overlay) and the item cap is
# the vanilla default, so anything it still lacks is attributable to
# EXPANSION_STARTER_CONTENT=0 alone.
#
# It asserts three semantic facts a scenario cannot see:
#   1. the content mechanic's callback is not even compiled in, so it cannot
#      have been registered -- which is what the scenarios' registerOkCount=1
#      (sample only, versus 2 in the content profile) means at the artifact
#      level;
#   2. the content name accessor -- the only production seam that can read
#      authored content text -- is absent, so src/bmitem.c's GetItemName() is
#      the vanilla one; and
#   3. the authored display text itself appears NOWHERE in the ROM image, and
#      gItemData is still the 206-record vanilla table.
# The authored string is read from the authoring source of truth, so renaming
# the content item cannot make this negative vacuous.
define modern_starter_content_disabled_negative
	@set -eu; \
	elf='$(MODERN_STARTER_PROFILE_ELF)'; \
	rom='$(MODERN_STARTER_PROFILE_ROM)'; \
	for symbol in ExpansionStarterContentCharmEvade ExpansionStarterContentItemName; do \
		if "$(MODERN_NM)" "$$elf" | grep -q " $$symbol$$"; then \
			printf 'error: %s is linked into the content-DISABLED starter profile ROM\n' "$$symbol" >&2; \
			exit 1; \
		fi; \
	done; \
	name=$$("$(PYTHON)" -c "import json; print(json.load(open('src/data/items_expansion.json'))['items'][0]['authoringName'])"); \
	if LC_ALL=C grep -a -q -F "$$name" "$$rom"; then \
		printf 'error: authored content text "%s" is present in the content-DISABLED ROM\n' "$$name" >&2; \
		exit 1; \
	fi; \
	size=$$("$(MODERN_NM)" -S "$$elf" | awk '$$4 == "gItemData" { print $$2 }'); \
	if [ -z "$$size" ]; then \
		printf 'error: gItemData has no linked size in %s\n' "$$elf" >&2; \
		exit 1; \
	fi; \
	expected=$$("$(PYTHON)" -c "from scripts.generated_data.items import schema; print(len(schema.load_records('src/data/items.json', item_cap=0xCD)) * $(MODERN_ITEM_DATA_RECORD_BYTES))"); \
	if [ $$(( 0x$$size )) -ne "$$expected" ]; then \
		printf 'error: content-disabled gItemData is 0x%s bytes, expected %s (the vanilla-cap table)\n' "$$size" "$$expected" >&2; \
		exit 1; \
	fi; \
	printf 'Content-disabled artifact negative passed (no content callback/accessor symbol, no authored text in the ROM, vanilla-cap gItemData): config=%s abi=%s\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'
endef

# Fail loudly rather than silently skipping when a scenario/fingerprint pair
# named by the matrix above is missing.
define modern_starter_require_pair
	@if [ ! -f "$(1)" ] || [ ! -f "$(2)" ]; then \
		printf '%s\n' "error: missing starter scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(1)" >&2; \
		printf '  fingerprint: %s\n' "$(2)" >&2; \
		exit 1; \
	fi
endef

define modern_starter_probe_binding
	"$(PYTHON)" tools/gba-playtest/check_starter_probe_addresses.py \
		--elf "$(1)" --nm "$(MODERN_NM)" \
		--scenario "$(2)" --fingerprint "$(3)" $(4)
endef

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-starter-hook-check: expansion-modern-boot-preflight \
		expansion-modern-rom expansion-modern-starter-profile-rom
	$(call modern_starter_require_pair,$(MODERN_STARTER_HOOK_SCENARIO),$(MODERN_STARTER_HOOK_FINGERPRINT))
	$(call modern_starter_require_pair,$(MODERN_STARTER_HOOK_NEG_SCENARIO),$(MODERN_STARTER_HOOK_NEG_FINGERPRINT))
	$(call modern_starter_probe_binding,$(MODERN_STARTER_PROFILE_ELF),$(MODERN_STARTER_HOOK_SCENARIO),$(MODERN_STARTER_HOOK_FINGERPRINT))
	$(call modern_starter_probe_binding,$(MODERN_ELF),$(MODERN_STARTER_HOOK_NEG_SCENARIO),$(MODERN_STARTER_HOOK_NEG_FINGERPRINT))
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_STARTER_PROFILE_ROM)" \
		--elf "$(MODERN_STARTER_PROFILE_ELF)" --nm "$(MODERN_NM)" \
		--scenario "$(MODERN_STARTER_HOOK_SCENARIO)" \
		--expected "$(MODERN_STARTER_HOOK_FINGERPRINT)" \
		--policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" --nm "$(MODERN_NM)" \
		--scenario "$(MODERN_STARTER_HOOK_NEG_SCENARIO)" \
		--expected "$(MODERN_STARTER_HOOK_NEG_FINGERPRINT)" \
		--policy behavior
	$(modern_starter_content_disabled_negative)
	@printf 'Modern ROM starter-hook-check passed (positive registerOk=1/apply=2/sampleTrigger=2 on profile ROM; negative all-zero on default ROM; content-disabled artifact negative): config=%s abi=%s\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'
else
expansion-modern-starter-hook-check: expansion-modern-boot-preflight \
		expansion-modern-rom expansion-modern-starter-profile-rom
	$(call modern_starter_require_pair,$(MODERN_STARTER_HOOK_CLEAN_SCENARIO),$(MODERN_STARTER_HOOK_CLEAN_FINGERPRINT))
	$(call modern_starter_require_pair,$(MODERN_STARTER_HOOK_CLEAN_NEG_SCENARIO),$(MODERN_STARTER_HOOK_CLEAN_NEG_FINGERPRINT))
	$(call modern_starter_probe_binding,$(MODERN_STARTER_PROFILE_ELF),$(MODERN_STARTER_HOOK_CLEAN_SCENARIO),$(MODERN_STARTER_HOOK_CLEAN_FINGERPRINT))
	$(call modern_starter_probe_binding,$(MODERN_ELF),$(MODERN_STARTER_HOOK_CLEAN_NEG_SCENARIO),$(MODERN_STARTER_HOOK_CLEAN_NEG_FINGERPRINT))
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_STARTER_PROFILE_ROM)" \
		--elf "$(MODERN_STARTER_PROFILE_ELF)" --nm "$(MODERN_NM)" \
		--scenario "$(MODERN_STARTER_HOOK_CLEAN_SCENARIO)" \
		--expected "$(MODERN_STARTER_HOOK_CLEAN_FINGERPRINT)" \
		--policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" --nm "$(MODERN_NM)" \
		--scenario "$(MODERN_STARTER_HOOK_CLEAN_NEG_SCENARIO)" \
		--expected "$(MODERN_STARTER_HOOK_CLEAN_NEG_FINGERPRINT)" \
		--policy behavior
	$(modern_starter_content_disabled_negative)
	@printf 'Modern ROM starter-hook-check passed (clean-boot Prologue bout: positive registerOk=1/apply=2/sampleTrigger=2/delta=+1 on profile ROM; negative all-zero on default ROM, same resolved battle; content-disabled artifact negative): config=%s abi=%s\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'
endif

# Player QoL danger/range overlay runtime gate. Runs in BOTH configs against
# the same ordinary clean-boot route (no launcher, no debug tools, no save
# fixture): the positive proves menuSelect/dangerDisplay 0->1->2, an exact
# 39-tile danger range, rangeGraphicsActive toggling 1->0 and
# cancelReturnCount 0->1->2 on a real, interactive Prologue map; the negative
# proves the always-linked probe stays all-zero on the default flags-off ROM
# reached by the same route.
expansion-modern-starter-qol-check: expansion-modern-boot-preflight \
		expansion-modern-rom expansion-modern-starter-profile-rom
	$(call modern_starter_require_pair,$(MODERN_STARTER_QOL_SCENARIO),$(MODERN_STARTER_QOL_FINGERPRINT))
	$(call modern_starter_require_pair,$(MODERN_STARTER_QOL_NEG_SCENARIO),$(MODERN_STARTER_QOL_NEG_FINGERPRINT))
	$(call modern_starter_probe_binding,$(MODERN_STARTER_PROFILE_ELF),$(MODERN_STARTER_QOL_SCENARIO),$(MODERN_STARTER_QOL_FINGERPRINT),--symbol gExpansionDangerOverlayProbe)
	$(call modern_starter_probe_binding,$(MODERN_ELF),$(MODERN_STARTER_QOL_NEG_SCENARIO),$(MODERN_STARTER_QOL_NEG_FINGERPRINT),--symbol gExpansionDangerOverlayProbe)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_STARTER_PROFILE_ROM)" \
		--elf "$(MODERN_STARTER_PROFILE_ELF)" --nm "$(MODERN_NM)" \
		--scenario "$(MODERN_STARTER_QOL_SCENARIO)" \
		--expected "$(MODERN_STARTER_QOL_FINGERPRINT)" \
		--policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" --nm "$(MODERN_NM)" \
		--scenario "$(MODERN_STARTER_QOL_NEG_SCENARIO)" \
		--expected "$(MODERN_STARTER_QOL_NEG_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM starter-qol-check passed (positive menuSelect/display 0->1->2, 39 danger tiles, cancel 0->1->2 on profile ROM; negative all-zero on default ROM): config=%s abi=%s\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'

# One entry point for the whole issue #6 starter runtime matrix. Both member
# checks depend on the same expansion-modern-starter-profile-rom, so a single
# make invocation builds that profile ROM once and reuses it for every
# scenario.
expansion-modern-starter-runtime-check: expansion-modern-starter-hook-check \
		expansion-modern-starter-qol-check
	@printf 'Modern ROM starter runtime matrix passed (mechanics hook + player QoL overlay, positive and default-disabled negative): config=%s abi=%s\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'

# Issue #83 optional HQ mixer gate. Enabled and disabled profiles are built
# into separate roots so an ambient feature override cannot contaminate the
# negative control. The runner binds every target probe through each exact ELF
# and reads PCM/interrupt-buffer state from real libmGBA execution.
MODERN_HQ_MIXER_PROFILE_ROOT := $(call fe8_project_aux_root,hq-mixer,build/expansion-modern-hq-mixer)
MODERN_HQ_MIXER_PROFILE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_HQ_MIXER_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_HQ_MIXER_PROFILE_ROM := $(MODERN_HQ_MIXER_PROFILE_OUTPUT_DIR)/fireemblem8.gba
MODERN_HQ_MIXER_PROFILE_ELF := $(MODERN_HQ_MIXER_PROFILE_OUTPUT_DIR)/fireemblem8.elf
MODERN_HQ_MIXER_PROFILE_MAP := $(MODERN_HQ_MIXER_PROFILE_OUTPUT_DIR)/fireemblem8.map
MODERN_HQ_MIXER_DISABLED_ROOT := $(call fe8_project_aux_root,hq-mixer-disabled,build/expansion-modern-hq-mixer-disabled)
MODERN_HQ_MIXER_DISABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_HQ_MIXER_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_HQ_MIXER_DISABLED_ROM := $(MODERN_HQ_MIXER_DISABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_HQ_MIXER_DISABLED_ELF := $(MODERN_HQ_MIXER_DISABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_HQ_MIXER_DISABLED_MAP := $(MODERN_HQ_MIXER_DISABLED_OUTPUT_DIR)/fireemblem8.map
MODERN_HQ_MIXER_RUNTIME_DIR := $(MODERN_OUTPUT_DIR)/hq-mixer-runtime
MODERN_HQ_MIXER_RUNTIME_SCRIPT := tools/gba-playtest/run_hq_mixer_checks.py
MODERN_HQ_MIXER_LISTENING_ROOT := $(call fe8_project_aux_root,hq-mixer-listening,build/expansion-modern-hq-mixer-listening)
MODERN_HQ_MIXER_LISTENING_ENABLED_ROOT := $(MODERN_HQ_MIXER_LISTENING_ROOT)/enabled
MODERN_HQ_MIXER_LISTENING_CONTROL_ROOT := $(MODERN_HQ_MIXER_LISTENING_ROOT)/stock-control
MODERN_HQ_MIXER_LISTENING_ENABLED_ROM := $(call fe8_project_output_dir,$(MODERN_HQ_MIXER_LISTENING_ENABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/fireemblem8.gba
MODERN_HQ_MIXER_LISTENING_CONTROL_ROM := $(call fe8_project_output_dir,$(MODERN_HQ_MIXER_LISTENING_CONTROL_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/fireemblem8.gba

CLEAN_DIRS += $(MODERN_HQ_MIXER_PROFILE_ROOT)
CLEAN_DIRS += $(MODERN_HQ_MIXER_DISABLED_ROOT)
CLEAN_DIRS += $(MODERN_HQ_MIXER_LISTENING_ROOT)

expansion-modern-hq-mixer-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_HQ_MIXER_PROFILE_ROOT) \
		EXPANSION_HQ_MIXER=1 \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_HQ_MIXER_TEST_FIXTURE=1

expansion-modern-hq-mixer-disabled-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_HQ_MIXER_DISABLED_ROOT) \
		EXPANSION_HQ_MIXER=0 \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_HQ_MIXER_TEST_FIXTURE=1

expansion-modern-hq-mixer-listening-enabled-rom:
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_HQ_MIXER_LISTENING_ENABLED_ROOT) \
		EXPANSION_HQ_MIXER=1 MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-hq-mixer-listening-control-rom:
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_HQ_MIXER_LISTENING_CONTROL_ROOT) \
		EXPANSION_HQ_MIXER=0 MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-hq-mixer-listening-roms:
	+$(modern_recursive_make) expansion-modern-hq-mixer-listening-enabled-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI)
	+$(modern_recursive_make) expansion-modern-hq-mixer-listening-control-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI)
	@printf 'HQ mixer normal-game listening ROMs built (no automation fixture):\n  enabled: %s\n  stock control: %s\n' \
		'$(MODERN_HQ_MIXER_LISTENING_ENABLED_ROM)' \
		'$(MODERN_HQ_MIXER_LISTENING_CONTROL_ROM)'

expansion-modern-hq-mixer-check: expansion-modern-boot-preflight \
		expansion-modern-hq-mixer-profile-rom \
		expansion-modern-hq-mixer-disabled-profile-rom
	MODERN_NM="$(MODERN_NM)" TMPDIR="$(abspath $(MODERN_HQ_MIXER_RUNTIME_DIR)/tmp)" \
		"$(PYTHON)" "$(MODERN_HQ_MIXER_RUNTIME_SCRIPT)" \
		--enabled-rom "$(MODERN_HQ_MIXER_PROFILE_ROM)" \
		--enabled-elf "$(MODERN_HQ_MIXER_PROFILE_ELF)" \
		--enabled-map "$(MODERN_HQ_MIXER_PROFILE_MAP)" \
		--disabled-rom "$(MODERN_HQ_MIXER_DISABLED_ROM)" \
		--disabled-elf "$(MODERN_HQ_MIXER_DISABLED_ELF)" \
		--disabled-map "$(MODERN_HQ_MIXER_DISABLED_MAP)" \
		--config "$(MODERN_CONFIG)" --nm "$(MODERN_NM)" \
		--out-dir "$(MODERN_HQ_MIXER_RUNTIME_DIR)"

# Issue #558 flashcart-safety gate (EXPANSION_EZFLASH_OMEGA=1 vs 0).
# Enabled and disabled profiles use isolated roots so neither ambient
# overrides nor build artifacts contaminate the comparison.
MODERN_FLASHCART_ENABLED_ROOT := $(call fe8_project_aux_root,flashcart-enabled,build/expansion-modern-flashcart-enabled)
MODERN_FLASHCART_ENABLED_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_FLASHCART_ENABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_FLASHCART_ENABLED_ROOT)/generated-data)
MODERN_FLASHCART_ENABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_FLASHCART_ENABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_FLASHCART_ENABLED_ROM := $(MODERN_FLASHCART_ENABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_FLASHCART_ENABLED_ELF := $(MODERN_FLASHCART_ENABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_FLASHCART_ENABLED_META := $(MODERN_FLASHCART_ENABLED_OUTPUT_DIR)/generated/expansion_build_metadata.json
MODERN_FLASHCART_DISABLED_ROOT := $(call fe8_project_aux_root,flashcart-disabled,build/expansion-modern-flashcart-disabled)
MODERN_FLASHCART_DISABLED_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_FLASHCART_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_FLASHCART_DISABLED_ROOT)/generated-data)
MODERN_FLASHCART_DISABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_FLASHCART_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_FLASHCART_DISABLED_ROM := $(MODERN_FLASHCART_DISABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_FLASHCART_DISABLED_ELF := $(MODERN_FLASHCART_DISABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_FLASHCART_DISABLED_META := $(MODERN_FLASHCART_DISABLED_OUTPUT_DIR)/generated/expansion_build_metadata.json
MODERN_FLASHCART_RUNTIME_DIR := $(MODERN_OUTPUT_DIR)/flashcart-runtime
MODERN_FLASHCART_RUNTIME_SCRIPT := tools/gba-playtest/run_flashcart_checks.py

MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROOT := $(call fe8_project_aux_root,flashcart-unit-stat-bundle,build/expansion-modern-flashcart-unit-stat-bundle)
MODERN_FLASHCART_UNIT_STAT_BUNDLE_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROOT)/generated-data)
MODERN_FLASHCART_UNIT_STAT_BUNDLE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROM := $(MODERN_FLASHCART_UNIT_STAT_BUNDLE_OUTPUT_DIR)/fireemblem8.gba
MODERN_FLASHCART_UNIT_STAT_BUNDLE_ELF := $(MODERN_FLASHCART_UNIT_STAT_BUNDLE_OUTPUT_DIR)/fireemblem8.elf
MODERN_FLASHCART_UNIT_STAT_BUNDLE_META := $(MODERN_FLASHCART_UNIT_STAT_BUNDLE_OUTPUT_DIR)/generated/expansion_build_metadata.json
MODERN_FLASHCART_AMBIENT_HEADER_OVERRIDE := \
	$(if $(filter-out default,$(FE8_PROJECT)),$(filter command line environment environment override,$(origin EXPANSION_ROM_TITLE) $(origin EXPANSION_ROM_GAME_CODE)),$(filter-out FIREEMBLEM2E:BE8E,$(EXPANSION_ROM_TITLE):$(EXPANSION_ROM_GAME_CODE)))
ifeq ($(wildcard $(AUTOTOOLS_CONFIG_MK)):$(EXPANSION_EZFLASH_OMEGA):$(EXPANSION_DISABLE_AUTOSAVE):$(EXPANSION_FLASHCART_SAFE_HEADER):$(strip $(MODERN_INTERNAL_TEST_DEFINES)):$(strip $(MODERN_FLASHCART_AMBIENT_HEADER_OVERRIDE)),:0:0:0::)
MODERN_FLASHCART_DISABLED_PREREQ := expansion-modern-rom
MODERN_FLASHCART_DISABLED_ACTIVE_ROM := $(MODERN_ROM)
MODERN_FLASHCART_DISABLED_ACTIVE_ELF := $(MODERN_ELF)
MODERN_FLASHCART_DISABLED_ACTIVE_META := $(MODERN_GENERATED_DIR)/expansion_build_metadata.json
else
MODERN_FLASHCART_DISABLED_PREREQ := expansion-modern-flashcart-disabled-rom
MODERN_FLASHCART_DISABLED_ACTIVE_ROM := $(MODERN_FLASHCART_DISABLED_ROM)
MODERN_FLASHCART_DISABLED_ACTIVE_ELF := $(MODERN_FLASHCART_DISABLED_ELF)
MODERN_FLASHCART_DISABLED_ACTIVE_META := $(MODERN_FLASHCART_DISABLED_META)
endif

CLEAN_DIRS += $(MODERN_FLASHCART_ENABLED_ROOT)
CLEAN_DIRS += $(MODERN_FLASHCART_DISABLED_ROOT)
CLEAN_DIRS += $(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROOT)

expansion-modern-flashcart-enabled-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_FLASHCART_ENABLED_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_FLASHCART_ENABLED_GENERATED_DIR)) \
		$(if $(filter-out default,$(FE8_PROJECT)),,EXPANSION_ROM_TITLE=FE8EXPANSION EXPANSION_ROM_GAME_CODE=BE8X) \
		EXPANSION_DISABLE_AUTOSAVE=1 \
		EXPANSION_FLASHCART_SAFE_HEADER=1 \
		EXPANSION_EZFLASH_OMEGA=1 \
		MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-flashcart-unit-stat-bundle-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_GENERATED_DIR)) \
		$(if $(filter-out default,$(FE8_PROJECT)),,EXPANSION_ROM_TITLE=FE8EXPANSION EXPANSION_ROM_GAME_CODE=BE8X) \
		EXPANSION_DISABLE_AUTOSAVE=1 \
		EXPANSION_FLASHCART_SAFE_HEADER=1 \
		EXPANSION_EZFLASH_OMEGA=1 \
		EXPANSION_UNIT_STAT_DEBUG_MENU=1 \
		MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-flashcart-disabled-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_FLASHCART_DISABLED_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_FLASHCART_DISABLED_GENERATED_DIR)) \
		$(if $(filter-out default,$(FE8_PROJECT)),,EXPANSION_ROM_TITLE=FIREEMBLEM2E EXPANSION_ROM_GAME_CODE=BE8E) \
		EXPANSION_EZFLASH_OMEGA=0 \
		EXPANSION_DISABLE_AUTOSAVE=0 \
		EXPANSION_FLASHCART_SAFE_HEADER=0 \
		MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-flashcart-check: expansion-modern-boot-preflight \
		expansion-modern-flashcart-unit-stat-bundle-rom \
		$(MODERN_FLASHCART_DISABLED_PREREQ)
	@mkdir -p "$(MODERN_FLASHCART_RUNTIME_DIR)/tmp"
	TMPDIR="$(abspath $(MODERN_FLASHCART_RUNTIME_DIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_FLASHCART_RUNTIME_SCRIPT)" \
		--enabled-rom "$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROM)" \
		--enabled-elf "$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ELF)" \
		--enabled-metadata "$(MODERN_FLASHCART_UNIT_STAT_BUNDLE_META)" \
		--disabled-rom "$(MODERN_FLASHCART_DISABLED_ACTIVE_ROM)" \
		--disabled-elf "$(MODERN_FLASHCART_DISABLED_ACTIVE_ELF)" \
		--disabled-metadata "$(MODERN_FLASHCART_DISABLED_ACTIVE_META)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_FLASHCART_RUNTIME_DIR)"

# Issue #578 / #634 map unit stat debug menu gate (EXPANSION_UNIT_STAT_DEBUG_MENU=1 vs 0).
# Unified MODERN_CONFIG=debug defaults to 1 (so the disabled control uses a
# dedicated explicit-0 root unless the caller already forced 0); release
# defaults to 0 (reusing the ordinary release ROM as the disabled control).
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROOT := $(call fe8_project_aux_root,unit-stat-debug-menu-enabled,build/expansion-modern-unit-stat-debug-menu-enabled)
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROOT)/generated-data)
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROM := $(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ELF := $(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_META := $(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_OUTPUT_DIR)/generated/expansion_build_metadata.json
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROOT := $(call fe8_project_aux_root,unit-stat-debug-menu-disabled,build/expansion-modern-unit-stat-debug-menu-disabled)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROOT)/generated-data)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
ifeq ($(MODERN_CONFIG):$(EXPANSION_UNIT_STAT_DEBUG_MENU),release:0)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_PREREQ := expansion-modern-rom
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROM := $(MODERN_ROM)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ELF := $(MODERN_ELF)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_META := $(MODERN_GENERATED_DIR)/expansion_build_metadata.json
else ifeq ($(MODERN_EXPLICIT_UNIT_STAT_DEBUG_MENU_FLAG):$(EXPANSION_UNIT_STAT_DEBUG_MENU),1:0)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_PREREQ := expansion-modern-rom
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROM := $(MODERN_ROM)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ELF := $(MODERN_ELF)
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_META := $(MODERN_GENERATED_DIR)/expansion_build_metadata.json
else
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_PREREQ := expansion-modern-unit-stat-debug-menu-disabled-rom
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROM := $(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ELF := $(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_META := $(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_OUTPUT_DIR)/generated/expansion_build_metadata.json
endif
ifeq ($(MODERN_CONFIG):$(MODERN_EXPLICIT_UNIT_STAT_DEBUG_MENU_FLAG):$(EXPANSION_UNIT_STAT_DEBUG_MENU):$(strip $(MODERN_INTERNAL_TEST_DEFINES)),debug:0:0:)
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_PREREQ := expansion-modern-rom
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ROM := $(MODERN_ROM)
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ELF := $(MODERN_ELF)
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_META := $(MODERN_GENERATED_DIR)/expansion_build_metadata.json
else ifeq ($(FE8_PROJECT):$(wildcard $(AUTOTOOLS_CONFIG_MK)):$(EXPANSION_EZFLASH_OMEGA):$(EXPANSION_DISABLE_AUTOSAVE):$(EXPANSION_FLASHCART_SAFE_HEADER):$(strip $(MODERN_FLASHCART_AMBIENT_HEADER_OVERRIDE)),default::0:0:0:)
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_PREREQ := expansion-modern-flashcart-unit-stat-bundle-rom
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ROM := $(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ROM)
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ELF := $(MODERN_FLASHCART_UNIT_STAT_BUNDLE_ELF)
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_META := $(MODERN_FLASHCART_UNIT_STAT_BUNDLE_META)
else
MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_PREREQ := expansion-modern-unit-stat-debug-menu-enabled-rom
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ROM := $(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROM)
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ELF := $(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ELF)
MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_META := $(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_META)
endif
MODERN_UNIT_STAT_DEBUG_MENU_RUNTIME_DIR := $(MODERN_OUTPUT_DIR)/unit-stat-debug-menu-runtime
MODERN_UNIT_STAT_DEBUG_MENU_RUNTIME_SCRIPT := tools/gba-playtest/run_unit_stat_debug_menu_checks.py

CLEAN_DIRS += $(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROOT)
CLEAN_DIRS += $(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROOT)

expansion-modern-unit-stat-debug-menu-enabled-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_GENERATED_DIR)) \
		EXPANSION_UNIT_STAT_DEBUG_MENU=1 \
		MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-unit-stat-debug-menu-disabled-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_GENERATED_DIR)) \
		EXPANSION_UNIT_STAT_DEBUG_MENU=0 \
		MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-unit-stat-debug-menu-check: expansion-modern-boot-preflight \
		$(MODERN_UNIT_STAT_DEBUG_MENU_ENABLED_PREREQ) \
		$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_PREREQ)
	@mkdir -p "$(MODERN_UNIT_STAT_DEBUG_MENU_RUNTIME_DIR)/tmp"
	TMPDIR="$(abspath $(MODERN_UNIT_STAT_DEBUG_MENU_RUNTIME_DIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_UNIT_STAT_DEBUG_MENU_RUNTIME_SCRIPT)" \
		--enabled-rom "$(MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ROM)" \
		--enabled-elf "$(MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_ELF)" \
		--enabled-metadata "$(MODERN_UNIT_STAT_DEBUG_MENU_ACTIVE_ENABLED_META)" \
		--disabled-rom "$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ROM)" \
		--disabled-elf "$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_ELF)" \
		--disabled-metadata "$(MODERN_UNIT_STAT_DEBUG_MENU_DISABLED_META)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_UNIT_STAT_DEBUG_MENU_RUNTIME_DIR)"

# Issue #710 Story Auto-Play gate (EXPANSION_STORY_AUTOPLAY=1 vs 0).
# Modern builds default to 1 (reusing the primary ROM as enabled positive
# control unless overridden), while 0 compiles the row, hotkey, and timer out
# cleanly in an isolated negative-control build root.
MODERN_STORY_AUTOPLAY_ENABLED_ROOT := $(call fe8_project_aux_root,story-autoplay-enabled,build/expansion-modern-story-autoplay-enabled)
MODERN_STORY_AUTOPLAY_ENABLED_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_STORY_AUTOPLAY_ENABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_STORY_AUTOPLAY_ENABLED_ROOT)/generated-data)
MODERN_STORY_AUTOPLAY_ENABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_STORY_AUTOPLAY_ENABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_STORY_AUTOPLAY_DISABLED_ROOT := $(call fe8_project_aux_root,story-autoplay-disabled,build/expansion-modern-story-autoplay-disabled)
MODERN_STORY_AUTOPLAY_DISABLED_GENERATED_DIR := $(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_STORY_AUTOPLAY_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_STORY_AUTOPLAY_DISABLED_ROOT)/generated-data)
MODERN_STORY_AUTOPLAY_DISABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_STORY_AUTOPLAY_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
ifeq ($(EXPANSION_STORY_AUTOPLAY):$(strip $(MODERN_INTERNAL_TEST_DEFINES)),1:)
MODERN_STORY_AUTOPLAY_ENABLED_PREREQ := expansion-modern-rom
MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_ROM := $(MODERN_ROM)
MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_ELF := $(MODERN_ELF)
MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_META := $(MODERN_GENERATED_DIR)/expansion_build_metadata.json
else
MODERN_STORY_AUTOPLAY_ENABLED_PREREQ := expansion-modern-story-autoplay-enabled-rom
MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_ROM := $(MODERN_STORY_AUTOPLAY_ENABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_ELF := $(MODERN_STORY_AUTOPLAY_ENABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_META := $(MODERN_STORY_AUTOPLAY_ENABLED_OUTPUT_DIR)/generated/expansion_build_metadata.json
endif
ifeq ($(EXPANSION_STORY_AUTOPLAY):$(strip $(MODERN_INTERNAL_TEST_DEFINES)),0:)
MODERN_STORY_AUTOPLAY_DISABLED_PREREQ := expansion-modern-rom
MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_ROM := $(MODERN_ROM)
MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_ELF := $(MODERN_ELF)
MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_META := $(MODERN_GENERATED_DIR)/expansion_build_metadata.json
else
MODERN_STORY_AUTOPLAY_DISABLED_PREREQ := expansion-modern-story-autoplay-disabled-rom
MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_ROM := $(MODERN_STORY_AUTOPLAY_DISABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_ELF := $(MODERN_STORY_AUTOPLAY_DISABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_META := $(MODERN_STORY_AUTOPLAY_DISABLED_OUTPUT_DIR)/generated/expansion_build_metadata.json
endif
MODERN_STORY_AUTOPLAY_RUNTIME_DIR := $(MODERN_OUTPUT_DIR)/story-autoplay-runtime
MODERN_STORY_AUTOPLAY_RUNTIME_SCRIPT := tools/gba-playtest/run_story_autoplay_checks.py

CLEAN_DIRS += $(MODERN_STORY_AUTOPLAY_ENABLED_ROOT)
CLEAN_DIRS += $(MODERN_STORY_AUTOPLAY_DISABLED_ROOT)

expansion-modern-story-autoplay-enabled-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_STORY_AUTOPLAY_ENABLED_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_STORY_AUTOPLAY_ENABLED_GENERATED_DIR)) \
		EXPANSION_STORY_AUTOPLAY=1 \
		MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-story-autoplay-disabled-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_STORY_AUTOPLAY_DISABLED_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_STORY_AUTOPLAY_DISABLED_GENERATED_DIR)) \
		EXPANSION_STORY_AUTOPLAY=0 \
		MODERN_INTERNAL_TEST_DEFINES=

expansion-modern-story-autoplay-check: expansion-modern-boot-preflight \
		$(MODERN_STORY_AUTOPLAY_ENABLED_PREREQ) \
		$(MODERN_STORY_AUTOPLAY_DISABLED_PREREQ)
	@mkdir -p "$(MODERN_STORY_AUTOPLAY_RUNTIME_DIR)/tmp"
	TMPDIR="$(abspath $(MODERN_STORY_AUTOPLAY_RUNTIME_DIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_STORY_AUTOPLAY_RUNTIME_SCRIPT)" \
		--enabled-rom "$(MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_ROM)" \
		--enabled-elf "$(MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_ELF)" \
		--enabled-metadata "$(MODERN_STORY_AUTOPLAY_ACTIVE_ENABLED_META)" \
		--disabled-rom "$(MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_ROM)" \
		--disabled-elf "$(MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_ELF)" \
		--disabled-metadata "$(MODERN_STORY_AUTOPLAY_ACTIVE_DISABLED_META)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_STORY_AUTOPLAY_RUNTIME_DIR)"

MODERN_UDF_RUNTIME_DIR := $(MODERN_OUTPUT_DIR)/udf-runtime
MODERN_UDF_CHECK_SCRIPT := tools/gba-playtest/run_udf_checks.py

expansion-modern-udf-check: expansion-modern-boot-preflight expansion-modern-rom
	@mkdir -p "$(MODERN_UDF_RUNTIME_DIR)/tmp"
	TMPDIR="$(abspath $(MODERN_UDF_RUNTIME_DIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_OBJDUMP="$(MODERN_OBJDUMP)" \
		"$(PYTHON)" "$(MODERN_UDF_CHECK_SCRIPT)" \
		--elf "$(MODERN_ELF)" \
		--rom "$(MODERN_ROM)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_UDF_RUNTIME_DIR)" \
		$(if $(filter-out default,$(FE8_PROJECT)),--skip-runtime,)

# Issue #42 typed AoE runtime gate. The reference effect has its own enabled
# build root, and the disabled negative control has a separate build root that
# forces EXPANSION_AOE_REFERENCE=0. This prevents a command-line
# EXPANSION_AOE_REFERENCE=1 from contaminating both sides. Both use the same
# established real-map input route, while the runner resolves semantic probe
# addresses from each ELF independently.
MODERN_AOE_PROFILE_ROOT := $(call fe8_project_aux_root,aoe,build/expansion-modern-aoe)
MODERN_AOE_PROFILE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_AOE_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_AOE_PROFILE_ROM := $(MODERN_AOE_PROFILE_OUTPUT_DIR)/fireemblem8.gba
MODERN_AOE_PROFILE_ELF := $(MODERN_AOE_PROFILE_OUTPUT_DIR)/fireemblem8.elf
MODERN_AOE_DISABLED_PROFILE_ROOT := $(call fe8_project_aux_root,aoe-disabled,build/expansion-modern-aoe-disabled)
MODERN_AOE_DISABLED_PROFILE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_AOE_DISABLED_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_AOE_DISABLED_PROFILE_ROM := $(MODERN_AOE_DISABLED_PROFILE_OUTPUT_DIR)/fireemblem8.gba
MODERN_AOE_DISABLED_PROFILE_ELF := $(MODERN_AOE_DISABLED_PROFILE_OUTPUT_DIR)/fireemblem8.elf
MODERN_AOE_RUNTIME_OUTDIR := $(MODERN_OUTPUT_DIR)/aoe-runtime-check
MODERN_AOE_RUNTIME_SCRIPT := tools/gba-playtest/run_aoe_checks.py

CLEAN_DIRS += $(MODERN_AOE_PROFILE_ROOT)
CLEAN_DIRS += $(MODERN_AOE_DISABLED_PROFILE_ROOT)

expansion-modern-aoe-profile-rom:
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_AOE_PROFILE_ROOT) \
		EXPANSION_AOE_REFERENCE=1

expansion-modern-aoe-disabled-profile-rom:
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_AOE_DISABLED_PROFILE_ROOT) \
		EXPANSION_AOE_REFERENCE=0

expansion-modern-aoe-check: expansion-modern-boot-preflight \
		expansion-modern-aoe-profile-rom \
		expansion-modern-aoe-disabled-profile-rom
	MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_AOE_RUNTIME_SCRIPT)" \
		--enabled-rom "$(MODERN_AOE_PROFILE_ROM)" \
		--enabled-elf "$(MODERN_AOE_PROFILE_ELF)" \
		--disabled-rom "$(MODERN_AOE_DISABLED_PROFILE_ROM)" \
		--disabled-elf "$(MODERN_AOE_DISABLED_PROFILE_ELF)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_AOE_RUNTIME_OUTDIR)"

# Issue #85 transient blue controller. Debug exercises COMPUTER on a clean
# Chapter 2 fixture; debug and release both exercise the default PLAYER
# negative. The positive uses the documented debug-only activation chord and
# then observes pointer-free ELF symbols.
MODERN_AUTOPLAY_RUNTIME_SCRIPT := tools/gba-playtest/run_autoplay_checks.py
MODERN_AUTOPLAY_RUNTIME_OUTDIR := $(MODERN_OUTPUT_DIR)/autoplay-runtime-check
MODERN_AUTOPLAY_STRATEGY_PROFILE_ROOT := $(call fe8_project_aux_root,autoplay-strategy,build/expansion-modern-autoplay-strategy)
MODERN_AUTOPLAY_STRATEGY_PROFILE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_AUTOPLAY_STRATEGY_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_AUTOPLAY_STRATEGY_PROFILE_GENERATED_DIR := \
	$(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_AUTOPLAY_STRATEGY_PROFILE_OUTPUT_DIR)/generated/data,$(MODERN_AUTOPLAY_STRATEGY_PROFILE_ROOT)/generated-data)
MODERN_AUTOPLAY_STRATEGY_PROFILE_OBJECTIVES_INVENTORY := \
	$(call fe8_project_aux_output_dir,$(MODERN_AUTOPLAY_STRATEGY_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated_data_chapterobjectives_inventory.md
MODERN_AUTOPLAY_STRATEGY_PROFILE_STRATEGIES_INVENTORY := \
	$(call fe8_project_aux_output_dir,$(MODERN_AUTOPLAY_STRATEGY_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated_data_autoplaystrategies_inventory.md
MODERN_AUTOPLAY_STRATEGY_PROFILE_ROM := \
	$(MODERN_AUTOPLAY_STRATEGY_PROFILE_OUTPUT_DIR)/fireemblem8.gba
MODERN_AUTOPLAY_STRATEGY_PROFILE_ELF := \
	$(MODERN_AUTOPLAY_STRATEGY_PROFILE_OUTPUT_DIR)/fireemblem8.elf
MODERN_AUTOPLAY_STRATEGY_DISABLED_ROOT := \
	$(call fe8_project_aux_root,autoplay-strategy-disabled,build/expansion-modern-autoplay-strategy-disabled)
MODERN_AUTOPLAY_STRATEGY_DISABLED_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_AUTOPLAY_STRATEGY_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_AUTOPLAY_STRATEGY_DISABLED_GENERATED_DIR := \
	$(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_AUTOPLAY_STRATEGY_DISABLED_OUTPUT_DIR)/generated/data,$(MODERN_AUTOPLAY_STRATEGY_DISABLED_ROOT)/generated-data)
MODERN_AUTOPLAY_STRATEGY_DISABLED_OBJECTIVES_INVENTORY := \
	$(call fe8_project_aux_output_dir,$(MODERN_AUTOPLAY_STRATEGY_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated_data_chapterobjectives_inventory.md
MODERN_AUTOPLAY_STRATEGY_DISABLED_STRATEGIES_INVENTORY := \
	$(call fe8_project_aux_output_dir,$(MODERN_AUTOPLAY_STRATEGY_DISABLED_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated_data_autoplaystrategies_inventory.md
MODERN_AUTOPLAY_STRATEGY_DISABLED_ROM := \
	$(MODERN_AUTOPLAY_STRATEGY_DISABLED_OUTPUT_DIR)/fireemblem8.gba
MODERN_AUTOPLAY_STRATEGY_DISABLED_ELF := \
	$(MODERN_AUTOPLAY_STRATEGY_DISABLED_OUTPUT_DIR)/fireemblem8.elf
MODERN_AUTOPLAY_STRATEGY_RUNTIME_OUTDIR := \
	$(MODERN_AUTOPLAY_STRATEGY_PROFILE_OUTPUT_DIR)/runtime-check
MODERN_AUTOPLAY_STRATEGY_RUNTIME_SCRIPT := \
	tools/gba-playtest/run_autoplay_strategy_checks.py
MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT := \
	$(call fe8_project_aux_root,autoplay-strategy-budget,build/expansion-modern-autoplay-strategy-budget)
MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_BUILD_ROOT = \
	$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/enabled-$(MODERN_CONFIG)-build
MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_GENERATED_DIR = \
	$(if $(filter-out default,$(FE8_PROJECT)),$(call fe8_project_output_dir,$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_BUILD_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated/data,$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/enabled-$(MODERN_CONFIG)-generated)
MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_INVENTORY = \
	$(call fe8_project_aux_output_dir,$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/enabled-$(MODERN_CONFIG)-inventory.md
MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_REPORT = \
	$(call fe8_project_aux_output_dir,$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/enabled-$(MODERN_CONFIG).json
MODERN_AUTOPLAY_STRATEGY_BUDGET_ABSENT_BUILD_ROOT = \
	$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/absent-$(MODERN_CONFIG)-build
MODERN_AUTOPLAY_STRATEGY_BUDGET_ABSENT_REPORT = \
	$(call fe8_project_aux_output_dir,$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/absent-$(MODERN_CONFIG).json
MODERN_AUTOPLAY_STRATEGY_BUDGET_ABSENT_ELF = \
	$(call fe8_project_output_dir,$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ABSENT_BUILD_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/fireemblem8.elf
MODERN_AUTOPLAY_STRATEGY_BUDGET_REPORT := $(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_OUTPUT_DIR)/reports/autoplay_strategy_budget.json,reports/autoplay_strategy_budget.json)
MODERN_AUTOPLAY_STRATEGY_BUDGET_SCRIPT := \
	scripts/linker_report/autoplay_strategy_budget.py
MODERN_AUTOPLAY_STRATEGY_OBJECTIVES_SOURCE := \
	scripts/generated_data/tests/fixtures/chapterobjectives/strategy_runtime_valid.json
MODERN_AUTOPLAY_STRATEGY_SOURCE := \
	scripts/generated_data/tests/fixtures/autoplaystrategies/runtime_valid.json
MODERN_AUTOPLAY_STRATEGY_BUNDLE_SOURCE := \
	scripts/generated_data/tests/fixtures/chapterobjectives/strategy_runtime_bundle.json

CLEAN_DIRS += $(MODERN_AUTOPLAY_STRATEGY_PROFILE_ROOT)
CLEAN_DIRS += $(MODERN_AUTOPLAY_STRATEGY_DISABLED_ROOT)
CLEAN_DIRS += $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)

expansion-modern-autoplay-strategy-router-absent-budget:
	+$(modern_recursive_make) expansion-modern-budget \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ABSENT_BUILD_ROOT) \
		MODERN_INTERNAL_AUTOPLAY_STRATEGY_ROUTER_ABSENT=1 \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_INTERNAL_AUTOPLAY_STRATEGY_ROUTER_ABSENT=1 \
		EXPANSION_AUTOPLAY_STRATEGIES=0 \
		MODERN_BUDGET_REPORT=$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ABSENT_REPORT)

expansion-modern-autoplay-strategy-enabled-budget:
	+$(modern_recursive_make) expansion-modern-budget \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_BUILD_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_GENERATED_DIR)) \
		GENERATED_DATA_AUTOPLAYSTRATEGIES_INVENTORY=$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_INVENTORY) \
		EXPANSION_AUTOPLAY_STRATEGIES=1 \
		MODERN_BUDGET_REPORT=$(MODERN_AUTOPLAY_STRATEGY_BUDGET_ENABLED_REPORT)

expansion-modern-autoplay-strategy-budget:
	+$(modern_recursive_make) expansion-modern-autoplay-strategy-router-absent-budget \
		MODERN_CONFIG=debug MODERN_ABI=aapcs
	+$(modern_recursive_make) expansion-modern-autoplay-strategy-router-absent-budget \
		MODERN_CONFIG=release MODERN_ABI=aapcs
	+$(modern_recursive_make) expansion-modern-budget MODERN_CONFIG=debug MODERN_ABI=aapcs \
		EXPANSION_AUTOPLAY_STRATEGIES=0
	+$(modern_recursive_make) expansion-modern-budget MODERN_CONFIG=release MODERN_ABI=aapcs \
		EXPANSION_AUTOPLAY_STRATEGIES=0
	+$(modern_recursive_make) expansion-modern-autoplay-strategy-enabled-budget \
		MODERN_CONFIG=debug MODERN_ABI=aapcs
	+$(modern_recursive_make) expansion-modern-autoplay-strategy-enabled-budget \
		MODERN_CONFIG=release MODERN_ABI=aapcs
	"$(PYTHON)" "$(MODERN_AUTOPLAY_STRATEGY_BUDGET_SCRIPT)" \
		--nm "$(MODERN_NM)" \
		--absent-debug $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/absent-debug.json \
		--absent-release $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/absent-release.json \
		--disabled-debug reports/linker-budget/modern-debug.json \
		--disabled-release reports/linker-budget/modern-release.json \
		--enabled-debug $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/enabled-debug.json \
		--enabled-release $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/enabled-release.json \
		--absent-debug-elf $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/absent-debug-build/debug/aapcs/fireemblem8.elf \
		--absent-release-elf $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/absent-release-build/release/aapcs/fireemblem8.elf \
		--disabled-debug-elf build/expansion-modern/debug/aapcs/fireemblem8.elf \
		--disabled-release-elf build/expansion-modern/release/aapcs/fireemblem8.elf \
		--enabled-debug-elf $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/enabled-debug-build/debug/aapcs/fireemblem8.elf \
		--enabled-release-elf $(MODERN_AUTOPLAY_STRATEGY_BUDGET_ROOT)/enabled-release-build/release/aapcs/fireemblem8.elf \
		--output "$(MODERN_AUTOPLAY_STRATEGY_BUDGET_REPORT)"

expansion-modern-autoplay-check: expansion-modern-boot-preflight expansion-modern-rom
	@mkdir -p "$(MODERN_AUTOPLAY_RUNTIME_OUTDIR)/tmp"
	TMPDIR="$(abspath $(MODERN_AUTOPLAY_RUNTIME_OUTDIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_AUTOPLAY_RUNTIME_SCRIPT)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_AUTOPLAY_RUNTIME_OUTDIR)"

expansion-modern-autoplay-strategy-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_AUTOPLAY_STRATEGY_PROFILE_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_AUTOPLAY_STRATEGY_PROFILE_GENERATED_DIR)) \
		GENERATED_DATA_CHAPTEROBJECTIVES_SOURCE=$(MODERN_AUTOPLAY_STRATEGY_OBJECTIVES_SOURCE) \
		GENERATED_DATA_CHAPTEROBJECTIVES_CHAPTERBUNDLE_SOURCE=$(MODERN_AUTOPLAY_STRATEGY_BUNDLE_SOURCE) \
		GENERATED_DATA_CHAPTEROBJECTIVES_INVENTORY=$(MODERN_AUTOPLAY_STRATEGY_PROFILE_OBJECTIVES_INVENTORY) \
		GENERATED_DATA_AUTOPLAYSTRATEGIES_SOURCE=$(MODERN_AUTOPLAY_STRATEGY_SOURCE) \
		GENERATED_DATA_AUTOPLAYSTRATEGIES_CHAPTEROBJECTIVES_SOURCE=$(MODERN_AUTOPLAY_STRATEGY_OBJECTIVES_SOURCE) \
		GENERATED_DATA_AUTOPLAYSTRATEGIES_CHAPTERBUNDLE_SOURCE=$(MODERN_AUTOPLAY_STRATEGY_BUNDLE_SOURCE) \
		GENERATED_DATA_AUTOPLAYSTRATEGIES_INVENTORY=$(MODERN_AUTOPLAY_STRATEGY_PROFILE_STRATEGIES_INVENTORY) \
		EXPANSION_AUTOPLAY_STRATEGIES=1 \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_AUTOPLAY_STRATEGY_RUNTIME_TEST=1

expansion-modern-autoplay-strategy-disabled-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_AUTOPLAY_STRATEGY_DISABLED_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_AUTOPLAY_STRATEGY_DISABLED_GENERATED_DIR)) \
		GENERATED_DATA_CHAPTEROBJECTIVES_INVENTORY=$(MODERN_AUTOPLAY_STRATEGY_DISABLED_OBJECTIVES_INVENTORY) \
		GENERATED_DATA_AUTOPLAYSTRATEGIES_INVENTORY=$(MODERN_AUTOPLAY_STRATEGY_DISABLED_STRATEGIES_INVENTORY) \
		EXPANSION_AUTOPLAY_STRATEGIES=0 \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_AUTOPLAY_STRATEGY_RUNTIME_TEST=1

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-autoplay-strategy-runtime-check: expansion-modern-boot-preflight \
		expansion-modern-autoplay-strategy-profile-rom \
		expansion-modern-debug-probe-bundle-rom
	@mkdir -p "$(MODERN_AUTOPLAY_STRATEGY_RUNTIME_OUTDIR)/tmp"
	TMPDIR="$(abspath $(MODERN_AUTOPLAY_STRATEGY_RUNTIME_OUTDIR)/tmp)" \
		"$(PYTHON)" "$(MODERN_AUTOPLAY_STRATEGY_RUNTIME_SCRIPT)" \
		--enabled-rom "$(MODERN_AUTOPLAY_STRATEGY_PROFILE_ROM)" \
		--enabled-elf "$(MODERN_AUTOPLAY_STRATEGY_PROFILE_ELF)" \
		--disabled-rom "$(MODERN_DEBUG_PROBE_BUNDLE_ROM)" \
		--disabled-elf "$(MODERN_DEBUG_PROBE_BUNDLE_ELF)" \
		--nm "$(MODERN_NM)" \
		--out-dir "$(MODERN_AUTOPLAY_STRATEGY_RUNTIME_OUTDIR)"
else
expansion-modern-autoplay-strategy-runtime-check: \
		expansion-modern-autoplay-strategy-profile-rom
	@printf 'Modern autoplay strategy runtime check skipped: CpDecide activation is debug-calibrated for config=%s\n' \
		'$(MODERN_CONFIG)'
endif

# Issue #87 optional one-phase Charge command. The enabled build has its own
# root; the matching ordinary build is the disabled PLAYER/menu negative.
MODERN_BLUE_PHASE_DELEGATE_ROOT := $(call fe8_project_aux_root,blue-phase-delegate,build/expansion-modern-blue-phase-delegate)
MODERN_BLUE_PHASE_DELEGATE_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_BLUE_PHASE_DELEGATE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_BLUE_PHASE_DELEGATE_ROM := \
	$(MODERN_BLUE_PHASE_DELEGATE_OUTPUT_DIR)/fireemblem8.gba
MODERN_BLUE_PHASE_DELEGATE_ELF := \
	$(MODERN_BLUE_PHASE_DELEGATE_OUTPUT_DIR)/fireemblem8.elf
MODERN_BLUE_PHASE_DELEGATE_RUNTIME_SCRIPT := \
	tools/gba-playtest/run_blue_phase_delegate_checks.py
MODERN_BLUE_PHASE_DELEGATE_RUNTIME_OUTDIR := \
	$(MODERN_BLUE_PHASE_DELEGATE_OUTPUT_DIR)/runtime-check

expansion-modern-blue-phase-delegate-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_BLUE_PHASE_DELEGATE_ROOT) \
		EXPANSION_BLUE_PHASE_DELEGATE=1

expansion-modern-blue-phase-delegate-check: expansion-modern-boot-preflight \
		expansion-modern-rom \
		expansion-modern-blue-phase-delegate-profile-rom
	@mkdir -p "$(MODERN_BLUE_PHASE_DELEGATE_RUNTIME_OUTDIR)/tmp"
	TMPDIR="$(abspath $(MODERN_BLUE_PHASE_DELEGATE_RUNTIME_OUTDIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_BLUE_PHASE_DELEGATE_RUNTIME_SCRIPT)" \
		--enabled-rom "$(MODERN_BLUE_PHASE_DELEGATE_ROM)" \
		--enabled-elf "$(MODERN_BLUE_PHASE_DELEGATE_ELF)" \
		--disabled-rom "$(MODERN_ROM)" \
		--disabled-elf "$(MODERN_ELF)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_BLUE_PHASE_DELEGATE_RUNTIME_OUTDIR)"

# Issue #124 applies a turn request through the real Flag/Chapter submenu,
# then reuses #87's one-phase Charge profile to advance through an actual
# red boundary and return to a player-controlled map. The profile is needed
# only for the debug positive path; release replays the same inputs against
# the normal release ROM and proves the established debugtools probe is zero.
MODERN_DEBUGTOOLS_PHASE_CONTROL_ROOT := \
	$(call fe8_project_aux_root,debugtools-phase-control,build/expansion-modern-debugtools-phase-control)
MODERN_DEBUGTOOLS_PHASE_CONTROL_OUTPUT_DIR := \
	$(call fe8_project_output_dir,$(MODERN_DEBUGTOOLS_PHASE_CONTROL_ROOT),debug,$(MODERN_ABI))
MODERN_DEBUGTOOLS_PHASE_CONTROL_ROM := \
	$(MODERN_DEBUGTOOLS_PHASE_CONTROL_OUTPUT_DIR)/fireemblem8.gba
MODERN_DEBUGTOOLS_PHASE_CONTROL_ELF := \
	$(MODERN_DEBUGTOOLS_PHASE_CONTROL_OUTPUT_DIR)/fireemblem8.elf
MODERN_DEBUGTOOLS_PHASE_CONTROL_RUNTIME_SCRIPT := \
	tools/gba-playtest/run_debugtools_phase_control_checks.py
MODERN_DEBUGTOOLS_PHASE_CONTROL_RUNTIME_OUTDIR := \
	$(MODERN_OUTPUT_DIR)/debugtools-phase-control-runtime-check

expansion-modern-debugtools-phase-control-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=debug MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_DEBUGTOOLS_PHASE_CONTROL_ROOT) \
		EXPANSION_BLUE_PHASE_DELEGATE=1

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-debugtools-phase-control-check: expansion-modern-boot-preflight \
		expansion-modern-blue-phase-delegate-profile-rom
	@mkdir -p "$(MODERN_DEBUGTOOLS_PHASE_CONTROL_RUNTIME_OUTDIR)/tmp"
	TMPDIR="$(abspath $(MODERN_DEBUGTOOLS_PHASE_CONTROL_RUNTIME_OUTDIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_DEBUGTOOLS_PHASE_CONTROL_RUNTIME_SCRIPT)" \
		--rom "$(MODERN_BLUE_PHASE_DELEGATE_ROM)" \
		--elf "$(MODERN_BLUE_PHASE_DELEGATE_ELF)" \
		--config debug \
		--out-dir "$(MODERN_DEBUGTOOLS_PHASE_CONTROL_RUNTIME_OUTDIR)"
else
expansion-modern-debugtools-phase-control-check: expansion-modern-boot-preflight \
		expansion-modern-rom
	@mkdir -p "$(MODERN_OUTPUT_DIR)/debugtools-phase-control-runtime-check/tmp"
	TMPDIR="$(abspath $(MODERN_OUTPUT_DIR)/debugtools-phase-control-runtime-check/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_DEBUGTOOLS_PHASE_CONTROL_RUNTIME_SCRIPT)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--config release \
		--out-dir "$(MODERN_OUTPUT_DIR)/debugtools-phase-control-runtime-check"
endif

# Issue #86 bounded semantic run-until classification. This reuses the #85
# routes and telemetry while keeping fixed-frame scenarios and fingerprints
# unchanged.
MODERN_AUTOPLAY_BOUNDS_RUNTIME_SCRIPT := tools/gba-playtest/run_autoplay_bounds_checks.py
MODERN_AUTOPLAY_BOUNDS_RUNTIME_OUTDIR := $(MODERN_OUTPUT_DIR)/autoplay-bounds-runtime-check
MODERN_CHAPTER_OBJECTIVES_RUNTIME_SCRIPT := tools/gba-playtest/run_chapter_objective_checks.py
MODERN_CHAPTER_OBJECTIVES_RUNTIME_OUTDIR := $(MODERN_OUTPUT_DIR)/chapter-objectives-runtime-check
MODERN_CHAPTER_OBJECTIVES_PROFILE_ROOT := $(call fe8_project_aux_root,chapter-objectives,build/expansion-modern-chapter-objectives)
MODERN_CHAPTER_OBJECTIVES_PROFILE_OUTPUT_DIR := $(call fe8_project_output_dir,$(MODERN_CHAPTER_OBJECTIVES_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))
MODERN_CHAPTER_OBJECTIVES_PROFILE_GENERATED_DIR := \
	$(if $(filter-out default,$(FE8_PROJECT)),$(MODERN_CHAPTER_OBJECTIVES_PROFILE_OUTPUT_DIR)/generated/data,$(MODERN_CHAPTER_OBJECTIVES_PROFILE_ROOT)/generated-data)
MODERN_CHAPTER_OBJECTIVES_PROFILE_INVENTORY := \
	$(call fe8_project_aux_output_dir,$(MODERN_CHAPTER_OBJECTIVES_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/generated_data_chapterobjectives_inventory.md
MODERN_CHAPTER_OBJECTIVES_PROFILE_ROM := \
	$(MODERN_CHAPTER_OBJECTIVES_PROFILE_OUTPUT_DIR)/fireemblem8.gba
MODERN_CHAPTER_OBJECTIVES_PROFILE_ELF := \
	$(MODERN_CHAPTER_OBJECTIVES_PROFILE_OUTPUT_DIR)/fireemblem8.elf
MODERN_CHAPTER_OBJECTIVES_RUNTIME_FIXTURE := \
	scripts/generated_data/tests/fixtures/chapterobjectives/valid.json
MODERN_CHAPTER_OBJECTIVES_RUNTIME_CHAPTERBUNDLE_FIXTURE := \
	scripts/generated_data/tests/fixtures/chapterobjectives/ch2_bundle.json

CLEAN_DIRS += $(MODERN_CHAPTER_OBJECTIVES_PROFILE_ROOT)

expansion-modern-autoplay-bounds-check: expansion-modern-boot-preflight expansion-modern-rom
	@mkdir -p "$(MODERN_AUTOPLAY_BOUNDS_RUNTIME_OUTDIR)/tmp"
	TMPDIR="$(abspath $(MODERN_AUTOPLAY_BOUNDS_RUNTIME_OUTDIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_AUTOPLAY_BOUNDS_RUNTIME_SCRIPT)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--config "$(MODERN_CONFIG)" \
		--out-dir "$(MODERN_AUTOPLAY_BOUNDS_RUNTIME_OUTDIR)"

# Issue #88 accelerated-fidelity comparison. This is intentionally a
# debug-only, direct target: it runs paired profiles against one exact ROM and
# never becomes a broad visual/audio/timing scenario gate.
MODERN_AUTOPLAY_ACCELERATED_RUNTIME_SCRIPT := \
	tools/gba-playtest/run_accelerated_fidelity_checks.py
MODERN_AUTOPLAY_ACCELERATED_PROFILE_ROOT := \
	$(call fe8_project_aux_root,autoplay-accelerated-fidelity,build/expansion-modern-autoplay-accelerated-fidelity)
MODERN_AUTOPLAY_ACCELERATED_PROFILE_ROM := \
	$(call fe8_project_output_dir,$(MODERN_AUTOPLAY_ACCELERATED_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/fireemblem8.gba
MODERN_AUTOPLAY_ACCELERATED_PROFILE_ELF := \
	$(call fe8_project_output_dir,$(MODERN_AUTOPLAY_ACCELERATED_PROFILE_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/fireemblem8.elf
MODERN_AUTOPLAY_ACCELERATED_RUNTIME_OUTDIR := \
	$(MODERN_OUTPUT_DIR)/autoplay-accelerated-fidelity-check

CLEAN_DIRS += $(MODERN_AUTOPLAY_ACCELERATED_PROFILE_ROOT)

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-autoplay-accelerated-fidelity-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_AUTOPLAY_ACCELERATED_PROFILE_ROOT) \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_AUTOPLAY_EVENT_TRACE_TEST=1

expansion-modern-autoplay-accelerated-fidelity-check: \
		expansion-modern-boot-preflight \
		expansion-modern-debug-probe-bundle-rom
	@mkdir -p "$(MODERN_AUTOPLAY_ACCELERATED_RUNTIME_OUTDIR)/tmp"
	TMPDIR="$(abspath $(MODERN_AUTOPLAY_ACCELERATED_RUNTIME_OUTDIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_AUTOPLAY_ACCELERATED_RUNTIME_SCRIPT)" \
		--rom "$(MODERN_DEBUG_PROBE_BUNDLE_ROM)" \
		--elf "$(MODERN_DEBUG_PROBE_BUNDLE_ELF)" \
		--rom-commit "$(MODERN_BUILD_COMMIT)" \
		--configuration "modern-$(MODERN_CONFIG)/$(MODERN_ABI)" \
		--out-dir "$(MODERN_AUTOPLAY_ACCELERATED_RUNTIME_OUTDIR)"
else
expansion-modern-autoplay-accelerated-fidelity-check:
	@printf '%s\n' \
		"error: expansion-modern-autoplay-accelerated-fidelity-check requires MODERN_CONFIG=debug" >&2
	@exit 1
endif

expansion-modern-chapter-objectives-profile-rom: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_CHAPTER_OBJECTIVES_PROFILE_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_CHAPTER_OBJECTIVES_PROFILE_GENERATED_DIR)) \
		GENERATED_DATA_CHAPTEROBJECTIVES_INVENTORY=$(MODERN_CHAPTER_OBJECTIVES_PROFILE_INVENTORY) \
		GENERATED_DATA_CHAPTEROBJECTIVES_SOURCE=$(MODERN_CHAPTER_OBJECTIVES_RUNTIME_FIXTURE) \
		GENERATED_DATA_CHAPTEROBJECTIVES_CHAPTERBUNDLE_SOURCE=$(MODERN_CHAPTER_OBJECTIVES_RUNTIME_CHAPTERBUNDLE_FIXTURE) \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_CHAPTER_OBJECTIVES_RUNTIME_TEST=1

expansion-modern-chapter-objectives-profile-boot-check: | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-boot-check \
		MODERN_CONFIG=$(MODERN_CONFIG) MODERN_ABI=$(MODERN_ABI) \
		MODERN_BUILD_ROOT=$(MODERN_CHAPTER_OBJECTIVES_PROFILE_ROOT) \
		$(if $(filter-out default,$(FE8_PROJECT)),,GENERATED_DATA_OUT_DIR=$(MODERN_CHAPTER_OBJECTIVES_PROFILE_GENERATED_DIR)) \
		GENERATED_DATA_CHAPTEROBJECTIVES_INVENTORY=$(MODERN_CHAPTER_OBJECTIVES_PROFILE_INVENTORY) \
		GENERATED_DATA_CHAPTEROBJECTIVES_SOURCE=$(MODERN_CHAPTER_OBJECTIVES_RUNTIME_FIXTURE) \
		GENERATED_DATA_CHAPTEROBJECTIVES_CHAPTERBUNDLE_SOURCE=$(MODERN_CHAPTER_OBJECTIVES_RUNTIME_CHAPTERBUNDLE_FIXTURE) \
		MODERN_INTERNAL_TEST_DEFINES=-DFE8_CHAPTER_OBJECTIVES_RUNTIME_TEST=1

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-chapter-objectives-check: expansion-modern-boot-preflight expansion-modern-rom \
		expansion-modern-chapter-objectives-profile-rom
	@mkdir -p "$(MODERN_CHAPTER_OBJECTIVES_RUNTIME_OUTDIR)/tmp"
	TMPDIR="$(abspath $(MODERN_CHAPTER_OBJECTIVES_RUNTIME_OUTDIR)/tmp)" \
		MODERN_NM="$(MODERN_NM)" MODERN_TOOLCHAIN_ROOT="$(MODERN_TOOLCHAIN_ROOT)" \
		"$(PYTHON)" "$(MODERN_CHAPTER_OBJECTIVES_RUNTIME_SCRIPT)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--fixture-rom "$(MODERN_CHAPTER_OBJECTIVES_PROFILE_ROM)" \
		--fixture-elf "$(MODERN_CHAPTER_OBJECTIVES_PROFILE_ELF)" \
		--out-dir "$(MODERN_CHAPTER_OBJECTIVES_RUNTIME_OUTDIR)"
else
expansion-modern-chapter-objectives-check: expansion-modern-chapter-objectives-profile-boot-check
	@printf 'Modern chapter-objectives runtime check skipped: the authored Suspend -> reset -> Resume scenario is debug-calibrated; the enabled authored-data profile was built and boot-verified for config=%s\n' \
		'$(MODERN_CONFIG)'
endif

# Normal save/load runtime scenario (issue #13 closure). Reuses new-game.json's
# clean-boot SaveMenu New Game -> slot 0 write, then a real A+B+SELECT+START
# soft reset (RAM reinitialized), then the top-level SaveMenu RESTART item ->
# PostSaveMenuHandler -> ReadGameSave(0) (src/savemenu.c) -- a genuine normal
# game-save LOAD distinct from Suspend/ReadSuspendSave. Proven by the
# playthroughIdentifier/chapterModeIndex discriminants going 1 (created) -> 0
# (soft-reset cleared) -> 1 (loaded) plus before/after whole-SRAM hashes.
# Debug-only: its soft-reset input timing is debug-calibrated, exactly as
# savesuspend-resume-modern-debug.json is; release normal-save coverage is
# provided by expansion-modern-newgame-check (the WriteGameSave write path)
# and expansion-modern-savefmt-check (load classification). Needs the same
# deterministic pre-seeded CURRENT-format SRAM fixture as new-game.json.
MODERN_SAVELOAD_SCENARIO := tools/gba-playtest/scenarios/save-load.json
MODERN_SAVELOAD_FINGERPRINT := tools/gba-playtest/fingerprints/save-load-modern-debug.json

ifeq ($(MODERN_CONFIG),debug)
expansion-modern-saveload-check: expansion-modern-boot-preflight expansion-modern-rom \
		$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)
	@if [ ! -f "$(MODERN_SAVELOAD_SCENARIO)" ] || \
		[ ! -f "$(MODERN_SAVELOAD_FINGERPRINT)" ]; then \
		printf '%s\n' "error: missing save-load scenario or fingerprint" >&2; \
		printf '  scenario:    %s\n' "$(MODERN_SAVELOAD_SCENARIO)" >&2; \
		printf '  fingerprint: %s\n' "$(MODERN_SAVELOAD_FINGERPRINT)" >&2; \
		exit 1; \
	fi
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify \
		--rom "$(MODERN_ROM)" \
		--scenario "$(MODERN_SAVELOAD_SCENARIO)" \
		--sram-image "$(MODERN_DEBUGTOOLS_SRAM_FIXTURE)" \
		--expected "$(MODERN_SAVELOAD_FINGERPRINT)" \
		--policy behavior
	@printf 'Modern ROM saveload-check passed (SaveMenu RESTART -> ReadGameSave(0)): %s (config=%s abi=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)'
else
expansion-modern-saveload-check:
	@printf 'Modern ROM saveload-check skipped: the SaveMenu RESTART -> ReadGameSave(0) normal-load scenario uses a debug-calibrated soft-reset input sequence (as savesuspend-resume-modern-debug.json does) for config=%s; release normal-save coverage is provided by expansion-modern-newgame-check (write) and expansion-modern-savefmt-check (load classification) -- see reports/gba_playtest_issue13_closure.md\n' \
		'$(MODERN_CONFIG)'
endif

MODERN_BUDGET_REPORT ?= reports/linker-budget/modern-$(MODERN_CONFIG).json
MODERN_BUDGET_SCRIPT := scripts/linker_report/budget.py

# Linker budget report and drift check (issue #4 verification)
expansion-modern-budget: expansion-modern-elf
	READELF="$(MODERN_READELF)" "$(PYTHON)" "$(MODERN_BUDGET_SCRIPT)" \
		--map "$(MODERN_MAP)" \
		--elf "$(MODERN_ELF)" \
		--output "$(MODERN_BUDGET_REPORT)"

expansion-modern-budget-check: expansion-modern-elf
	READELF="$(MODERN_READELF)" "$(PYTHON)" "$(MODERN_BUDGET_SCRIPT)" \
		--map "$(MODERN_MAP)" \
		--elf "$(MODERN_ELF)" \
		--output "$(MODERN_BUDGET_REPORT)" \
		--check --validate-elf \
		--require-positive-headroom ewram \
		--require-positive-headroom iwram

# Localization-specific runtime budget rollup (issue #18 sprint 4): combines
# the real per-region headroom already computed above (real floating_end ->
# next-pinned-region free_bytes from THIS build's own .map, never a hardcoded
# 2820/3508-style constant), the source-catalog budget (build-config-
# independent string/index/glyph counts from scripts/localization/generate
# .build_budget), and real `nm`-derived EWRAM/ROM symbol sizes for the
# concrete locale-resolver + language-menu-probe module symbols. See
# scripts/linker_report/localization_budget.py's module docstring for the
# exact provenance of every field. `--check` only fails on a real map-
# reported region overflow -- it asserts no magic byte thresholds.
MODERN_LOCALIZATION_BUDGET_REPORT ?= reports/linker-budget/modern-localization-$(MODERN_CONFIG).json
MODERN_LOCALIZATION_BUDGET_SCRIPT := scripts/linker_report/localization_budget.py

expansion-modern-localization-budget: expansion-modern-elf $(MODERN_LOCALIZATION_BUDGET_JSON)
	NM="$(MODERN_NM)" "$(PYTHON)" "$(MODERN_LOCALIZATION_BUDGET_SCRIPT)" \
		--map "$(MODERN_MAP)" \
		--elf "$(MODERN_ELF)" \
		--localization-budget "$(MODERN_LOCALIZATION_BUDGET_JSON)" \
		--output "$(MODERN_LOCALIZATION_BUDGET_REPORT)"

expansion-modern-localization-budget-check: expansion-modern-elf $(MODERN_LOCALIZATION_BUDGET_JSON)
	NM="$(MODERN_NM)" "$(PYTHON)" "$(MODERN_LOCALIZATION_BUDGET_SCRIPT)" \
		--map "$(MODERN_MAP)" \
		--elf "$(MODERN_ELF)" \
		--localization-budget "$(MODERN_LOCALIZATION_BUDGET_JSON)" \
		--output "$(MODERN_LOCALIZATION_BUDGET_REPORT)" \
		--check

MODERN_SHIFTCHECK_DIR := $(MODERN_OUTPUT_DIR)/shiftcheck
MODERN_RELOCS_ELF := $(MODERN_SHIFTCHECK_DIR)/fireemblem8.relocs.elf
MODERN_OVERLAY_REPORT := $(MODERN_SHIFTCHECK_DIR)/overlay-audit.json
MODERN_RELINK_SCRIPT := scripts/shiftcheck/modern_emit_relocs.sh
MODERN_OVERLAY_SCRIPT := scripts/linker_report/overlay_audit.py
MODERN_SHIFTED_SCRIPT := scripts/shiftcheck/modern_shifted_boot.sh
MODERN_SHIFT_AMOUNT ?= 0x40000
MODERN_SHIFTED_OUTDIR := $(MODERN_SHIFTCHECK_DIR)/shift-$(MODERN_SHIFT_AMOUNT)
# Sprint 6 (issue #18 gate-order race diagnosis): expansion-modern-shifted-check
# and expansion-modern-localization-runtime-shifted-check are undeclared-order
# SIBLING prerequisites of expansion-modern-linker-check (see that target's own
# prerequisite list below) -- under `make -jN` with N>1 (exactly what
# `python3 -m scripts.upstream_port verify --jobs N` passes through per gate),
# GNU Make is free to run sibling prerequisites concurrently. Both targets
# used to pass the SAME literal $(MODERN_SHIFTED_OUTDIR) as SHIFTCHECK_OUTDIR
# to scripts/shiftcheck/modern_shifted_boot.sh, which links straight to a
# fixed "$OUTDIR/shifted.elf" path with no temp-file-plus-rename step. Two
# concurrent invocations therefore raced two `arm-none-eabi-ld` processes
# writing the same shifted.elf, producing a torn ELF and an intermittent
# "nm failed ... file format not recognized" failure inside
# expansion-modern-linker-check (reproduced locally under -j16 while
# investigating the reported intermittent modern-itemexpansion-check-debug
# gItemExpansionProbe failure -- see
# reports/itemexpansion_gate_order_race_diagnosis.md). This is the exact
# same *class* of bug as commit 92ed1b6b (a shared, non-isolated output path
# torn by concurrent sibling recipes), just on a different pair of targets --
# so it is fixed the same way that precedent used elsewhere in this file:
# give each sibling its own, non-shared output directory, instead of trying
# to serialize two otherwise-independent checks via an artificial ordering
# edge (which would only re-hide the same class of bug behind a fragile,
# easy-to-lose dependency the next time either target is touched).
MODERN_SHIFTED_OUTDIR_BOOT := $(MODERN_SHIFTED_OUTDIR)/boot-check
MODERN_SHIFTED_OUTDIR_LOCALE := $(MODERN_SHIFTED_OUTDIR)/localization-runtime-check

$(MODERN_RELOCS_ELF): $(MODERN_ELF) $(MODERN_ELF_OBJECTS_LST) \
		$(MODERN_RELINK_SCRIPT) scripts/shiftcheck/modern_toolchain.sh
	@mkdir -p "$(@D)"
	MODERN_CC="$(MODERN_CC)" \
	MODERN_LD="$(MODERN_LD)" \
	MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
	OBJECTS_LST="$(MODERN_ELF_OBJECTS_LST)" \
	BANIM_SYM="$(MODERN_ELF_BANIM_SYM)" \
	LDSCRIPT="$(MODERN_CLEAN_LDSCRIPT)" \
	ROM_SIZE_BYTES="$(MODERN_ROM_SIZE_BYTES)" \
	TEXT_SHIFT=0 \
	"$(MODERN_RELINK_SCRIPT)" "$@"

expansion-modern-relocs: $(MODERN_RELOCS_ELF)
	@printf 'Modern retained-relocation ELF ready: %s\n' "$(MODERN_RELOCS_ELF)"

expansion-modern-overlay-audit: expansion-modern-relocs
	READELF="$(MODERN_READELF)" \
	"$(PYTHON)" "$(MODERN_OVERLAY_SCRIPT)" \
		--map "$(MODERN_MAP)" \
		--elf "$(MODERN_RELOCS_ELF)" \
		--output "$(MODERN_OVERLAY_REPORT)" \
		--require-relocations
	@printf 'Modern overlay audit passed: %s\n' "$(MODERN_OVERLAY_REPORT)"

expansion-modern-shifted-check: expansion-modern-boot-preflight expansion-modern-rom
	MODERN_CC="$(MODERN_CC)" \
	MODERN_LD="$(MODERN_LD)" \
	MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
	MODERN_NM="$(MODERN_NM)" \
	MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
	SHIFTCHECK_OUTDIR="$(MODERN_SHIFTED_OUTDIR_BOOT)" \
	SHIFTCHECK_OBJECTS_LST="$(MODERN_ELF_OBJECTS_LST)" \
	SHIFTCHECK_BANIM_SYM="$(MODERN_ELF_BANIM_SYM)" \
	SHIFTCHECK_LDSCRIPT="$(MODERN_CLEAN_LDSCRIPT)" \
	SHIFTCHECK_BASE_ELF="$(MODERN_ELF)" \
	SHIFTCHECK_ROM_SIZE_BYTES="$(MODERN_ROM_SIZE_BYTES)" \
	SHIFTCHECK_ROM_SIZE="$(MODERN_ROM_SIZE)" \
	SHIFTCHECK_PAD_TO="$(MODERN_PAD_TO)" \
	SHIFTCHECK_BOOT_EXPECTED="$(MODERN_BOOT_FINGERPRINT)" \
	SHIFTCHECK_TITLE_EXPECTED="$(MODERN_TITLE_FINGERPRINT)" \
	"$(MODERN_SHIFTED_SCRIPT)" "$(MODERN_SHIFT_AMOUNT)"


# --- Issue #18 sprint 4: semantic locale runtime scenarios -----------------
# Real libmGBA captures proving locale-selection/persistence/settings/
# corrupt-prefs-safety milestones are actually reached at runtime -- never
# just host-structure or frame-replay self-assertions. Every scenario here
# was captured against a real built ROM + a byte-exact synthetic SRAM
# fixture (tools/gba-playtest/tests/locale_prefs_fixture.py /
# sram_fixture.py), verified via gba_playtest.py's own inline-expectation
# and fingerprint-equality checks (never hand-written fingerprint JSON).
MODERN_LOCALE_SCEN := tools/gba-playtest/scenarios
MODERN_LOCALE_FP := tools/gba-playtest/fingerprints
MODERN_LOCALE_FIXTURE_DIR := $(MODERN_OUTPUT_DIR)/locale-fixtures
MODERN_LOCALE_PREFS_FIXTURE_PY := tools/gba-playtest/tests/locale_prefs_fixture.py
MODERN_LOCALE_SRAM_FIXTURE_PY := tools/gba-playtest/tests/sram_fixture.py
MODERN_SAVE_FORMAT_TOOL_PY := scripts/modernize/save_format_tool.py
MODERN_EXPANSION_CONFIG_PY := scripts/modernize/expansion_config.py

# Issue #18 sprint 6 verifier-blocker fix: every fixture below is
# regenerated from config.mk (via save_format_tool.py's
# build_current_expansion_save_meta()/resolve_*() helpers) at *this*
# invocation's own live state, never a stale cached .sav left over from a
# previous config.mk/generator-script revision -- these real prerequisites
# (rather than none) are what make that true instead of merely asserted:
# without them, a change to config.mk or either generator script left an
# already-built build/ tree's *.sav byte-for-byte stale, silently
# reproducing whatever fixture the *previous* revision would have built.
# (The remaining source of non-determinism -- ExpansionSaveMeta.
# buildCommitShort's dependence on live `git rev-parse HEAD` -- is fixed
# directly in locale_prefs_fixture.py itself: see its own docstring and
# _freeze_diagnostic_build_commit().)
MODERN_LOCALE_FIXTURE_DEPS := \
	$(MODERN_LOCALE_PREFS_FIXTURE_PY) \
	$(MODERN_LOCALE_SRAM_FIXTURE_PY) \
	$(MODERN_SAVE_FORMAT_TOOL_PY) \
	$(MODERN_EXPANSION_CONFIG_PY) \
	config.mk

$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav: $(MODERN_LOCALE_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_LOCALE_SRAM_FIXTURE_PY)" write-state SAVE_COMPAT_EMPTY "$@"

$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav: $(MODERN_LOCALE_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_LOCALE_PREFS_FIXTURE_PY)" EXPANSION_USER_PREFS_UNSET "$@"

$(MODERN_LOCALE_FIXTURE_DIR)/corrupt.sav: $(MODERN_LOCALE_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_LOCALE_PREFS_FIXTURE_PY)" EXPANSION_USER_PREFS_CORRUPT "$@"

$(MODERN_LOCALE_FIXTURE_DIR)/unknown.sav: $(MODERN_LOCALE_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_LOCALE_PREFS_FIXTURE_PY)" EXPANSION_USER_PREFS_UNKNOWN_LOCALE "$@"

$(MODERN_LOCALE_FIXTURE_DIR)/disabled_on_default.sav: $(MODERN_LOCALE_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_LOCALE_PREFS_FIXTURE_PY)" EXPANSION_USER_PREFS_DISABLED_LOCALE "$@" \
		--disabled-locale-id 7

# Issue #18 sprint 7: a second disabled-locale fixture for the multi-locale
# (en, qps-ploc) repair-matrix scenarios below. disabled_on_default.sav
# above uses localeId=7 (qps-ploc) because the *single*-locale default
# build only enables en, making qps-ploc the supported-but-not-enabled id
# for THAT build; the multi-locale build enables both en and qps-ploc, so
# qps-ploc is no longer disabled there -- this fixture instead uses
# localeId=1 (EXPANSION_LOCALE_JA, include/expansion_locale.h), a real,
# in-range, ExpansionLocale_IsSupported()-true id that is genuinely not
# enabled by EXPANSION_ENABLED_LOCALES=en,qps-ploc.
$(MODERN_LOCALE_FIXTURE_DIR)/disabled_on_multi.sav: $(MODERN_LOCALE_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_LOCALE_PREFS_FIXTURE_PY)" EXPANSION_USER_PREFS_DISABLED_LOCALE "$@" \
		--disabled-locale-id 1

# Issue #18 sprint 6 (runtime blocker fix): a real "already
# first-start-selected + persisted" fixture -- state VALID, locale en --
# needed by locale-settings-real-navigation-multi-modern-debug once blank
# SRAM on a multi-locale build correctly shows the first-start selector
# (see the blank-sram-selector-multi scenario above): that settings-
# submenu-reachability scenario's own real debugtools-hotkey boot recipe
# assumes it starts from an already-past-first-boot state (its point is
# Options -> Configuration -> Language row reachability, not first-start
# prompt reachability, which the blank-sram-selector-multi scenario
# already covers on its own), so it must no longer rely on blank SRAM's
# now-correctly-different (selector-shown) behavior to reach that state.
$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav: $(MODERN_LOCALE_FIXTURE_DEPS)
	@mkdir -p "$(@D)"
	"$(PYTHON)" "$(MODERN_LOCALE_PREFS_FIXTURE_PY)" valid-explicit "$@" --locale-id 0

# 1. Blank SRAM + single-locale default build: auto-stamp path never shows
#    the selector; unset (never-saved) prefs on that same build auto-selects
#    the sole enabled locale with no visible selector either.
expansion-modern-localization-runtime-debug-check: expansion-modern-boot-preflight \
		expansion-modern-rom \
		$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav
ifeq ($(MODERN_CONFIG),debug)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-blank-sram-no-selector-default-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-blank-sram-no-selector-default-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-auto-select-single-locale-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-auto-select-single-locale-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	@printf 'Modern ROM localization-runtime debug-check passed (blank-sram + auto-select): %s\n' "$(MODERN_ROM)"
else
	@printf 'Modern ROM localization-runtime debug-check skipped for config=%s (debug-only boot-timing calibration)\n' '$(MODERN_CONFIG)'
endif

# 2. Same milestones, release build (different EWRAM probe-symbol layout,
#    same SKIP_HS boot-timing recipe -- both captured for real, separately).
expansion-modern-localization-runtime-release-check: expansion-modern-boot-preflight \
		expansion-modern-rom \
		$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav
ifeq ($(MODERN_CONFIG),release)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-blank-sram-no-selector-default-modern-release.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-blank-sram-no-selector-default-modern-release.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-auto-select-single-locale-modern-release.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-auto-select-single-locale-modern-release.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-settings-inline-single-modern-release.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-settings-inline-single-modern-release.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav" --policy behavior
	@printf 'Modern ROM localization-runtime release-check passed (blank-sram + auto-select + inline settings): %s\n' "$(MODERN_ROM)"
else
	@printf 'Modern ROM localization-runtime release-check skipped for config=%s (release-only)\n' '$(MODERN_CONFIG)'
endif

# 3. Multi-locale (en + qps-ploc) build: issue #18 sprint 6 fixed a runtime
#    blocker where blank SRAM never showed the selector here (silently
#    auto-stamping a syntactically VALID ExpansionUserPrefs record via
#    BuildCurrentExpansionSaveMeta() regardless of enabled-locale count --
#    see src/bmsave-lib.c and locale-blank-sram-selector-multi-modern-
#    {debug,release}.json, which SUPERSEDE the pre-fix locale-blank-sram-
#    no-selector-multi-modern-{debug,release} pair that encoded that bug
#    as 'expected' and have been deleted); blank SRAM now correctly shows
#    the selector (active=1, needsPreferenceRepair=1) exactly like real
#    unset prefs does, and DOWN+A picks qps-ploc there -- proving the
#    EWRAM SetCurrent/GetCurrent round-trip fixed in an earlier sprint
#    actually works.
#    Uses its own build root + EXPANSION_ENABLED_LOCALES override so it
#    never disturbs the default single-locale $(MODERN_ROM) above.
#
#    Issue #18 sprint 5: derived from $(MODERN_BUILD_ROOT) (a "-multi"
#    sibling) rather than a hardcoded "build/expansion-modern-multi"
#    literal, so a caller that overrides MODERN_BUILD_ROOT (e.g. an
#    isolated/hermetic regression test -- see
#    scripts/modernize/tests/test_modern_localization_header_bootstrap.py's
#    ModernLocalizationMultiCheckColdCleanTests) gets its own equally
#    isolated multi-locale build root instead of always falling through to
#    the real repository-tracked default path regardless of the caller's
#    own override. The default value (MODERN_BUILD_ROOT's own default,
#    "build/expansion-modern") still resolves to exactly
#    "build/expansion-modern-multi" as before, so no real invocation's
#    on-disk output path actually changes.
MODERN_LOCALE_MULTI_BUILD_ROOT := $(call fe8_project_aux_root,multi,$(MODERN_BUILD_ROOT)-multi)
MODERN_LOCALE_MULTI_ROM := $(call fe8_project_output_dir,$(MODERN_LOCALE_MULTI_BUILD_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/fireemblem8.gba
MODERN_LOCALE_MULTI_ELF := $(call fe8_project_output_dir,$(MODERN_LOCALE_MULTI_BUILD_ROOT),$(MODERN_CONFIG),$(MODERN_ABI))/fireemblem8.elf

expansion-modern-localization-runtime-multi-check: expansion-modern-boot-preflight \
		$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/corrupt.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/unknown.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/disabled_on_multi.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav | $(MODERN_LINKER_CHECK_ROM_WARMUP)
	+$(modern_recursive_make) expansion-modern-rom MODERN_CONFIG=$(MODERN_CONFIG) \
		MODERN_BUILD_ROOT=$(MODERN_LOCALE_MULTI_BUILD_ROOT) \
		EXPANSION_ENABLED_LOCALES=en,qps-ploc EXPANSION_PSEUDO_LOCALE=1
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-blank-sram-selector-multi-modern-$(MODERN_CONFIG).json" \
		--expected "$(MODERN_LOCALE_FP)/locale-blank-sram-selector-multi-modern-$(MODERN_CONFIG).json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav" --policy behavior
	# Issue #18 sprint 7: real multi-locale prompt/choose-default REPAIR
	# matrix (4 ExpansionUserPrefs sub-states that require a re-prompt x
	# both configs = 8 real scenarios, mandatory for every config -- never
	# gated to debug-only, unlike the single-locale AUTO_SELECT-collapsed
	# no-wipe checks in expansion-modern-localization-runtime-prefs-check
	# below, which this section does not replace/skip). Each scenario
	# shows the real blocking selector (never AUTO_SELECT -- this build
	# enables 2 locales), navigates it, explicitly confirms the English
	# row, proves the whole-SRAM-minus-prefs-record hash is unchanged, and
	# proves persistence + re-prompt suppression across a real
	# A+B+SELECT+START soft reset. See tools/gba-playtest/scenarios/
	# locale-repair-*-multi-modern-*.json and docs/localization.md.
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-repair-unset-multi-modern-$(MODERN_CONFIG).json" \
		--expected "$(MODERN_LOCALE_FP)/locale-repair-unset-multi-modern-$(MODERN_CONFIG).json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-repair-corrupt-multi-modern-$(MODERN_CONFIG).json" \
		--expected "$(MODERN_LOCALE_FP)/locale-repair-corrupt-multi-modern-$(MODERN_CONFIG).json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/corrupt.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-repair-unknown-multi-modern-$(MODERN_CONFIG).json" \
		--expected "$(MODERN_LOCALE_FP)/locale-repair-unknown-multi-modern-$(MODERN_CONFIG).json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unknown.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-repair-disabled-multi-modern-$(MODERN_CONFIG).json" \
		--expected "$(MODERN_LOCALE_FP)/locale-repair-disabled-multi-modern-$(MODERN_CONFIG).json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/disabled_on_multi.sav" --policy behavior
ifeq ($(MODERN_CONFIG),debug)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-selector-multi-switch-qps-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-selector-multi-switch-qps-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-settings-real-navigation-multi-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-settings-real-navigation-multi-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_MULTI_ROM)" \
		--elf "$(MODERN_LOCALE_MULTI_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-softreset-persistence-multi-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-softreset-persistence-multi-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
endif
	@printf 'Modern ROM localization-runtime multi-check passed (config=%s): %s\n' '$(MODERN_CONFIG)' "$(MODERN_LOCALE_MULTI_ROM)"

# 4. Production CJK matrix: all four named profiles first pass the exact
#    product map/ELF headroom gate above. The trilingual profile then runs
#    captured first-start Japanese/Chinese choices, inline Config switching
#    across all three real locales, and Simplified Chinese persistence across
#    a real soft reset.
MODERN_LOCALE_CJK_ROM := \
	$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_ROOT)/$(MODERN_CONFIG)/$(MODERN_ABI)/fireemblem8.gba
MODERN_LOCALE_CJK_ELF := \
	$(MODERN_LOCALE_PROFILE_EN_JA_ZH_HANS_ROOT)/$(MODERN_CONFIG)/$(MODERN_ABI)/fireemblem8.elf

expansion-modern-localization-runtime-cjk-check: expansion-modern-boot-preflight \
		expansion-modern-localization-profile-headroom-check \
		$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav
ifeq ($(MODERN_CONFIG),debug)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_CJK_ROM)" \
		--elf "$(MODERN_LOCALE_CJK_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-cjk-first-start-ja-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-cjk-first-start-ja-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_CJK_ROM)" \
		--elf "$(MODERN_LOCALE_CJK_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-cjk-first-start-zh-hans-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-cjk-first-start-zh-hans-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_CJK_ROM)" \
		--elf "$(MODERN_LOCALE_CJK_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-cjk-settings-inline-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-cjk-settings-inline-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_CJK_ROM)" \
		--elf "$(MODERN_LOCALE_CJK_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-cjk-softreset-persistence-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-cjk-softreset-persistence-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	@printf 'Modern ROM localization-runtime CJK check passed: %s\n' "$(MODERN_LOCALE_CJK_ROM)"
else
	@printf 'Modern ROM localization-runtime CJK check skipped for config=%s (debug fingerprints only)\n' '$(MODERN_CONFIG)'
endif

# 5. Production European profile: fresh preferences show all five rows and
#    a real DOWN+A selection persists French (stable locale id 3). A second
#    deterministic route starts from explicit English preferences, opens the
#    virtual More row, selects Italian, closes the submenu, and proves the
#    parent Configuration screen redrew with the persisted locale.
MODERN_LOCALE_EU_ROM := \
	$(MODERN_LOCALE_PROFILE_EN_EU_ROOT)/$(MODERN_CONFIG)/$(MODERN_ABI)/fireemblem8.gba
MODERN_LOCALE_EU_ELF := \
	$(MODERN_LOCALE_PROFILE_EN_EU_ROOT)/$(MODERN_CONFIG)/$(MODERN_ABI)/fireemblem8.elf

expansion-modern-localization-runtime-eu-check: expansion-modern-boot-preflight \
		expansion-modern-localization-profile-en-fr-de-es-it \
		$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav
ifeq ($(MODERN_CONFIG),debug)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_LOCALE_EU_ROM)" \
		--elf "$(MODERN_LOCALE_EU_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-eu-first-start-fr-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-eu-first-start-fr-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --nm "$(MODERN_NM)" --rom "$(MODERN_LOCALE_EU_ROM)" \
		--elf "$(MODERN_LOCALE_EU_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-settings-more-eu-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-settings-more-eu-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/valid_explicit_en.sav" --policy behavior
	@printf 'Modern ROM localization-runtime EU check passed: %s\n' "$(MODERN_LOCALE_EU_ROM)"
else
	@printf 'Modern ROM localization-runtime EU check skipped for config=%s (debug fingerprint only)\n' '$(MODERN_CONFIG)'
endif

# 6. Corrupt/unknown-locale/disabled-locale ExpansionUserPrefs sub-states
#    all re-prompt (collapsing to AUTO_SELECT on this single-locale
#    default build, debug-only boot-timing calibration) and provably
#    never wipe SRAM outside (a) the 12-byte prefs record itself and (b)
#    the pre-existing, locale-unrelated vanilla SoundRoomSaveData struct
#    (include/bmsave.h) that ordinary boot-time bookkeeping legitimately
#    rewrites on every boot regardless of prefs state (see reports/
#    issue18_localization_closure.md). Issue #18 sprint 7: this single-
#    locale/AUTO_SELECT check is a real, honestly-named scenario in its
#    own right (a single-enabled-locale build genuinely collapses to
#    AUTO_SELECT -- that is not a gap), but it is NOT a substitute for the
#    real multi-locale PROMPT/choose-default repair matrix -- see the 8
#    locale-repair-*-multi-modern-{debug,release}.json scenarios wired
#    into expansion-modern-localization-runtime-multi-check above, which
#    close that previously-missing coverage for both configs.
expansion-modern-localization-runtime-prefs-check: expansion-modern-boot-preflight \
		expansion-modern-rom \
		$(MODERN_LOCALE_FIXTURE_DIR)/corrupt.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/unknown.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/disabled_on_default.sav
ifeq ($(MODERN_CONFIG),debug)
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-prefs-corrupt-no-wipe-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-prefs-corrupt-no-wipe-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/corrupt.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-prefs-unknown-locale-no-wipe-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-prefs-unknown-locale-no-wipe-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/unknown.sav" --policy behavior
	"$(PYTHON)" "$(MODERN_PLAYTEST)" verify --rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--scenario "$(MODERN_LOCALE_SCEN)/locale-prefs-disabled-locale-no-wipe-modern-debug.json" \
		--expected "$(MODERN_LOCALE_FP)/locale-prefs-disabled-locale-no-wipe-modern-debug.json" \
		--sram-image "$(MODERN_LOCALE_FIXTURE_DIR)/disabled_on_default.sav" --policy behavior
	@printf 'Modern ROM localization-runtime prefs-check passed (corrupt/unknown/disabled no-wipe): %s\n' "$(MODERN_ROM)"
else
	@printf 'Modern ROM localization-runtime prefs-check skipped for config=%s (debug-only boot-timing calibration)\n' '$(MODERN_CONFIG)'
endif

# 6. Locale prefs must not regress ordinary normal save/load and
#    suspend/resume behavior -- reruns the existing (unmodified) issue #13
#    save-path gates as-is; this is a regression check, not a new scenario.
expansion-modern-localization-runtime-save-check: expansion-modern-saveload-check \
		expansion-modern-savefmt-check
	@printf 'Modern ROM localization-runtime save-check passed (normal save/load + suspend/resume unaffected, config=%s)\n' '$(MODERN_CONFIG)'

# 7. Shifted ROM layout (P9-A __text_shift regression class): locale
#    resolver/selector probes must behave identically after the whole ROM
#    is relocated. The same symbolic scenarios/fingerprints are reused, but
#    modern_shifted_boot.sh binds them from shifted.elf itself.
expansion-modern-localization-runtime-shifted-check: expansion-modern-boot-preflight \
		expansion-modern-rom \
		$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav \
		$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav
ifeq ($(MODERN_CONFIG),debug)
	MODERN_CC="$(MODERN_CC)" MODERN_LD="$(MODERN_LD)" MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
	MODERN_NM="$(MODERN_NM)" MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
	SHIFTCHECK_OUTDIR="$(MODERN_SHIFTED_OUTDIR_LOCALE)" SHIFTCHECK_OBJECTS_LST="$(MODERN_ELF_OBJECTS_LST)" \
	SHIFTCHECK_BANIM_SYM="$(MODERN_ELF_BANIM_SYM)" SHIFTCHECK_LDSCRIPT="$(MODERN_CLEAN_LDSCRIPT)" \
	SHIFTCHECK_BASE_ELF="$(MODERN_ELF)" SHIFTCHECK_ROM_SIZE_BYTES="$(MODERN_ROM_SIZE_BYTES)" \
	SHIFTCHECK_ROM_SIZE="$(MODERN_ROM_SIZE)" SHIFTCHECK_PAD_TO="$(MODERN_PAD_TO)" \
	SHIFTCHECK_SRAM_IMAGE="$(MODERN_LOCALE_FIXTURE_DIR)/blank.sav" \
	SHIFTCHECK_SCENARIO="$(MODERN_LOCALE_SCEN)/locale-blank-sram-no-selector-default-modern-debug.json" \
	SHIFTCHECK_EXPECTED="$(MODERN_LOCALE_FP)/locale-blank-sram-no-selector-default-modern-debug.json" \
		"$(MODERN_SHIFTED_SCRIPT)" "$(MODERN_SHIFT_AMOUNT)"
	MODERN_CC="$(MODERN_CC)" MODERN_LD="$(MODERN_LD)" MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
	MODERN_NM="$(MODERN_NM)" MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
	SHIFTCHECK_OUTDIR="$(MODERN_SHIFTED_OUTDIR_LOCALE)" SHIFTCHECK_OBJECTS_LST="$(MODERN_ELF_OBJECTS_LST)" \
	SHIFTCHECK_BANIM_SYM="$(MODERN_ELF_BANIM_SYM)" SHIFTCHECK_LDSCRIPT="$(MODERN_CLEAN_LDSCRIPT)" \
	SHIFTCHECK_BASE_ELF="$(MODERN_ELF)" SHIFTCHECK_ROM_SIZE_BYTES="$(MODERN_ROM_SIZE_BYTES)" \
	SHIFTCHECK_ROM_SIZE="$(MODERN_ROM_SIZE)" SHIFTCHECK_PAD_TO="$(MODERN_PAD_TO)" \
	SHIFTCHECK_SRAM_IMAGE="$(MODERN_LOCALE_FIXTURE_DIR)/unset.sav" \
	SHIFTCHECK_SCENARIO="$(MODERN_LOCALE_SCEN)/locale-auto-select-single-locale-modern-debug.json" \
	SHIFTCHECK_EXPECTED="$(MODERN_LOCALE_FP)/locale-auto-select-single-locale-modern-debug.json" \
		"$(MODERN_SHIFTED_SCRIPT)" "$(MODERN_SHIFT_AMOUNT)"
	@printf 'Modern ROM localization-runtime shifted-check passed (locale resolver/selector probes unaffected by __text_shift), shifted output: %s\n' "$(MODERN_SHIFTED_OUTDIR_LOCALE)"
else
	@printf 'Modern ROM localization-runtime shifted-check skipped for config=%s (debug-only boot-timing calibration, matches expansion-modern-shifted-check)\n' '$(MODERN_CONFIG)'
endif

.PHONY: \
	expansion-modern-localization-budget \
	expansion-modern-localization-budget-check \
	expansion-modern-localization-runtime-debug-check \
	expansion-modern-localization-runtime-release-check \
	expansion-modern-localization-runtime-multi-check \
	expansion-modern-localization-runtime-cjk-check \
	expansion-modern-localization-runtime-eu-check \
	expansion-modern-localization-runtime-prefs-check \
	expansion-modern-localization-runtime-save-check \
	expansion-modern-localization-runtime-shifted-check
# ---------------------------------------------------------------------------
# Issue #10: opt-in runtime item-ID-expansion probe
# ---------------------------------------------------------------------------
# Runs the real, booted expansion ROM and asserts what its own production
# paths recorded for the expanded item ID: the runtime GetItemData() record,
# the event engine's EV_CMD_GIVEITEM decoder placing it in a real unit
# inventory, the item menu/stat-screen draw, and the MultiArena/link, game
# save and suspend/resume roundtrips -- with the legacy 0xCD and empty
# (0x0000) item values unchanged next to it.
#
# Requires a probe build: FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1.
# The probe's EWRAM address is resolved from the linked ELF at check time,
# so this gate pins no ROM layout and needs no committed frame oracle.
#
# MODERN_CONFIG=release runs the boot-reachable stage set: a modern release
# ROM does not reach a battle map in this headless harness at all (a plain
# release ROM with no probe code, driven through the ordinary New Game route
# with full navigation input, stalls on the world map exactly the same way),
# so the map-dependent stages are proven against the debug configuration.
# See docs/id_space.md, "Runtime probe".
#
# Issue #6 (Sprint 2) rides this SAME gate and this SAME single ROM build
# rather than adding a second harness or a second ROM: when the caller also
# supplies the bundled-content profile (EXPANSION_STARTER_CONTENT=1, which
# itself requires EXPANSION_MECHANICS_HOOKS=1, plus EXPANSION_MECHANICS_SAMPLE=1
# so both the content mechanic and the pre-existing content-free sample are
# registered), the runner additionally asserts the authored content record's
# original name/description/uses/type/attributes/icon and the content
# mechanic's bounded, item-gated bonus. Requiring them here (instead of
# silently skipping) keeps the gate's contract explicit and its ROM one build.
MODERN_ITEMEXPANSION_SCRIPT := tools/gba-playtest/run_item_expansion_checks.py
MODERN_ITEMEXPANSION_DIR := $(MODERN_OUTPUT_DIR)/itemexpansion
MODERN_ITEMEXPANSION_STAGES := $(if $(filter release,$(MODERN_CONFIG)),boot,all)
MODERN_ITEMEXPANSION_ACTIVE_HEADER := $(GENERATED_DATA_ACTIVE_HEADER)

expansion-modern-itemexpansion-check: expansion-modern-rom
	@if [ "$(FE8_EXPANSION_ITEMTEST)" != "1" ] || [ -z "$(FE8_ITEM_ID_CAP)" ]; then \
		printf 'error: %s needs a probe build\n' 'expansion-modern-itemexpansion-check' >&2; \
		printf '  run: FE8_ITEM_ID_CAP=0xCE FE8_EXPANSION_ITEMTEST=1 make %s MODERN_CONFIG=%s MODERN_ABI=%s EXPANSION_STARTER_CONTENT=1 EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1\n' \
			'expansion-modern-itemexpansion-check' '$(MODERN_CONFIG)' '$(MODERN_ABI)' >&2; \
		exit 1; \
	fi
	@if [ "$(EXPANSION_STARTER_CONTENT)" = "1" ] && \
		{ [ "$(EXPANSION_MECHANICS_HOOKS)" != "1" ] || [ "$(EXPANSION_MECHANICS_SAMPLE)" != "1" ]; }; then \
		printf 'error: %s with EXPANSION_STARTER_CONTENT=1 needs the full content profile\n' \
			'expansion-modern-itemexpansion-check' >&2; \
		printf '  add: EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1\n' >&2; \
		exit 1; \
	fi
	NM="$(MODERN_NM)" "$(PYTHON)" "$(MODERN_ITEMEXPANSION_SCRIPT)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--config "$(MODERN_CONFIG)" \
		--cap "$(FE8_ITEM_ID_CAP)" \
		--content "$(EXPANSION_STARTER_CONTENT)" \
		--active-header "$(MODERN_ITEMEXPANSION_ACTIVE_HEADER)" \
		--require-stages "$(MODERN_ITEMEXPANSION_STAGES)" \
		--out-dir "$(MODERN_ITEMEXPANSION_DIR)"
	@printf 'Modern ROM item-expansion runtime check passed: %s (config=%s abi=%s cap=%s stages=%s content=%s)\n' \
		"$(MODERN_ROM)" '$(MODERN_CONFIG)' '$(MODERN_ABI)' '$(FE8_ITEM_ID_CAP)' '$(MODERN_ITEMEXPANSION_STAGES)' '$(EXPANSION_STARTER_CONTENT)'

# Issue #77 isolated battle-spell lifecycle probe. The caller supplies a
# dedicated MODERN_BUILD_ROOT so production outputs are never reused and
# enables the test-only harness explicitly. The ROM bypasses StartGame and
# chapter scripts, creates bounded Anim fixtures, and calls the public
# StartSpellAnimation dispatch before exposing scalar state to libmGBA.
MODERN_CUSTOM_SPELL_TEST_SCRIPT := tools/gba-playtest/run_custom_spell_effect_checks.py
MODERN_CUSTOM_SPELL_TEST_DIR := $(MODERN_OUTPUT_DIR)/custom-spell-test

expansion-modern-custom-spell-check: expansion-modern-rom
	@if [ "$(FE8_EXPANSION_CUSTOM_SPELL_TEST)" != "1" ]; then \
		printf 'error: %s needs FE8_EXPANSION_CUSTOM_SPELL_TEST=1\n' \
			'expansion-modern-custom-spell-check' >&2; \
		exit 1; \
	fi
	NM="$(MODERN_NM)" "$(PYTHON)" "$(MODERN_CUSTOM_SPELL_TEST_SCRIPT)" \
		--rom "$(MODERN_ROM)" \
		--elf "$(MODERN_ELF)" \
		--config "$(MODERN_CONFIG)" \
		--enabled "$(EXPANSION_CUSTOM_SPELL_EFFECTS)" \
		--out-dir "$(MODERN_CUSTOM_SPELL_TEST_DIR)"

.PHONY: expansion-modern-review-arm-check
expansion-modern-review-arm-check: expansion-modern-toolchain-check
	MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" MODERN_SIZE="$(MODERN_SIZE)" \
		"$(PYTHON)" -m unittest scripts.workflow_pilot.tests.arm_review_subjects -v

expansion-modern-native-project-shard-1-check: | expansion-modern-boot-check
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_catalog_tracks_selected_raw_font_assets_for_direct_and_parent_goals \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_default_catalog_header_aliases_resolve_cjk_locales -v

expansion-modern-native-project-shard-2-check: | expansion-modern-boot-check
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_selected_translation_and_mapping_use_the_real_engine_root \
		scripts.localization.game_catalog.tests.test_modern_integration.ModernGameLocalizationIntegrationTests.test_modern_generation_passes_the_selected_catalog_profile \
		scripts.fonttools.cjk.tests.test_grado_fonts.GradoCjkFontNativeTests -v

expansion-modern-native-project-shard-3-check: | expansion-modern-boot-check
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_text_metrics_read_selected_private_font_objects \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_warm_presplit_dependencies_use_rebuilt_font_metrics \
		scripts.localization.game_catalog.tests.test_build_fixture.FixtureBuildTests.test_generated_cjk_storage_has_one_measured_native_owner \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionRomTests \
		scripts.localization.game_catalog.tests.test_grado_narrative_bindings.GradoNarrativeNativeTests -v

expansion-modern-native-project-shard-4-check: | expansion-modern-boot-check
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_text_context_records_actual_recipes_without_catalog \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_context_keeps_implicit_makefile_with_preloaded_input \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_context_captures_target_specific_native_tools \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_data_dependencies_follow_target_specific_tools \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_public_build_entrypoints_capture_only_c_without_execution \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_cleanup_does_not_import_the_catalog_migrator \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_english_object_does_not_force_declarations \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_payload_preserves_selected_declarations_on_source_mismatch \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_cjk_fonts_bootstrap_without_payload_generation \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_selected_regional_metrics_and_cross_slot_relocations_are_native \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_selected_code_is_compiled_in_the_original_logical_object_slot \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_selected_english_source_generates_and_compiles_its_own_message_header \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_selected_font_binary_is_preprocessed_and_compiled_in_its_existing_slot \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_modern_project_link_preparation_builds_real_shared_assembly \
		scripts.localization.game_catalog.tests.runtime.initial_cache_native -v

ifeq ($(MODERN_CONFIG),debug)
MODERN_LINKER_CHECK_ACCELERATED_FIDELITY := \
		expansion-modern-autoplay-accelerated-fidelity-check
MODERN_LINKER_CHECK_NATIVE_PROJECT_SHARDS := \
		expansion-modern-native-project-shard-1-check \
		expansion-modern-native-project-shard-2-check \
		expansion-modern-native-project-shard-3-check \
		expansion-modern-native-project-shard-4-check
else
MODERN_LINKER_CHECK_ACCELERATED_FIDELITY :=
MODERN_LINKER_CHECK_NATIVE_PROJECT_SHARDS :=
endif

expansion-modern-linker-check: expansion-modern-review-arm-check \
		expansion-modern-budget-check \
		expansion-modern-overlay-audit \
		expansion-modern-autoplay-check \
		expansion-modern-autoplay-bounds-check \
		expansion-modern-chapter-objectives-check \
		expansion-modern-autoplay-strategy-runtime-check \
		$(MODERN_LINKER_CHECK_ACCELERATED_FIDELITY) \
		expansion-modern-blue-phase-delegate-check \
		expansion-modern-starter-runtime-check \
		expansion-modern-boot-check \
		$(MODERN_LINKER_CHECK_NATIVE_PROJECT_SHARDS) \
		expansion-modern-title-check \
		expansion-modern-debugtools-check \
		expansion-modern-debugtools-timer-check \
		expansion-modern-debugtools-map-check \
		expansion-modern-debugtools-music-check \
		expansion-modern-debugtools-face-check \
		expansion-modern-debugtools-win-check \
		expansion-modern-debugtools-tools-check \
		expansion-modern-debug-save-fixture-check \
		expansion-modern-debugtools-phase-control-check \
		expansion-modern-debugtools-diagnostics-check \
		expansion-modern-debugtools-prep-check \
		expansion-modern-debugtools-ch4prep-check \
		expansion-modern-newgame-check \
		expansion-modern-combat-check \
		expansion-modern-saveload-check \
		expansion-modern-hq-mixer-check \
		expansion-modern-flashcart-check \
		expansion-modern-unit-stat-debug-menu-check \
		expansion-modern-story-autoplay-check \
		expansion-modern-udf-check \
		expansion-modern-savefmt-check \
		expansion-modern-shifted-check \
		expansion-modern-localization-budget-check \
		expansion-modern-localization-runtime-debug-check \
		expansion-modern-localization-runtime-release-check \
		expansion-modern-localization-runtime-multi-check \
		expansion-modern-localization-runtime-cjk-check \
		expansion-modern-localization-runtime-prefs-check \
		expansion-modern-localization-runtime-save-check \
		expansion-modern-localization-runtime-shifted-check
ifeq ($(MODERN_CONFIG),debug)
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest \
		scripts.modernize.tests.test_expansion_config.BluePhaseDelegateFlagTests \
		scripts.modernize.tests.test_expansion_config.ProjectSelectionIdentityTests.test_native_parallel_capture_reads_only_complete_dependency_products -v
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		FE8_REQUIRE_ARM_CC=1 \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest \
		tools.gba-playtest.tests.test_village_visit_closure -v
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest discover \
		-s tools/gba-playtest/tests -p 'test_grado_*_native.py' -v
	env -u MAKEFLAGS -u MFLAGS -u MAKEOVERRIDES -u MAKELEVEL \
		-u GBA_PLAYTEST_HOST_ONLY \
		MODERN_CC="$(MODERN_CC)" MODERN_NM="$(MODERN_NM)" \
		MODERN_OBJCOPY="$(MODERN_OBJCOPY)" \
		MODERN_BINUTILS_DIR="$(MODERN_BINUTILS_DIR)" \
		MODERN_NEWLIB_INCLUDE="$(MODERN_NEWLIB_INCLUDE)" \
		MODERN_NEWLIB_LIB="$(MODERN_NEWLIB_LIB)" \
		"$(PYTHON)" -m unittest \
		tools.gba-playtest.tests.test_custom_terrain_native \
		tools.gba-playtest.tests.test_custom_tileset_native -v
ifeq ($(filter-out default,$(FE8_PROJECT)),)
	+$(modern_recursive_make) expansion-modern-banim-package-runtime-check MODERN_CONFIG=debug MODERN_ABI=aapcs
endif
endif
	"$(PYTHON)" scripts/shiftcheck/scan_build_addrs.py \
		--makefile Makefile \
		--ldscript "$(MODERN_CLEAN_LDSCRIPT)" \
		--banim-ldscript linker_script_banim.txt
	scripts/shiftcheck/scan_raw_casts.sh
	@printf 'Modern expansion linker checks passed (config=%s abi=%s)\n' \
		'$(MODERN_CONFIG)' '$(MODERN_ABI)'

.PHONY: \
	expansion-modern-native-project-shard-1-check \
	expansion-modern-native-project-shard-2-check \
	expansion-modern-native-project-shard-3-check \
	expansion-modern-native-project-shard-4-check \
	expansion-modern-title-check \
	expansion-modern-debugtools-check \
	expansion-modern-debugtools-timer-check \
	expansion-modern-debugtools-map-check \
	expansion-modern-debugtools-music-check \
	expansion-modern-debugtools-face-check \
	expansion-modern-debugtools-win-check \
	expansion-modern-debugtools-tools-check \
	expansion-modern-debug-save-fixture-check \
	expansion-modern-debugtools-phase-control-check \
	expansion-modern-debugtools-diagnostics-check \
	expansion-modern-debugtools-prep-check \
	expansion-modern-debugtools-ch4prep-check \
	expansion-modern-debugtools-selector-check \
	expansion-modern-newgame-check \
	expansion-modern-combat-check \
	expansion-modern-saveload-check \
	expansion-modern-savefmt-check \
	expansion-modern-itemexpansion-check \
	expansion-modern-custom-spell-check \
	expansion-modern-budget \
	expansion-modern-budget-check \
	expansion-modern-relocs \
	expansion-modern-overlay-audit \
	expansion-modern-shifted-check \
	expansion-modern-linker-check \
	expansion-modern-starter-profile-rom \
	expansion-modern-starter-hook-check \
	expansion-modern-starter-qol-check \
	expansion-modern-starter-runtime-check

-include $(wildcard $(sort $(MODERN_COHORT_DEPS) $(MODERN_ALL_DEPS) $(MODERN_TEXT_OBSERVATION_DEPS) $(MODERN_TEXT_OBSERVATION_STAMP_DEP) $(MODERN_FE6SIO_OBJ:.o=.d)))
