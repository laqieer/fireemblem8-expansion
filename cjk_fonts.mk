PYTHON ?= python3
FEBUILDER_CLI ?= FEBuilderGBA.CLI
CJK_BUILD_DIR ?= build/tmp/cjk-fonts
CJK_OBSERVE_CONFIG ?= release
CJK_OBSERVE_ABI ?= aapcs
CJK_OBSERVE_LOCALES ?= en,ja,zh-Hans
CJK_OBSERVE_BUILD_ROOT ?= build/expansion-modern-locale-en-ja-zh-hans
CJK_OBSERVE_OUTPUT_DIR := $(CJK_OBSERVE_BUILD_ROOT)/$(CJK_OBSERVE_CONFIG)/$(CJK_OBSERVE_ABI)
CJK_COMPILE_CONTEXT ?= $(CJK_OBSERVE_OUTPUT_DIR)/selected-text-inputs.json
CJK_OBSERVATIONS_DIR ?=
CJK_USE_DEFAULT_COMPILE_CONTEXT := $(filter $(CJK_OBSERVE_OUTPUT_DIR)/selected-text-inputs.json,$(CJK_COMPILE_CONTEXT))
CJK_SELECTED_OBS_ARGS := --compile-context "$(CJK_COMPILE_CONTEXT)" $(if $(strip $(CJK_OBSERVATIONS_DIR)),--observations-dir "$(CJK_OBSERVATIONS_DIR)")
CJK_PACKAGE_DIR := $(CJK_BUILD_DIR)/package
CJK_MANIFEST := fonts/cjk/febuilder-manifest.json
CJK_DRY_RUN_REPORT := $(CJK_BUILD_DIR)/dry-run-report.json
CJK_TEMP_GENERATION_REPORT := $(CJK_BUILD_DIR)/generation-report.json
CJK_GENERATION_REPORT := fonts/cjk/reports/febuilder-generation-report.json
CJK_GATE_REPORT := fonts/cjk/reports/febuilder-gates.json
CJK_PACKAGE_ARCHIVE := $(CJK_BUILD_DIR)/febuilder-schema-v1.zip
FEBUILDER_COMMIT ?= c1700532b27c579511585ca63e2d63222b9ea646
FEBUILDER_DOTNET_SDK ?= 10.0.302
FEBUILDER_REPOSITORY ?= https://github.com/laqieer/FEBuilderGBA
FEBUILDER_EVIDENCE_COMMAND ?= FEBuilderGBA.CLI --build-font-library
FEHRR_ROOT ?= ../FEHRR

.DEFAULT_GOAL := cjk-fonts-check
.NOTPARALLEL:

.PHONY: cjk-fonts-prepare-observations
.PHONY: cjk-fonts-check cjk-fonts-test cjk-fonts-generate-inventory
.PHONY: cjk-fonts-muzaipixel-bootstrap cjk-fonts-muzaipixel-generate cjk-fonts-muzaipixel-check
.PHONY: cjk-fonts-refresh-provenance
.PHONY: cjk-fonts-import-fehrr
.PHONY: cjk-fonts-split-runtime
.PHONY: cjk-fonts-febuilder-dry-run cjk-fonts-febuilder-generate
.PHONY: cjk-fonts-febuilder-validate cjk-fonts-febuilder-roundtrip
.PHONY: cjk-fonts-record-gates cjk-fonts-import cjk-fonts-febuilder-all

cjk-fonts-prepare-observations:
ifneq ($(strip $(CJK_USE_DEFAULT_COMPILE_CONTEXT)),)
	@test -x tools/gbagfx/gbagfx || $(MAKE) -C tools/gbagfx
	@test -x tools/bin2c/bin2c || $(MAKE) -C tools/bin2c
	@test -x tools/jsonproc/jsonproc || $(MAKE) -C tools/jsonproc
	@test -x tools/preproc/preproc || $(MAKE) -C tools/preproc
	$(MAKE) -f Makefile expansion-modern-text-observations \
		FE8_PROJECT=default \
		FE8_PROJECT_PROFILE=default \
		MODERN_CONFIG="$(CJK_OBSERVE_CONFIG)" \
		MODERN_ABI="$(CJK_OBSERVE_ABI)" \
		MODERN_BUILD_ROOT="$(CJK_OBSERVE_BUILD_ROOT)" \
		MODERN_ROM_SIZE=32M \
		EXPANSION_DEFAULT_LOCALE=en \
		EXPANSION_PSEUDO_LOCALE=0 \
		EXPANSION_HQ_MIXER=0 \
		EXPANSION_ENABLED_LOCALES="$(CJK_OBSERVE_LOCALES)"
endif

cjk-fonts-check: cjk-fonts-prepare-observations cjk-fonts-muzaipixel-check
	$(PYTHON) -m scripts.fonttools.cjk check $(CJK_SELECTED_OBS_ARGS)

cjk-fonts-muzaipixel-bootstrap:
	$(PYTHON) -m scripts.fonttools.muzaipixel bootstrap

cjk-fonts-muzaipixel-generate: cjk-fonts-muzaipixel-bootstrap
	$(PYTHON) -m scripts.fonttools.muzaipixel generate

cjk-fonts-muzaipixel-check:
	$(PYTHON) -m scripts.fonttools.muzaipixel check

cjk-fonts-test:
	$(PYTHON) -m unittest discover -s scripts/fonttools/cjk/tests -p 'test_*.py' -v
	$(PYTHON) -m unittest discover -s scripts/fonttools/muzaipixel/tests -p 'test_*.py' -v

cjk-fonts-generate-inventory: cjk-fonts-prepare-observations
	$(PYTHON) -m scripts.fonttools.cjk generate-inventory $(CJK_SELECTED_OBS_ARGS)

cjk-fonts-refresh-provenance: cjk-fonts-generate-inventory
	$(PYTHON) -m scripts.fonttools.cjk refresh-provenance

cjk-fonts-import-fehrr:
	$(MAKE) --no-print-directory cjk-fonts-split-runtime FEHRR_ROOT="$(FEHRR_ROOT)"

cjk-fonts-split-runtime: cjk-fonts-generate-inventory
	$(PYTHON) -m scripts.fonttools.cjk split-runtime-corpora --fehrr-root "$(FEHRR_ROOT)"

cjk-fonts-febuilder-dry-run: cjk-fonts-generate-inventory
	rm -rf $(CJK_BUILD_DIR)/dry-run-package $(CJK_DRY_RUN_REPORT)
	mkdir -p $(CJK_BUILD_DIR)
	$(FEBUILDER_CLI) --build-font-library --manifest=$(CJK_MANIFEST) \
		--out=$(CJK_BUILD_DIR)/dry-run-package --mode=dry-run \
		--report=$(CJK_DRY_RUN_REPORT)

cjk-fonts-febuilder-generate: cjk-fonts-febuilder-dry-run
	rm -rf $(CJK_PACKAGE_DIR) $(CJK_TEMP_GENERATION_REPORT)
	mkdir -p $(CJK_BUILD_DIR)
	$(FEBUILDER_CLI) --build-font-library --manifest=$(CJK_MANIFEST) \
		--out=$(CJK_PACKAGE_DIR) --mode=generate \
		--report=$(CJK_TEMP_GENERATION_REPORT)

cjk-fonts-febuilder-validate: cjk-fonts-febuilder-generate
	$(FEBUILDER_CLI) --build-font-library --manifest=$(CJK_MANIFEST) \
		--out=$(CJK_PACKAGE_DIR) --mode=validate \
		--report=$(CJK_TEMP_GENERATION_REPORT)

cjk-fonts-febuilder-roundtrip: cjk-fonts-febuilder-validate
	$(FEBUILDER_CLI) --build-font-library --manifest=$(CJK_MANIFEST) \
		--out=$(CJK_PACKAGE_DIR) --mode=roundtrip \
		--report=$(CJK_TEMP_GENERATION_REPORT)

cjk-fonts-record-gates: cjk-fonts-febuilder-roundtrip
	$(PYTHON) -m scripts.fonttools.cjk record-gates \
		--dry-run-report $(CJK_DRY_RUN_REPORT) \
		--generation-report $(CJK_TEMP_GENERATION_REPORT) \
		--output-report $(CJK_GENERATION_REPORT) \
		--gate-report $(CJK_GATE_REPORT) \
		--cli-command "$(FEBUILDER_EVIDENCE_COMMAND)" \
		--commit $(FEBUILDER_COMMIT) \
		--dotnet-sdk $(FEBUILDER_DOTNET_SDK) \
		--repository $(FEBUILDER_REPOSITORY)

cjk-fonts-import: cjk-fonts-record-gates
	$(PYTHON) -m scripts.fonttools.cjk archive-package \
		--package-dir $(CJK_PACKAGE_DIR) --output $(CJK_PACKAGE_ARCHIVE)
	$(PYTHON) -m scripts.fonttools.cjk import-package \
		--package $(CJK_PACKAGE_ARCHIVE) --report $(CJK_TEMP_GENERATION_REPORT)

cjk-fonts-febuilder-all: cjk-fonts-import cjk-fonts-prepare-observations
	cp fonts/cjk/febuilder-manifest.json fonts/cjk/febuilder-baseline-manifest.json
	$(PYTHON) -m scripts.fonttools.cjk generate-inventory $(CJK_SELECTED_OBS_ARGS)
	$(PYTHON) -m scripts.fonttools.cjk split-runtime-corpora --fehrr-root "$(FEHRR_ROOT)"
	$(PYTHON) -m scripts.fonttools.cjk check $(CJK_SELECTED_OBS_ARGS)
	$(PYTHON) -m unittest discover -s scripts/fonttools/cjk/tests -p 'test_*.py' -v
