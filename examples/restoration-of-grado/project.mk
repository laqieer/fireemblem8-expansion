FE8_PROJECT_PROFILES := primary en-backup ja-backup zh-Hans-backup reference
FE8_PROJECT_DEFAULT_PROFILE := primary

_GRADO_PROFILE := $(or $(FE8_PROJECT_PROFILE),$(FE8_PROJECT_DEFAULT_PROFILE))

_GRADO_VISUAL_CODE_REPLACEMENTS := \
	src/banim_pal_chara.c=examples/restoration-of-grado/providers/banim_pal_chara.c \
	src/classchg-data.c=examples/restoration-of-grado/providers/classchg-data.c \
	src/data/data_banim_pal.c=examples/restoration-of-grado/providers/data_banim_pal.c \
	src/cg.c=examples/restoration-of-grado/providers/cg.c \
	src/eventscr2.c=examples/restoration-of-grado/providers/eventscr2.c \
	src/data/data_opanim_gfx.c=examples/restoration-of-grado/providers/data_opanim_gfx.c \
	src/opinfo.c=examples/restoration-of-grado/providers/opinfo.c \
	src/data/data_bg.c=examples/restoration-of-grado/providers/data_bg.c \
	src/data/data_titlescreen.c=examples/restoration-of-grado/providers/data_titlescreen.c \
	src/data/localized_ui_graphics.c=examples/restoration-of-grado/providers/localized_ui_graphics.c \
	src/data/ending/ending_cg.c=examples/restoration-of-grado/providers/ending_cg.c \
	src/data/const_data_chapter_maps.c=examples/restoration-of-grado/providers/const_data_chapter_maps.c

_GRADO_M1_GAMEPLAY_CODE_REPLACEMENTS := \
	src/banim-efxsound.c=examples/restoration-of-grado/providers/banim-efxsound.c \
	src/bmcontainer.c=examples/restoration-of-grado/providers/bmcontainer.c \
	src/chapterdata.c=examples/restoration-of-grado/providers/chapterdata.c \
	src/chapter_title.c=examples/restoration-of-grado/providers/chapter_title.c \
	src/bmdifficulty.c=examples/restoration-of-grado/providers/bmdifficulty.c \
	src/bmmenu.c=examples/restoration-of-grado/providers/bmmenu.c \
	src/bmunit.c=examples/restoration-of-grado/providers/bmunit.c \
	src/cp_data.c=examples/restoration-of-grado/providers/cp_data.c \
	src/cp_perform.c=examples/restoration-of-grado/providers/cp_perform.c \
	src/cp_script.c=examples/restoration-of-grado/providers/cp_script.c \
	src/gamecontrol.c=examples/restoration-of-grado/providers/gamecontrol.c \
	src/prep_sallycursor.c=examples/restoration-of-grado/providers/prep_sallycursor.c \
	src/worldmap_path.c=examples/restoration-of-grado/providers/worldmap_path.c \
	src/data_event_trigger.c=examples/restoration-of-grado/providers/data_event_trigger.c \
	src/data_battlequotes.c=examples/restoration-of-grado/providers/data_battlequotes.c \
	src/ending_details.c=examples/restoration-of-grado/providers/ending_details.c \
	src/data/expansion_custom_terrain_data.c=examples/restoration-of-grado/providers/expansion_custom_terrain_data.c

_GRADO_STATE_CODE_REPLACEMENTS := \
	src/bmdebug.c=examples/restoration-of-grado/src/native_bmdebug.c \
	src/bmguide.c=examples/restoration-of-grado/src/static_guide.c \
	src/eventinfo.c=examples/restoration-of-grado/src/native_flags.c \
	src/events_script.c=examples/restoration-of-grado/src/static_guide_events.c \
	src/events_wm.c=examples/restoration-of-grado/src/static_guide_worldmap.c \
	src/debug_save_fixture.c=examples/restoration-of-grado/src/native_debug_save_fixture.c \
	src/savemenu.c=examples/restoration-of-grado/src/native_savemenu.c \
	src/sio_term.c=examples/restoration-of-grado/src/native_sio_term.c

_GRADO_STATE_C_SOURCES := \
	examples/restoration-of-grado/src/state.c \
	examples/restoration-of-grado/src/values.c \
	examples/restoration-of-grado/src/campaign_state.c \
	examples/restoration-of-grado/src/lifecycle.c \
	examples/restoration-of-grado/src/native_save_load.c \
	examples/restoration-of-grado/src/native_save_load_ui.c

ifeq ($(_GRADO_PROFILE),reference)
FE8_PROJECT_REQUIRED_SETTINGS := EXPANSION_SAVE_COMPAT_EPOCH
FE8_PROJECT_reference_EXPANSION_SAVE_COMPAT_EPOCH := 256

FE8_PROJECT_REPLACE := code
FE8_PROJECT_INHERIT := $(filter-out $(FE8_PROJECT_REPLACE),$(FE8_PROJECT_MODULES))
FE8_PROJECT_CODE_REPLACEMENTS := $(_GRADO_STATE_CODE_REPLACEMENTS)
FE8_PROJECT_C_SOURCES := $(_GRADO_STATE_C_SOURCES)
else
# Accepted Restoration of Grado four-profile release contract (DEC-028 / §2.3):
# primary (en,ja,zh-Hans; default en), en-backup (en), ja-backup (en,ja; default ja),
# zh-Hans-backup (en,zh-Hans; default zh-Hans) — all 32 MiB, schema v1 epoch 256.
FE8_PROJECT_REQUIRED_SETTINGS := \
	MODERN_ROM_SIZE \
	EXPANSION_ROM_TITLE \
	EXPANSION_ENABLED_LOCALES \
	EXPANSION_DEFAULT_LOCALE \
	EXPANSION_SAVE_COMPAT_EPOCH

FE8_PROJECT_primary_MODERN_ROM_SIZE := 32M
FE8_PROJECT_primary_EXPANSION_ROM_TITLE := GRADO RESTOR
FE8_PROJECT_primary_EXPANSION_ENABLED_LOCALES := en,ja,zh-Hans
FE8_PROJECT_primary_EXPANSION_DEFAULT_LOCALE := en
FE8_PROJECT_primary_EXPANSION_SAVE_COMPAT_EPOCH := 256

FE8_PROJECT_en-backup_MODERN_ROM_SIZE := 32M
FE8_PROJECT_en-backup_EXPANSION_ROM_TITLE := GRADO RESTOR
FE8_PROJECT_en-backup_EXPANSION_ENABLED_LOCALES := en
FE8_PROJECT_en-backup_EXPANSION_DEFAULT_LOCALE := en
FE8_PROJECT_en-backup_EXPANSION_SAVE_COMPAT_EPOCH := 256

FE8_PROJECT_ja-backup_MODERN_ROM_SIZE := 32M
FE8_PROJECT_ja-backup_EXPANSION_ROM_TITLE := GRADO RESTOR
FE8_PROJECT_ja-backup_EXPANSION_ENABLED_LOCALES := en,ja
FE8_PROJECT_ja-backup_EXPANSION_DEFAULT_LOCALE := ja
FE8_PROJECT_ja-backup_EXPANSION_SAVE_COMPAT_EPOCH := 256

FE8_PROJECT_zh-Hans-backup_MODERN_ROM_SIZE := 32M
FE8_PROJECT_zh-Hans-backup_EXPANSION_ROM_TITLE := GRADO RESTOR
FE8_PROJECT_zh-Hans-backup_EXPANSION_ENABLED_LOCALES := en,zh-Hans
FE8_PROJECT_zh-Hans-backup_EXPANSION_DEFAULT_LOCALE := zh-Hans
FE8_PROJECT_zh-Hans-backup_EXPANSION_SAVE_COMPAT_EPOCH := 256

ifeq ($(_GRADO_PROFILE),en-backup)
# English-only backup keeps the untouched framework Latin font path with zero CJK tables
# while compiling, admitting, and embedding the Grado release text provider and consumers.
FE8_PROJECT_REPLACE := assets characters supports chapterbundle code game-text game-mapping game-fixed-width-aliases game-authored-ja game-authored-zh-Hans
else
FE8_PROJECT_REPLACE := assets characters supports chapterbundle code fonts game-text game-mapping game-fixed-width-aliases game-authored-ja game-authored-zh-Hans
FE8_PROJECT_FONT_REPLACEMENTS := \
	src/data/localized_font_data.c=examples/restoration-of-grado/providers/localized_font_data.c
endif
FE8_PROJECT_INHERIT := $(filter-out $(FE8_PROJECT_REPLACE),$(FE8_PROJECT_MODULES))

FE8_PROJECT_SOURCE_assets := examples/restoration-of-grado/assets/manifest.json
FE8_PROJECT_SOURCE_characters := examples/restoration-of-grado/data/characters.json
FE8_PROJECT_SOURCE_supports := examples/restoration-of-grado/data/supports.json
FE8_PROJECT_SOURCE_chapterbundle := examples/restoration-of-grado/data/chapterbundle
FE8_PROJECT_TEXT_MAIN := examples/restoration-of-grado/text/release_texts.txt
FE8_PROJECT_TEXT_DEFS := examples/restoration-of-grado/text/textdefs.txt
FE8_PROJECT_SOURCE_game-mapping := examples/restoration-of-grado/text/release_mapping.json
FE8_PROJECT_SOURCE_game-fixed-width-aliases := examples/restoration-of-grado/text/release_fixed_width_aliases.json
FE8_PROJECT_SOURCE_game-authored-ja := examples/restoration-of-grado/text/release_authored_ja.json
FE8_PROJECT_SOURCE_game-authored-zh-Hans := examples/restoration-of-grado/text/release_authored_zh_hans.json
FE8_PROJECT_BOOT_FINGERPRINT := examples/restoration-of-grado/boot_fingerprint.json
ifeq ($(_GRADO_PROFILE),primary)
FE8_PROJECT_TITLE_FINGERPRINT_debug := examples/restoration-of-grado/title_progression_primary_debug.json
FE8_PROJECT_TITLE_FINGERPRINT_release := examples/restoration-of-grado/title_progression_primary_release.json
endif
FE8_PROJECT_CODE_REPLACEMENTS := $(_GRADO_VISUAL_CODE_REPLACEMENTS) $(_GRADO_M1_GAMEPLAY_CODE_REPLACEMENTS) $(_GRADO_STATE_CODE_REPLACEMENTS)
FE8_PROJECT_C_SOURCES := \
	$(_GRADO_STATE_C_SOURCES) \
	examples/restoration-of-grado/src/grado_narrative_consumers.c \
	examples/restoration-of-grado/src/ch00_events.c \
	examples/restoration-of-grado/src/ch01_events.c \
	examples/restoration-of-grado/src/ch02_events.c \
	examples/restoration-of-grado/src/ch03_events.c \
	examples/restoration-of-grado/src/ch04_events.c \
	examples/restoration-of-grado/src/ch05_events.c \
	examples/restoration-of-grado/src/ch05x_events.c \
	examples/restoration-of-grado/src/ch06_events.c \
	examples/restoration-of-grado/src/ch07_events.c \
	examples/restoration-of-grado/src/ch08_events.c \
	examples/restoration-of-grado/src/grado_chest_dispatch.c \
	examples/restoration-of-grado/src/ch09_events.c \
	examples/restoration-of-grado/src/ch10_events.c \
	examples/restoration-of-grado/src/ch11_events.c \
	examples/restoration-of-grado/src/ch12_events.c \
	examples/restoration-of-grado/src/ch13_events.c \
	examples/restoration-of-grado/src/ch14_events.c \
	examples/restoration-of-grado/src/ch15_events.c \
	examples/restoration-of-grado/src/ch16_events.c \
	examples/restoration-of-grado/src/ch17_events.c \
	examples/restoration-of-grado/src/ch18_events.c \
	examples/restoration-of-grado/src/ch18x_events.c \
	examples/restoration-of-grado/src/chfinal_events.c
endif
