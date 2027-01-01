# config.mk -- central, committed defaults for the expansion framework's
# semantic version and GBA ROM identity (issue #8). `./configure` may write
# ignored overrides to config.autotools.mk; this file remains the source of
# defaults when no persistent option was selected.
#
# This file intentionally does NOT redefine or duplicate MODERN_CONFIG
# (debug|release), MODERN_ABI (aapcs|apcs-gnu), MODERN_ROM_SIZE (16M|32M),
# or MODERN_TEXT_SHIFT: those presets remain owned and validated in
# modern.mk. config.mk only owns the values modern.mk did not previously
# have anywhere: the framework's semantic version and the GBA cartridge
# header identity fields.
#
# Every value below is validated by scripts/modernize/expansion_config.py
# before any modern C/assembly compilation or linking is attempted (see
# modern.mk's "Framework configuration and ROM identity" section), and is
# embedded into every modern ROM's expansion metadata record (see
# include/expansion_metadata.h and src/expansion_metadata.c). Overriding a
# value on the `make` command line (e.g. `make ... EXPANSION_ROM_TITLE=...`)
# changes the built ROM's identity; see docs/config_identity.md for the
# full settings reference, including which settings affect ABI, ROM
# data/layout, runtime behavior, or future save compatibility.

# --- Framework semantic version --------------------------------------------
# Each component must be an integer in [0, 255]. Bump these to mark a
# framework/config-identity change; the packed/string forms are derived
# automatically (see FE8_EXPANSION_VERSION_PACKED in
# include/expansion_config.h) and both are embedded in every modern ROM.
EXPANSION_VERSION_MAJOR ?= 0
EXPANSION_VERSION_MINOR ?= 1
EXPANSION_VERSION_PATCH ?= 0

# --- GBA cartridge header identity ------------------------------------------
# Defaults match the values hardcoded today in src/rom_header.s (the legacy
# build path, left untouched). The modern ROM recipe (modern.mk) patches a
# copy of the built ROM's header with these same fields and regenerates the
# header checksum accordingly -- see scripts/modernize/finalize_rom_header.py.
#   EXPANSION_ROM_TITLE      -- up to 12 printable-ASCII bytes (NUL-padded).
#   EXPANSION_ROM_GAME_CODE  -- exactly 4 printable-ASCII bytes.
#   EXPANSION_ROM_MAKER_CODE -- exactly 2 printable-ASCII bytes.
#   EXPANSION_ROM_REVISION   -- an integer in [0, 255] (the header's
#                               "software version" byte).
EXPANSION_ROM_TITLE      ?= FIREEMBLEM2E
EXPANSION_ROM_GAME_CODE  ?= BE8E
EXPANSION_ROM_MAKER_CODE ?= 01
EXPANSION_ROM_REVISION   ?= 0

# --- Deterministic build identity -------------------------------------------
# Explicit override for the embedded build id, e.g. for a CI-provided value
# on a reproducible source-archive build that has no .git directory. Empty
# by default: modern.mk then falls back to `git rev-parse HEAD` (works the
# same for a normal branch checkout or a detached HEAD) and finally to the
# fixed "unknown" sentinel when no git metadata is available at all. Never
# a timestamp, branch name, or host path -- see docs/config_identity.md.
EXPANSION_BUILD_ID ?=

# --- Save-format compatibility (issue #2 slice 1) ---------------------------
# An integer in [0, 65535] identifying the on-media SRAM save format's
# compatibility generation. This is INDEPENDENT of EXPANSION_VERSION_* above:
# the framework version can change (new features, unrelated fixes) without
# the save format changing, and vice versa. Bump this value only when a
# change would make an existing on-media save (include/save_format.h's
# `struct ExpansionSaveMeta`, or any current save-block struct it gates) no
# longer safely interpretable by the new build -- e.g. reordering/resizing a
# current save-block struct, changing the metadata checksum domain, or
# changing what a field means. Do NOT bump it for diagnostic-only changes
# (build commit, config fingerprint, ABI, title, ROM size, debug/release) --
# see docs/save_format.md for the full compatibility-vs-diagnostic field
# list and docs/config_identity.md for how this fits the rest of the
# identity surface.
#
# Bumped 1 -> 2 for issue #18 sprint 2: struct ExpansionUserPrefs
# (include/expansion_save_prefs.h) now occupies part of ExpansionSaveMeta's
# `reserved` tail.
EXPANSION_SAVE_COMPAT_EPOCH ?= 2

# --- Localization (issue #18) -----------------------------------------------
# EXPANSION_ENABLED_LOCALES -- comma-separated stable locale ids (see
#   scripts/localization/schema.py's LOCALE_IDS) enabled for this build; must
#   include "en" and must not repeat an id. The production allowlist is
#   "en", "ja", "zh-Hans", "fr", "de", "es", "it", plus "qps-ploc" (an
#   ASCII pseudo-locale test harness, never a real translation -- see
#   scripts/localization/pseudo.py). Enabling any real non-English locale
#   requires MODERN_ROM_SIZE=32M so its full-game catalog and localized
#   resources live in the dedicated upper-ROM locale bank.
#   Normalized into the fixed stable-id order regardless of the order given
#   here (see scripts/modernize/expansion_config.py's validate_enabled_locales).
EXPANSION_ENABLED_LOCALES ?= en

# EXPANSION_DEFAULT_LOCALE -- the locale the runtime resolver
# (src/expansion_locale.c) starts in; must be one of EXPANSION_ENABLED_LOCALES.
EXPANSION_DEFAULT_LOCALE ?= en

# EXPANSION_PSEUDO_LOCALE -- exactly "0" or "1"; must be "1" if and only if
# "qps-ploc" is present in EXPANSION_ENABLED_LOCALES above (this is checked,
# not just documented -- an inconsistent combination fails the build before
# any compilation). This setting (like EXPANSION_ENABLED_LOCALES/
# EXPANSION_DEFAULT_LOCALE above) folds into the config identity fingerprint
# but never changes EXPANSION_SAVE_COMPAT_EPOCH: locale configuration is
# diagnostic/UI-facing, never a save-format compatibility concern.
EXPANSION_PSEUDO_LOCALE ?= 0

# --- Starter-feature opt-in build flags (issue #6) --------------------------
# Independent 0/1 switches for the issue #6 starter-feature foundation. Each
# flag defaults to 0, so a default build links none of them and stays
# byte/behaviour-identical to today's ROM (see docs/starter_features.md).
# `./configure --enable-*` persists these choices in config.autotools.mk.
# Overriding a flag on the `make` command line (e.g.
# `make ... EXPANSION_MECHANICS_HOOKS=1`) remains available for one build.
# scripts/modernize/expansion_config.py validates every value (only 0 or 1
# is accepted; -1/2/text fail with an actionable message) and folds every
# one of them into the config-identity fingerprint and embedded metadata JSON --
# they are diagnostic identity only and never change the save format (see
# EXPANSION_SAVE_COMPAT_EPOCH above, which stays independent).
#
#   EXPANSION_MECHANICS_HOOKS     -- link the public battle-stat mechanics
#                                    hook registry (include/expansion_mechanics.h).
#   EXPANSION_MECHANICS_SAMPLE    -- register the bundled sample mechanic
#                                    through that registry. Requires
#                                    EXPANSION_MECHANICS_HOOKS=1 (validated:
#                                    sample=1 with hooks=0 is a hard error).
#   EXPANSION_DANGER_OVERLAY_MENU -- expose the player-facing danger/range
#                                    overlay map-menu surface (reuses the
#                                    existing danger-zone range path).
#   EXPANSION_STARTER_CONTENT     -- link the bundled generated-data content
#                                    example: the framework-authored item
#                                    ITEM_EXPANSION_CE ("Sample Charm",
#                                    src/data/items_expansion.json) and its
#                                    mechanic, registered through the public
#                                    hook registry. Requires
#                                    EXPANSION_MECHANICS_HOOKS=1 AND an
#                                    expanded item ID cap
#                                    (FE8_ITEM_ID_CAP=0xCE or higher) --
#                                    both validated, both hard errors.
#   EXPANSION_AOE_REFERENCE       -- enable issue #42's bounded, test-entry-
#                                    only radius-heal reference module. The
#                                    typed AoE API and item/action seam remain
#                                    available independently.
EXPANSION_MECHANICS_HOOKS     ?= 0
EXPANSION_MECHANICS_SAMPLE    ?= 0
EXPANSION_DANGER_OVERLAY_MENU ?= 0
EXPANSION_STARTER_CONTENT     ?= 0
EXPANSION_AOE_REFERENCE       ?= 0

# EXPANSION_CUSTOM_SPELL_EFFECTS -- permanent, default-off custom battle
# spell runtime and strict #78 package adapter. At 1, ASSET_MANIFEST must
# select one or more validated custom-spell-effect records; generation emits
# their typed descriptors, SpellAssoc bindings, and private assets under
# build/generated/assets. The selected generated contract changes ROM identity
# but adds no save data or migration.
EXPANSION_CUSTOM_SPELL_EFFECTS ?= 0
ASSET_MANIFEST ?= assets/manifest.json

# --- Optional one-phase blue delegation (issue #87) ------------------------
# Expose one localized map-menu command that delegates the remaining eligible
# blue actions in the current phase through issue #85's transient controller.
# Strict 0/1 validation, config identity, save compatibility, and supported
# profiles are documented in docs/autoplay.md.
EXPANSION_BLUE_PHASE_DELEGATE ?= 0

# EXPANSION_LOCALIZED_TEXT_AUTO_WRAP -- opt-in runtime safety net for real
# CJK profiles. When 1, the dialogue engine measures the next VWF glyph
# against the active Text allocation and advances to the next line before it
# would overrun. Generated catalogs already contain validated safe breaks;
# this catches runtime substitutions and hand-authored streams. Default 0
# preserves historical rendering exactly.
EXPANSION_LOCALIZED_TEXT_AUTO_WRAP ?= 0

# EXPANSION_CASUAL_MODE -- opt-in ordinary player defeat restoration. Combat
# and arena defeats are restored at the chapter boundary; scripted deaths and
# explicit permanent removals remain permanent. It participates in config
# identity but does not change the save layout.
EXPANSION_CASUAL_MODE ?= 0

# EXPANSION_BGM_CONTINUATION_POLICY -- permanent project policy for music
# transitions. `preserve` reproduces the current behavior (active same-song
# transitions are no-ops and a changed map song starts normally); `resume`
# also restarts a target song when the player is silent; `restart` uses a
# fade-in when a changed context returns. The value participates in config
# identity but never changes save compatibility.
EXPANSION_BGM_CONTINUATION_POLICY ?= preserve

# EXPANSION_HQ_MIXER -- optional, modern-only high-resolution MP2K PCM
# mixer (issue #83). The default preserves the stock mixer exactly; 1 selects
# the pinned DMA-disabled HQ mixer and participates in configuration identity.
# It changes neither save data nor the save-compatibility epoch, and the
# archival agbcc lane rejects it before compilation.
EXPANSION_HQ_MIXER ?= 0

# EXPANSION_AUTOPLAY_STRATEGIES -- permanent, default-off reference profiles
# for the typed autoplay strategy registry. The registry and generated
# assignment data stay available for downstream strategies; this flag only
# compiles Aggressive and Objective-first. It changes config identity but not
# save data or the save-compatibility epoch.
EXPANSION_AUTOPLAY_STRATEGIES ?= 0

# EXPANSION_AUTOPLAY_PLANNER -- debug-only local planner bridge. When 1, the
# modern debug ROM exports only typed planner observation/mailbox symbols;
# release and archival builds reject or compile out the bridge. This changes
# configuration identity but has no save data, migration, or network surface.
EXPANSION_AUTOPLAY_PLANNER ?= 0

# --- Flashcart-safety switches (issue #558) ---------------------------------
# EXPANSION_DISABLE_AUTOSAVE -- opt-in suppression of high-frequency automatic
#   in-game suspend/SRAM autosaves (`WriteAutoSuspendSave` and mid-chapter
#   `PidStatsRecordLoseData` direct SRAM writes). Explicit manual `Suspend`
#   and `WriteGameSave` remain enabled. Changes config identity only; save
#   format and EXPANSION_SAVE_COMPAT_EPOCH are unchanged.
# EXPANSION_FLASHCART_SAFE_HEADER -- opt-in masking of vanilla Fire Emblem
#   GBA header identity (`BE8E` -> `BE8X` at 0xAC; `FIREEMBLEM2E` ->
#   `FE8EXPANSION` at 0xA0 when not project/user-overridden) to stop
#   flashcart kernels such as EZ-FLASH OMEGA (`Check_Fire_Emblem()` and
#   `use_internal_engine()`) from patching shifted addresses. Rejects
#   explicit vanilla FE Game Code/Title overrides.
# EXPANSION_EZFLASH_OMEGA -- opt-in EZ-FLASH OMEGA build profile gate that
#   enables both EXPANSION_DISABLE_AUTOSAVE=1 and
#   EXPANSION_FLASHCART_SAFE_HEADER=1 and rejects explicit contradictions.
EXPANSION_DISABLE_AUTOSAVE      ?= 0
EXPANSION_FLASHCART_SAFE_HEADER ?= 0
EXPANSION_EZFLASH_OMEGA         ?= 0

# --- Map unit stat balance debug menu (issue #578 / unified debug #634) -----
# EXPANSION_UNIT_STAT_DEBUG_MENU -- modern map-phase debug menu (`SELECT+A`
#   during live PlayerPhase, and reachable from the Debug Tools Hub) for
#   tweaking unit stats in RAM across all four factions (Blue, Red, Green,
#   and 4P/Purple). Defaults to 1 in MODERN_CONFIG=debug (part of the single
#   unified debug build) and 0 in MODERN_CONFIG=release; explicit 0/1
#   overrides (CLI, env, or ./configure --enable/--disable-unit-stat-debug-menu)
#   are honored in either preset. Changes config identity without touching
#   save layout or EXPANSION_SAVE_COMPAT_EPOCH, compiles out completely at 0,
#   and is rejected by the archival agbcc lane.
EXPANSION_UNIT_STAT_DEBUG_MENU  ?= 0

# --- MuzaiPixel fallback for FEHRR-missing CJK glyphs (issue #655) ----------
# EXPANSION_MUZAIPIXEL_FALLBACK -- permanent project choice (0 or 1, default 1)
#   controlling whether CJK scalars absent from FEHRR resolve to hand-crafted
#   DWNfonts/MuzaiPixel (OFL-1.1) 2bpp pixel glyphs (1) or FEBuilderGBA-
#   rasterized Noto Sans CJK glyphs (0). FEHRR-backed original-game and
#   supplemental glyphs remain unchanged under either setting. Changes config
#   identity when overridden to 0 without touching save layout or
#   EXPANSION_SAVE_COMPAT_EPOCH.
EXPANSION_MUZAIPIXEL_FALLBACK   ?= 1

# --- Story Auto-Play config option & dialogue toggle (issue #710) -----------
# EXPANSION_STORY_AUTOPLAY -- permanent project choice (0 or 1, default 1)
#   enabling the localized in-game Options/Config Story Auto-Play row
#   (OFF / Slow / Norm / Fast, persisted in PlaySt_OptionBits with default
#   OFF so vanilla dialogue pause is unchanged until opted in) and the live
#   in-dialogue L-button toggle hotkey across Talk, CgText, and BoxDialogue
#   cutscenes. Setting 0 (--disable-story-autoplay) compiles the row, hotkey,
#   and auto-advance timer out completely and participates in config identity
#   without touching save layout or EXPANSION_SAVE_COMPAT_EPOCH. Rejected by
#   the archival agbcc lane.
EXPANSION_STORY_AUTOPLAY        ?= 1

# Scenario/build contract namespace used by the planner START provenance.
# Downstream planner scenarios may override this stable 32-bit value; the
# runtime also binds the current chapter and map dimensions.
EXPANSION_AUTOPLAY_PLANNER_SCENARIO_ID ?= 0x00009201
