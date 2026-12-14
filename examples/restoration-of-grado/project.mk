FE8_PROJECT_PROFILES := primary reference
FE8_PROJECT_DEFAULT_PROFILE := reference

ifeq ($(or $(FE8_PROJECT_PROFILE),$(FE8_PROJECT_DEFAULT_PROFILE)),primary)
FE8_PROJECT_REQUIRED_SETTINGS :=
FE8_PROJECT_REPLACE := assets code fonts
FE8_PROJECT_INHERIT := $(filter-out $(FE8_PROJECT_REPLACE),$(FE8_PROJECT_MODULES))

FE8_PROJECT_SOURCE_assets := examples/restoration-of-grado/assets/manifest.json
FE8_PROJECT_CODE_REPLACEMENTS := \
	src/cg.c=examples/restoration-of-grado/providers/cg.c \
	src/eventscr2.c=examples/restoration-of-grado/providers/eventscr2.c \
	src/data/data_bg.c=examples/restoration-of-grado/providers/data_bg.c \
	src/data/ending/ending_cg.c=examples/restoration-of-grado/providers/ending_cg.c
FE8_PROJECT_FONT_REPLACEMENTS := \
	src/data/localized_font_data.c=examples/restoration-of-grado/providers/localized_font_data.c
else
FE8_PROJECT_REQUIRED_SETTINGS := EXPANSION_SAVE_COMPAT_EPOCH
FE8_PROJECT_reference_EXPANSION_SAVE_COMPAT_EPOCH := 256

FE8_PROJECT_REPLACE := code
FE8_PROJECT_INHERIT := $(filter-out $(FE8_PROJECT_REPLACE),$(FE8_PROJECT_MODULES))
FE8_PROJECT_CODE_REPLACEMENTS := \
	src/bmdebug.c=examples/restoration-of-grado/src/native_bmdebug.c \
	src/bmguide.c=examples/restoration-of-grado/src/static_guide.c \
	src/eventinfo.c=examples/restoration-of-grado/src/native_flags.c \
	src/events_script.c=examples/restoration-of-grado/src/static_guide_events.c \
	src/events_wm.c=examples/restoration-of-grado/src/static_guide_worldmap.c \
	src/debug_save_fixture.c=examples/restoration-of-grado/src/native_debug_save_fixture.c \
	src/savemenu.c=examples/restoration-of-grado/src/native_savemenu.c \
	src/sio_term.c=examples/restoration-of-grado/src/native_sio_term.c
FE8_PROJECT_C_SOURCES := \
	examples/restoration-of-grado/src/state.c \
	examples/restoration-of-grado/src/values.c \
	examples/restoration-of-grado/src/campaign_state.c \
	examples/restoration-of-grado/src/lifecycle.c \
	examples/restoration-of-grado/src/native_save_load.c \
	examples/restoration-of-grado/src/native_save_load_ui.c
endif
