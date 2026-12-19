#!/usr/bin/env python3
"""Authoritative M11 (#339 / TC-GRADO-M11-001) Full-Content Beta Qualification verifier.

Covers all five tester-facing M11 Beta contracts against real full-game artifacts
and preserves strict honesty under #534 and .github/manual-testing-handoff.json:
  - TEST-I18N-LQA (check_m11_i18n_lqa): #534-authorized AI full-corpus linguistic QA
    across all 1,003 x 3 = 3,009 localized strings (control-code & speaker parity,
    canonical FE8U/FE8J/Grado proper-noun & terminology glossary, zero leakage/calques/
    punctuation/spacing defects) + built-in negative controls. Explicitly distinguished
    from human native-speaker review!
  - TEST-TEXT-CJK-GLYPHS (check_m11_cjk_glyphs): 100% System & Talk glyph coverage
    across all 1,003 active segments + dynamic expansion UI strings + substitution
    surfaces in ja & zh-Hans, exact Huffman roundtrip across en/ja/zh-Hans, 3,009/3,009
    native C render probes (<=240px Talk/System, <=192px Box/HelpBox, <=40px Name),
    and unmapped-CJK-scalar negative control.
  - TEST-REGRESSION-SUITE (check_m11_native): native C Beta QA regressions against real
    production C code (TEST-SKIP-SAFE across all 22 chapters & all 10 irreversible
    choice locks, TEST-SAVE-COMPAT schema v1 epoch 256 / normal / suspend / legacy /
    out-of-epoch / corrupt multi-bit / EXILED & ABANDONED recovery without replay /
    missing-direction reopen, TEST-SOFTLOCK worst-case adversarial failure path across
    all 20 mandatory chapters + 3-difficulty scaling, TEST-AI FEAT-AI-SWITCH transitions,
    and exhaustive TEST-MAPCHANGE across CH-00..CH-FINAL).
  - TEST-I18N-BUILD-PARITY & Budgets (check_m11_profile_parity_and_budgets): inspects
    all FOUR built 32 MiB release profiles (primary, en-backup, ja-backup, zh-Hans-backup)
    + 16 MiB reference isolation control (ROM headers, embedded ExpansionMetadata &
    gGradoCompiledSaveCompatEpoch==256, non-locale ELF symbol parity, MSG_COUNT, ROM/
    floating/upper-bank/EWRAM/IWRAM headroom, and live libmGBA boot + runtime locale
    selector parity TEST-I18N-RUNTIME-SELECT!).
  - TEST-PERF & Live SRAM TEST-SAVE-COMPAT (check_m11_emulator_perf_and_save): live
    ARM7TDMI libmGBA dense-scene performance across CH-00, CH-04, CH-13, CH-16, CH-17,
    and CH-FINAL (monotonic gGameClock VBlank progression, zero stalls/hangs, and real
    observed IWRAM stack watermark headroom), live ARM7TDMI SRAM Suspend/Resume +
    out-of-epoch & corrupt multi-bit fail-closed rejection, and live 5-profile boot/locale
    parity.
  - capture-handoff-evidence CLI subcommand: hashes non-instrumented primary (positive)
    and reference (control) ROMs and renders deterministic 240x160 libmGBA PNG screenshots
    to a caller-specified directory (never committed to git) for .github/manual-testing-handoff.json.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.localization.game_catalog.english_source import (
    encode_english_source_text,
    load_english_definitions,
)
from scripts.modernize.expansion_config import load_identity
from scripts.modernize.verify_rom_header import (
    EXPANSION_METADATA_STRUCT,
    ExpansionMetadataError,
    RomHeaderError,
    find_expansion_metadata,
    parse_expansion_metadata,
    verify_rom_header,
)
from scripts.texttools.multilang_codec import build_catalog

DEFAULT_LQA_REVIEW_RECORD_REL = Path("examples/restoration-of-grado/m11/lqa_review_record.json")

PROFILE_ARTIFACT_SPECS: Mapping[str, Mapping[str, Any]] = {
    "primary": {
        "rom": Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"),
        "elf": Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"),
        "rom_bytes": 32 * 1024 * 1024,
        "rom_title": "GRADO RESTOR",
        "enabled_locales": ("en", "ja", "zh-Hans"),
        "default_locale": "en",
        "default_locale_id": 0,
        "enabled_locale_mask": 0x07,
        "expect_locale_bank_nonzero": True,
        "expect_runtime_selector_prompt": True,
        "expect_msg_count_min": 4417,
    },
    "en-backup": {
        "rom": Path("build/projects/restoration-of-grado/en-backup/release/aapcs/fireemblem8.gba"),
        "elf": Path("build/projects/restoration-of-grado/en-backup/release/aapcs/fireemblem8.elf"),
        "rom_bytes": 32 * 1024 * 1024,
        "rom_title": "GRADO RESTOR",
        "enabled_locales": ("en",),
        "default_locale": "en",
        "default_locale_id": 0,
        "enabled_locale_mask": 0x01,
        "expect_locale_bank_nonzero": False,
        "expect_runtime_selector_prompt": False,
        "expect_msg_count_min": 4417,
    },
    "ja-backup": {
        "rom": Path("build/projects/restoration-of-grado/ja-backup/release/aapcs/fireemblem8.gba"),
        "elf": Path("build/projects/restoration-of-grado/ja-backup/release/aapcs/fireemblem8.elf"),
        "rom_bytes": 32 * 1024 * 1024,
        "rom_title": "GRADO RESTOR",
        "enabled_locales": ("en", "ja"),
        "default_locale": "ja",
        "default_locale_id": 1,
        "enabled_locale_mask": 0x03,
        "expect_locale_bank_nonzero": True,
        "expect_runtime_selector_prompt": True,
        "expect_msg_count_min": 4417,
    },
    "zh-Hans-backup": {
        "rom": Path("build/projects/restoration-of-grado/zh-Hans-backup/release/aapcs/fireemblem8.gba"),
        "elf": Path("build/projects/restoration-of-grado/zh-Hans-backup/release/aapcs/fireemblem8.elf"),
        "rom_bytes": 32 * 1024 * 1024,
        "rom_title": "GRADO RESTOR",
        "enabled_locales": ("en", "zh-Hans"),
        "default_locale": "zh-Hans",
        "default_locale_id": 2,
        "enabled_locale_mask": 0x05,
        "expect_locale_bank_nonzero": True,
        "expect_runtime_selector_prompt": True,
        "expect_msg_count_min": 4417,
    },
    "reference": {
        "rom": Path("build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.gba"),
        "elf": Path("build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.elf"),
        "rom_bytes": 16 * 1024 * 1024,
        "rom_title": None,
        "enabled_locales": ("en",),
        "default_locale": "en",
        "default_locale_id": 0,
        "enabled_locale_mask": 0x01,
        "expect_locale_bank_nonzero": False,
        "expect_runtime_selector_prompt": False,
        "expect_msg_count_min": 3414,
    },
}

RELEASE_QUALIFICATION_STATUS = "beta-qualified-pending-manual-hardware-av-ux"
LQA_AUTHORITY_STATEMENT = (
    "ai-lqa-accepted (#534-authorized autonomous full-corpus AI linguistic acceptance; "
    "explicitly distinct from human native-speaker review)"
)
MANUAL_TESTING_HANDOFF_BOUNDARY: dict[str, Any] = {
    "handoff_schema": ".github/manual-testing-handoff.json",
    "waiting_label": "waiting-for-manual-testing",
    "agent_verified_on_libmgba": [
        "All 1,003 x 3 = 3,009 localized strings: automated structural/glossary/control/leakage regression + candidate-bound #534 AI linguistic acceptance (lqa_review_record.json, 12 S2 defects fixed, S1=0/S2=0)",
        "100% ja & zh-Hans System/Talk CJK glyph coverage across all 1,003 control-tagged segments and raw expansion UI strings (including bracketed '[テキストなし]'/'[缺少文本]'), lossless Huffman roundtrip, 3,009/3,009 native C render probes (TEST-TEXT-CJK-GLYPHS)",
        "All 4 built 32 MiB release profiles (primary, en-backup, ja-backup, zh-Hans-backup) + 16 MiB reference control built, bytewise ELF-to-ROM bound, ELF-parity verified, and booted live on libmGBA",
        "Native C Beta regressions linking unmodified src/event.c, src/eventscr.c, src/uimenu.c, src/proc.c, src/hardware.c (TEST-SKIP-SAFE across 22 chapters & 10 irreversible choice locks with START/held-A/fresh-A/B-cancel, TEST-SAVE-COMPAT epoch 256, TEST-SOFTLOCK 20/20 adversarial mandatory clears via production victory triggers + 21 blocked-objective negative controls, TEST-AI FEAT-AI-SWITCH, exhaustive TEST-MAPCHANGE)",
        "Live ARM7TDMI libmGBA dense-scene TEST-PERF (CH-00, CH-04, CH-13, CH-16, CH-17, CH-FINAL real completed main-loop iterations & missed frame deadlines via gBmSt.prevVCount + full 4-byte 0xA55AA55A IWRAM canary & sampled User/System SP headroom), live target-ROM CH-02 Turn 2 TEST-SKIP-SAFE, and live SRAM TEST-SAVE-COMPAT",
    ],
    "requires_human_manual_handoff": [
        "Physical GBA hardware / flashcart boot, SRAM battery persistence, and real-hardware timing verification",
        "Subjective human visual, portrait, audio/BGM mixing, pacing, and UX judgment (visual/audio/ux eligibility)",
    ],
    "human_native_review_claimed": False,
    "physical_hardware_verified_by_agent": False,
}

# Canonical trilingual glossary enforced across ALL 1,003 segments (UI-NAME-* + story + supports + endings)
CANONICAL_GLOSSARY: Mapping[str, tuple[str, str, str]] = {
    "Amelia":    ("Amelia",    "アメリア",     "阿米莉娅"),
    "Duessel":   ("Duessel",   "デュッセル",   "杜塞尔"),
    "Natasha":   ("Natasha",   "ナターシャ",   "娜塔莎"),
    "Knoll":     ("Knoll",     "ノール",       "克诺鲁"),
    "Cormag":    ("Cormag",    "クーガー",     "科玛古"),
    "Lyon":      ("Lyon",      "リオン",       "利昂"),
    "Grado":     ("Grado",     "グラド",       "古拉德"),
    "Renais":    ("Renais",    "ルネス",       "鲁内斯"),
    "Rausten":   ("Rausten",   "ロストン",     "罗斯顿"),
    "Frelia":    ("Frelia",    "フレリア",     "弗雷利亚"),
    "Roderich":  ("Roderich",  "ローデリヒ",   "罗德里希"),
    "Ingrid":    ("Ingrid",    "イングリット", "英格丽"),
    "Lund":      ("Lund",      "ルンド",       "伦德"),
    "Baldric":   ("Baldric",   "バルド",       "巴德里克"),
    "Kahn":      ("Kahn",      "カーン",       "卡恩"),
    "Reva":      ("Reva",      "レーヴァ",     "蕾娃"),
    "Odo":       ("Odo",       "オド",         "奥多"),
    "Perrin":    ("Perrin",    "ペラン",       "佩兰"),
    "Rein":      ("Rein",      "ライン",       "莱因"),
    "Vera":      ("Vera",      "ヴェラ",       "薇拉"),
    "Falk":      ("Falk",      "ファルク",     "法尔克"),
    "Halric":    ("Halric",    "ハルリク",     "哈里克"),
    "Elna":      ("Elna",      "エルナ",       "艾尔娜"),
    "Drus":      ("Drus",      "ドルス",       "德鲁斯"),
    "Garr":      ("Garr",      "ガル",         "加尔"),
    "Hagen":     ("Hagen",     "ハーゲン",     "哈根"),
    "Corbin":    ("Corbin",    "コルビン",     "科尔本"),
    "Selas":     ("Selas",     "セラス",       "塞拉斯"),
    "Oran":      ("Oran",      "オラン",       "奥兰"),
    "Delvin":    ("Delvin",    "デルビン",     "德尔文"),
    "Krahl":     ("Krahl",     "クラール",     "克拉尔"),
    "Weiss":     ("Weiss",     "ヴァイス",     "韦斯"),
    "Vosk":      ("Vosk",      "ヴォスク",     "沃斯克"),
    "Holk":      ("Holk",      "ホルク",       "赫尔克"),
    "Elwin":     ("Elwin",     "エルウィン",   "埃尔文"),
}

# Exact UI-NAME-* segment bindings that must match CANONICAL_GLOSSARY verbatim
UI_NAME_GLOSSARY_MAP: Mapping[str, str] = {
    "UI-NAME-CHAR-AMELIA":    "Amelia",
    "UI-NAME-CHAR-DUESSEL":   "Duessel",
    "UI-NAME-CHAR-NATASHA":   "Natasha",
    "UI-NAME-CHAR-KNOLL":     "Knoll",
    "UI-NAME-CHAR-CORMAG":    "Cormag",
    "UI-NAME-CHAR-REVA":      "Reva",
    "UI-NAME-CHAR-ODO":       "Odo",
    "UI-NAME-CHAR-PERRIN":    "Perrin",
    "UI-NAME-CHAR-RODERICH":  "Roderich",
    "UI-NAME-NPC-CH02-INGRID":"Ingrid",
    "UI-NAME-CHAR-LUND":      "Lund",
    "UI-NAME-CHAR-BALDRIC":   "Baldric",
    "UI-NAME-NPC-CH03-KAHN":  "Kahn",
    "UI-NAME-CHAR-REIN":      "Rein",
    "UI-NAME-CHAR-VERA":      "Vera",
    "UI-NAME-CHAR-FALK":      "Falk",
    "UI-NAME-CHAR-HALRIC":    "Halric",
    "UI-NAME-CHAR-ELNA":      "Elna",
    "UI-NAME-BOSS-CH02-DRUS": "Drus",
    "UI-NAME-BOSS-CH01-GARR": "Garr",
    "UI-NAME-BOSS-CH04-HAGEN":"Hagen",
    "UI-NAME-BOSS-CH05-CORBIN":"Corbin",
    "UI-NAME-BOSS-CH06-SELAS":"Selas",
    "UI-NAME-NPC-CH07-ORAN":  "Oran",
    "UI-NAME-BOSS-CH07-DELVIN":"Delvin",
    "UI-NAME-CHAR-KRAHL":     "Krahl",
    "UI-NAME-CHAR-WEISS":     "Weiss",
    "UI-NAME-BOSS-CH14-VOSK": "Vosk",
    "UI-NAME-BOSS-CH15-HOLK": "Holk",
    "UI-NAME-NPC-ELWIN":      "Elwin",
}

# Forbidden inconsistent/calque patterns across locales (every fixed LQA defect stays permanently locked out!)
FORBIDDEN_LOCALE_PATTERNS: Mapping[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "en": (
        ("placeholder_token", re.compile(r"\b(?:TODO|TBD|FIXME|PLACEHOLDER|UNTRANSLATED)\b", re.I)),
        ("midline_pause_missing_space", re.compile(r"[^\s\]]\[\.+\][^\s\[]")),
        ("trailing_space_before_tag", re.compile(r" \[(?:NL|NL2|A|X)\]")),
        ("cjk_in_en", re.compile(r"[\u3000-\u9fff\uff00-\uffef]")),
    ),
    "ja": (
        ("ascii_latin_leak", re.compile(r"[A-Za-z]{2,}")),
        ("ascii_punct_leak", re.compile(r"[?!,;:\"']|\.\.")),
        ("halfwidth_kana", re.compile(r"[\uff61-\uff9f]")),
        ("fullwidth_digit", re.compile(r"[０-９]")),
        ("single_ellipsis", re.compile(r"(?<!…)…(?!…)")),
        ("reva_short_variant", re.compile(r"(?<!ー)レヴァ")),
        ("roderich_short_variant", re.compile(r"(?<!ー)ロデリヒ")),
        ("baldric_long_variant", re.compile(r"バルドリック")),
        ("chinese_calque_ekizan", re.compile(r"駅站")),
        ("chinese_calque_saiku", re.compile(r"災区")),
        ("chinese_calque_kyugoei", re.compile(r"救護営|避難営")),
        ("chinese_calque_bare_kyubu", re.compile(r"旧部(?!下)")),
        ("gaiden_stutter", re.compile(r"外伝・第5章外伝")),
    ),
    "zh-Hans": (
        ("ascii_latin_leak", re.compile(r"[A-Za-z]{2,}")),
        ("ascii_punct_leak", re.compile(r"[?!,;:\"']|\.\.")),
        ("japanese_kana_leak", re.compile(r"[\u3040-\u30ff]")),
        ("fullwidth_digit", re.compile(r"[０-９]")),
        ("japanese_corner_quotes", re.compile(r"[「」『』]")),
        ("cormag_kuge_variant", re.compile(r"库格")),
        ("amelia_ya_typo", re.compile(r"阿米莉亚")),
        ("lyon_liang_variant", re.compile(r"里昂")),
        ("baldric_long_variant", re.compile(r"巴尔德里克")),
        ("grado_geladuo_variant", re.compile(r"格拉多|古拉多")),
        ("renais_lunaisi_variant", re.compile(r"路奈斯|雷内斯")),
        ("ch00_boss_mismatch", re.compile(r"护旗首领")),
        ("gaiden_stutter", re.compile(r"外传第5章外传")),
    ),
}

LQA_DEFECTS_FIXED: list[dict[str, Any]] = [
    {"id": "M11-LQA-001", "severity": "S2", "locale": "zh-Hans", "segments": 4,
     "summary": "Cormag inconsistently rendered as 库格 in CH-07 (UI-DESC-CHAR-FALK, ORAN/FALK talks) instead of canonical 科玛古."},
    {"id": "M11-LQA-002", "severity": "S2", "locale": "zh-Hans", "segments": 2,
     "summary": "Protagonist Amelia misspelled as 阿米莉亚 instead of canonical 阿米莉娅 in UI-DESC-NPC-ELWIN & UI-DESC-NPC-VILLAGE-REP."},
    {"id": "M11-LQA-003", "severity": "S2", "locale": "zh-Hans", "segments": 1,
     "summary": "Prince Lyon rendered as 里昂 instead of canonical 利昂 in SCN-CH18X-OPEN-01-TALK."},
    {"id": "M11-LQA-004", "severity": "S2", "locale": "zh-Hans", "segments": 3,
     "summary": "Baldric rendered as 巴尔德里克 in CH-13 battle quotes instead of canonical 巴德里克 (UI-NAME-CHAR-BALDRIC / CH-03 / SUP-017)."},
    {"id": "M11-LQA-005", "severity": "S2", "locale": "ja", "segments": 2,
     "summary": "Reva rendered as レヴァ in CH-01 notice/talk instead of canonical レーヴァ (UI-NAME-CHAR-REVA / SUP-010)."},
    {"id": "M11-LQA-006", "severity": "S2", "locale": "ja", "segments": 6,
     "summary": "Roderich rendered as ロデリヒ in CH-17/CH-18/CH-FINAL instead of canonical ローデリヒ (UI-NAME-CHAR-RODERICH / CH-02 / SUP-012)."},
    {"id": "M11-LQA-007", "severity": "S2", "locale": "ja", "segments": 3,
     "summary": "Baldric rendered as バルドリック in CH-13 battle quotes instead of canonical 40px-bound name bar バルド (UI-NAME-CHAR-BALDRIC / CH-03 / SUP-017)."},
    {"id": "M11-LQA-008", "severity": "S2", "locale": "ja", "segments": 12,
     "summary": "Chinese calque leakage in Japanese prose/UI: 駅站->宿場 (4 CH-06 segs), 災区->被災地 (4 CH-11 segs), 旧部->旧部下 (UI-TITLE-CH-07), 救護営/避難営->救護所/避難所 (3 CH-09 segs)."},
    {"id": "M11-LQA-009", "severity": "S2", "locale": "ja/zh-Hans", "segments": 2,
     "summary": "Redundant gaiden stutter in UI-NOTICE-CH05X-UNLOCKED (外伝・第5章外伝 -> 第5章外伝; 解锁外传第5章外传 -> 已解锁第5章外传)."},
    {"id": "M11-LQA-010", "severity": "S2", "locale": "en", "segments": 26,
     "summary": "Zero-width [....] pause lacked trailing word space across 28 support lines (rendering jammed e.g. 'No.If'), plus 3 trailing spaces before [NL]."},
    {"id": "M11-LQA-011", "severity": "S2", "locale": "ja/zh-Hans", "segments": 21,
     "summary": "Punctuation & CH-00 terminology normalization: 10 single-char …->…… and fullwidth 第３章->第3章 in ja; 8 Japanese corner brackets 「」/『』->“” and CH-00 护旗首领->护旗队长 in zh-Hans."},
    {"id": "M11-LQA-012", "severity": "S2", "locale": "en/ja/zh-Hans", "segments": 2,
     "summary": "Post-M4 delta independent AI LQA review: replaced JA directional mistranslation 突破口 with 魔物が迫る場所を教えてください。 in SCN-CH09-TALK-ARTUR, and fixed same-speaker 2-page talk bubble break [A][NL]->[A][NL2] in SCN-CH09-TALK-ELNA and SCN-CH09-TALK-ARTUR across en/ja/zh-Hans."},
]

_CTRL_RE = re.compile(r"\[([^\[\]]+)\]")
_OPEN_SLOTS = frozenset((
    "OpenLeft", "OpenMidLeft", "OpenRight", "OpenMidRight",
    "OpenFarLeft", "OpenFarRight", "OpenFarFarLeft", "OpenFarFarRight",
))
_TOGGLE_CTRLS = frozenset(("ToggleSmile", "ToggleMouthMove", "ToggleRed", "ToggleColorInvert"))
_M11_EMU_CONFIG_FAST = (3 << 5) | (1 << 7) | (1 << 17) | (1 << 21)

_LIBMGBA_SHOT_C = r"""
#include <mgba/core/core.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void silent_log(struct mLogger* l, int c, enum mLogLevel lv, const char* fmt, va_list a) {
    (void)l; (void)c; (void)lv; (void)fmt; (void)a;
}

struct Range { uint32_t s, e, k; };

int main(int argc, char** argv) {
    if (argc < 5) return 2;
    const char* rom_path = argv[1];
    const char* sram_path = argv[2];
    uint32_t target_frame = (uint32_t)strtoul(argv[3], NULL, 10);
    const char* out_rgb = argv[4];

    static struct Range ranges[512];
    int nrange = 0;
    for (int i = 5; i + 2 < argc && nrange < 512; i += 3) {
        ranges[nrange].s = (uint32_t)strtoul(argv[i], NULL, 10);
        ranges[nrange].e = (uint32_t)strtoul(argv[i + 1], NULL, 10);
        ranges[nrange].k = (uint32_t)strtoul(argv[i + 2], NULL, 0);
        nrange++;
    }

    struct mLogger logger = { .log = silent_log };
    mLogSetDefaultLogger(&logger);

    struct mCore* core = mCoreFind(rom_path);
    if (!core) return 3;
    core->init(core);
    mCoreInitConfig(core, NULL);
    mCoreConfigSetDefaultIntValue(&core->config, "useBios", 0);
    mCoreConfigSetDefaultIntValue(&core->config, "skipBios", 1);
    mCoreLoadConfig(core);
    if (!mCoreLoadFile(core, rom_path)) { core->deinit(core); return 4; }

    unsigned w = 0, h = 0;
    core->desiredVideoDimensions(core, &w, &h);
    color_t* fb = calloc((size_t)w * (size_t)h, sizeof(color_t));
    if (!fb) { core->deinit(core); return 5; }
    core->setVideoBuffer(core, fb, w);
    core->reset(core);

    if (strcmp(sram_path, "-") != 0) {
        FILE* sf = fopen(sram_path, "rb");
        if (!sf) { free(fb); core->deinit(core); return 6; }
        uint8_t sram[0x8000];
        size_t nr = fread(sram, 1, sizeof(sram), sf);
        fclose(sf);
        for (size_t off = 0; off < nr; off++)
            core->busWrite8(core, 0x0E000000u + (uint32_t)off, sram[off]);
        core->reset(core);
    }

    for (uint32_t f = 0; f <= target_frame; f++) {
        uint32_t keys = 0;
        for (int r = 0; r < nrange; r++) {
            if (f >= ranges[r].s && f <= ranges[r].e)
                keys |= ranges[r].k;
        }
        core->setKeys(core, keys);
        core->runFrame(core);
    }

    FILE* of = fopen(out_rgb, "wb");
    if (!of) { free(fb); core->deinit(core); return 7; }
    for (size_t i = 0; i < (size_t)w * (size_t)h; i++) {
        color_t c = fb[i];
        uint8_t rgb[3] = {
            (uint8_t)(c & 0xFFu),
            (uint8_t)((c >> 8) & 0xFFu),
            (uint8_t)((c >> 16) & 0xFFu),
        };
        fwrite(rgb, 1, 3, of);
    }
    fclose(of);
    free(fb);
    core->deinit(core);
    return 0;
}
"""

_LIBMGBA_PERF_C = r"""
#include <mgba/core/core.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>
#include <mgba/internal/arm/arm.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define STACK_CANARY_WORD 0xA55AA55Au
#define IWRAM_SP_USR 0x03007F00u

static void silent_log(struct mLogger* l, int c, enum mLogLevel lv, const char* fmt, va_list a) {
    (void)l; (void)c; (void)lv; (void)fmt; (void)a;
}

struct Range { uint32_t s, e, k; };
struct MemProbe { uint32_t addr; unsigned size; };
struct UnitScanSpec { uint32_t addr; unsigned count; };
struct UnitSnap { uint8_t valid; uint8_t x; uint8_t y; uint8_t hp; uint8_t ai1; uint8_t ai2; };
struct TileProbeSpec { uint32_t ptr_addr; unsigned x; unsigned y; };

struct PerfCtx {
    struct mCore* core;
    bool canary_armed;
    uint32_t min_sampled_sp;
    uint32_t sp_samples;
    uint32_t keys_read_events;
};

static uint32_t read_usr_sp(struct mCore* core) {
    struct ARMCore* cpu = (struct ARMCore*)core->cpu;
    uint32_t sp = 0;
    if (cpu->privilegeMode == MODE_SYSTEM || cpu->privilegeMode == MODE_USER) {
        sp = (uint32_t)cpu->gprs[ARM_SP];
    } else {
        /* User/System r13 is banked in BANK_NONE slot 5 (r8..r14 -> 0..6). */
        sp = (uint32_t)cpu->bankedRegisters[BANK_NONE][5];
    }
    return sp;
}

static void sample_sp(struct PerfCtx* ctx) {
    if (!ctx->canary_armed) return;
    uint32_t sp = read_usr_sp(ctx->core);
    if (sp >= 0x03000000u && sp <= IWRAM_SP_USR) {
        if (sp < ctx->min_sampled_sp) ctx->min_sampled_sp = sp;
        ctx->sp_samples++;
    }
}

static void on_video_frame_ended(void* context) {
    sample_sp((struct PerfCtx*)context);
}

static void on_keys_read(void* context) {
    struct PerfCtx* ctx = (struct PerfCtx*)context;
    ctx->keys_read_events++;
    sample_sp(ctx);
}

static uint32_t read_probe(struct mCore* core, uint32_t addr, unsigned size) {
    if (size == 1) return core->busRead8(core, addr);
    if (size == 2) return core->busRead16(core, addr);
    return core->busRead32(core, addr);
}

/*
 * Usage:
 *   perf <rom> <sram_or_-> <t0> <t1> <iwram_end> <gclk_addr> <prev_vcount_addr>
 *        <gmain_cb_addr> <canary_arm_frame> <stall_main_frame_or_0>
 *        <inject_zero_stack_addr_or_0>
 *        [--probe <addr> <size>]... [--key <start> <end> <mask>]...
 */
int main(int argc, char** argv) {
    if (argc < 12) return 2;
    const char* rom_path = argv[1];
    const char* sram_path = argv[2];
    uint32_t t0 = (uint32_t)strtoul(argv[3], NULL, 0);
    uint32_t t1 = (uint32_t)strtoul(argv[4], NULL, 0);
    uint32_t iwram_end = (uint32_t)strtoul(argv[5], NULL, 0);
    uint32_t gclk_addr = (uint32_t)strtoul(argv[6], NULL, 0);
    uint32_t prev_vcount_addr = (uint32_t)strtoul(argv[7], NULL, 0);
    uint32_t gmain_cb_addr = (uint32_t)strtoul(argv[8], NULL, 0);
    uint32_t canary_arm_frame = (uint32_t)strtoul(argv[9], NULL, 0);
    uint32_t stall_main_frame = (uint32_t)strtoul(argv[10], NULL, 0);
    uint32_t inject_zero_addr = (uint32_t)strtoul(argv[11], NULL, 0);

    static struct Range ranges[512];
    int nrange = 0;
    static struct MemProbe probes[64];
    int nprobe = 0;
    uint32_t watch_faction_addr = 0;
    static struct UnitScanSpec uscans[8];
    int nuscan = 0;
    static struct TileProbeSpec tprobes[16];
    int ntprobe = 0;

    for (int i = 12; i < argc; ) {
        if (strcmp(argv[i], "--key") == 0 && i + 3 < argc && nrange < 512) {
            ranges[nrange].s = (uint32_t)strtoul(argv[i + 1], NULL, 0);
            ranges[nrange].e = (uint32_t)strtoul(argv[i + 2], NULL, 0);
            ranges[nrange].k = (uint32_t)strtoul(argv[i + 3], NULL, 0);
            nrange++;
            i += 4;
        } else if (strcmp(argv[i], "--probe") == 0 && i + 2 < argc && nprobe < 64) {
            probes[nprobe].addr = (uint32_t)strtoul(argv[i + 1], NULL, 0);
            probes[nprobe].size = (unsigned)strtoul(argv[i + 2], NULL, 0);
            nprobe++;
            i += 3;
        } else if (strcmp(argv[i], "--watch-faction") == 0 && i + 1 < argc) {
            watch_faction_addr = (uint32_t)strtoul(argv[i + 1], NULL, 0);
            i += 2;
        } else if (strcmp(argv[i], "--unit-scan") == 0 && i + 2 < argc && nuscan < 8) {
            uscans[nuscan].addr = (uint32_t)strtoul(argv[i + 1], NULL, 0);
            uscans[nuscan].count = (unsigned)strtoul(argv[i + 2], NULL, 0);
            if (uscans[nuscan].count > 64) uscans[nuscan].count = 64;
            nuscan++;
            i += 3;
        } else if (strcmp(argv[i], "--tile-probe") == 0 && i + 3 < argc && ntprobe < 16) {
            tprobes[ntprobe].ptr_addr = (uint32_t)strtoul(argv[i + 1], NULL, 0);
            tprobes[ntprobe].x = (unsigned)strtoul(argv[i + 2], NULL, 0);
            tprobes[ntprobe].y = (unsigned)strtoul(argv[i + 3], NULL, 0);
            ntprobe++;
            i += 4;
        } else {
            return 2;
        }
    }

    struct mLogger logger = { .log = silent_log };
    mLogSetDefaultLogger(&logger);

    struct mCore* core = mCoreFind(rom_path);
    if (!core) return 3;
    core->init(core);
    mCoreInitConfig(core, NULL);
    mCoreConfigSetDefaultIntValue(&core->config, "useBios", 0);
    mCoreConfigSetDefaultIntValue(&core->config, "skipBios", 1);
    mCoreLoadConfig(core);
    if (!mCoreLoadFile(core, rom_path)) { core->deinit(core); return 4; }

    unsigned w = 0, h = 0;
    core->desiredVideoDimensions(core, &w, &h);
    color_t* fb = calloc((size_t)w * (size_t)h, sizeof(color_t));
    if (!fb) { core->deinit(core); return 5; }
    core->setVideoBuffer(core, fb, w);
    core->reset(core);

    if (strcmp(sram_path, "-") != 0) {
        FILE* sf = fopen(sram_path, "rb");
        if (!sf) { free(fb); core->deinit(core); return 6; }
        uint8_t sram[0x8000];
        size_t nr = fread(sram, 1, sizeof(sram), sf);
        fclose(sf);
        for (size_t off = 0; off < nr; off++)
            core->busWrite8(core, 0x0E000000u + (uint32_t)off, sram[off]);
        core->reset(core);
    }

    struct PerfCtx ctx = {
        .core = core,
        .canary_armed = false,
        .min_sampled_sp = IWRAM_SP_USR,
        .sp_samples = 0,
        .keys_read_events = 0,
    };
    struct mCoreCallbacks cbs;
    memset(&cbs, 0, sizeof(cbs));
    cbs.context = &ctx;
    cbs.videoFrameEnded = on_video_frame_ended;
    cbs.keysRead = on_keys_read;
    core->addCoreCallbacks(core, &cbs);

    uint32_t canary_lo = (iwram_end + 3u) & ~3u;
    uint32_t canary_hi = canary_lo;
    uint32_t gclk_t0 = 0, gclk_t1 = 0;
    uint32_t keys_t0 = 0, keys_t1 = 0;
    uint32_t completed_main_loops = 0;
    uint32_t missed_frame_deadlines = 0;
    uint32_t consec_missed = 0;
    uint32_t max_consec_missed = 0;
    uint32_t max_vcount = 0;
    uint32_t vals_t0[64] = {0};
    uint32_t vals_t1[64] = {0};
    uint32_t factions_seen_mask = 0;
    static struct UnitSnap usnap_t0[8][64];
    static struct UnitSnap usnap_t1[8][64];
    memset(usnap_t0, 0, sizeof(usnap_t0));
    memset(usnap_t1, 0, sizeof(usnap_t1));
    uint32_t tiles_t0[16] = {0};
    uint32_t tiles_t1[16] = {0};

    for (uint32_t f = 0; f <= t1; f++) {
        uint32_t keys = 0;
        for (int r = 0; r < nrange; r++) {
            if (f >= ranges[r].s && f <= ranges[r].e)
                keys |= ranges[r].k;
        }
        core->setKeys(core, keys);

        /* Safely arm 4-byte stack canary across [canary_lo, sp_now - 64) after frame-0 IWRAM clear. */
        if (!ctx.canary_armed && f == canary_arm_frame) {
            uint32_t sp_now = read_usr_sp(core);
            if (sp_now > canary_lo + 128u && sp_now <= IWRAM_SP_USR) {
                canary_hi = (sp_now - 64u) & ~3u;
                for (uint32_t a = canary_lo; a < canary_hi; a += 4u)
                    core->busWrite32(core, a, STACK_CANARY_WORD);
                ctx.min_sampled_sp = sp_now;
                ctx.canary_armed = true;
            }
        }

        /* Negative control hook: freeze gMainCallback in a Thumb `b .` loop while VBlank IRQs stay enabled! */
        if (stall_main_frame != 0 && f == stall_main_frame) {
            const uint32_t trap_addr = 0x0203FFF0u;
            core->busWrite16(core, trap_addr, 0xE7FEu); /* Thumb: b . (infinite main-loop hang) */
            core->busWrite32(core, gmain_cb_addr, trap_addr | 1u);
        }

        /* Negative control hook: write a zero-filled 4-byte stack word inside the canary window. */
        if (inject_zero_addr != 0 && f == t0 + 1u) {
            core->busWrite32(core, inject_zero_addr, 0x00000000u);
        }

        /* Write sentinel 0xFFFF to gBmSt.prevVCount before frame in measurement window (t0, t1];
         * ONLY real main-loop completion (OnMain / battle main loop) overwrites prevVCount with REG_VCOUNT (<228). */
        bool measure_this = (f > t0 && f <= t1);
        if (measure_this) {
            core->busWrite16(core, prev_vcount_addr, 0xFFFFu);
        }

        core->runFrame(core);
        sample_sp(&ctx);

        if (f == t0) {
            gclk_t0 = core->busRead32(core, gclk_addr);
            keys_t0 = ctx.keys_read_events;
            for (int p = 0; p < nprobe; p++)
                vals_t0[p] = read_probe(core, probes[p].addr, probes[p].size);
            if (watch_faction_addr != 0) {
                uint8_t fac = (uint8_t)core->busRead8(core, watch_faction_addr);
                factions_seen_mask |= (1u << ((fac >> 6) & 3u));
            }
            for (int s = 0; s < nuscan; s++) {
                for (unsigned idx = 0; idx < uscans[s].count; idx++) {
                    uint32_t ubase = uscans[s].addr + idx * 0x48u;
                    uint32_t pchar = core->busRead32(core, ubase + 0x00u);
                    uint32_t state = core->busRead32(core, ubase + 0x0Cu);
                    usnap_t0[s][idx].valid = (pchar != 0 && (state & 0x0001000Cu) == 0) ? 1u : 0u;
                    usnap_t0[s][idx].x = (uint8_t)core->busRead8(core, ubase + 0x10u);
                    usnap_t0[s][idx].y = (uint8_t)core->busRead8(core, ubase + 0x11u);
                    usnap_t0[s][idx].hp = (uint8_t)core->busRead8(core, ubase + 0x13u);
                    usnap_t0[s][idx].ai1 = (uint8_t)core->busRead8(core, ubase + 0x42u);
                    usnap_t0[s][idx].ai2 = (uint8_t)core->busRead8(core, ubase + 0x44u);
                }
            }
            for (int tp = 0; tp < ntprobe; tp++) {
                uint32_t table_ptr = core->busRead32(core, tprobes[tp].ptr_addr);
                if (table_ptr >= 0x02000000u && table_ptr < 0x0203FF00u) {
                    uint32_t row_ptr = core->busRead32(core, table_ptr + tprobes[tp].y * 4u);
                    if (row_ptr >= 0x02000000u && row_ptr < 0x0203FF00u)
                        tiles_t0[tp] = core->busRead16(core, row_ptr + tprobes[tp].x * 2u);
                }
            }
        }
        if (measure_this) {
            if (watch_faction_addr != 0) {
                uint8_t fac = (uint8_t)core->busRead8(core, watch_faction_addr);
                factions_seen_mask |= (1u << ((fac >> 6) & 3u));
            }
            uint16_t vc = (uint16_t)core->busRead16(core, prev_vcount_addr);
            if (vc != 0xFFFFu) {
                completed_main_loops++;
                consec_missed = 0;
                if (vc > max_vcount) max_vcount = vc;
            } else {
                missed_frame_deadlines++;
                consec_missed++;
                if (consec_missed > max_consec_missed) max_consec_missed = consec_missed;
            }
        }
        if (f == t1) {
            gclk_t1 = core->busRead32(core, gclk_addr);
            keys_t1 = ctx.keys_read_events;
            for (int p = 0; p < nprobe; p++)
                vals_t1[p] = read_probe(core, probes[p].addr, probes[p].size);
            for (int s = 0; s < nuscan; s++) {
                for (unsigned idx = 0; idx < uscans[s].count; idx++) {
                    uint32_t ubase = uscans[s].addr + idx * 0x48u;
                    uint32_t pchar = core->busRead32(core, ubase + 0x00u);
                    uint32_t state = core->busRead32(core, ubase + 0x0Cu);
                    usnap_t1[s][idx].valid = (pchar != 0 && (state & 0x0001000Cu) == 0) ? 1u : 0u;
                    usnap_t1[s][idx].x = (uint8_t)core->busRead8(core, ubase + 0x10u);
                    usnap_t1[s][idx].y = (uint8_t)core->busRead8(core, ubase + 0x11u);
                    usnap_t1[s][idx].hp = (uint8_t)core->busRead8(core, ubase + 0x13u);
                    usnap_t1[s][idx].ai1 = (uint8_t)core->busRead8(core, ubase + 0x42u);
                    usnap_t1[s][idx].ai2 = (uint8_t)core->busRead8(core, ubase + 0x44u);
                }
            }
            for (int tp = 0; tp < ntprobe; tp++) {
                uint32_t table_ptr = core->busRead32(core, tprobes[tp].ptr_addr);
                if (table_ptr >= 0x02000000u && table_ptr < 0x0203FF00u) {
                    uint32_t row_ptr = core->busRead32(core, table_ptr + tprobes[tp].y * 4u);
                    if (row_ptr >= 0x02000000u && row_ptr < 0x0203FF00u)
                        tiles_t1[tp] = core->busRead16(core, row_ptr + tprobes[tp].x * 2u);
                }
            }
        }
    }

    /* Full 4-byte word-by-word inspection across the ENTIRE [canary_lo, canary_hi) region! */
    uint32_t lowest_canary_touched = canary_hi;
    uint32_t canary_words_inspected = 0;
    if (ctx.canary_armed) {
        for (uint32_t a = canary_lo; a < canary_hi; a += 4u) {
            canary_words_inspected++;
            uint32_t wv = core->busRead32(core, a);
            if (wv != STACK_CANARY_WORD && lowest_canary_touched == canary_hi) {
                lowest_canary_touched = a;
            }
        }
    }

    printf("{\n");
    printf("  \"canary_armed\": %s,\n", ctx.canary_armed ? "true" : "false");
    printf("  \"canary_lo\": %u,\n", canary_lo);
    printf("  \"canary_hi\": %u,\n", canary_hi);
    printf("  \"canary_words_inspected\": %u,\n", canary_words_inspected);
    printf("  \"lowest_canary_touched\": %u,\n", lowest_canary_touched);
    printf("  \"min_sampled_sp\": %u,\n", ctx.min_sampled_sp);
    printf("  \"sp_samples\": %u,\n", ctx.sp_samples);
    printf("  \"window_frames\": %u,\n", t1 - t0);
    printf("  \"vblank_clock_delta\": %u,\n", gclk_t1 - gclk_t0);
    printf("  \"completed_main_loops\": %u,\n", completed_main_loops);
    printf("  \"missed_frame_deadlines\": %u,\n", missed_frame_deadlines);
    printf("  \"max_consecutive_missed_frames\": %u,\n", max_consec_missed);
    printf("  \"max_vcount_at_main_end\": %u,\n", max_vcount);
    printf("  \"main_loop_keys_read_delta\": %u,\n", keys_t1 - keys_t0);
    printf("  \"factions_seen_mask\": %u,\n", factions_seen_mask);
    printf("  \"unit_scans\": [");
    for (int s = 0; s < nuscan; s++) {
        unsigned alive0 = 0, alive1 = 0, spawned = 0, cleared = 0, moved = 0, hp_chg = 0, ai_chg = 0;
        for (unsigned idx = 0; idx < uscans[s].count; idx++) {
            if (usnap_t0[s][idx].valid) alive0++;
            if (usnap_t1[s][idx].valid) alive1++;
            if (!usnap_t0[s][idx].valid && usnap_t1[s][idx].valid) spawned++;
            if (usnap_t0[s][idx].valid && !usnap_t1[s][idx].valid) cleared++;
            if (usnap_t0[s][idx].valid && usnap_t1[s][idx].valid) {
                if (usnap_t0[s][idx].x != usnap_t1[s][idx].x || usnap_t0[s][idx].y != usnap_t1[s][idx].y)
                    moved++;
                if (usnap_t0[s][idx].hp != usnap_t1[s][idx].hp)
                    hp_chg++;
                if (usnap_t0[s][idx].ai1 != usnap_t1[s][idx].ai1 || usnap_t0[s][idx].ai2 != usnap_t1[s][idx].ai2)
                    ai_chg++;
            }
        }
        printf("%s{\"alive_t0\": %u, \"alive_t1\": %u, \"spawned\": %u, \"cleared\": %u, \"moved\": %u, \"hp_changed\": %u, \"ai_changed\": %u}",
               s ? ", " : "", alive0, alive1, spawned, cleared, moved, hp_chg, ai_chg);
    }
    printf("],\n");
    printf("  \"tiles_t0\": [");
    for (int tp = 0; tp < ntprobe; tp++) printf("%s%u", tp ? ", " : "", tiles_t0[tp]);
    printf("],\n");
    printf("  \"tiles_t1\": [");
    for (int tp = 0; tp < ntprobe; tp++) printf("%s%u", tp ? ", " : "", tiles_t1[tp]);
    printf("],\n");
    printf("  \"probes_t0\": [");
    for (int p = 0; p < nprobe; p++) printf("%s%u", p ? ", " : "", vals_t0[p]);
    printf("],\n");
    printf("  \"probes_t1\": [");
    for (int p = 0; p < nprobe; p++) printf("%s%u", p ? ", " : "", vals_t1[p]);
    printf("]\n}\n");

    free(fb);
    core->deinit(core);
    return 0;
}
"""

_GBA_KEY_BITS = {
    "A": 1 << 0, "B": 1 << 1, "SELECT": 1 << 2, "START": 1 << 3,
    "RIGHT": 1 << 4, "LEFT": 1 << 5, "UP": 1 << 6, "DOWN": 1 << 7,
    "R": 1 << 8, "L": 1 << 9,
}


class M11VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M11 Beta qualification criterion fails."""


def _load_py(name: str, rel_path: str, repo_root: Path):
    spec = importlib.util.spec_from_file_location(name, repo_root / rel_path)
    if spec is None or spec.loader is None:
        raise M11VerificationError(f"failed to load module {rel_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _verify_elf_matches_rom(
    rom_path: Path,
    elf_path: Path,
    objcopy: str,
    label: str,
    build_dir: Path,
) -> bytes:
    """Bind the inspected ELF bytewise to the booted .gba ROM via objcopy PT_LOAD comparison
    (reusing M0B's qualify_m0b.py:1707-1748 contract before trusting any ELF address or budget)."""
    rom_bytes = rom_path.read_bytes()
    rom_size = len(rom_bytes)
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"grado_m11_elfbind_{label}_", dir=build_dir) as td_str:
        elf_bin_path = Path(td_str) / "from_elf.bin"
        cp = subprocess.run(
            [
                objcopy,
                "--strip-debug",
                "-O",
                "binary",
                "--gap-fill=0xff",
                str(elf_path),
                str(elf_bin_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if cp.returncode != 0:
            raise M11VerificationError(f"{label}: objcopy failed on {elf_path}: {cp.stderr}")
        elf_bin = elf_bin_path.read_bytes()
        if len(elf_bin) > rom_size:
            raise M11VerificationError(
                f"{label}: ELF binary image ({len(elf_bin)} B) exceeds ROM size ({rom_size} B)"
            )
        # modern_rom_header.py finalize stamps the GBA title/code/checksum at 0xA0..0xBD
        # after objcopy; verify_rom_header checks that slice. Every other byte must match verbatim.
        if (
            rom_bytes[:0xA0] != elf_bin[:0xA0]
            or rom_bytes[0xBE : len(elf_bin)] != elf_bin[0xBE:]
        ):
            raise M11VerificationError(
                f"{label}: ROM bytes do not match ELF {elf_path} (stale or mismatched ROM/ELF pair)"
            )
        tail = rom_bytes[len(elf_bin) :]
        if tail and set(tail) - {0xFF, 0x00}:
            raise M11VerificationError(
                f"{label}: ROM padding past ELF end contains unexpected non-pad bytes"
            )
    return rom_bytes


def _compute_lqa_corpus_sha256(
    bindings_doc: Mapping[str, Any],
    catalogs: Mapping[str, Mapping[str, str]],
) -> str:
    """Compute canonical SHA-256 fingerprint of the trilingual corpus (segment semantic
    bindings including chapter/condition/continuations/short_ui_surface/msg_id/macro/
    speakers, speaker definitions, and all en/ja/zh-Hans strings) to bind #534 AI
    linguistic acceptance to the exact reviewed candidate."""
    h = hashlib.sha256()
    h.update(b"fe8.grado.m11.lqa-corpus.v2\n")
    seg_rows = sorted(
        (
            {
                "segment_id": s["segment_id"],
                "kind": s.get("kind"),
                "chapter": s.get("chapter"),
                "msg_id": s.get("msg_id"),
                "macro": s.get("macro"),
                "renderer": s.get("renderer"),
                "continuations": s.get("continuations"),
                "condition": s.get("condition"),
                "short_ui_surface": s.get("short_ui_surface"),
                "speaker": s.get("speaker"),
                "speakers": s.get("speakers"),
            }
            for s in bindings_doc["segments"]
        ),
        key=lambda r: r["segment_id"],
    )
    h.update(json.dumps(seg_rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    h.update(b"\n")
    speakers_doc = bindings_doc.get("speakers")
    h.update(json.dumps(speakers_doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    h.update(b"\n")
    for loc in ("en", "ja", "zh-Hans"):
        cat_rows = sorted(catalogs[loc].items())
        h.update(loc.encode("ascii"))
        h.update(b"\n")
        h.update(json.dumps(cat_rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_rgb24_png(rgb_bytes: bytes, width: int, height: int, out_png: Path) -> None:
    if len(rgb_bytes) != width * height * 3:
        raise M11VerificationError(f"RGB buffer size mismatch: {len(rgb_bytes)} != {width * height * 3}")

    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)  # filter type 0 (None)
        raw_rows.extend(rgb_bytes[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw_rows), 9)) + _chunk(b"IEND", b"")
    out_png.write_bytes(png)


def _control_signature(text: str) -> tuple[list[str], list[str], dict[str, int]]:
    toks = _CTRL_RE.findall(text)
    sig: list[str] = []
    faces: list[str] = []
    toggle_counts = {t: 0 for t in _TOGGLE_CTRLS}
    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok == "LoadFace":
            fid = toks[i + 1] if i + 1 < len(toks) else "<MISSING>"
            faces.append(fid)
            sig.append(f"LoadFace:{fid}")
            i += 2
            continue
        if tok in _OPEN_SLOTS:
            sig.append(tok)
        elif tok in _TOGGLE_CTRLS:
            toggle_counts[tok] += 1
            sig.append(tok)
        elif tok in ("ClearFace", "BreakTalk", "SendToBack", "Yes", "No", "BuySell", "ShopContinue"):
            sig.append(tok)
        elif tok in ("NL", "NL2", "A", "X") or (tok and set(tok) <= {"."}):
            pass
        else:
            sig.append(f"CTRL:{tok}")
        i += 1
    return sig, faces, toggle_counts


# =============================================================================
# 1. TEST-I18N-LQA (#534-Authorized Full-Corpus Trilingual Linguistic QA)
# =============================================================================
def check_m11_i18n_lqa(
    repo_root: Path = REPO_ROOT,
    *,
    text_dir: Path | None = None,
    review_record_path: Path | None = None,
    verify_release_providers: bool = True,
    require_current_review: bool = True,
) -> dict[str, Any]:
    """Run automated structural/glossary/control/leakage regression checks across all
    1,003 x 3 = 3,009 trilingual strings AND separately verify #534 AI linguistic
    acceptance bound to the exact reviewed candidate corpus SHA-256."""
    repo_root = repo_root.resolve()
    tdir = (text_dir if text_dir is not None else repo_root / "examples/restoration-of-grado/text").resolve()
    rec_path = (
        review_record_path
        if review_record_path is not None
        else repo_root / DEFAULT_LQA_REVIEW_RECORD_REL
    ).resolve()
    adapter = _load_py("grado_text_adapter_m11", "examples/restoration-of-grado/text/adapter.py", repo_root)

    try:
        validated = adapter.validate_grado_bindings(tdir, repo_root=repo_root)
        release_info = (
            adapter.check_grado_release_providers(tdir, repo_root=repo_root)
            if verify_release_providers
            else None
        )
    except Exception as exc:
        raise M11VerificationError(f"TEST-I18N-LQA adapter validation failed: {exc}") from exc

    bdoc = validated["bindings"]
    cats = validated["catalogs"]
    segs = bdoc["segments"]
    speakers = bdoc["speakers"]

    if len(segs) < 1003:
        raise M11VerificationError(f"expected >= 1003 segments, got {len(segs)}")

    errors: list[str] = []
    controls_checked = 0
    glossary_hits = 0

    # Verify exact UI-NAME-* canonical glossary bindings across en, ja, zh-Hans
    for ui_sid, entity in UI_NAME_GLOSSARY_MAP.items():
        exp_en, exp_ja, exp_zh = CANONICAL_GLOSSARY[entity]
        for loc, exp_val in (("en", exp_en), ("ja", exp_ja), ("zh-Hans", exp_zh)):
            actual = _CTRL_RE.sub("", cats[loc][ui_sid])
            if actual != exp_val:
                errors.append(f"glossary UI mismatch {loc}:{ui_sid}: got {actual!r}, expected {exp_val!r}")
            else:
                glossary_hits += 1

    for seg in segs:
        sid = seg["segment_id"]
        rend = seg["renderer"]
        sp_list = seg.get("speakers") or ([seg["speaker"]] if seg.get("speaker") else [])
        allowed_fids = {speakers[sp]["fid_token"] for sp in sp_list if sp in speakers and speakers[sp].get("fid_token")}

        sigs: dict[str, list[str]] = {}
        en_raw = cats["en"][sid]
        for loc in ("en", "ja", "zh-Hans"):
            raw = cats[loc][sid]
            stripped = _CTRL_RE.sub("", raw)
            if not stripped.strip():
                errors.append(f"{loc}:{sid}: empty visible string")
            if "[" in stripped or "]" in stripped:
                errors.append(f"{loc}:{sid}: stray unmatched bracket")
            if not raw.endswith("[X]") or raw.count("[X]") != 1:
                errors.append(f"{loc}:{sid}: invalid [X] terminator")
            if loc != "en" and raw == en_raw:
                errors.append(f"{loc}:{sid}: untranslated English copy")

            sig, faces, tcounts = _control_signature(raw)
            sigs[loc] = sig
            controls_checked += len(sig)
            for tg, cnt in tcounts.items():
                if cnt % 2 != 0:
                    errors.append(f"{loc}:{sid}: unbalanced [{tg}] ({cnt})")
            if allowed_fids and faces:
                extra = set(faces) - allowed_fids
                if extra:
                    errors.append(f"{loc}:{sid}: undeclared face FID {sorted(extra)} (allowed {sorted(allowed_fids)})")
            if seg["kind"] == "support" and len(set(faces)) != 2:
                errors.append(f"{loc}:{sid}: support segment must load exactly 2 speaker faces, got {faces}")

            # Page-structure validation for Talk & Box renderers
            if rend == "talk_dialogue_240":
                if any(bad in raw for bad in ("[A][A]", "[NL][NL]", "[NL2][NL]", "[NL][A]", "[NL2][A]")):
                    errors.append(f"{loc}:{sid}: malformed talk pagination sequence")
                if not raw.endswith("[A][X]") and "[Yes]" not in raw and "[No]" not in raw:
                    errors.append(f"{loc}:{sid}: talk segment missing [A] before [X]")

            # Locale-specific forbidden patterns (leakage, terminology variants, calques, punctuation, spacing)
            for pname, pat in FORBIDDEN_LOCALE_PATTERNS[loc]:
                target = raw if pname in ("midline_pause_missing_space", "trailing_space_before_tag") else stripped
                if pat.search(target):
                    errors.append(f"{loc}:{sid}: forbidden pattern {pname} in {target[:80]!r}")

            # Quote balance & encoding purity
            if loc == "ja":
                if stripped.count("「") != stripped.count("」") or stripped.count("『") != stripped.count("』") or stripped.count("（") != stripped.count("）"):
                    errors.append(f"ja:{sid}: unbalanced Japanese quotes/parens")
                for ch in stripped:
                    try:
                        ch.encode("cp932")
                    except UnicodeEncodeError:
                        if ch not in ("—", "…", "「", "」", "『", "』"):
                            errors.append(f"ja:{sid}: non-CP932 character U+{ord(ch):04X}")
                            break
            elif loc == "zh-Hans":
                if stripped.count("“") != stripped.count("”") or stripped.count("《") != stripped.count("》") or stripped.count("（") != stripped.count("）"):
                    errors.append(f"zh-Hans:{sid}: unbalanced Chinese quotes/parens")
                for ch in stripped:
                    try:
                        ch.encode("gb2312")
                    except UnicodeEncodeError:
                        if ch not in ("—", "…", "“", "”", "‘", "’", "・", "·"):
                            errors.append(f"zh-Hans:{sid}: non-GB2312 character U+{ord(ch):04X}")
                            break

        if not (sigs["en"] == sigs["ja"] == sigs["zh-Hans"]):
            errors.append(
                f"{sid}: control/speaker parity mismatch en={sigs['en']} ja={sigs['ja']} zh={sigs['zh-Hans']}"
            )

    if errors:
        raise M11VerificationError(f"TEST-I18N-LQA automated regression found {len(errors)} defect(s): {errors[:8]}")

    # 1. Automated structural/glossary/control/leakage regression results (explicitly NOT semantic LQA acceptance!)
    automated_lqa_checks: dict[str, Any] = {
        "status": "ok",
        "scope": "structural-control-glossary-leakage-encoding-regression-only",
        "proves_semantic_or_gameplay_fidelity": False,
        "segments_checked": len(segs),
        "locales_checked": ["en", "ja", "zh-Hans"],
        "localized_strings_checked": len(segs) * 3,
        "canonical_glossary_entries": len(CANONICAL_GLOSSARY),
        "ui_name_glossary_assertions": glossary_hits,
        "control_tokens_parity_verified": controls_checked,
        "release_providers": release_info,
    }

    # 2. Candidate-bound #534 AI linguistic acceptance (tied strictly to reviewed_corpus_sha256
    #    AND requiring open_s1_defects == 0 and open_s2_defects == 0 as strict non-bool ints!)
    actual_corpus_sha256 = _compute_lqa_corpus_sha256(bdoc, cats)
    review_rec: dict[str, Any] | None = None
    if rec_path.is_file():
        review_rec = json.loads(rec_path.read_text(encoding="utf-8"))

    def _is_strict_zero_int(val: Any) -> bool:
        return isinstance(val, int) and not isinstance(val, bool) and val == 0

    review_matches_corpus = (
        isinstance(review_rec, dict)
        and review_rec.get("schema") == "fe8.grado.m11.ai-lqa-review-record.v1"
        and review_rec.get("authorization_issue") == "#534"
        and review_rec.get("review_kind") == "autonomous-ai-semantic-and-gameplay-fidelity-review"
        and review_rec.get("human_native_review_claimed") is False
        and review_rec.get("locales_reviewed") == ["en", "ja", "zh-Hans"]
        and review_rec.get("acceptance_status") == "ai-lqa-accepted"
        and review_rec.get("reviewed_corpus_sha256") == actual_corpus_sha256
        and review_rec.get("segments_reviewed") == len(segs)
        and review_rec.get("localized_strings_reviewed") == len(segs) * 3
    )
    raw_s1 = review_rec.get("open_s1_defects") if isinstance(review_rec, dict) else None
    raw_s2 = review_rec.get("open_s2_defects") if isinstance(review_rec, dict) else None
    defects_clear = _is_strict_zero_int(raw_s1) and _is_strict_zero_int(raw_s2)
    review_current = review_matches_corpus and defects_clear

    if review_current and review_rec is not None:
        ai_lqa_acceptance: dict[str, Any] = {
            "status": "ai-lqa-accepted",
            "is_current": True,
            "authorization_issue": review_rec["authorization_issue"],
            "lqa_authority": LQA_AUTHORITY_STATEMENT,
            "human_native_review_claimed": bool(review_rec.get("human_native_review_claimed", False)),
            "review_record": str(rec_path.relative_to(repo_root)) if rec_path.is_relative_to(repo_root) else str(rec_path),
            "reviewed_corpus_sha256": review_rec["reviewed_corpus_sha256"],
            "actual_corpus_sha256": actual_corpus_sha256,
            "defects_fixed_in_m11": len(review_rec.get("defects_fixed_in_review", [])),
            "open_s1_defects": 0,
            "open_s2_defects": 0,
        }
    elif review_matches_corpus and review_rec is not None:
        ai_lqa_acceptance = {
            "status": "blocked-open-defects",
            "is_current": False,
            "authorization_issue": review_rec["authorization_issue"],
            "lqa_authority": (
                "blocked-open-defects (#534 AI linguistic review record matches corpus digest "
                "but records non-zero or invalid open_s1_defects/open_s2_defects blockers)"
            ),
            "human_native_review_claimed": bool(review_rec.get("human_native_review_claimed", False)),
            "review_record": str(rec_path.relative_to(repo_root)) if rec_path.is_relative_to(repo_root) else str(rec_path),
            "reviewed_corpus_sha256": review_rec["reviewed_corpus_sha256"],
            "actual_corpus_sha256": actual_corpus_sha256,
            "defects_fixed_in_m11": len(review_rec.get("defects_fixed_in_review", [])),
            "open_s1_defects": raw_s1,
            "open_s2_defects": raw_s2,
        }
        if require_current_review:
            raise M11VerificationError(
                f"TEST-I18N-LQA #534 AI linguistic acceptance blocked: open S1/S2 defects must both be 0 "
                f"(open_s1_defects={raw_s1!r}, open_s2_defects={raw_s2!r})"
            )
    else:
        ai_lqa_acceptance = {
            "status": "stale-review-required",
            "is_current": False,
            "authorization_issue": "#534",
            "lqa_authority": (
                "stale-review-required (candidate corpus digest does not match #534 reviewed "
                "lqa_review_record.json; automated regression checks alone cannot assert semantic "
                "or gameplay-reward fidelity)"
            ),
            "human_native_review_claimed": False,
            "review_record": str(rec_path.relative_to(repo_root)) if rec_path.is_relative_to(repo_root) else str(rec_path),
            "reviewed_corpus_sha256": review_rec.get("reviewed_corpus_sha256") if isinstance(review_rec, dict) else None,
            "actual_corpus_sha256": actual_corpus_sha256,
            "defects_fixed_in_m11": len(review_rec.get("defects_fixed_in_review", [])) if isinstance(review_rec, dict) else 0,
            "open_s1_defects": None,
            "open_s2_defects": None,
        }
        if require_current_review:
            raise M11VerificationError(
                f"TEST-I18N-LQA #534 AI linguistic acceptance is stale/review-required: "
                f"actual corpus sha256={actual_corpus_sha256[:16]}... != "
                f"reviewed={str(ai_lqa_acceptance['reviewed_corpus_sha256'])[:16]}..."
            )

    return {
        "status": "ok" if review_current else ("blocked-open-defects" if review_matches_corpus else "review-required"),
        "contract": "TEST-I18N-LQA",
        "automated_lqa_checks": automated_lqa_checks,
        "ai_lqa_acceptance": ai_lqa_acceptance,
    }


def check_m11_i18n_lqa_negative_controls(
    repo_root: Path = REPO_ROOT,
    *,
    text_dir: Path | None = None,
    review_record_path: Path | None = None,
) -> dict[str, Any]:
    """Prove:
      1) Automated TEST-I18N-LQA fails closed on English leakage, mismatched face ID,
         broken terminology, Japanese calques, and malformed control tokens WITH
         require_current_review=False (decoupled from digest invalidation!).
      2) Mutating a gameplay reward number preserves automated checks while failing strict
         #534 corpus-digest acceptance.
      3) Mutating ONLY a segment's semantic condition binding (leaving all prose bytes
         identical) preserves automated checks while failing strict #534 corpus-digest
         acceptance (`review-required`).
      4) Recording non-zero or invalid open_s1_defects / open_s2_defects with an otherwise
         valid, current-digest review record (seeded from the selected review_record_path)
         is rejected by the acceptance predicate!"""
    repo_root = repo_root.resolve()
    src_tdir = (text_dir if text_dir is not None else repo_root / "examples/restoration-of-grado/text").resolve()
    src_rec = (
        review_record_path
        if review_record_path is not None
        else repo_root / DEFAULT_LQA_REVIEW_RECORD_REL
    ).resolve()
    if not src_rec.is_file():
        raise M11VerificationError(f"missing LQA review record: {src_rec}")
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}

    cases = (
        (
            "english_leakage_in_ja",
            "catalog.ja.json",
            "UI-TITLE-CH-00",
            "Funeral of an Empire[X]",
            ("untranslated English copy", "ascii_latin_leak"),
        ),
        (
            "mismatched_face_id",
            "catalog.zh-Hans.json",
            "SCN-CH00-REINFORCE-WARN",
            "[OpenMidRight][LoadFace][FID_Amelia]陛下的护旗队，还伏在陵门里。[A][X]",
            ("portrait ID 0x0019 is not bound by segment speakers", "undeclared face FID", "control/speaker parity mismatch"),
        ),
        (
            "broken_terminology_zh_cormag",
            "catalog.zh-Hans.json",
            "UI-DESC-CHAR-FALK",
            "只愿追随库格归队的[NL]格伦旧部飞龙骑士。[X]",
            ("cormag_kuge_variant",),
        ),
        (
            "broken_terminology_ja_calque",
            "catalog.ja.json",
            "UI-OBJ-CH-06",
            "駅站へ到達[X]",
            ("chinese_calque_ekizan",),
        ),
        (
            "malformed_control_token",
            "catalog.ja.json",
            "SCN-CH00-REINFORCE-WARN",
            "__INJECT_UNBALANCED_TOGGLE_SMILE__",
            ("unbalanced [ToggleSmile]",),
        ),
    )
    for cname, fname, seg_id, bad_val, expected_tokens in cases:
        with tempfile.TemporaryDirectory(prefix=f"grado_m11_lqaneg_{cname}_", dir=build_dir) as td_str:
            td = Path(td_str)
            for item in ("bindings.json", "catalog.en.json", "catalog.ja.json", "catalog.zh-Hans.json", "textdefs.txt"):
                shutil.copy2(src_tdir / item, td / item)
            if bad_val == "__INJECT_UNBALANCED_TOGGLE_SMILE__":
                for loc_fn in ("catalog.en.json", "catalog.ja.json", "catalog.zh-Hans.json"):
                    ldoc = json.loads((td / loc_fn).read_text(encoding="utf-8"))
                    ldoc["strings"][seg_id] = ldoc["strings"][seg_id].replace("[A][X]", "[ToggleSmile][A][X]", 1)
                    (td / loc_fn).write_text(json.dumps(ldoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            else:
                doc = json.loads((td / fname).read_text(encoding="utf-8"))
                doc["strings"][seg_id] = bad_val
                (td / fname).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            try:
                # Decouple automated-defect detection from corpus-digest invalidation!
                check_m11_i18n_lqa(
                    repo_root,
                    text_dir=td,
                    review_record_path=src_rec,
                    verify_release_providers=False,
                    require_current_review=False,
                )
            except M11VerificationError as err:
                msg = str(err)
                is_automated = (
                    "automated regression found" in msg
                    or "adapter validation failed" in msg
                )
                if not is_automated or not any(tok in msg for tok in expected_tokens):
                    raise M11VerificationError(
                        f"negative control {cname} failed for unexpected reason (expected automated "
                        f"defect {expected_tokens}): {msg}"
                    )
                results[cname] = msg[:200]
            else:
                raise M11VerificationError(f"negative control {cname} unexpectedly passed with require_current_review=False!")

    # Semantic reward-mutation negative control (#534 honesty proof):
    # Mutating a gameplay reward number ("1000" -> "9000") preserves all structural,
    # control-code, glossary, and encoding constraints, so automated_lqa_checks stays "ok"
    # while ai_lqa_acceptance MUST report stale-review-required (open_s1/s2=None) and fail closed!
    with tempfile.TemporaryDirectory(prefix="grado_m11_lqaneg_reward_", dir=build_dir) as td_str:
        td = Path(td_str)
        for item in ("bindings.json", "catalog.en.json", "catalog.ja.json", "catalog.zh-Hans.json", "textdefs.txt"):
            shutil.copy2(src_tdir / item, td / item)
        doc = json.loads((td / "catalog.ja.json").read_text(encoding="utf-8"))
        orig = doc["strings"]["SCN-CH05-VISIT-STEWARD"]
        if "1000" not in orig:
            raise M11VerificationError(f"expected '1000' reward in ja SCN-CH05-VISIT-STEWARD, got {orig!r}")
        doc["strings"]["SCN-CH05-VISIT-STEWARD"] = orig.replace("1000", "9000", 1)
        (td / "catalog.ja.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        non_strict = check_m11_i18n_lqa(
            repo_root,
            text_dir=td,
            review_record_path=src_rec,
            verify_release_providers=False,
            require_current_review=False,
        )
        if (
            non_strict["automated_lqa_checks"]["status"] != "ok"
            or non_strict["ai_lqa_acceptance"]["status"] != "stale-review-required"
            or non_strict["ai_lqa_acceptance"]["is_current"] is not False
            or non_strict["ai_lqa_acceptance"]["open_s1_defects"] is not None
            or non_strict["ai_lqa_acceptance"]["open_s2_defects"] is not None
        ):
            raise M11VerificationError(f"reward-mutation negative control did not separate automated vs AI acceptance: {non_strict}")

        try:
            check_m11_i18n_lqa(
                repo_root,
                text_dir=td,
                review_record_path=src_rec,
                verify_release_providers=False,
                require_current_review=True,
            )
        except M11VerificationError as err:
            results["mutated_reward_invalidates_ai_acceptance"] = {
                "automated_lqa_status": non_strict["automated_lqa_checks"]["status"],
                "ai_lqa_status": non_strict["ai_lqa_acceptance"]["status"],
                "strict_error": str(err)[:160],
            }
        else:
            raise M11VerificationError("mutated reward number unexpectedly passed strict check_m11_i18n_lqa!")

    # Condition-only negative control (#534 branch-binding proof):
    # Mutating ONLY CHOICE-CH02-LEGITIMACY.CENTRAL.CONFIRM's semantic condition from
    # CENTRAL/1 to LOCAL/3 leaves all en/ja/zh-Hans prose bytes identical and still passes
    # adapter/automated checks, yet MUST invalidate the corpus digest to review-required!
    with tempfile.TemporaryDirectory(prefix="grado_m11_lqaneg_cond_", dir=build_dir) as td_str:
        td = Path(td_str)
        for item in ("bindings.json", "catalog.en.json", "catalog.ja.json", "catalog.zh-Hans.json", "textdefs.txt"):
            shutil.copy2(src_tdir / item, td / item)
        bdoc_mut = json.loads((td / "bindings.json").read_text(encoding="utf-8"))
        mutated_target = False
        for seg in bdoc_mut["segments"]:
            if seg["segment_id"] == "CHOICE-CH02-LEGITIMACY.CENTRAL.CONFIRM":
                cond = seg.get("condition")
                if not isinstance(cond, dict) or cond.get("alias") != "GRADO_FLAG_CH02_CENTRAL" or cond.get("value") != 1:
                    raise M11VerificationError(
                        f"unexpected baseline condition on CHOICE-CH02-LEGITIMACY.CENTRAL.CONFIRM: {cond!r}"
                    )
                seg["condition"] = {
                    "kind": "choice_option",
                    "field": "GRADO_STATE_LEGITIMACY",
                    "alias": "GRADO_FLAG_CH02_LOCAL",
                    "value": 3,
                }
                mutated_target = True
                break
        if not mutated_target:
            raise M11VerificationError("missing CHOICE-CH02-LEGITIMACY.CENTRAL.CONFIRM in bindings.json")
        (td / "bindings.json").write_text(json.dumps(bdoc_mut, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        non_strict_cond = check_m11_i18n_lqa(
            repo_root,
            text_dir=td,
            review_record_path=src_rec,
            verify_release_providers=False,
            require_current_review=False,
        )
        if (
            non_strict_cond["status"] != "review-required"
            or non_strict_cond["automated_lqa_checks"]["status"] != "ok"
            or non_strict_cond["ai_lqa_acceptance"]["status"] != "stale-review-required"
            or non_strict_cond["ai_lqa_acceptance"]["is_current"] is not False
            or non_strict_cond["ai_lqa_acceptance"]["open_s1_defects"] is not None
            or non_strict_cond["ai_lqa_acceptance"]["open_s2_defects"] is not None
        ):
            raise M11VerificationError(
                f"condition-only negative control did not invalidate AI acceptance to review-required: {non_strict_cond}"
            )

        try:
            check_m11_i18n_lqa(
                repo_root,
                text_dir=td,
                review_record_path=src_rec,
                verify_release_providers=False,
                require_current_review=True,
            )
        except M11VerificationError as err:
            results["mutated_condition_invalidates_ai_acceptance"] = {
                "top_level_status": non_strict_cond["status"],
                "automated_lqa_status": non_strict_cond["automated_lqa_checks"]["status"],
                "ai_lqa_status": non_strict_cond["ai_lqa_acceptance"]["status"],
                "strict_error": str(err)[:160],
            }
        else:
            raise M11VerificationError("mutated segment condition unexpectedly passed strict check_m11_i18n_lqa!")

    # Recorded S1/S2 blocker negative controls (exact matching corpus digest + ai-lqa-accepted status!):
    base_rec = json.loads(src_rec.read_text(encoding="utf-8"))
    blocker_cases = (
        ("open_s1_blocker_rejected", {"open_s1_defects": 1, "open_s2_defects": 0}),
        ("open_s2_blocker_rejected", {"open_s1_defects": 0, "open_s2_defects": 1}),
        ("negative_s2_blocker_rejected", {"open_s1_defects": 0, "open_s2_defects": -1}),
        ("bool_s1_blocker_rejected", {"open_s1_defects": False, "open_s2_defects": 0}),
    )
    with tempfile.TemporaryDirectory(prefix="grado_m11_lqaneg_blockers_", dir=build_dir) as td_str:
        td = Path(td_str)
        for bname, overrides in blocker_cases:
            rec_copy = dict(base_rec)
            rec_copy.update(overrides)
            rec_p = td / f"{bname}.json"
            rec_p.write_text(json.dumps(rec_copy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            non_strict = check_m11_i18n_lqa(
                repo_root,
                text_dir=src_tdir,
                review_record_path=rec_p,
                verify_release_providers=False,
                require_current_review=False,
            )
            if (
                non_strict["status"] != "blocked-open-defects"
                or non_strict["ai_lqa_acceptance"]["status"] != "blocked-open-defects"
                or non_strict["ai_lqa_acceptance"]["is_current"] is not False
            ):
                raise M11VerificationError(
                    f"blocker negative control {bname} did not report blocked-open-defects: {non_strict}"
                )

            try:
                check_m11_i18n_lqa(
                    repo_root,
                    text_dir=src_tdir,
                    review_record_path=rec_p,
                    verify_release_providers=False,
                    require_current_review=True,
                )
            except M11VerificationError as err:
                msg = str(err)
                if "open S1/S2 defects must both be 0" not in msg:
                    raise M11VerificationError(f"blocker negative control {bname} failed for wrong reason: {msg}")
                results[bname] = msg[:200]
            else:
                raise M11VerificationError(f"blocker negative control {bname} unexpectedly passed!")

    # Provenance mutation negative controls (#534 AI-vs-human boundary & full-locale coverage):
    # Even with an exact matching corpus digest and S1/S2 == 0, claiming human native review
    # or omitting a reviewed locale MUST invalidate acceptance to stale-review-required and fail closed!
    provenance_cases = (
        ("human_native_claim_rejected", {"human_native_review_claimed": True}),
        ("missing_locale_rejected", {"locales_reviewed": ["en", "ja"]}),
    )
    with tempfile.TemporaryDirectory(prefix="grado_m11_lqaneg_prov_", dir=build_dir) as td_str:
        td = Path(td_str)
        for pname, overrides in provenance_cases:
            rec_copy = dict(base_rec)
            rec_copy.update(overrides)
            rec_p = td / f"{pname}.json"
            rec_p.write_text(json.dumps(rec_copy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            non_strict = check_m11_i18n_lqa(
                repo_root,
                text_dir=src_tdir,
                review_record_path=rec_p,
                verify_release_providers=False,
                require_current_review=False,
            )
            if (
                non_strict["status"] != "review-required"
                or non_strict["ai_lqa_acceptance"]["status"] != "stale-review-required"
                or non_strict["ai_lqa_acceptance"]["is_current"] is not False
            ):
                raise M11VerificationError(
                    f"provenance negative control {pname} did not report stale-review-required: {non_strict}"
                )

            try:
                check_m11_i18n_lqa(
                    repo_root,
                    text_dir=src_tdir,
                    review_record_path=rec_p,
                    verify_release_providers=False,
                    require_current_review=True,
                )
            except M11VerificationError as err:
                results[pname] = str(err)[:200]
            else:
                raise M11VerificationError(f"provenance negative control {pname} unexpectedly passed!")

    return results


# =============================================================================
# 2. TEST-TEXT-CJK-GLYPHS (Full System & Talk Glyph Coverage + Huffman + Render Probes)
# =============================================================================
def _strip_known_control_tags(text: str, known_control_tokens: frozenset[str]) -> str:
    """Strip ONLY known FE8 control tags defined in textdefs.txt; preserve any literal bracketed text."""
    return _CTRL_RE.sub(lambda m: "" if m.group(1) in known_control_tokens else m.group(0), text)


def _verify_cjk_text_coverage(
    locale: str,
    style: str,
    text: str,
    codepoints: Mapping[str, Mapping[str, set[int]]],
    label: str,
    *,
    is_raw_ui: bool = False,
    known_control_tokens: frozenset[str] | None = None,
) -> int:
    """Validate every visible non-ASCII character has a glyph in the target font table.
    Raw expansion UI strings (is_raw_ui=True) treat '[' and ']' as literal visible text
    (e.g. '[テキストなし]', '[缺少文本]') and NEVER strip bracketed substrings; control-tagged
    FE8 dialogue strings strip ONLY known textdefs.txt control tokens."""
    if is_raw_ui:
        plain = text
    elif known_control_tokens is not None:
        plain = _strip_known_control_tags(text, known_control_tokens)
    else:
        plain = _CTRL_RE.sub("", text)
    checked = 0
    for ch in plain:
        cp = ord(ch)
        if cp >= 0x80:
            checked += 1
            if cp not in codepoints[locale][style]:
                raise M11VerificationError(
                    f"TEST-TEXT-CJK-GLYPHS missing glyph U+{cp:04X} ({ch!r}) in {locale}.{style} for {label}"
                )
    return checked


def check_m11_cjk_glyphs(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify 100% System & Talk glyph coverage across all 1,003 Grado segments + raw
    dynamic expansion UI strings (including bracketed visible text like '[テキストなし]'
    and '[缺少文本]'), exact Huffman roundtrip across all 3 locales, 3,009 native C
    render probes (<=240px / <=192px / <=40px), and unmapped-scalar negative controls."""
    repo_root = repo_root.resolve()
    tdir = repo_root / "examples/restoration-of-grado/text"
    fdir = repo_root / "graphics/fonts/grado"

    font_cps: dict[str, dict[str, set[int]]] = {}
    for loc in ("ja", "zh-Hans"):
        font_cps[loc] = {}
        for st in ("system", "talk"):
            raw = (fdir / f"{loc}.{st}.codepoints.u32le").read_bytes()
            font_cps[loc][st] = set(struct.unpack(f"<{len(raw) // 4}I", raw))

    bindings = json.loads((tdir / "bindings.json").read_text(encoding="utf-8"))
    rend_by_seg = {s["segment_id"]: s["renderer"] for s in bindings["segments"]}
    defs = load_english_definitions(tdir / "textdefs.txt")
    known_control_tokens = frozenset(defs.keys())

    cjk_scalars_checked = 0
    dynamic_ui_checked = 0
    raw_bracketed_ui_scalars_checked: dict[str, int] = {}
    huffman_stats: dict[str, dict[str, int]] = {}

    for loc in ("en", "ja", "zh-Hans"):
        cat = json.loads((tdir / f"catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
        streams: list[bytes] = []
        for sid, text in sorted(cat.items()):
            if loc in ("ja", "zh-Hans"):
                rend = rend_by_seg[sid]
                req_styles = (
                    ("system", "talk")
                    if rend == "box_dialogue_192"
                    else (("system",) if rend in ("character_name_40", "system_default_240") else ("talk",))
                )
                for st in req_styles:
                    cjk_scalars_checked += _verify_cjk_text_coverage(
                        loc,
                        st,
                        text,
                        font_cps,
                        sid,
                        is_raw_ui=False,
                        known_control_tokens=known_control_tokens,
                    )
            streams.append(encode_english_source_text(text, defs, source_name=f"{loc}:{sid}"))
        hcat = build_catalog(tuple(streams), suffix_share=True, bit_framed=True)
        for idx, expected in enumerate(streams):
            if hcat.decode_entry(idx) != expected:
                raise M11VerificationError(f"TEST-TEXT-CJK-GLYPHS Huffman roundtrip failed for {loc}[{idx}]")
        huffman_stats[loc] = {
            "segments": len(streams),
            "raw_bytes": sum(len(s) for s in streams),
            "compressed_bytes": len(hcat.compressed_blob),
        }

    # Verify raw dynamic expansion UI strings (language selector, save notices, config labels,
    # and bracketed visible labels like '[テキストなし]' / '[缺少文本]' with is_raw_ui=True!).
    for loc in ("ja", "zh-Hans"):
        exp_cat_path = repo_root / f"texts/expansion/catalog.{loc}.json"
        if exp_cat_path.is_file():
            exp_doc = json.loads(exp_cat_path.read_text(encoding="utf-8"))
            entries = exp_doc.get("entries") or exp_doc.get("strings") or {}
            if isinstance(entries, dict):
                bracketed_count = 0
                for key, val in entries.items():
                    sval = val.get("text", "") if isinstance(val, dict) else (val if isinstance(val, str) else "")
                    if sval:
                        n_checked = _verify_cjk_text_coverage(
                            loc,
                            "system",
                            sval,
                            font_cps,
                            f"expansion:{key}",
                            is_raw_ui=True,
                        )
                        cjk_scalars_checked += n_checked
                        if "[" in sval and "]" in sval:
                            bracketed_count += n_checked
                        dynamic_ui_checked += 1
                if bracketed_count <= 0:
                    raise M11VerificationError(
                        f"TEST-TEXT-CJK-GLYPHS expected >0 non-ASCII scalars verified inside raw bracketed UI strings for {loc}"
                    )
                raw_bracketed_ui_scalars_checked[loc] = bracketed_count

    # Full 3,009/3,009 native C render probes (real src/fontgrp.c width + glyph rendering!)
    m0b = _load_py("grado_m0b_m11", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    render_probe = m0b.check_native_render_probe(repo_root)
    if render_probe["probed_records"] < 3009 or render_probe["max_measured_px"] > 240:
        raise M11VerificationError(f"native render probe failed: {render_probe}")

    # Negative control 1: unmapped CJK scalar U+9FFF in control-tagged dialogue MUST fail closed!
    neg_err = ""
    try:
        _verify_cjk_text_coverage(
            "zh-Hans",
            "talk",
            "测试\u9FFF[X]",
            font_cps,
            "neg_control_unmapped",
            is_raw_ui=False,
            known_control_tokens=known_control_tokens,
        )
    except M11VerificationError as err:
        neg_err = str(err)
    else:
        raise M11VerificationError("negative control unmapped CJK scalar U+9FFF was not rejected!")

    # Negative control 2: unmapped CJK scalar inside literal brackets of a raw UI string MUST fail closed!
    neg_raw_bracket_err = ""
    try:
        _verify_cjk_text_coverage(
            "zh-Hans",
            "system",
            "[缺少\u9FFF文本]",
            font_cps,
            "neg_control_raw_bracketed_ui",
            is_raw_ui=True,
        )
    except M11VerificationError as err:
        neg_raw_bracket_err = str(err)
    else:
        raise M11VerificationError("negative control unmapped CJK scalar inside raw bracketed UI string was not rejected!")

    return {
        "status": "ok",
        "contract": "TEST-TEXT-CJK-GLYPHS",
        "missing_glyphs": 0,
        "tofu_or_fallback_count": 0,
        "cjk_scalars_verified": cjk_scalars_checked,
        "dynamic_ui_strings_verified": dynamic_ui_checked,
        "raw_bracketed_ui_scalars_verified": raw_bracketed_ui_scalars_checked,
        "huffman_roundtrip": huffman_stats,
        "native_render_probe": render_probe,
        "negative_control_unmapped_scalar": neg_err,
        "negative_control_raw_bracketed_ui_unmapped_scalar": neg_raw_bracket_err,
    }


# =============================================================================
# 3. TEST-REGRESSION-SUITE (Native C Beta QA: SKIP-SAFE, SAVE-COMPAT, SOFTLOCK, AI, MAPCHANGE)
# =============================================================================
def check_m11_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Compile and execute test_m11_beta_qa.c against real production C sources."""
    repo_root = repo_root.resolve()
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M11VerificationError("host C compiler not found")

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m11_native_", dir=build_dir) as td_str:
        td = Path(td_str)
        gen_dir = td / "gen"
        inc_dir = td / "inc"
        (inc_dir / "constants").mkdir(parents=True, exist_ok=True)
        (inc_dir / "src/data").mkdir(parents=True, exist_ok=True)
        gen_dir.mkdir(parents=True, exist_ok=True)

        cp_txt = subprocess.run(
            [
                sys.executable,
                str(repo_root / "scripts/texttools/textprocess.py"),
                str(repo_root / "examples/restoration-of-grado/text/release_texts.txt"),
                str(repo_root / "examples/restoration-of-grado/text/textdefs.txt"),
                str(gen_dir / "msg_data.c"),
                str(inc_dir / "constants/msg.h"),
                "utf8",
                "--grammar",
                "native",
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_txt.returncode != 0:
            raise M11VerificationError(f"textprocess failed:\n{cp_txt.stderr}")

        for tbl in ("supports", "characters", "movecost", "terrainstats"):
            cp_gen = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.generated_data",
                    "--source-override",
                    "characters=examples/restoration-of-grado/data/characters.json",
                    "--source-override",
                    "supports=examples/restoration-of-grado/data/supports.json",
                    "--message-header",
                    str(inc_dir / "constants/msg.h"),
                    "--asset-manifest",
                    "examples/restoration-of-grado/assets/manifest.json",
                    "--inventory-dir",
                    str(gen_dir / "reports"),
                    "generate",
                    "--table",
                    tbl,
                    "--out-dir",
                    str(gen_dir),
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_gen.returncode != 0:
                raise M11VerificationError(f"generated_data {tbl} failed:\n{cp_gen.stderr}")

        (inc_dir / "src/data/chapter_settings.h").write_text(
            "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n",
            encoding="ascii",
        )
        (inc_dir / "grado_m11_generated_tables.inc").write_text(
            '#include "data_supports.c"\n#include "data_characters.c"\n',
            encoding="ascii",
        )
        host_prelude = inc_dir / "grado_m11_host_prelude.h"
        host_prelude.write_text(
            '#include "global.h"\n#undef CONST_DATA\n#define CONST_DATA\n',
            encoding="ascii",
        )

        classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
        banim_syms = sorted({row["battleAnim"] for row in classes_doc["classes"] if row.get("battleAnim")})
        banim_stub = td / "banimconf_host_stub.c"
        banim_stub.write_text(
            '#include "global.h"\n#include "ekrbattle.h"\n'
            + "\n".join(f"CONST_DATA struct BattleAnimDef {sym}[1] = {{ {{ 0 }} }};" for sym in banim_syms)
            + "\n",
            encoding="ascii",
        )

        bw = td / "bmsave_host.c"
        bw.write_text(
            '#include "global.h"\n'
            '#include "bmunit.h"\n'
            '#undef UNIT_CHAR_ID\n'
            '#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n'
            '#include "src/bmsave.c"\n',
            encoding="ascii",
        )

        # 64-bit host-safe wrapper for unmodified production src/proc.c:
        # On 64-bit hosts, struct MenuProc holds 11 8-byte pointers (larger than 32-bit sizeof(struct Proc)).
        # Padding struct Proc solely inside proc_host.c keeps PROC_HEADER offsets identical across all
        # translation units while guaranteeing every sProcArray slot fits MenuProc & EventEngineProc safely!
        proc_host = td / "proc_host.c"
        proc_host.write_text(
            '#include "global.h"\n'
            '#include "src/proc.c"\n'
            '#include "uimenu.h"\n'
            '#include "event.h"\n'
            '_Static_assert(sizeof(struct Proc) >= sizeof(struct MenuProc), "Host Proc slot too small for MenuProc");\n'
            '_Static_assert(sizeof(struct Proc) >= sizeof(struct EventEngineProc), "Host Proc slot too small for EventEngineProc");\n',
            encoding="ascii",
        )

        hardware_host = td / "hardware_host.c"
        hardware_host.write_text(
            '#include "global.h"\n'
            '#define asm(...) ((void)0)\n'
            '#include "src/hardware.c"\n'
            '#undef asm\n',
            encoding="ascii",
        )

        # Rename only CallEvent's definition inside src/event.c so intra-TU calls from real
        # CallTileChangeEvent route through -Wl,--wrap=CallEvent instead of pulling in worldmap cmd tables.
        event_host = td / "event_host.c"
        event_src = (repo_root / "src/event.c").read_text(encoding="utf-8")
        event_patched, n_ev = re.subn(
            r"\bvoid\s+CallEvent\s*\(\s*const\s+u16\s*\*\s*events\s*,\s*u8\s+execType\s*\)\s*\{",
            "void Stock_CallEvent(const u16* events, u8 execType) {",
            event_src,
            count=1,
        )
        if n_ev != 1:
            raise M11VerificationError("failed to prepare host event.c wrapper")
        event_host.write_text(event_patched, encoding="utf-8")

        common = [
            cc,
            "-std=gnu11",
            "-fgnu89-inline",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Wno-unused-parameter",
            "-Wno-unused-variable",
            "-Wno-unused-but-set-variable",
            "-Wno-unused-function",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-sign-compare",
            "-Wno-missing-field-initializers",
            "-Wno-missing-braces",
            "-Wno-unused-value",
            "-Wno-type-limits",
            "-Wno-override-init",
            "-Wno-return-type",
            "-Wno-pointer-sign",
            "-Wno-array-bounds",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DBUGFIX=1",
            "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
            "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
            "-I", str(inc_dir),
            "-I", str(gen_dir),
            "-I", str(repo_root / "include"),
            "-I", str(repo_root / "examples/restoration-of-grado/include"),
            "-I", str(repo_root),
            "-include", str(host_prelude),
            "-include", str(inc_dir / "constants/msg.h"),
        ]

        sources = [
            repo_root / "examples/restoration-of-grado/m11/test_m11_beta_qa.c",
            *[
                repo_root / f"examples/restoration-of-grado/src/ch{c}_events.c"
                for c in (
                    "00", "01", "02", "03", "04", "05", "05x", "06", "07", "08",
                    "09", "10", "11", "12", "13", "14", "15", "16", "17", "18", "18x", "final",
                )
            ],
            repo_root / "examples/restoration-of-grado/src/state.c",
            repo_root / "examples/restoration-of-grado/src/values.c",
            repo_root / "examples/restoration-of-grado/src/campaign_state.c",
            repo_root / "examples/restoration-of-grado/src/lifecycle.c",
            repo_root / "examples/restoration-of-grado/src/native_save_load.c",
            bw,
            repo_root / "src/bmsave-lib.c",
            repo_root / "examples/restoration-of-grado/src/native_flags.c",
            repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c",
            repo_root / "examples/restoration-of-grado/providers/chapterdata.c",
            repo_root / "examples/restoration-of-grado/providers/chapter_title.c",
            repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c",
            repo_root / "examples/restoration-of-grado/providers/bmmenu.c",
            repo_root / "examples/restoration-of-grado/providers/worldmap_path.c",
            repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c",
            repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c",
            repo_root / "examples/restoration-of-grado/providers/ending_details.c",
            proc_host,
            repo_root / "src/uimenu.c",
            hardware_host,
            event_host,
            repo_root / "src/eventscr.c",
            repo_root / "src/eventscr_utils.c",
            repo_root / "src/bmreliance.c",
            repo_root / "src/bmreliance-data.c",
            repo_root / "src/bmitem.c",
            repo_root / "src/data_items.c",
            repo_root / "src/data_itembonus.c",
            repo_root / "src/data_itemuse.c",
            repo_root / "src/data_classes.c",
            repo_root / "src/data_terrains.c",
            repo_root / "src/bmtrick.c",
            gen_dir / "data_movecost.c",
            gen_dir / "data_terrainstats.c",
            banim_stub,
            repo_root / "src/data_banimconfunk.c",
            repo_root / "src/sysutil.c",
            gen_dir / "msg_data.c",
        ]

        objs: list[str] = []
        for idx, src in enumerate(sources):
            obj = td / f"o{idx}.o"
            if src == proc_host:
                extra_flags = ["-Dunk6A=unk6A; u8 _host64_pad[128]"]
            elif src == repo_root / "src/eventscr.c":
                extra_flags = [
                    "-DEventScr_CommonPrep=Stock_EventScr_CommonPrep",
                    "-DEventScr_GameOver=Stock_EventScr_GameOver",
                ]
            else:
                extra_flags = []
            cp_c = subprocess.run(
                common + extra_flags + ["-c", str(src), "-o", str(obj)],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_c.returncode != 0:
                raise M11VerificationError(f"M11 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))

        bin_path = td / "test_m11_beta_qa"
        cp_l = subprocess.run(
            common + objs + [
                "-Wl,--gc-sections",
                "-Wl,--wrap=SramOffsetToAddr",
                "-Wl,--wrap=SramAddrToOffset",
                "-Wl,--wrap=GetChapterMapChangesPointer",
                "-Wl,--wrap=StartMenu",
                "-Wl,--wrap=CallEvent",
                "-Wl,--wrap=CallGameOverEvent",
                "-Wl,--wrap=CallBattleQuoteEventInBattle",
                "-Wl,--wrap=EventEngine_CreateBattle",
                "-Wl,--wrap=CallChestOpeningEvent",
                "-Wl,--wrap=CallMapSupportEvent",
                "-Wl,--wrap=BattleEventEngineExists",
                "-o", str(bin_path),
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_l.returncode != 0:
            raise M11VerificationError(f"M11 host link failed:\n{cp_l.stderr}")

        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M11VerificationError(
                f"M11 native C Beta QA suite failed (exit {cp_r.returncode}):\n{cp_r.stderr or cp_r.stdout}"
            )
        res = json.loads(cp_r.stdout.strip())
        if (
            res.get("status") != "ok"
            or not res["skip_safe"].get("production_event_handlers_linked")
            or not res["skip_safe"].get("production_event0d_asmcall_linked")
            or res["skip_safe"].get("event0d_asmcall_invocations", 0) < 40
            or res["skip_safe"]["chapters_verified"] != 22
            or res["skip_safe"]["irreversible_choice_locks_verified"] != 10
            or res["skip_safe"]["held_a_confirmations_rejected"] < 22
            or res["skip_safe"]["start_blocked_during_open_menus"] < 22
            or res["skip_safe"]["fresh_a_confirmations_accepted"] < 21
            or res["skip_safe"]["b_blocked_on_primary_choice"] < 1
            or res["skip_safe"]["b_cancelled_on_confirm_loop"] < 1
            or not res["skip_safe"].get("asmc2_skip_negative_control_passed")
            or res["save_compat"]["compiled_epoch"] != 256
            or res["save_compat"]["checks_passed"] != 7
            or not res["softlock_and_difficulty"].get("cleared_via_production_victory_triggers")
            or res["softlock_and_difficulty"]["adversarial_mandatory_chapters_cleared"] != 20
            or res["softlock_and_difficulty"]["blocked_objective_negative_controls_passed"] < 20
            or not res["softlock_and_difficulty"]["three_difficulty_monotonic"]
            or res["ai_switch"]["transitions_verified"] != 6
            or not res["map_changes"].get("production_apply_map_changes_linked")
            or res["map_changes"]["chapters_checked"] != 22
            or res["map_changes"]["entries_verified"] < 36
            or res["map_changes"]["nonzero_tiles_applied"] < 38
            or res["map_changes"]["zero_tiles_preserved"] < 3
            or not res["map_changes"].get("all_zero_tile_array_rejected")
        ):
            raise M11VerificationError(f"M11 native C results violated contract: {res}")
        return res


# =============================================================================
# 4. All-4-Profile Build Parity, Budgets & Live Boot / Locale Selector Parity
# =============================================================================
def _build_blank_epoch256_sram(repo_root: Path, *, explicit_locale: int | None = None) -> bytes:
    for rel in ("tools/gba-playtest/tests", "scripts/modernize", "scripts/modernize/tests"):
        p = str(repo_root / rel)
        if p not in sys.path:
            sys.path.insert(0, p)
    import save_format_tool as sft  # type: ignore[import-not-found]
    import sram_fixture  # type: ignore[import-not-found]
    from test_save_format_tool import make_header, make_image  # type: ignore[import-not-found]

    meta = sft.build_current_expansion_save_meta(repo_root)
    meta.compat_epoch = 256
    meta.build_commit_short = sram_fixture.DETERMINISTIC_BUILD_COMMIT_SHORT
    if explicit_locale is not None:
        prefs = sft.build_default_user_prefs(explicit_locale, explicit_selection=True).pack()
        meta.reserved = prefs + (b"\x00" * (sft.EXPANSION_SAVE_META_RESERVED_SIZE - len(prefs)))
    else:
        meta.reserved = b"\x00" * sft.EXPANSION_SAVE_META_RESERVED_SIZE
    meta.checksum = 0
    meta.checksum = meta.computed_checksum()
    hdr = make_header(valid=True)
    return bytes(make_image(hdr, bytearray(meta.pack())))


def _verify_profile_rom_identity(
    repo_root: Path,
    prof: str,
    rom_path: Path,
    elf_path: Path,
    objcopy: str | None,
    build_dir: Path,
    *,
    expected_build_commit: str | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Verify exact GBA ROM header, embedded ExpansionMetadata (INCLUDING release
    configuration, profile fingerprint, and exact candidate build_commit matching HEAD!),
    and mandatory bytewise ELF-to-ROM PT_LOAD binding (zero fallback to header-only validation)."""
    spec = PROFILE_ARTIFACT_SPECS[prof]
    ident = load_identity(
        repo_root / "config.mk",
        config_preset="release",
        abi="aapcs",
        rom_size=None,
        repo_root=repo_root,
        project="restoration-of-grado",
        project_profile=prof,
    )
    exp_meta = ident.to_dict()
    if expected_build_commit is not None:
        exp_meta["build_commit"] = expected_build_commit
    if (repo_root / ".git").exists() and exp_meta.get("build_commit") == "unknown":
        raise M11VerificationError(
            f"profile {prof}: failed to resolve expected candidate git HEAD build_commit"
        )
    try:
        hdr_kwargs: dict[str, Any] = {
            "expected_size": spec["rom_bytes"],
            "expected_metadata": exp_meta,
        }
        if spec["rom_title"] is not None:
            hdr_kwargs["expected_title"] = spec["rom_title"]
        verify_rom_header(rom_path, **hdr_kwargs)
    except (RomHeaderError, ExpansionMetadataError) as err:
        raise M11VerificationError(
            f"profile {prof}: ROM header/metadata check failed: {err}"
        ) from err

    if elf_path is None or not elf_path.is_file():
        raise M11VerificationError(
            f"profile {prof}: missing matching ELF for bytewise ROM binding: {elf_path}"
        )
    if not objcopy:
        raise M11VerificationError(
            f"profile {prof}: arm-none-eabi-objcopy is required for ELF-to-ROM binding"
        )
    rom_bytes = _verify_elf_matches_rom(rom_path, elf_path, objcopy, f"profile {prof}", build_dir)
    embedded_meta = parse_expansion_metadata(rom_bytes)
    return rom_bytes, embedded_meta


def check_m11_profile_parity_and_budgets(
    repo_root: Path = REPO_ROOT,
    *,
    profile_overrides: Mapping[str, tuple[Path, Path]] | None = None,
    expected_build_commit: str | None = None,
) -> dict[str, Any]:
    """Verify all 4 built 32 MiB release profiles + 16 MiB reference control:
    ROM headers & embedded ExpansionMetadata (including exact candidate build_commit!),
    bytewise ELF-to-ROM PT_LOAD binding, gGradoCompiledSaveCompatEpoch==256, non-locale
    ELF symbol parity, MSG_COUNT, ROM/EWRAM/IWRAM budgets, and live libmGBA boot +
    runtime locale selector parity."""
    repo_root = repo_root.resolve()
    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    if not readelf or not nm or not objcopy:
        raise M11VerificationError("arm-none-eabi-readelf, arm-none-eabi-nm, and arm-none-eabi-objcopy are required")

    m0b = _load_py("grado_m0b_m11_prof", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    blank_unset_sram = _build_blank_epoch256_sram(repo_root, explicit_locale=None)

    profile_reports: dict[str, Any] = {}
    parity_baseline: dict[str, int] | None = None

    with tempfile.TemporaryDirectory(prefix="grado_m11_profboot_", dir=build_dir) as td_str:
        td = Path(td_str)
        unset_sram_path = td / "unset_prefs.sav"
        unset_sram_path.write_bytes(blank_unset_sram)

        for prof, spec in PROFILE_ARTIFACT_SPECS.items():
            if profile_overrides and prof in profile_overrides:
                rom_path, elf_path = profile_overrides[prof]
            else:
                rom_path = (repo_root / spec["rom"]).resolve()
                elf_path = (repo_root / spec["elf"]).resolve()
            if not rom_path.is_file() or not elf_path.is_file():
                raise M11VerificationError(f"profile {prof}: missing built ROM or ELF: {rom_path} / {elf_path}")

            # Verify exact header, candidate build_commit, and bytewise ELF-to-ROM PT_LOAD binding!
            rom_bytes, embedded_meta = _verify_profile_rom_identity(
                repo_root,
                prof,
                rom_path,
                elf_path,
                objcopy,
                build_dir,
                expected_build_commit=expected_build_commit,
            )

            sections = m0b._read_elf_sections(elf_path, readelf)
            syms = m0b._read_elf_symbols(elf_path, nm, repo_root=repo_root)

            ewram_end = 0x02000000
            iwram_end = 0x03000000
            for sec in sections:
                addr, size = sec["addr"], sec["size"]
                if 0x02000000 <= addr < 0x02040000:
                    ewram_end = max(ewram_end, addr + size)
                elif 0x03000000 <= addr < 0x03008000:
                    iwram_end = max(iwram_end, addr + size)
            ewram_used = ewram_end - 0x02000000
            ewram_headroom = (256 * 1024) - ewram_used
            iwram_used = iwram_end - 0x03000000
            iwram_stack_headroom = m0b.IWRAM_SP_USR - iwram_end
            if ewram_headroom <= 0 or iwram_stack_headroom < m0b.MIN_IWRAM_STACK_HEADROOM_BYTES:
                raise M11VerificationError(
                    f"profile {prof}: RAM budget breach ewram_headroom={ewram_headroom} iwram_stack={iwram_stack_headroom}"
                )

            floating_end = syms["__floating_end"][0]
            floating_headroom = m0b.FLOATING_ROM_LIMIT - floating_end
            if floating_headroom < 128 * 1024:
                raise M11VerificationError(f"profile {prof}: lower floating ROM headroom low ({floating_headroom})")

            locale_end = syms["__locale_bank_end"][0]
            upper_used = locale_end - m0b.LOCALE_BANK_BASE
            upper_headroom = (m0b.ROM_32M_END - locale_end) if spec["rom_bytes"] == 32 * 1024 * 1024 else 0
            if spec["expect_locale_bank_nonzero"] and upper_used <= 0:
                raise M11VerificationError(f"profile {prof}: expected non-empty .locale_data upper bank, got 0")
            if not spec["expect_locale_bank_nonzero"] and upper_used != 0:
                raise M11VerificationError(f"profile {prof}: expected 0 B .locale_data (no CJK tables), got {upper_used}")

            # Verify gGradoCompiledSaveCompatEpoch directly in ROM bytes!
            ep_addr = syms["gGradoCompiledSaveCompatEpoch"][0]
            compiled_epoch = struct.unpack_from("<H", rom_bytes, ep_addr - 0x08000000)[0]
            if compiled_epoch != 256:
                raise M11VerificationError(f"profile {prof}: gGradoCompiledSaveCompatEpoch={compiled_epoch} != 256")

            msg_count = syms["gMsgTable"][1] // 4
            if msg_count < spec["expect_msg_count_min"]:
                raise M11VerificationError(f"profile {prof}: MSG_COUNT={msg_count} < {spec['expect_msg_count_min']}")

            # Cross-profile non-locale gameplay/state/save ELF symbol size parity across the 4 release profiles!
            if prof != "reference":
                cur_parity = {}
                for dsym in m0b.PARITY_DATA_SYMBOLS:
                    if dsym not in syms:
                        raise M11VerificationError(f"profile {prof}: missing parity data symbol {dsym}")
                    cur_parity[dsym] = syms[dsym][1]
                for csym in m0b.PARITY_CODE_SYMBOLS:
                    if csym not in syms:
                        raise M11VerificationError(f"profile {prof}: missing parity code symbol {csym}")
                if parity_baseline is None:
                    parity_baseline = cur_parity
                elif cur_parity != parity_baseline:
                    raise M11VerificationError(
                        f"profile {prof}: non-locale symbol parity mismatch vs primary: {cur_parity} != {parity_baseline}"
                    )

            # Live libmGBA boot + TEST-I18N-RUNTIME-SELECT verification!
            # Boot with unset prefs SRAM: multi-locale profiles open ProcScr_ExpansionLanguageSelector;
            # single-locale en-backup and reference auto-select English without opening the language menu!
            resolver = probe_bindings.ElfSymbolResolver(elf_path)
            lang_sel_addr = resolver("ProcScr_ExpansionLanguageSelector")[0]
            game_clock_hex = f"0x{syms['gGameClock'][0]:08X}"
            game_clock_key = game_clock_hex.lower()
            probes = [
                {"address": game_clock_hex, "size": 4},
                {"address": "sCurrentLocale", "size": 1},
            ] + [{"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4} for i in range(16)]
            sp = td / f"boot_{prof}.json"
            sp.write_text(
                json.dumps({
                    "schema_version": 1,
                    "name": f"m11-boot-{prof}",
                    "frames": [
                        {"start": 90, "end": 95, "keys": ["A"]},
                        {"start": 155, "end": 160, "keys": ["START"]},
                        {"start": 220, "end": 225, "keys": ["A"]},
                        {"start": 285, "end": 290, "keys": ["START"]},
                    ],
                    "checkpoints": [
                        {"name": "early", "frame": 360, "framebuffer": False, "probes": probes},
                        {"name": "settled", "frame": 600, "framebuffer": False, "probes": probes},
                    ],
                }),
                encoding="utf-8",
            )
            cap = gba_playtest.capture(
                rom_path,
                gba_playtest.load_scenario(sp, symbol_resolver=resolver),
                sram_image=unset_sram_path,
            )
            cp_map = {
                c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
                for c in cap["checkpoints"]
            }
            clk_delta = cp_map["settled"][game_clock_key] - cp_map["early"][game_clock_key]
            if clk_delta < 100:
                raise M11VerificationError(f"profile {prof}: boot stall detected (gGameClock delta={clk_delta})")
            selector_seen = any(
                cp_map[cn].get(f"sprocarray+0x{i * 0x6c:x}") == lang_sel_addr
                for cn in ("early", "settled")
                for i in range(16)
            )
            if selector_seen != spec["expect_runtime_selector_prompt"]:
                raise M11VerificationError(
                    f"profile {prof}: runtime locale selector seen={selector_seen}, "
                    f"expected={spec['expect_runtime_selector_prompt']}"
                )
            if not spec["expect_runtime_selector_prompt"] and cp_map["settled"]["scurrentlocale"] != 0:
                raise M11VerificationError(
                    f"profile {prof}: single-locale profile did not auto-select en (sCurrentLocale={cp_map['settled']['scurrentlocale']})"
                )

            profile_reports[prof] = {
                "rom": str(rom_path.relative_to(repo_root)) if rom_path.is_relative_to(repo_root) else str(rom_path),
                "rom_sha256": _sha256_file(rom_path),
                "build_commit": embedded_meta["build_commit"],
                "elf_rom_binding_verified": True,
                "rom_bytes": spec["rom_bytes"],
                "save_compat_epoch": compiled_epoch,
                "enabled_locales": list(spec["enabled_locales"]),
                "default_locale": spec["default_locale"],
                "enabled_locale_mask": spec["enabled_locale_mask"],
                "msg_count": msg_count,
                "floating_rom_end": f"0x{floating_end:08X}",
                "floating_rom_headroom_bytes": floating_headroom,
                "upper_bank_used_bytes": upper_used,
                "upper_bank_headroom_bytes": upper_headroom,
                "ewram_used_bytes": ewram_used,
                "ewram_headroom_bytes": ewram_headroom,
                "iwram_used_bytes": iwram_used,
                "iwram_stack_headroom_bytes": iwram_stack_headroom,
                "live_boot_clock_delta": clk_delta,
                "runtime_locale_selector_active_on_unset_sram": selector_seen,
            }

    return {
        "status": "ok",
        "contracts": ["TEST-I18N-BUILD-PARITY", "TEST-I18N-RUNTIME-SELECT", "TEST-SAVE-COMPAT", "TEST-ROM-SPACE"],
        "profiles_built_and_verified": list(PROFILE_ARTIFACT_SPECS.keys()),
        "non_locale_symbol_parity_sizes": parity_baseline,
        "profiles": profile_reports,
    }


# =============================================================================
# 5. TEST-PERF (Dense Chapters + Real Main-Loop Work + Full 4-Byte Stack Canary)
#    + Live SRAM TEST-SAVE-COMPAT + Live Target-ROM TEST-SKIP-SAFE
# =============================================================================
_STACK_MEASUREMENT_BOUNDS_NOTE = (
    "4-byte canary 0xA55AA55A fills [iwram_end_aligned, sp_at_arm-64) after frame-0 IWRAM clear "
    "and inspects EVERY 4-byte word at t1 (detecting zero-filled frames), combined with per-frame "
    "and callback ARM7TDMI User/System SP samples; unwritten SP reservations between samples are "
    "not trapped without per-instruction stepping."
)


def _compile_libmgba_perf_helper(cc: str, td: Path) -> Path:
    src_c = td / "perf_runner.c"
    bin_p = td / "perf_runner"
    src_c.write_text(_LIBMGBA_PERF_C, encoding="ascii")
    cp = subprocess.run([cc, "-O2", str(src_c), "-lmgba", "-o", str(bin_p)], capture_output=True, text=True, check=False)
    if cp.returncode != 0:
        raise M11VerificationError(f"failed to compile libmGBA perf telemetry helper:\n{cp.stderr}")
    return bin_p


def _run_libmgba_perf_scene(
    bin_p: Path,
    rom_path: Path,
    sram_path: Path | None,
    *,
    label: str,
    t0: int,
    t1: int,
    iwram_end: int,
    gclk_addr: int,
    prev_vcount_addr: int,
    gmain_cb_addr: int,
    frames: Sequence[dict[str, Any]],
    probes: Sequence[tuple[int, int]],
    min_completed_main_loops: int,
    max_consecutive_missed_frames: int,
    min_stack_headroom_bytes: int = 1024,
    canary_arm_frame: int = 30,
    stall_main_frame: int = 0,
    inject_zero_stack_addr: int = 0,
    iwram_sp_usr: int = 0x03007F00,
    watch_faction_addr: int = 0,
    unit_scans: Sequence[tuple[int, int]] = (),
    tile_probes: Sequence[tuple[int, int, int]] = (),
) -> dict[str, Any]:
    """Run one deterministic ARM7TDMI libmGBA scene and validate real completed main-loop
    iterations (gBmSt.prevVCount sentinel overwrite per frame, NOT VBlank gGameClock alone)
    plus full 4-byte IWRAM stack canary & sampled User/System SP headroom."""
    cmd = [
        str(bin_p),
        str(rom_path),
        str(sram_path) if sram_path is not None else "-",
        str(t0),
        str(t1),
        hex(iwram_end),
        hex(gclk_addr),
        hex(prev_vcount_addr),
        hex(gmain_cb_addr),
        str(canary_arm_frame),
        str(stall_main_frame),
        hex(inject_zero_stack_addr),
    ]
    if watch_faction_addr:
        cmd.extend(["--watch-faction", hex(watch_faction_addr)])
    for uaddr, ucnt in unit_scans:
        cmd.extend(["--unit-scan", hex(uaddr), str(ucnt)])
    for ptr_addr, tx, ty in tile_probes:
        cmd.extend(["--tile-probe", hex(ptr_addr), str(tx), str(ty)])
    for addr, sz in probes:
        cmd.extend(["--probe", hex(addr), str(sz)])
    for fr in frames:
        mask = 0
        for k in fr["keys"]:
            mask |= _GBA_KEY_BITS[k]
        cmd.extend(["--key", str(fr["start"]), str(fr["end"]), hex(mask)])

    cp = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if cp.returncode != 0:
        raise M11VerificationError(f"libmGBA perf runner failed for {label} (rc={cp.returncode}): {cp.stderr}")
    raw = json.loads(cp.stdout)

    if not raw.get("canary_armed") or raw["canary_words_inspected"] <= 0:
        raise M11VerificationError(f"TEST-PERF {label}: IWRAM stack canary failed to arm: {raw}")

    min_bound = min(raw["lowest_canary_touched"], raw["min_sampled_sp"])
    observed_stack_used = iwram_sp_usr - min_bound
    observed_headroom = min_bound - iwram_end

    if raw["completed_main_loops"] < min_completed_main_loops:
        raise M11VerificationError(
            f"TEST-PERF {label}: main-loop stall detected "
            f"(completed_main_loops={raw['completed_main_loops']} < {min_completed_main_loops}, "
            f"missed_frame_deadlines={raw['missed_frame_deadlines']}, "
            f"vblank_clock_delta={raw['vblank_clock_delta']})"
        )
    if raw["max_consecutive_missed_frames"] > max_consecutive_missed_frames:
        raise M11VerificationError(
            f"TEST-PERF {label}: consecutive missed frame deadlines exceeded threshold "
            f"({raw['max_consecutive_missed_frames']} > {max_consecutive_missed_frames}, "
            f"missed_frame_deadlines={raw['missed_frame_deadlines']})"
        )
    if observed_headroom < min_stack_headroom_bytes:
        raise M11VerificationError(
            f"TEST-PERF {label}: IWRAM stack headroom breach "
            f"(observed_headroom={observed_headroom} < {min_stack_headroom_bytes}, "
            f"lowest_canary_touched=0x{raw['lowest_canary_touched']:08X}, "
            f"min_sampled_sp=0x{raw['min_sampled_sp']:08X})"
        )

    factions_seen: list[str] = []
    fmask = int(raw.get("factions_seen_mask", 0))
    for bit_idx, fname in ((0, "BLUE"), (1, "GREEN"), (2, "RED"), (3, "PURPLE")):
        if fmask & (1 << bit_idx):
            factions_seen.append(fname)

    return {
        "raw": raw,
        "observed_stack_used_bytes": observed_stack_used,
        "observed_stack_headroom_bytes": observed_headroom,
        "lowest_canary_touched": f"0x{raw['lowest_canary_touched']:08X}",
        "min_sampled_sp": f"0x{raw['min_sampled_sp']:08X}",
        "canary_region": [f"0x{raw['canary_lo']:08X}", f"0x{raw['canary_hi']:08X}"],
        "canary_words_inspected": raw["canary_words_inspected"],
        "sp_samples": raw["sp_samples"],
        "window_frames": raw["window_frames"],
        "vblank_clock_delta": raw["vblank_clock_delta"],
        "completed_main_loops": raw["completed_main_loops"],
        "missed_frame_deadlines": raw["missed_frame_deadlines"],
        "max_consecutive_missed_frames": raw["max_consecutive_missed_frames"],
        "max_vcount_at_main_end": raw["max_vcount_at_main_end"],
        "main_loop_keys_read_delta": raw["main_loop_keys_read_delta"],
        "factions_seen": factions_seen,
        "unit_scans": raw.get("unit_scans", []),
        "tiles_t0": raw.get("tiles_t0", []),
        "tiles_t1": raw.get("tiles_t1", []),
        "probes_t0": raw["probes_t0"],
        "probes_t1": raw["probes_t1"],
    }


def _validate_ch00_perf_result(
    r0: Mapping[str, Any],
    *,
    min_completed_main_loops: int = 220,
) -> tuple[int, int]:
    """Require CH-00 qualification to reach actual Turn 1 gameplay
    (gPlaySt.chapterIndex == 0 AND gPlaySt.chapterTurnNumber == 1) with real
    completed main loops — rejecting title/menu runs where chapterIndex is 0
    and chapterTurnNumber remains 0 while OnMain still updates prevVCount."""
    probes_t1 = r0.get("probes_t1")
    if not isinstance(probes_t1, Sequence) or isinstance(probes_t1, (str, bytes)) or len(probes_t1) < 3:
        raise M11VerificationError(f"TEST-PERF CH-00 missing required gPlaySt probes: {probes_t1!r}")
    chapter_index = int(probes_t1[1])
    chapter_turn = int(probes_t1[2])
    completed_main_loops = int(r0.get("completed_main_loops", 0))
    if chapter_index != 0 or chapter_turn != 1:
        raise M11VerificationError(
            f"TEST-PERF CH-00 did not reach CH-00 Turn 1 "
            f"(chapterIndex={chapter_index}, chapterTurnNumber={chapter_turn}; expected 0, 1)"
        )
    if completed_main_loops < min_completed_main_loops:
        raise M11VerificationError(
            f"TEST-PERF CH-00 insufficient completed_main_loops={completed_main_loops} "
            f"(expected >= {min_completed_main_loops})"
        )
    return chapter_index, chapter_turn


def _perf_window_summary(r: Mapping[str, Any], frames_emulated: int) -> dict[str, Any]:
    return {
        "frames_emulated": frames_emulated,
        "window_frames": r["window_frames"],
        "vblank_clock_delta": r["vblank_clock_delta"],
        "completed_main_loops": r["completed_main_loops"],
        "missed_frame_deadlines": r["missed_frame_deadlines"],
        "max_consecutive_missed_frames": r["max_consecutive_missed_frames"],
        "max_vcount_at_main_end": r["max_vcount_at_main_end"],
        "main_loop_keys_read_delta": r["main_loop_keys_read_delta"],
        "canary_region": r["canary_region"],
        "canary_words_inspected": r["canary_words_inspected"],
        "lowest_canary_touched": r["lowest_canary_touched"],
        "min_sampled_sp": r["min_sampled_sp"],
        "sp_samples": r["sp_samples"],
        "observed_stack_used_bytes": r["observed_stack_used_bytes"],
        "observed_stack_headroom_bytes": r["observed_stack_headroom_bytes"],
        "stalls": 0,
    }


def check_m11_emulator_perf_and_save(
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    expected_build_commit: str | None = None,
    include_backup_profiles: bool = True,
) -> dict[str, Any]:
    """Live ARM7TDMI libmGBA TEST-PERF across 6 dense chapters (CH-00, CH-04, CH-13,
    CH-16, CH-17, CH-FINAL) measuring BOTH cursor-only idle baselines AND active heavy
    production phases (live turn-end -> enemy/NPC AI, reinforcements, civilian escape AI,
    CH-16 Turn 4 Strong Aftershock Quake + twin fissure tile changes + rockfall damage)
    with real completed main-loop iterations (gBmSt.prevVCount) and full 4-byte IWRAM
    stack canary + SP sampling, exact candidate build_commit + bytewise ELF-to-ROM
    binding, live ARM7TDMI TEST-SKIP-SAFE, live SRAM TEST-SAVE-COMPAT, and optional
    multi-profile default-locale runtime parity."""
    repo_root = repo_root.resolve()
    p_rom = (primary_rom if primary_rom is not None else repo_root / PROFILE_ARTIFACT_SPECS["primary"]["rom"]).resolve()
    p_elf = (primary_elf if primary_elf is not None else repo_root / PROFILE_ARTIFACT_SPECS["primary"]["elf"]).resolve()
    if not p_rom.is_file() or not p_elf.is_file():
        raise M11VerificationError(f"missing built primary ROM or ELF: {p_rom} / {p_elf}")

    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    cc = shutil.which("gcc") or shutil.which("cc")
    if not readelf or not nm or not objcopy or not cc:
        raise M11VerificationError(
            "arm-none-eabi-readelf, arm-none-eabi-nm, arm-none-eabi-objcopy, and host gcc are required"
        )

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    # Enforce exact candidate build_commit AND bytewise ELF-to-ROM binding on primary ROM/ELF!
    p_rom_bytes, p_meta = _verify_profile_rom_identity(
        repo_root,
        "primary",
        p_rom,
        p_elf,
        objcopy,
        build_dir,
        expected_build_commit=expected_build_commit,
    )
    p_rom_sha256 = hashlib.sha256(p_rom_bytes).hexdigest()

    m0b = _load_py("grado_m0b_m11_perf", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    m10 = _load_py("grado_m10_m11_perf", "examples/restoration-of-grado/m10/verify_m10_slice.py", repo_root)
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    sections = m0b._read_elf_sections(p_elf, readelf)
    p_syms = m0b._read_elf_symbols(p_elf, nm, repo_root=repo_root)
    gclk_addr = p_syms["gGameClock"][0]
    gclk_hex = f"0x{gclk_addr:08X}"
    prev_vcount_addr = p_syms["gBmSt"][0] + 6
    gmain_cb_addr = p_syms["gMainCallback"][0]
    gplayst_addr = p_syms["gPlaySt"][0]
    sproc_array_addr = p_syms["sProcArray"][0]
    menu_proc_addr = p_syms["sProc_Menu"][0]
    perm_flags_addr = p_syms["gPermanentFlagBits"][0]
    chap_flags_addr = p_syms["gChapterFlagBits"][0]
    unit_blue_addr = p_syms["gUnitArrayBlue"][0]
    unit_red_addr = p_syms["gUnitArrayRed"][0]
    unit_green_addr = p_syms["gUnitArrayGreen"][0]
    base_tiles_ptr_addr = p_syms["gBmMapBaseTiles"][0]

    iwram_end = 0x03000000
    for sec in sections:
        if 0x03000000 <= sec["addr"] < 0x03008000:
            iwram_end = max(iwram_end, sec["addr"] + sec["size"])

    resolver = probe_bindings.ElfSymbolResolver(p_elf)
    char_endings_addr = resolver("gProcScr_CharacterEndings")[0]
    credits_addr = resolver("ProcScr_EndingCredits")[0]

    def _run_playtest(rom_p: Path, res_obj, td: Path, name: str, frames: list[dict[str, Any]], cps: list[dict[str, Any]], sram_p: Path):
        sp = td / f"{name}.json"
        sp.write_text(json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": cps}), encoding="utf-8")
        cap = gba_playtest.capture(rom_p, gba_playtest.load_scenario(sp, symbol_resolver=res_obj), sram_image=sram_p)
        return {c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]} for c in cap["checkpoints"]}

    slance = (20 << 8) | 0x16
    ilance = (45 << 8) | 0x14
    vuln = (3 << 8) | 0x6B
    naglfar = (20 << 8) | 0x48
    base_playtest_probes = [
        {"address": gclk_hex, "size": 4},
        {"address": "gPlaySt+0x08", "size": 4},
        {"address": "gPlaySt+0x0E", "size": 1},
        {"address": "gPlaySt+0x10", "size": 2},
        {"address": "gPlaySt+0x14", "size": 1},
        {"address": "sCurrentLocale", "size": 1},
    ]
    # Standard raw probes for _LIBMGBA_PERF_C: [gold, ch_idx, turn, statebits, chap_flags_u32]
    perf_mem_probes = [
        (gplayst_addr + 0x08, 4),
        (gplayst_addr + 0x0E, 1),
        (gplayst_addr + 0x10, 2),
        (gplayst_addr + 0x14, 1),
        (chap_flags_addr, 4),
    ]
    dense_unit_scans = [
        (unit_blue_addr, 62),
        (unit_red_addr, 50),
        (unit_green_addr, 20),
    ]

    perf_results: dict[str, Any] = {}
    sram_results: dict[str, Any] = {}
    locale_parity_live: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="grado_m11_perf_", dir=build_dir) as td_str:
        td = Path(td_str)
        perf_bin = _compile_libmgba_perf_helper(cc, td)

        # ------------------------------------------------------------------
        # 5A. Dense-scene TEST-PERF across CH-00, CH-04, CH-13, CH-16, CH-17, CH-FINAL!
        #     Every scene validates REAL completed main-loop iterations (gBmSt.prevVCount),
        #     missed frame deadlines, AND full 4-byte IWRAM canary + sampled SP headroom!
        # ------------------------------------------------------------------
        # (1) CH-00 Prologue full New Game boot -> Turn 1 + 240-frame steady-state main-loop & stack check
        s0 = td / "perf_ch00.sav"
        s0.write_bytes(m10._build_grado_m10_sram(repo_root, None, locale_id=0))
        r0 = _run_libmgba_perf_scene(
            perf_bin, p_rom, s0,
            label="CH-00", t0=2550, t1=2790,
            iwram_end=iwram_end, gclk_addr=gclk_addr,
            prev_vcount_addr=prev_vcount_addr, gmain_cb_addr=gmain_cb_addr,
            frames=m10._emu_new_game_ch00_frames(),
            probes=perf_mem_probes,
            min_completed_main_loops=220,
            max_consecutive_missed_frames=2,
            iwram_sp_usr=m0b.IWRAM_SP_USR,
        )
        ch00_idx, ch00_turn = _validate_ch00_perf_result(r0, min_completed_main_loops=220)
        perf_results["CH-00"] = {
            "chapter_index": ch00_idx,
            "turn": ch00_turn,
            "frames_emulated": 2790,
            "window_frames": r0["window_frames"],
            "vblank_clock_delta": r0["vblank_clock_delta"],
            "completed_main_loops": r0["completed_main_loops"],
            "missed_frame_deadlines": r0["missed_frame_deadlines"],
            "max_consecutive_missed_frames": r0["max_consecutive_missed_frames"],
            "max_vcount_at_main_end": r0["max_vcount_at_main_end"],
            "main_loop_keys_read_delta": r0["main_loop_keys_read_delta"],
            "canary_region": r0["canary_region"],
            "canary_words_inspected": r0["canary_words_inspected"],
            "lowest_canary_touched": r0["lowest_canary_touched"],
            "min_sampled_sp": r0["min_sampled_sp"],
            "sp_samples": r0["sp_samples"],
            "observed_stack_used_bytes": r0["observed_stack_used_bytes"],
            "observed_stack_headroom_bytes": r0["observed_stack_headroom_bytes"],
            "stalls": 0,
        }

        # (2..5) Full-density gameplay/reinforcement/evacuation/quake/phantom chapters:
        #        CH-04, CH-13, CH-16, CH-17!
        #        For EVERY chapter we record:
        #          (a) idle_cursor_baseline: 240-frame cursor movement baseline (strict <=2 missed consec.)
        #          (b) heavy_workload_phase: live player turn-end via GBA Map Menu (A -> UP -> A) driving
        #              real production enemy/NPC AI, reinforcement spawns, civilian escape AI, and CH-16's
        #              Turn 4 Strong Aftershock Quake + twin fissure TILECHANGE(0x0/0x1) + rockfall!
        iaxe = (45 << 8) | 0x1F
        saxe = (30 << 8) | 0x20
        isword = (46 << 8) | 0x01
        ssword = (30 << 8) | 0x03
        ibow = (45 << 8) | 0x2D
        rotten_clw = (40 << 8) | 0xAD
        sharp_claw = (30 << 8) | 0x8B
        evil_eye = (30 << 8) | 0xB3
        elfire = (30 << 8) | 0x3A
        aura = (20 << 8) | 0x43
        nosferatu = (20 << 8) | 0x47
        killer_l = (30 << 8) | 0x1A
        spear = (15 << 8) | 0x1D
        dense_specs = (
            (
                "CH-04", 4, 5000,
                {
                    "turn": 3, "cx": 1, "cy": 4,
                    "blue": [
                        # Exact CH-04 deploy roster: Amelia, Duessel, Cormag, Natasha, Knoll, Reva, Odo, Perrin
                        m10._pack_suspend_unit(0x12, 0x47, 14, 2, 4, 48, 48, 20, 18, 18, 22, 16, 16, slance, vuln),
                        m10._pack_suspend_unit(0x1D, 0x35, 14, 3, 4, 52, 52, 22, 18, 16, 24, 14, 14, slance, vuln),
                        m10._pack_suspend_unit(0x0E, 0x1F, 13, 2, 5, 48, 48, 20, 16, 16, 20, 12, 12, slance, vuln),
                        m10._pack_suspend_unit(0x0D, 0x4A, 12, 3, 5, 42, 42, 14, 14, 16, 18, 20, 16, vuln),
                        m10._pack_suspend_unit(0x1F, 0x2D, 12, 2, 6, 44, 44, 18, 16, 16, 18, 18, 12, nosferatu, vuln),
                        m10._pack_suspend_unit(0x07, 0x1A, 12, 3, 6, 44, 44, 16, 18, 18, 18, 14, 14, ibow, vuln),
                        m10._pack_suspend_unit(0x03, 0x09, 12, 2, 7, 50, 50, 18, 14, 12, 24, 12, 12, slance, vuln),
                        m10._pack_suspend_unit(0x10, 0x05, 12, 3, 7, 46, 46, 18, 16, 18, 18, 12, 14, slance, vuln),
                    ],
                    "green": [
                        # Exact CH-04 CIV-01..04 (KLIMT/DARA/ISMAIRE/HAYDEN) with autonomous escape AI + Rein
                        m10._pack_suspend_unit(0xC9, 0x70, 1, 7, 4, 30, 30, 0, 0, 8, 16, 16, 8, 0, ai1=6, ai2=12),
                        m10._pack_suspend_unit(0xCA, 0x6F, 1, 11, 4, 30, 30, 0, 0, 8, 16, 16, 8, 0, ai1=6, ai2=12),
                        m10._pack_suspend_unit(0xCB, 0x70, 1, 12, 6, 30, 30, 0, 0, 8, 16, 16, 8, 0, ai1=6, ai2=12),
                        m10._pack_suspend_unit(0xC7, 0x6F, 1, 8, 8, 30, 30, 0, 0, 8, 16, 16, 8, 0, ai1=6, ai2=12),
                        m10._pack_suspend_unit(0x0B, 0x0D, 6, 13, 8, 34, 34, 12, 14, 16, 14, 12, 10, isword, ai1=3, ai2=3),
                    ],
                    "red": [
                        # Exact CH-04 Boss Hagen (CHARACTER_BAZBA=0x48, starts AI_B_03 -> switches to AI_B_00 on Turn 3!)
                        m10._pack_suspend_unit(0x48, 0x3F, 9, 9, 1, 38, 38, 14, 10, 10, 12, 6, 0, saxe, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0x8F, 0x3F, 6, 8, 2, 32, 32, 12, 8, 8, 8, 4, 0, iaxe, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x8F, 0x0F, 6, 10, 2, 32, 32, 12, 10, 10, 8, 4, 0, isword, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x8F, 0x4E, 5, 8, 1, 30, 30, 10, 8, 8, 8, 4, 0, ilance, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0x8F, 0x19, 6, 10, 1, 30, 30, 10, 10, 8, 8, 4, 0, ibow, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0x90, 0x52, 5, 16, 4, 28, 28, 12, 8, 8, 8, 2, 0, rotten_clw, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x90, 0x52, 6, 15, 6, 28, 28, 12, 8, 8, 8, 2, 0, rotten_clw, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x90, 0x58, 6, 16, 8, 30, 30, 12, 8, 8, 8, 2, 0, sharp_claw, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x90, 0x5F, 5, 14, 5, 28, 28, 12, 8, 8, 8, 6, 0, evil_eye, ai1=0, ai2=12),
                    ],
                },
                {
                    "workload_kind": "turn3-r1-reinforcements-hagen-aggro-enemy-and-civilian-escape-ai",
                    "t1": 4400,
                    "extra_keys": [{"start": t_s, "end": t_s + 5, "keys": ["A"]} for t_s in range(1600, 4250, 85)],
                    "expected_end_turn": 4,
                    "required_factions": ("RED", "GREEN"),
                    "required_chap_flags": (15, 22),  # EVFLAG_TMP(15)=Hagen aggro, EVFLAG_TMP(22)=R1 wave spawned
                    "min_red_spawned": 1,
                    "min_red_moved": 4,
                    "min_red_ai_changed": 1,
                    "min_green_moved": 3,
                    "min_blue_hp_changed": 0,
                    "tile_probes": (),
                    "expected_tiles_t1": (),
                    "min_completed_main_loops": 2700,
                    "max_consecutive_missed_frames": 30,
                },
            ),
            (
                "CH-13", 14, 26300,
                {
                    "turn": 4, "cx": 1, "cy": 9,
                    "blue": [
                        # Exact CH-13 deploy roster: Amelia, Cormag, Duessel, Natasha, Knoll, Tana, Falk, Elna
                        m10._pack_suspend_unit(0x12, 0x47, 18, 3, 9, 54, 54, 24, 22, 22, 24, 18, 18, slance, vuln),
                        m10._pack_suspend_unit(0x0E, 0x1F, 18, 4, 9, 56, 56, 24, 20, 20, 24, 14, 14, slance, vuln),
                        m10._pack_suspend_unit(0x1D, 0x35, 18, 5, 9, 58, 58, 24, 20, 18, 26, 16, 14, slance, vuln),
                        m10._pack_suspend_unit(0x0D, 0x4A, 16, 6, 9, 48, 48, 18, 18, 20, 20, 24, 18, vuln),
                        m10._pack_suspend_unit(0x1F, 0x2D, 16, 3, 10, 50, 50, 22, 20, 20, 20, 22, 16, nosferatu, vuln),
                        m10._pack_suspend_unit(0x22, 0x49, 16, 2, 8, 50, 50, 22, 22, 24, 20, 20, 20, slance, vuln),
                        m10._pack_suspend_unit(0x11, 0x1F, 16, 4, 10, 52, 52, 22, 18, 18, 22, 14, 14, slance, vuln),
                        m10._pack_suspend_unit(0x05, 0x4A, 15, 5, 10, 46, 46, 18, 18, 18, 20, 22, 18, vuln),
                    ],
                    "green": [
                        m10._pack_suspend_unit(0xA0, 0x6D, 1, 8, 7, 36, 36, 0, 0, 8, 18, 18, 8, 0, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0xA0, 0x6E, 1, 9, 7, 36, 36, 0, 0, 8, 18, 18, 8, 0, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0xA0, 0x6F, 1, 10, 7, 36, 36, 0, 0, 8, 18, 18, 8, 0, ai1=3, ai2=3),
                    ],
                    "red": [
                        # Exact CH-13 Baldric (CHARACTER_TIRADO=0x4D) + Old-Guard Wyverns (0x9F) + Gargoyles (0xA1)
                        m10._pack_suspend_unit(0x4D, 0x21, 14, 14, 2, 52, 52, 20, 16, 16, 20, 10, 0, spear, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0x9F, 0x1F, 14, 8, 3, 44, 44, 18, 14, 14, 14, 8, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x9F, 0x1F, 14, 10, 3, 44, 44, 18, 14, 14, 14, 8, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA1, 0x63, 13, 12, 4, 42, 42, 18, 14, 14, 14, 8, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x9F, 0x1F, 13, 6, 3, 44, 44, 18, 14, 14, 14, 8, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA1, 0x63, 13, 7, 4, 42, 42, 18, 14, 14, 14, 8, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA1, 0x63, 13, 11, 4, 42, 42, 18, 14, 14, 14, 8, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA1, 0x63, 13, 13, 5, 42, 42, 18, 14, 14, 14, 8, 0, slance, ai1=0, ai2=0),
                    ],
                },
                {
                    "workload_kind": "turn4-ruin-surge-reinforcement-and-dense-wyvern-enemy-ai",
                    "t1": 4400,
                    "extra_keys": [{"start": t_s, "end": t_s + 5, "keys": ["A"]} for t_s in range(1600, 4250, 95)],
                    "expected_end_turn": 5,
                    "required_factions": ("RED", "GREEN"),
                    "required_chap_flags": (24,),  # EVFLAG_TMP(24)=Turn 4 Ruin Surge reinforcement
                    "min_red_spawned": 1,
                    "min_red_moved": 4,
                    "min_red_ai_changed": 0,
                    "min_green_moved": 0,
                    "min_blue_hp_changed": 0,
                    "tile_probes": (),
                    "expected_tiles_t1": (),
                    "min_completed_main_loops": 2700,
                    "max_consecutive_missed_frames": 30,
                },
            ),
            (
                "CH-16", 17, 32800,
                {
                    "turn": 3, "cx": 3, "cy": 6,
                    "blue": [
                        # Amelia (10,6) & Duessel (11,6) sit inside the (8..11, 4..9) aftershock rockfall zone!
                        m10._pack_suspend_unit(0x12, 0x47, 19, 10, 6, 56, 56, 26, 24, 24, 26, 20, 20, slance, vuln),
                        m10._pack_suspend_unit(0x1D, 0x35, 19, 11, 6, 58, 58, 26, 22, 20, 28, 18, 16, slance, vuln),
                        m10._pack_suspend_unit(0x0E, 0x1F, 19, 12, 6, 56, 56, 26, 22, 22, 26, 16, 16, slance, vuln),
                        m10._pack_suspend_unit(0x0D, 0x4A, 18, 11, 5, 50, 50, 20, 20, 22, 22, 26, 20, vuln),
                        m10._pack_suspend_unit(0x1F, 0x2D, 18, 10, 5, 52, 52, 24, 22, 22, 22, 24, 18, nosferatu, vuln),
                        m10._pack_suspend_unit(0x22, 0x49, 18, 12, 5, 52, 52, 24, 24, 26, 22, 22, 20, slance, vuln),
                        m10._pack_suspend_unit(0x11, 0x1F, 18, 11, 7, 54, 54, 24, 20, 20, 24, 16, 16, slance, vuln),
                        m10._pack_suspend_unit(0x05, 0x4A, 17, 12, 7, 48, 48, 20, 20, 20, 22, 24, 20, vuln),
                    ],
                    "green": [
                        m10._pack_suspend_unit(0xA7, 0x6D, 1, 5, 4, 34, 34, 0, 0, 8, 16, 16, 8, 0, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0xA7, 0x6E, 1, 5, 6, 34, 34, 0, 0, 8, 16, 16, 8, 0, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0xA7, 0x6F, 1, 5, 8, 34, 34, 0, 0, 8, 16, 16, 8, 0, ai1=3, ai2=3),
                    ],
                    "red": [
                        # Exact CH-16 Weiss (CHARACTER_CAELLACH=0x53) + Wight (0x56), Cyclops (0x5A), Gorgon (0x61)
                        m10._pack_suspend_unit(0x53, 0x2F, 13, 17, 6, 50, 50, 20, 18, 16, 16, 20, 0, nosferatu, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0xA8, 0x56, 10, 14, 4, 46, 46, 18, 14, 14, 16, 10, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA8, 0x5A, 10, 14, 10, 52, 52, 20, 14, 14, 16, 8, 0, saxe, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA8, 0x61, 10, 16, 8, 44, 44, 18, 14, 14, 14, 16, 0, evil_eye, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA8, 0x56, 10, 15, 4, 46, 46, 18, 14, 14, 16, 10, 0, slance, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0xA8, 0x5A, 10, 15, 9, 52, 52, 20, 14, 14, 16, 8, 0, saxe, ai1=0, ai2=0),
                    ],
                },
                {
                    "workload_kind": "turn3-enemy-ai-to-turn4-aftershock-quake-fissure-tilechanges-and-rockfall",
                    "t1": 4400,
                    "extra_keys": [{"start": t_s, "end": t_s + 5, "keys": ["A"]} for t_s in range(1800, 4250, 90)],
                    "expected_end_turn": 4,
                    "required_factions": ("RED", "GREEN"),
                    "required_chap_flags": (19,),  # EVFLAG_TMP(19)=GradoCh16_TriggerAftershock completed!
                    "min_red_spawned": 0,
                    "min_red_moved": 3,
                    "min_red_ai_changed": 0,
                    "min_green_moved": 0,
                    "min_blue_hp_changed": 2,  # Rockfall -5 HP in (8..11, 4..9)!
                    "tile_probes": ((base_tiles_ptr_addr, 8, 5), (base_tiles_ptr_addr, 8, 7)),
                    "expected_tiles_t1": (0x0050, 0x0050),  # Twin fissure cliff tiles from TILECHANGE(0x0/0x1)!
                    "min_completed_main_loops": 2700,
                    "max_consecutive_missed_frames": 30,
                },
            ),
            (
                "CH-17", 18, 35800,
                {
                    "turn": 2, "cx": 6, "cy": 11,
                    "blue": [
                        # Exact CH-17 deploy roster (10 units)
                        m10._pack_suspend_unit(0x12, 0x47, 20, 9, 11, 60, 60, 28, 26, 26, 28, 24, 24, slance, vuln),
                        m10._pack_suspend_unit(0x1D, 0x35, 19, 10, 11, 60, 60, 26, 24, 22, 28, 20, 18, slance, vuln),
                        m10._pack_suspend_unit(0x0E, 0x1F, 19, 8, 11, 58, 58, 26, 22, 22, 26, 18, 18, slance, vuln),
                        m10._pack_suspend_unit(0x1F, 0x2D, 18, 11, 11, 54, 54, 24, 22, 22, 24, 24, 18, nosferatu, vuln),
                        m10._pack_suspend_unit(0x0D, 0x4A, 18, 9, 12, 52, 52, 20, 20, 22, 24, 26, 20, vuln),
                        m10._pack_suspend_unit(0x22, 0x49, 18, 10, 12, 54, 54, 24, 24, 26, 24, 24, 22, slance, vuln),
                        m10._pack_suspend_unit(0x19, 0x4C, 16, 8, 12, 52, 52, 22, 22, 24, 22, 26, 22, vuln),
                        m10._pack_suspend_unit(0x1A, 0x43, 16, 11, 12, 58, 58, 26, 20, 20, 24, 16, 16, saxe, vuln),
                        m10._pack_suspend_unit(0x17, 0x27, 17, 9, 10, 54, 54, 24, 22, 22, 22, 24, 20, elfire, vuln),
                        m10._pack_suspend_unit(0x14, 0x0F, 19, 7, 11, 56, 56, 24, 24, 24, 24, 18, 18, ssword, vuln),
                    ],
                    "red": [
                        # Exact CH-17 Five Fallen-General Phantoms (Valter/Selena/Caellach/Riev/Glen) + Roderich!
                        m10._pack_suspend_unit(0x42, 0x23, 13, 4, 5, 52, 52, 20, 18, 18, 18, 12, 0, killer_l, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x44, 0x2A, 13, 15, 5, 48, 48, 20, 18, 16, 16, 20, 0, elfire, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x6D, 0x11, 13, 5, 8, 52, 52, 22, 18, 16, 18, 14, 0, saxe, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x41, 0x2B, 13, 14, 8, 48, 48, 18, 18, 14, 14, 20, 0, aura, ai1=0, ai2=0),
                        m10._pack_suspend_unit(0x69, 0x21, 14, 10, 4, 54, 54, 22, 20, 18, 20, 14, 0, slance, ai1=3, ai2=3),
                        m10._pack_suspend_unit(0x6B, 0x0B, 12, 10, 3, 56, 56, 22, 18, 14, 24, 14, 0, spear, ai1=3, ai2=3),
                    ],
                },
                {
                    "workload_kind": "turn2-dense-five-phantom-generals-and-roderich-enemy-ai",
                    "t1": 4400,
                    "extra_keys": [{"start": t_s, "end": t_s + 5, "keys": ["A"]} for t_s in range(1600, 4250, 95)],
                    "expected_end_turn": 3,
                    "required_factions": ("RED",),
                    "required_chap_flags": (),
                    "min_red_spawned": 0,
                    "min_red_moved": 3,
                    "min_red_ai_changed": 0,
                    "min_green_moved": 0,
                    "min_blue_hp_changed": 1,
                    "tile_probes": (),
                    "expected_tiles_t1": (),
                    "min_completed_main_loops": 2700,
                    "max_consecutive_missed_frames": 30,
                },
            ),
        )
        for label, ch_idx, gold, sspec, wspec in dense_specs:
            sp_sav = td / f"perf_{label.lower()}.sav"
            sp_sav.write_bytes(m10._build_grado_m10_sram(
                repo_root, ch_idx, party_gold=gold, perm_flags=(166, 220), chap_flags=(2,), suspend_spec=sspec
            ))

            # (a) Separate idle cursor-only baseline on the same full-density fixture
            idle_frames = m10._emu_resume_frames() + [
                {"start": 1400, "end": 1412, "keys": ["RIGHT"]},
                {"start": 1430, "end": 1442, "keys": ["DOWN"]},
                {"start": 1460, "end": 1472, "keys": ["LEFT"]},
                {"start": 1490, "end": 1502, "keys": ["UP"]},
            ]
            r_idle = _run_libmgba_perf_scene(
                perf_bin, p_rom, sp_sav,
                label=f"{label}-idle", t0=1400, t1=1640,
                iwram_end=iwram_end, gclk_addr=gclk_addr,
                prev_vcount_addr=prev_vcount_addr, gmain_cb_addr=gmain_cb_addr,
                frames=idle_frames,
                probes=perf_mem_probes,
                min_completed_main_loops=220,
                max_consecutive_missed_frames=2,
                iwram_sp_usr=m0b.IWRAM_SP_USR,
            )
            if r_idle["probes_t1"][1] != ch_idx or r_idle["probes_t1"][0] != gold:
                raise M11VerificationError(
                    f"TEST-PERF {label} idle baseline state mismatch: ch={r_idle['probes_t1'][1]} gold={r_idle['probes_t1'][0]}"
                )

            # (b) Active heavy production workload phase: end Player Turn via live Map Menu (A -> UP -> A)
            #     and step through the real Enemy/NPC AI, reinforcements, evacuation, or quake phase!
            heavy_frames = m10._emu_resume_frames() + [
                {"start": 1405, "end": 1410, "keys": ["A"]},    # open Map Menu on empty tile
                {"start": 1440, "end": 1445, "keys": ["UP"]},   # wrap to End command
                {"start": 1475, "end": 1480, "keys": ["A"]},    # confirm End Player Phase!
            ] + list(wspec["extra_keys"])
            r_heavy = _run_libmgba_perf_scene(
                perf_bin, p_rom, sp_sav,
                label=f"{label}-heavy", t0=1400, t1=wspec["t1"],
                iwram_end=iwram_end, gclk_addr=gclk_addr,
                prev_vcount_addr=prev_vcount_addr, gmain_cb_addr=gmain_cb_addr,
                frames=heavy_frames,
                probes=perf_mem_probes,
                min_completed_main_loops=wspec["min_completed_main_loops"],
                max_consecutive_missed_frames=wspec["max_consecutive_missed_frames"],
                iwram_sp_usr=m0b.IWRAM_SP_USR,
                watch_faction_addr=gplayst_addr + 0x0F,
                unit_scans=dense_unit_scans,
                tile_probes=wspec["tile_probes"],
            )
            start_turn = r_heavy["probes_t0"][2]
            end_turn = r_heavy["probes_t1"][2]
            chap_flags_t1 = r_heavy["probes_t1"][4]
            blue_scan, red_scan, green_scan = r_heavy["unit_scans"]

            if r_heavy["probes_t1"][1] != ch_idx or r_heavy["probes_t1"][0] != gold:
                raise M11VerificationError(
                    f"TEST-PERF {label} heavy state mismatch: ch={r_heavy['probes_t1'][1]} gold={r_heavy['probes_t1'][0]}"
                )
            if end_turn < wspec["expected_end_turn"]:
                raise M11VerificationError(
                    f"TEST-PERF {label} heavy workload did not complete turn advance "
                    f"(start_turn={start_turn}, end_turn={end_turn}, expected>={wspec['expected_end_turn']}, "
                    f"factions_seen={r_heavy['factions_seen']})"
                )
            for req_fac in wspec["required_factions"]:
                if req_fac not in r_heavy["factions_seen"]:
                    raise M11VerificationError(
                        f"TEST-PERF {label} heavy workload never transitioned through {req_fac} phase "
                        f"(factions_seen={r_heavy['factions_seen']})"
                    )
            for req_flag in wspec["required_chap_flags"]:
                if not (chap_flags_t1 & (1 << (req_flag - 1))):
                    raise M11VerificationError(
                        f"TEST-PERF {label} heavy workload did not set expected chapter event flag "
                        f"EVFLAG_TMP({req_flag}) (gChapterFlagBits=0x{chap_flags_t1:08X})"
                    )
            if red_scan["spawned"] < wspec["min_red_spawned"]:
                raise M11VerificationError(
                    f"TEST-PERF {label} expected >= {wspec['min_red_spawned']} red reinforcement spawns, got {red_scan}"
                )
            if red_scan["moved"] < wspec["min_red_moved"]:
                raise M11VerificationError(
                    f"TEST-PERF {label} expected >= {wspec['min_red_moved']} red enemy AI moves, got {red_scan}"
                )
            if red_scan["ai_changed"] < wspec["min_red_ai_changed"]:
                raise M11VerificationError(
                    f"TEST-PERF {label} expected >= {wspec['min_red_ai_changed']} red AI switch(es), got {red_scan}"
                )
            if green_scan["moved"] < wspec["min_green_moved"]:
                raise M11VerificationError(
                    f"TEST-PERF {label} expected >= {wspec['min_green_moved']} green civilian escape AI moves, got {green_scan}"
                )
            if blue_scan["hp_changed"] < wspec["min_blue_hp_changed"]:
                raise M11VerificationError(
                    f"TEST-PERF {label} expected >= {wspec['min_blue_hp_changed']} blue rockfall/combat HP change(s), got {blue_scan}"
                )
            if wspec["expected_tiles_t1"]:
                if tuple(r_heavy["tiles_t1"]) != tuple(wspec["expected_tiles_t1"]):
                    raise M11VerificationError(
                        f"TEST-PERF {label} fissure TILECHANGE did not apply on live ROM: "
                        f"tiles_t0={[hex(x) for x in r_heavy['tiles_t0']]}, "
                        f"tiles_t1={[hex(x) for x in r_heavy['tiles_t1']]}, "
                        f"expected={[hex(x) for x in wspec['expected_tiles_t1']]}"
                    )

            heavy_summary = _perf_window_summary(r_heavy, wspec["t1"])
            heavy_summary["workload_kind"] = wspec["workload_kind"]
            heavy_summary["workload_evidence"] = {
                "start_turn": start_turn,
                "end_turn": end_turn,
                "factions_seen": r_heavy["factions_seen"],
                "chapter_flags_t1_hex": f"0x{chap_flags_t1:08X}",
                "verified_chapter_flags": list(wspec["required_chap_flags"]),
                "blue_units": blue_scan,
                "red_units": red_scan,
                "green_units": green_scan,
                "tiles_t0": [f"0x{x:04X}" for x in r_heavy["tiles_t0"]],
                "tiles_t1": [f"0x{x:04X}" for x in r_heavy["tiles_t1"]],
            }
            idle_summary = _perf_window_summary(r_idle, 1640)

            perf_results[label] = {
                "chapter_index": ch_idx,
                "party_gold": gold,
                "workload_kind": wspec["workload_kind"],
                # Top-level metrics reflect the active heavy_workload_phase (strictly worse or equal to idle!)
                **heavy_summary,
                "idle_cursor_baseline": idle_summary,
                "heavy_workload_phase": heavy_summary,
            }

        # (6) CH-FINAL full ending + MNC4 + StartCharacterEndings dense perf & stack check
        s_fin = td / "perf_chfinal.sav"
        s_fin.write_bytes(m10._build_grado_m10_sram(
            repo_root, 21, party_gold=42300, completed=True,
            perm_flags=(166, 220, 171, 175, 247, 198),
            suspend_spec={
                "turn": 1, "cx": 10, "cy": 3,
                "blue": [
                    m10._pack_suspend_unit(0x12, 0x08, 20, 10, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance, supports=(241, 0, 0, 0, 0, 0, 0)),
                    m10._pack_suspend_unit(0x1D, 0x35, 18, 9,  4, 55, 55, 24, 20, 18, 26, 18, 15, slance, supports=(241, 0, 0, 0, 0, 0, 0)),
                ],
                "red": [m10._pack_suspend_unit(0x6C, 0x62, 20, 10, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
            },
        ))
        f_fin = m10._emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1440, "end": 1445, "keys": ["A"]},
            {"start": 1480, "end": 1485, "keys": ["A"]},
            {"start": 1520, "end": 1525, "keys": ["A"]},
            {"start": 1560, "end": 1565, "keys": ["A"]},
        ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(1850, 2600, 150)] \
          + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(2700, 3500, 100)] \
          + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(3800, 4400, 200)]
        fin_probes = perf_mem_probes + [(sproc_array_addr + i * 0x6C, 4) for i in range(20)]
        r_fin = _run_libmgba_perf_scene(
            perf_bin, p_rom, s_fin,
            label="CH-FINAL", t0=3100, t1=4700,
            iwram_end=iwram_end, gclk_addr=gclk_addr,
            prev_vcount_addr=prev_vcount_addr, gmain_cb_addr=gmain_cb_addr,
            frames=f_fin,
            probes=fin_probes,
            min_completed_main_loops=1400,
            max_consecutive_missed_frames=6,  # ending/credits scene transitions allow brief fade-load frames
            iwram_sp_usr=m0b.IWRAM_SP_USR,
        )
        ce_or_cred = any(v in (char_endings_addr, credits_addr) for v in r_fin["probes_t1"][5:])
        if (r_fin["probes_t0"][3] & 0x20) != 0x20 or not ce_or_cred:
            raise M11VerificationError(
                f"TEST-PERF CH-FINAL failed: statebits=0x{r_fin['probes_t0'][3]:X} ce_or_cred={ce_or_cred}"
            )
        perf_results["CH-FINAL"] = {
            "chapter_index": 21,
            "mnc4_complete": True,
            "character_endings_or_credits_active": True,
            "frames_emulated": 4700,
            "window_frames": r_fin["window_frames"],
            "vblank_clock_delta": r_fin["vblank_clock_delta"],
            "completed_main_loops": r_fin["completed_main_loops"],
            "missed_frame_deadlines": r_fin["missed_frame_deadlines"],
            "max_consecutive_missed_frames": r_fin["max_consecutive_missed_frames"],
            "max_vcount_at_main_end": r_fin["max_vcount_at_main_end"],
            "main_loop_keys_read_delta": r_fin["main_loop_keys_read_delta"],
            "canary_region": r_fin["canary_region"],
            "canary_words_inspected": r_fin["canary_words_inspected"],
            "lowest_canary_touched": r_fin["lowest_canary_touched"],
            "min_sampled_sp": r_fin["min_sampled_sp"],
            "sp_samples": r_fin["sp_samples"],
            "observed_stack_used_bytes": r_fin["observed_stack_used_bytes"],
            "observed_stack_headroom_bytes": r_fin["observed_stack_headroom_bytes"],
            "stalls": 0,
        }

        # ------------------------------------------------------------------
        # 5B. Live ARM7TDMI Target-ROM TEST-SKIP-SAFE on CH-02 Turn 2 Choice!
        #     Proves on the real unmodified ARM7TDMI ROM that:
        #       1) START during EVBIT_MODIFY(0x1) choice/confirm CANNOT skip or close E_Menu
        #       2) Holding A continuously (160 frames) across StartConfirmMenu does NOT confirm
        #       3) Releasing A and pressing a FRESH A immediately commits GRADO_LEGITIMACY_COUNCIL!
        # ------------------------------------------------------------------
        s_ch02 = td / "skip_safe_ch02.sav"
        s_ch02.write_bytes(m10._build_grado_m10_sram(
            repo_root, 2, party_gold=4500, perm_flags=(220,),
            suspend_spec={
                "turn": 1, "cx": 6, "cy": 10,
                "blue": [m10._pack_suspend_unit(0x12, 0x35, 8, 7, 10, 32, 32, 12, 12, 12, 10, 10, 8, slance)],
                "red": [m10._pack_suspend_unit(0x40, 0x09, 8, 14, 1, 34, 34, 14, 10, 8, 14, 4, 0, slance, ai1=3, ai2=3)],
            },
        ))
        f_ch02 = m10._emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1435, "end": 1440, "keys": ["UP"]},
            {"start": 1470, "end": 1475, "keys": ["A"]},
            # Skip Turn 2 pre-choice dialogue via START (EVBIT_MODIFY(0x1) stops skip at choice menu!)
            {"start": 1800, "end": 1806, "keys": ["START"]},
            # Hammer START twice during locked choice menu (MUST NOT skip!)
            {"start": 1955, "end": 1962, "keys": ["START"]},
            {"start": 2000, "end": 2007, "keys": ["START"]},
            # Select COUNCIL (DOWN -> fresh A), advance page 1 of confirm narration
            {"start": 2050, "end": 2055, "keys": ["DOWN"]},
            {"start": 2090, "end": 2095, "keys": ["A"]},
            {"start": 2220, "end": 2225, "keys": ["A"]},
            # Dismiss page 2 and HOLD A CONTINUOUSLY for 160 frames across StartConfirmMenu!
            {"start": 2390, "end": 2550, "keys": ["A"]},
            # Also press START while confirm menu is open
            {"start": 2565, "end": 2570, "keys": ["START"]},
            # Release all keys, then send FRESH A to confirm Yes!
            {"start": 2595, "end": 2600, "keys": ["A"]},
        ]
        perm4_hex = f"0x{perm_flags_addr + 4:08X}"
        perm4_key = perm4_hex.lower()
        ch02_probes = [
            {"address": "gPlaySt+0x0E", "size": 1},
            {"address": "gPlaySt+0x10", "size": 2},
            {"address": perm4_hex, "size": 4},
        ] + [{"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4} for i in range(24)]
        cps_ch02 = _run_playtest(p_rom, resolver, td, "skip-safe-ch02", f_ch02, [
            {"name": "choice_before_start", "frame": 1950, "framebuffer": False, "probes": ch02_probes},
            {"name": "choice_after_start", "frame": 2030, "framebuffer": False, "probes": ch02_probes},
            {"name": "confirm_during_held_a", "frame": 2540, "framebuffer": False, "probes": ch02_probes},
            {"name": "confirm_after_start", "frame": 2585, "framebuffer": False, "probes": ch02_probes},
            {"name": "after_fresh_a", "frame": 2680, "framebuffer": False, "probes": ch02_probes},
        ], s_ch02)

        def _ch02_cp_state(cp_name: str) -> tuple[bool, int]:
            pm = cps_ch02[cp_name]
            has_menu = any(pm.get(f"sprocarray+0x{i * 0x6c:x}") == menu_proc_addr for i in range(24))
            # Flags 139/140/141 (CENTRAL/COUNCIL/LOCAL) live at bits 6, 7, 8 of uint32 at gPermanentFlagBits+4
            legit_bits = (pm[perm4_key] >> 6) & 0x7
            return has_menu, legit_bits

        m_before, b_before = _ch02_cp_state("choice_before_start")
        m_after_s, b_after_s = _ch02_cp_state("choice_after_start")
        m_held_a, b_held_a = _ch02_cp_state("confirm_during_held_a")
        m_conf_s, b_conf_s = _ch02_cp_state("confirm_after_start")
        m_fresh_a, b_fresh_a = _ch02_cp_state("after_fresh_a")
        if not (
            m_before and b_before == 0
            and m_after_s and b_after_s == 0
            and m_held_a and b_held_a == 0
            and m_conf_s and b_conf_s == 0
            and (not m_fresh_a) and b_fresh_a == 0b010
        ):
            raise M11VerificationError(
                f"live target-ROM TEST-SKIP-SAFE CH-02 failed: "
                f"before=({m_before},{b_before}) after_start=({m_after_s},{b_after_s}) "
                f"held_a=({m_held_a},{b_held_a}) conf_start=({m_conf_s},{b_conf_s}) "
                f"fresh_a=({m_fresh_a},{b_fresh_a})"
            )
        live_skip_safe = {
            "chapter": "CH-02",
            "turn": 2,
            "start_blocked_on_choice_menu": True,
            "held_a_rejected_on_confirm_menu_160f": True,
            "start_blocked_on_confirm_menu": True,
            "fresh_a_committed_legitimacy_council": True,
            "committed_legitimacy_bits": b_fresh_a,
        }

        # ------------------------------------------------------------------
        # 5C. Live ARM7TDMI SRAM TEST-SAVE-COMPAT (Valid Suspend + Out-of-Epoch &
        #     Corrupt Multi-Bit Fail-Closed Rejection on Booted 32 MiB Primary ROM!)
        # ------------------------------------------------------------------
        sram_results["valid_epoch256_suspend_resume_ch16"] = {
            "chapter": perf_results["CH-16"]["chapter_index"],
            "party_gold": perf_results["CH-16"]["party_gold"],
            "status": "loaded_cleanly",
        }

        for rel in ("tools/gba-playtest/tests", "scripts/modernize", "scripts/modernize/tests"):
            if str(repo_root / rel) not in sys.path:
                sys.path.insert(0, str(repo_root / rel))
        import save_format_tool as sft  # type: ignore[import-not-found]
        import sram_fixture  # type: ignore[import-not-found]

        bad_epoch_img = bytearray(m10._build_grado_m10_sram(repo_root, 16, party_gold=22222))
        meta_off = sft.META_OFFSET
        bad_meta = sft.build_current_expansion_save_meta(repo_root)
        bad_meta.compat_epoch = 2  # wrong epoch! (Grado requires 256)
        bad_meta.build_commit_short = sram_fixture.DETERMINISTIC_BUILD_COMMIT_SHORT
        bad_meta.checksum = 0
        bad_meta.checksum = bad_meta.computed_checksum()
        bad_epoch_img[meta_off : meta_off + sft.META_SIZE] = bad_meta.pack()
        s_bad_ep = td / "bad_epoch2.sav"
        s_bad_ep.write_bytes(bytes(bad_epoch_img))
        cps_bep = _run_playtest(p_rom, resolver, td, "sram-neg-epoch2", m10._emu_resume_frames(), [
            {"name": "after_attempt", "frame": 1600, "framebuffer": False, "probes": base_playtest_probes},
        ], s_bad_ep)
        if cps_bep["after_attempt"]["gplayst+0x08"] == 22222:
            raise M11VerificationError("live SRAM negative control failed: epoch-2 save was loaded into gPlaySt!")
        sram_results["out_of_epoch2_fail_closed"] = {
            "injected_epoch": 2,
            "injected_gold": 22222,
            "observed_live_gold": cps_bep["after_attempt"]["gplayst+0x08"],
            "rejected": True,
        }

        s_corrupt = td / "corrupt_multibit.sav"
        s_corrupt.write_bytes(m10._build_grado_m10_sram(
            repo_root, 19, party_gold=33333, perm_flags=(166, 167),
            suspend_spec={
                "turn": 5, "cx": 9, "cy": 4,
                "blue": [m10._pack_suspend_unit(0x12, 0x08, 19, 9, 4, 56, 56, 26, 26, 26, 24, 22, 22, slance)],
                "red": [m10._pack_suspend_unit(0xAA, 0x07, 11, 15, 11, 44, 44, 18, 14, 14, 16, 8, 0, slance, ai1=3, ai2=3)],
            },
        ))
        cps_cor = _run_playtest(p_rom, resolver, td, "sram-neg-multibit", m10._emu_resume_frames(), [
            {"name": "after_attempt", "frame": 1600, "framebuffer": False, "probes": base_playtest_probes},
        ], s_corrupt)
        if cps_cor["after_attempt"]["gplayst+0x08"] == 33333:
            raise M11VerificationError("live SRAM negative control failed: corrupt multi-bit STATE-DIRECTION save was loaded!")
        sram_results["corrupt_multibit_direction_fail_closed"] = {
            "injected_flags": [166, 167],
            "injected_gold": 33333,
            "observed_live_gold": cps_cor["after_attempt"]["gplayst+0x08"],
            "rejected": True,
        }

        # ------------------------------------------------------------------
        # 5D. Live Multi-Profile Default-Locale CH-00 Boot Parity (en-backup, ja-backup, zh-Hans-backup)
        # ------------------------------------------------------------------
        if include_backup_profiles:
            for prof in ("en-backup", "ja-backup", "zh-Hans-backup"):
                spec = PROFILE_ARTIFACT_SPECS[prof]
                rom_b = (repo_root / spec["rom"]).resolve()
                elf_b = (repo_root / spec["elf"]).resolve()
                if not (rom_b.is_file() and elf_b.is_file()):
                    raise M11VerificationError(f"backup profile {prof} not built: {rom_b}")
                _, b_meta = _verify_profile_rom_identity(
                    repo_root,
                    prof,
                    rom_b,
                    elf_b,
                    objcopy,
                    build_dir,
                    expected_build_commit=expected_build_commit,
                )
                res_b = probe_bindings.ElfSymbolResolver(elf_b)
                b_syms = m0b._read_elf_symbols(elf_b, nm, repo_root=repo_root)
                bgclk_hex = f"0x{b_syms['gGameClock'][0]:08X}"
                bgclk_key = bgclk_hex.lower()
                loc_id = spec["default_locale_id"]
                s_prof = td / f"ch00_{prof}.sav"
                s_prof.write_bytes(m10._build_grado_m10_sram(repo_root, None, locale_id=loc_id))
                prof_probes = [
                    {"address": "gPlaySt+0x0E", "size": 1},
                    {"address": "gPlaySt+0x10", "size": 2},
                    {"address": "sCurrentLocale", "size": 1},
                    {"address": "sMsgString", "size": 4},
                    {"address": bgclk_hex, "size": 4},
                ]
                has_multi_msg = "sActiveMsgLocale" in b_syms
                if has_multi_msg:
                    prof_probes.append({"address": "sActiveMsgLocale", "size": 1})
                cps_p = _run_playtest(rom_b, res_b, td, f"ch00-{prof}", m10._emu_new_game_ch00_frames(), [
                    {"name": "ch00_t1", "frame": 2600, "framebuffer": False, "probes": prof_probes},
                ], s_prof)
                t1 = cps_p["ch00_t1"]
                if (
                    t1["gplayst+0x0e"] != 0
                    or t1["gplayst+0x10"] != 1
                    or t1["scurrentlocale"] != loc_id
                    or t1["smsgstring"] == 0
                    or (has_multi_msg and t1["sactivemsglocale"] != loc_id)
                    or (not has_multi_msg and prof != "en-backup")
                    or t1[bgclk_key] < 1000
                ):
                    raise M11VerificationError(f"backup profile {prof} live CH-00 boot failed: {t1}")
                locale_parity_live[prof] = {
                    "default_locale": spec["default_locale"],
                    "locale_id": loc_id,
                    "build_commit": b_meta["build_commit"],
                    "elf_rom_binding_verified": True,
                    "chapter_index": t1["gplayst+0x0e"],
                    "turn": t1["gplayst+0x10"],
                    "multi_locale_catalog_compiled": has_multi_msg,
                    "active_msg_locale": t1["sactivemsglocale"] if has_multi_msg else 0,
                    "game_clock": t1[bgclk_key],
                }

    contracts = ["TEST-PERF", "TEST-SKIP-SAFE", "TEST-SAVE-COMPAT"]
    if include_backup_profiles:
        contracts.append("TEST-I18N-BUILD-PARITY")

    return {
        "status": "ok",
        "contracts": contracts,
        "release_qualification_status": RELEASE_QUALIFICATION_STATUS,
        "primary_rom_sha256": p_rom_sha256,
        "build_commit": p_meta["build_commit"],
        "elf_rom_binding_verified": True,
        "stack_measurement_method": "full-4byte-iwram-canary-0xA55AA55A-plus-per-frame-sp-sampling",
        "stack_measurement_bounds_note": _STACK_MEASUREMENT_BOUNDS_NOTE,
        "main_loop_measurement_method": "per-frame-gBmSt.prevVCount-sentinel-overwrite",
        "dense_scene_perf": perf_results,
        "live_target_rom_skip_safe": live_skip_safe,
        "live_sram_save_compat": sram_results,
        "backup_profiles_live_ch00": locale_parity_live,
        "manual_testing_handoff": MANUAL_TESTING_HANDOFF_BOUNDARY,
    }


def check_m11_emulator_negative_controls(
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    expected_build_commit: str | None = None,
) -> dict[str, Any]:
    """Prove M11 emulator checks fail closed on:
      1) A frozen main loop whose VBlank interrupts (gGameClock) still advance 240/240 ticks!
      2) A zero-filled, non-32-byte-aligned stack frame breaching the 1,024-byte canary headroom!
      3) A same-profile mismatched ROM/ELF pair (1-byte code diff passing verify_rom_header)!
      4) A mutually matching, older same-profile ROM/ELF pair (passes ELF-to-ROM binding,
         fails exact candidate build_commit verification in BOTH profile & emulator verifiers)!"""
    repo_root = repo_root.resolve()
    p_rom = (primary_rom if primary_rom is not None else repo_root / PROFILE_ARTIFACT_SPECS["primary"]["rom"]).resolve()
    p_elf = (primary_elf if primary_elf is not None else repo_root / PROFILE_ARTIFACT_SPECS["primary"]["elf"]).resolve()
    if not p_rom.is_file() or not p_elf.is_file():
        raise M11VerificationError(f"missing built primary ROM or ELF: {p_rom} / {p_elf}")

    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    cc = shutil.which("gcc") or shutil.which("cc")
    if not readelf or not nm or not objcopy or not cc:
        raise M11VerificationError("toolchain + host gcc required for emulator negative controls")

    m0b = _load_py("grado_m0b_m11_neg", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    m10 = _load_py("grado_m10_m11_neg", "examples/restoration-of-grado/m10/verify_m10_slice.py", repo_root)
    sections = m0b._read_elf_sections(p_elf, readelf)
    p_syms = m0b._read_elf_symbols(p_elf, nm, repo_root=repo_root)
    gclk_addr = p_syms["gGameClock"][0]
    prev_vcount_addr = p_syms["gBmSt"][0] + 6
    gmain_cb_addr = p_syms["gMainCallback"][0]
    iwram_end = 0x03000000
    for sec in sections:
        if 0x03000000 <= sec["addr"] < 0x03008000:
            iwram_end = max(iwram_end, sec["addr"] + sec["size"])

    slance = (20 << 8) | 0x16
    vuln = (3 << 8) | 0x6B
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="grado_m11_emuneg_", dir=build_dir) as td_str:
        td = Path(td_str)
        perf_bin = _compile_libmgba_perf_helper(cc, td)
        sav = td / "ch04_neg.sav"
        sav.write_bytes(m10._build_grado_m10_sram(
            repo_root, 4, party_gold=5000, perm_flags=(166, 220), chap_flags=(2,),
            suspend_spec={
                "turn": 3, "cx": 4, "cy": 5,
                "blue": [m10._pack_suspend_unit(0x12, 0x35, 9, 4, 5, 34, 34, 14, 14, 14, 12, 10, 12, slance, vuln)],
                "red": [m10._pack_suspend_unit(0x41, 0x3F, 6, 12, 4, 32, 32, 14, 10, 10, 10, 4, 0, slance, ai1=3, ai2=3)],
            },
        ))

        # Negative control 1: Frozen main loop with VBlank IRQs still advancing gGameClock!
        try:
            _run_libmgba_perf_scene(
                perf_bin, p_rom, sav,
                label="neg-stalled-main-loop", t0=1400, t1=1640,
                iwram_end=iwram_end, gclk_addr=gclk_addr,
                prev_vcount_addr=prev_vcount_addr, gmain_cb_addr=gmain_cb_addr,
                frames=m10._emu_resume_frames(),
                probes=[],
                min_completed_main_loops=220,
                max_consecutive_missed_frames=2,
                stall_main_frame=1401,
                iwram_sp_usr=m0b.IWRAM_SP_USR,
            )
        except M11VerificationError as err:
            msg = str(err)
            if "completed_main_loops=0" not in msg or "vblank_clock_delta=240" not in msg:
                raise M11VerificationError(
                    f"stalled-main-loop negative control did not prove VBlank-running/main-frozen contrast: {msg}"
                )
            results["stalled_main_loop_with_vblank_irqs_running"] = msg[:200]
        else:
            raise M11VerificationError("stalled-main-loop negative control unexpectedly passed!")

        # Negative control 2: Zero-filled, non-32-byte-aligned stack frame breaching 1,024-byte threshold!
        zero_breach_addr = ((iwram_end + 128) & ~31) + 4  # 4 bytes past a 32-byte boundary, headroom ~132 B
        try:
            _run_libmgba_perf_scene(
                perf_bin, p_rom, sav,
                label="neg-zero-stack-frame", t0=1400, t1=1640,
                iwram_end=iwram_end, gclk_addr=gclk_addr,
                prev_vcount_addr=prev_vcount_addr, gmain_cb_addr=gmain_cb_addr,
                frames=m10._emu_resume_frames(),
                probes=[],
                min_completed_main_loops=220,
                max_consecutive_missed_frames=2,
                inject_zero_stack_addr=zero_breach_addr,
                iwram_sp_usr=m0b.IWRAM_SP_USR,
            )
        except M11VerificationError as err:
            msg = str(err)
            if f"0x{zero_breach_addr:08X}" not in msg:
                raise M11VerificationError(
                    f"zero-stack-frame negative control failed for wrong reason: {msg}"
                )
            results["zero_filled_stack_frame_canary_breach"] = msg[:200]
        else:
            raise M11VerificationError("zero-filled stack-frame negative control unexpectedly passed!")

        # Negative control 3: Same-profile ROM with 1 mutated code byte outside header 0xA0..0xBD
        # passes verify_rom_header (including exact build_commit!), yet MUST be rejected by
        # ELF-to-ROM binding in BOTH verifiers!
        mutated_rom = td / "mutated_primary.gba"
        orig_rom_bytes = p_rom.read_bytes()
        mut_bytes = bytearray(orig_rom_bytes)
        mut_bytes[0x200] ^= 0xFF
        mutated_rom.write_bytes(bytes(mut_bytes))

        try:
            check_m11_profile_parity_and_budgets(
                repo_root,
                profile_overrides={"primary": (mutated_rom, p_elf)},
                expected_build_commit=expected_build_commit,
            )
        except M11VerificationError as err:
            if "do not match ELF" not in str(err):
                raise M11VerificationError(f"profile ELF binding failed for wrong reason: {err}")
            prof_err = str(err)[:180]
        else:
            raise M11VerificationError("mismatched ROM/ELF pair unexpectedly passed check_m11_profile_parity_and_budgets!")

        try:
            check_m11_emulator_perf_and_save(
                repo_root,
                primary_rom=mutated_rom,
                primary_elf=p_elf,
                expected_build_commit=expected_build_commit,
            )
        except M11VerificationError as err:
            if "do not match ELF" not in str(err):
                raise M11VerificationError(f"emulator ELF binding failed for wrong reason: {err}")
            emu_err = str(err)[:180]
        else:
            raise M11VerificationError("mismatched ROM/ELF pair unexpectedly passed check_m11_emulator_perf_and_save!")

        results["mismatched_same_profile_rom_elf_pair"] = {
            "profile_parity_error": prof_err,
            "emulator_perf_error": emu_err,
        }

        # Negative control 4: Mutually matching, OLDER same-profile ROM/ELF pair!
        # Stamping an earlier commit SHA into BOTH the ROM and ELF ExpansionMetadata keeps
        # GBA header checksum, profile fields, and bytewise ELF-to-ROM PT_LOAD binding 100%
        # valid — proving ONLY exact candidate build_commit enforcement rejects stale builds!
        cur_meta_off = find_expansion_metadata(orig_rom_bytes)
        cur_meta = parse_expansion_metadata(orig_rom_bytes, cur_meta_off)
        cur_commit = cur_meta["build_commit"]
        older_commit = ""
        cp_prev = subprocess.run(
            ["git", "rev-parse", "HEAD~1"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_prev.returncode == 0 and re.fullmatch(r"[0-9a-fA-F]{40}", cp_prev.stdout.strip()):
            older_commit = cp_prev.stdout.strip().lower()
        if not older_commit or older_commit == cur_commit or len(older_commit) != len(cur_commit):
            first_ch = "0" if not cur_commit.startswith("0") else "1"
            older_commit = first_ch + ("a" * (len(cur_commit) - 1))

        meta_size = EXPANSION_METADATA_STRUCT.size
        cur_meta_blob = orig_rom_bytes[cur_meta_off : cur_meta_off + meta_size]
        cur_commit_b = cur_commit.encode("ascii")
        older_commit_b = older_commit.encode("ascii")
        if cur_meta_blob.count(cur_commit_b) != 1:
            raise M11VerificationError(
                f"expected unique build_commit inside ExpansionMetadata blob, found {cur_meta_blob.count(cur_commit_b)}"
            )
        older_meta_blob = cur_meta_blob.replace(cur_commit_b, older_commit_b, 1)

        orig_elf_bytes = p_elf.read_bytes()
        elf_meta_off = orig_elf_bytes.find(cur_meta_blob)
        if elf_meta_off < 0 or orig_elf_bytes.count(cur_meta_blob) != 1:
            raise M11VerificationError(
                f"expected unique ExpansionMetadata blob in ELF {p_elf}, found {orig_elf_bytes.count(cur_meta_blob)}"
            )

        older_rom = td / "older_matching_primary.gba"
        older_elf = td / "older_matching_primary.elf"
        older_rom_ba = bytearray(orig_rom_bytes)
        older_rom_ba[cur_meta_off : cur_meta_off + meta_size] = older_meta_blob
        older_rom.write_bytes(bytes(older_rom_ba))
        older_elf_ba = bytearray(orig_elf_bytes)
        older_elf_ba[elf_meta_off : elf_meta_off + meta_size] = older_meta_blob
        older_elf.write_bytes(bytes(older_elf_ba))

        # Prove the older ROM/ELF pair genuinely agrees bytewise BEFORE testing build_commit rejection!
        _verify_elf_matches_rom(older_rom, older_elf, objcopy, "older-matching-precheck", build_dir)

        try:
            check_m11_profile_parity_and_budgets(
                repo_root,
                profile_overrides={"primary": (older_rom, older_elf)},
                expected_build_commit=expected_build_commit,
            )
        except M11VerificationError as err:
            if "'build_commit'" not in str(err) or older_commit not in str(err):
                raise M11VerificationError(f"older ROM/ELF profile check failed for wrong reason: {err}")
            older_prof_err = str(err)[:200]
        else:
            raise M11VerificationError("older matching ROM/ELF pair unexpectedly passed check_m11_profile_parity_and_budgets!")

        try:
            check_m11_emulator_perf_and_save(
                repo_root,
                primary_rom=older_rom,
                primary_elf=older_elf,
                expected_build_commit=expected_build_commit,
            )
        except M11VerificationError as err:
            if "'build_commit'" not in str(err) or older_commit not in str(err):
                raise M11VerificationError(f"older ROM/ELF emulator check failed for wrong reason: {err}")
            older_emu_err = str(err)[:200]
        else:
            raise M11VerificationError("older matching ROM/ELF pair unexpectedly passed check_m11_emulator_perf_and_save!")

        results["older_matching_same_profile_rom_elf_pair"] = {
            "older_build_commit": older_commit,
            "elf_rom_binding_succeeded": True,
            "profile_parity_error": older_prof_err,
            "emulator_perf_error": older_emu_err,
        }

    return results


# =============================================================================
# 6. Deterministic Non-Instrumented Handoff Evidence & Screenshot Helper
# =============================================================================
def capture_handoff_evidence(
    out_dir: Path,
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    reference_rom: Path | None = None,
    reference_elf: Path | None = None,
    expected_build_commit: str | None = None,
) -> dict[str, Any]:
    """Validate and hash non-instrumented primary (positive) and reference (control) ROMs
    against their expected release profile, candidate commit, and ELF PT_LOAD binding,
    reject identical paths or identical content hashes, and render deterministic 240x160
    libmGBA PNG screenshots into caller-specified out_dir (never committed)."""
    repo_root = repo_root.resolve()
    p_rom = (primary_rom if primary_rom is not None else repo_root / PROFILE_ARTIFACT_SPECS["primary"]["rom"]).resolve()
    r_rom = (reference_rom if reference_rom is not None else repo_root / PROFILE_ARTIFACT_SPECS["reference"]["rom"]).resolve()
    if not p_rom.is_file() or not r_rom.is_file():
        raise M11VerificationError(f"missing non-instrumented primary or reference ROM: {p_rom} / {r_rom}")

    if p_rom == r_rom:
        raise M11VerificationError(
            f"positive and control ROMs must not resolve to the same path: {p_rom}"
        )

    p_sha256 = _sha256_file(p_rom)
    r_sha256 = _sha256_file(r_rom)
    if p_sha256 == r_sha256:
        raise M11VerificationError(
            f"positive and control ROMs must not have identical content SHA-256 ({p_sha256}): "
            f"{p_rom} vs {r_rom}"
        )

    if primary_elf is not None:
        p_elf = primary_elf.resolve()
    elif primary_rom is None:
        p_elf = (repo_root / PROFILE_ARTIFACT_SPECS["primary"]["elf"]).resolve()
    else:
        p_elf = p_rom.with_suffix(".elf")

    if reference_elf is not None:
        r_elf = reference_elf.resolve()
    elif reference_rom is None:
        r_elf = (repo_root / PROFILE_ARTIFACT_SPECS["reference"]["elf"]).resolve()
    else:
        r_elf = r_rom.with_suffix(".elf")

    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    _, p_meta = _verify_profile_rom_identity(
        repo_root,
        "primary",
        p_rom,
        p_elf,
        objcopy,
        build_dir,
        expected_build_commit=expected_build_commit,
    )
    _, r_meta = _verify_profile_rom_identity(
        repo_root,
        "reference",
        r_rom,
        r_elf,
        objcopy,
        build_dir,
        expected_build_commit=expected_build_commit,
    )

    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M11VerificationError("host C compiler required to build libmGBA screenshot helper")

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    m10 = _load_py("grado_m10_m11_shot", "examples/restoration-of-grado/m10/verify_m10_slice.py", repo_root)

    with tempfile.TemporaryDirectory(prefix="grado_m11_shot_", dir=build_dir) as td_str:
        td = Path(td_str)
        src_c = td / "shot.c"
        bin_p = td / "shot"
        src_c.write_text(_LIBMGBA_SHOT_C, encoding="ascii")
        cp = subprocess.run([cc, "-O2", str(src_c), "-lmgba", "-o", str(bin_p)], capture_output=True, text=True, check=False)
        if cp.returncode != 0:
            raise M11VerificationError(f"failed to compile libmGBA screenshot helper:\n{cp.stderr}")

        def _snap(rom_p: Path, sram_bytes: bytes | None, frames: Sequence[dict[str, Any]], target_frame: int, png_name: str) -> dict[str, Any]:
            sram_arg = "-"
            if sram_bytes is not None:
                sp = td / f"{png_name}.sav"
                sp.write_bytes(sram_bytes)
                sram_arg = str(sp)
            rgb_p = td / f"{png_name}.rgb"
            cmd = [str(bin_p), str(rom_p), sram_arg, str(target_frame), str(rgb_p)]
            for fr in frames:
                mask = 0
                for k in fr["keys"]:
                    mask |= _GBA_KEY_BITS[k]
                cmd.extend([str(fr["start"]), str(fr["end"]), hex(mask)])
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode != 0:
                raise M11VerificationError(f"screenshot capture failed for {png_name} (rc={res.returncode}): {res.stderr}")
            out_png = out_dir / png_name
            _write_rgb24_png(rgb_p.read_bytes(), 240, 160, out_png)
            return {
                "file": str(out_png),
                "name": png_name,
                "frame": target_frame,
                "width": 240,
                "height": 160,
                "sha256": _sha256_file(out_png),
            }

        title_frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 155, "end": 160, "keys": ["START"]},
            {"start": 220, "end": 225, "keys": ["A"]},
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 706, "keys": ["A"]},
        ]
        # Dialogue opening frames (stop inside CH-00 opening dialogue before START-skipping!)
        ch00_dlg_frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 155, "end": 160, "keys": ["START"]},
            {"start": 220, "end": 225, "keys": ["A"]},
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 706, "keys": ["A"]},
            {"start": 950, "end": 956, "keys": ["START"]},
            {"start": 1080, "end": 1086, "keys": ["A"]},
            {"start": 1200, "end": 1206, "keys": ["A"]},
            {"start": 1300, "end": 1306, "keys": ["DOWN"]},
            {"start": 1340, "end": 1346, "keys": ["A"]},
            {"start": 1450, "end": 1456, "keys": ["A"]},
        ]
        slance = (20 << 8) | 0x16
        naglfar = (20 << 8) | 0x48
        chfinal_sram = m10._build_grado_m10_sram(
            repo_root, 21, locale_id=0, party_gold=42300,
            perm_flags=(166, 220, 171, 175, 247),
            suspend_spec={
                "turn": 1, "cx": 10, "cy": 3,
                "blue": [m10._pack_suspend_unit(0x12, 0x08, 20, 10, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance)],
                "red": [m10._pack_suspend_unit(0x6C, 0x62, 20, 10, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
            },
        )
        chfinal_frames = m10._emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1440, "end": 1445, "keys": ["A"]},
            {"start": 1480, "end": 1485, "keys": ["A"]},
            {"start": 1520, "end": 1525, "keys": ["A"]},
            {"start": 1560, "end": 1565, "keys": ["A"]},
            {"start": 2150, "end": 2155, "keys": ["A"]},
            {"start": 2230, "end": 2235, "keys": ["A"]},
            {"start": 2310, "end": 2315, "keys": ["A"]},
            {"start": 2390, "end": 2395, "keys": ["A"]},
        ]

        shots: list[dict[str, Any]] = []
        shots.append(_snap(p_rom, m10._build_grado_m10_sram(repo_root, None, locale_id=0), title_frames, 860, "primary_en_title.png"))
        shots.append(_snap(p_rom, m10._build_grado_m10_sram(repo_root, None, locale_id=0), ch00_dlg_frames, 1950, "primary_en_ch00_dialogue.png"))
        shots.append(_snap(p_rom, m10._build_grado_m10_sram(repo_root, None, locale_id=1), ch00_dlg_frames, 1950, "primary_ja_ch00_dialogue.png"))
        shots.append(_snap(p_rom, m10._build_grado_m10_sram(repo_root, None, locale_id=2), ch00_dlg_frames, 1950, "primary_zh_ch00_dialogue.png"))
        shots.append(_snap(p_rom, m10._build_grado_m10_sram(repo_root, 17, party_gold=32800), m10._emu_resume_frames(), 1400, "primary_en_ch16_title.png"))
        shots.append(_snap(p_rom, chfinal_sram, chfinal_frames, 2520, "primary_en_chfinal_ending.png"))
        shots.append(_snap(r_rom, _build_blank_epoch256_sram(repo_root, explicit_locale=0), title_frames, 860, "reference_en_title.png"))

    manifest = {
        "schema": "fe8.manual-testing-handoff.v1",
        "case_id": "TC-GRADO-M11-001",
        "issue": "#339",
        "positive_artifact_path": str(p_rom.relative_to(repo_root)) if p_rom.is_relative_to(repo_root) else str(p_rom),
        "positive_artifact_sha256": p_sha256,
        "positive_artifact_profile": "primary",
        "positive_artifact_config_preset": p_meta["config_preset"],
        "positive_artifact_build_commit": p_meta["build_commit"],
        "positive_elf_rom_binding_verified": True,
        "control_artifact_path": str(r_rom.relative_to(repo_root)) if r_rom.is_relative_to(repo_root) else str(r_rom),
        "control_artifact_sha256": r_sha256,
        "control_artifact_profile": "reference",
        "control_artifact_config_preset": r_meta["config_preset"],
        "control_artifact_build_commit": r_meta["build_commit"],
        "control_elf_rom_binding_verified": True,
        "lqa_authority": LQA_AUTHORITY_STATEMENT,
        "screenshots": shots,
        "manual_testing_handoff": MANUAL_TESTING_HANDOFF_BOUNDARY,
    }
    (out_dir / "handoff_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M11 (#339) Beta Qualification Verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_lqa = sub.add_parser("check-lqa", help="Run #534-authorized full-corpus TEST-I18N-LQA + negative controls")
    p_lqa.add_argument("--review-record", type=Path, default=None, help="Override path to lqa_review_record.json")
    sub.add_parser("check-glyphs", help="Run TEST-TEXT-CJK-GLYPHS + native render probes + negative control")
    sub.add_parser("check-native", help="Run native C Beta QA regressions (SKIP-SAFE, SAVE-COMPAT, SOFTLOCK, AI, MAPCHANGE)")
    sub.add_parser("check-profiles", help="Verify all 4 built release profiles + reference budgets & live locale selector")
    sub.add_parser("check-emulator", help="Run live ARM7TDMI libmGBA TEST-PERF & SRAM TEST-SAVE-COMPAT")
    p_all = sub.add_parser("check-all", help="Run all M11 Beta qualification checks")
    p_all.add_argument("--review-record", type=Path, default=None, help="Override path to lqa_review_record.json")
    p_shot = sub.add_parser("capture-handoff-evidence", help="Validate & hash non-instrumented ROMs & capture deterministic PNG screenshots")
    p_shot.add_argument("--out-dir", type=Path, required=True, help="Output directory (outside git tracking) for PNGs & manifest")
    p_shot.add_argument("--primary-rom", type=Path, default=None, help="Override path to non-instrumented primary (positive) ROM")
    p_shot.add_argument("--primary-elf", type=Path, default=None, help="Override path to primary ELF for mandatory PT_LOAD binding (defaults to sibling .elf; fails closed if absent)")
    p_shot.add_argument("--reference-rom", type=Path, default=None, help="Override path to non-instrumented reference (control) ROM")
    p_shot.add_argument("--reference-elf", type=Path, default=None, help="Override path to reference ELF for mandatory PT_LOAD binding (defaults to sibling .elf; fails closed if absent)")
    p_shot.add_argument("--expected-build-commit", type=str, default=None, help="Override expected candidate git commit SHA")
    args = parser.parse_args(argv)

    if args.cmd == "check-lqa":
        out = {
            "lqa": check_m11_i18n_lqa(REPO_ROOT, review_record_path=args.review_record),
            "negative_controls": check_m11_i18n_lqa_negative_controls(
                REPO_ROOT,
                review_record_path=args.review_record,
            ),
        }
    elif args.cmd == "check-glyphs":
        out = check_m11_cjk_glyphs(REPO_ROOT)
    elif args.cmd == "check-native":
        out = check_m11_native(REPO_ROOT)
    elif args.cmd == "check-profiles":
        out = check_m11_profile_parity_and_budgets(REPO_ROOT)
    elif args.cmd == "check-emulator":
        out = {
            "emulator_perf_and_save": check_m11_emulator_perf_and_save(REPO_ROOT),
            "emulator_negative_controls": check_m11_emulator_negative_controls(REPO_ROOT),
        }
    elif args.cmd == "capture-handoff-evidence":
        out = capture_handoff_evidence(
            args.out_dir,
            REPO_ROOT,
            primary_rom=args.primary_rom,
            primary_elf=args.primary_elf,
            reference_rom=args.reference_rom,
            reference_elf=args.reference_elf,
            expected_build_commit=args.expected_build_commit,
        )
    else:
        out = {
            "status": "ok",
            "release_qualification_status": RELEASE_QUALIFICATION_STATUS,
            "lqa": check_m11_i18n_lqa(REPO_ROOT, review_record_path=args.review_record),
            "lqa_negative_controls": check_m11_i18n_lqa_negative_controls(
                REPO_ROOT,
                review_record_path=args.review_record,
            ),
            "cjk_glyphs": check_m11_cjk_glyphs(REPO_ROOT),
            "native_beta_qa": check_m11_native(REPO_ROOT),
            "profiles_and_budgets": check_m11_profile_parity_and_budgets(REPO_ROOT),
            "emulator_perf_and_save": check_m11_emulator_perf_and_save(REPO_ROOT),
            "emulator_negative_controls": check_m11_emulator_negative_controls(REPO_ROOT),
        }

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
