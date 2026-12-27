#!/usr/bin/env python3
"""Authoritative generator for Restoration of Grado M7 (#335 / TC-GRADO-M7-001).

Generates:
  1. examples/restoration-of-grado/data/supports.json ($schema: fe8.supports.v1)
     covering all 26 playable characters with exact 44 reciprocal pairs
     (Core 5: degree 5; Original 8 + Returning 13: degree 3; total 88 edges).
  2. examples/restoration-of-grado/data/support_policy.json recording all 44
     adopted SUP-* chains, all 7 reserved/excluded IDs (SUP-004, SUP-005,
     SUP-018, SUP-021, SUP-022, SUP-035, SUP-045), relation types, canon
     compatibility policies, and romantic-ambiguity scope (SUP-033 ONLY).
  3. All 254 reviewed trilingual (en/ja/zh-Hans) support & ending segments
     imported from laqieer/Restoration_of_Grado-Design@7dbecc6c13 (#322/#323/#324):
       - 132 C/B/A support conversations (44 chains x 3 ranks)
       - 44 base paired endings + 7 state-dependent paired ending variants
       - 26 base solo endings + 24 state-dependent/retirement solo variants
       - 21 permanent-death solo epitaphs
     preserving typed conditions, speakers, source_ref, and lqa_status in
     text/bindings.json and text/catalog.{en,ja,zh-Hans}.json, verified against
     #326 CJK fonts and GBA textbox bounds.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import struct
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
DESIGN_REVISION_FULL = "7dbecc6c13b4f74a3753f6138827e6b77edaeecd"
DESIGN_REVISION_SHORT = "7dbecc6c13"
CORPUS_PATH = pathlib.Path(__file__).resolve().parent / "m7_reviewed_corpus.json"

# Canonical 26 playable Grado characters:
#   (slug, fe8_char, support_symbol, role, fid_token, en_name, ja_name, zh_name, earliest_ch)
PLAYABLE_ROSTER: list[tuple[str, str, str, str, str, str, str, str, int]] = [
    # Core 5 (degree 5 each)
    ("AMELIA",   "CHARACTER_AMELIA",   "SupportData_Amelia",   "core",      "FID_Amelia",      "Amelia",   "アメリア",   "阿米莉娅", 0),
    ("DUESSEL",  "CHARACTER_DUESSEL",  "SupportData_Duessel",  "core",      "FID_Duessel",     "Duessel",  "デュッセル", "杜塞尔",   0),
    ("KNOLL",    "CHARACTER_KNOLL",    "SupportData_Knoll",    "core",      "FID_Knoll",       "Knoll",    "ノール",     "克诺鲁",   2),
    ("CORMAG",   "CHARACTER_CORMAG",   "SupportData_Cormag",   "core",      "FID_Cormag",      "Cormag",   "クーガー",   "科玛古",   3),
    ("NATASHA",  "CHARACTER_NATASHA",  "SupportData_Natasha",  "core",      "FID_Natasha",     "Natasha",  "ナターシャ", "娜塔莎",   0),
    # Original 8 (degree 3 each)
    ("ODO",      "CHARACTER_GILLIAM",  "SupportData_Gilliam",  "original",  "FID_GradoOdo",    "Odo",      "オド",       "奥多",     2),
    ("REVA",     "CHARACTER_ROSS",     "SupportData_Ross",     "original",  "FID_GradoReva",   "Reva",     "レーヴァ",   "蕾娃",     1),
    ("REIN",     "CHARACTER_INNES",    "SupportData_Innes",    "original",  "FID_GradoRein",   "Rein",     "ライン",     "莱因",     4),
    ("ELNA",     "CHARACTER_MOULDER",  "SupportData_Moulder",  "original",  "FID_GradoElna",   "Elna",     "エルナ",     "艾尔娜",   10),
    ("FALK",     "CHARACTER_KYLE",     "SupportData_Kyle",     "original",  "FID_GradoFalk",   "Falk",     "ファルク",   "法尔克",   8),
    ("PERRIN",   "CHARACTER_FORDE",    "SupportData_Forde",    "original",  "FID_GradoPerrin", "Perrin",   "ペラン",     "佩兰",     2),
    ("VERA",     "CHARACTER_SYRENE",   "SupportData_Syrene",   "original",  "FID_GradoVera",   "Vera",     "ヴェラ",     "薇拉",     5),
    ("HALRIC",   "CHARACTER_GARCIA",   "SupportData_Garcia",   "original",  "FID_GradoHalric", "Halric",   "ハルリク",   "哈里克",   9),
    # Returning 13 (degree 3 each)
    ("GERIK",    "CHARACTER_GERIK",    "SupportData_Gerik",    "returning", "FID_Gerik",       "Gerik",    "ジスト",     "杰斯特",   6),
    ("TETHYS",   "CHARACTER_TETHYS",   "SupportData_Tethys",   "returning", "FID_Tethys",      "Tethys",   "テティス",   "特缇斯",   6),
    ("MARISA",   "CHARACTER_MARISA",   "SupportData_Marisa",   "returning", "FID_Marisa",      "Marisa",   "マリカ",     "玛莉卡",   6),
    ("VANESSA",  "CHARACTER_VANESSA",  "SupportData_Vanessa",  "returning", "FID_Vanessa",     "Vanessa",  "ヴァネッサ", "瓦内萨",   7),
    ("FRANZ",    "CHARACTER_FRANZ",    "SupportData_Franz",    "returning", "FID_Franz",       "Franz",    "フランツ",   "弗朗茨",   7),
    ("NEIMI",    "CHARACTER_NEIMI",    "SupportData_Neimi",    "returning", "FID_Neimi",       "Neimi",    "ネイミー",   "梅米",     7),
    ("COLM",     "CHARACTER_COLM",     "SupportData_Colm",     "returning", "FID_Colm",        "Colm",     "コーマ",     "科曼",     7),
    ("SALEH",    "CHARACTER_SALEH",    "SupportData_Saleh",    "returning", "FID_Saleh",       "Saleh",    "サレフ",     "塞勒夫",   13),
    ("EWAN",     "CHARACTER_EWAN",     "SupportData_Ewan",     "returning", "FID_Ewan",        "Ewan",     "ユアン",     "尤恩",     13),
    ("ARTUR",    "CHARACTER_ARTUR",    "SupportData_Artur",    "returning", "FID_Artur",       "Artur",    "アスレイ",   "阿斯雷",   10),
    ("LARACHEL", "CHARACTER_LARACHEL", "SupportData_LArachel", "returning", "FID_LArachel",    "L'Arachel","ラーチェル", "拉切尔",   16),
    ("DOZLA",    "CHARACTER_DOZLA",    "SupportData_Dozla",    "returning", "FID_Dozla",       "Dozla",    "ドズラ",     "多兹拉",   16),
    ("TANA",     "CHARACTER_TANA",     "SupportData_Tana",     "returning", "FID_Tana",        "Tana",     "ターナ",     "塔娜",     14),
]

ROSTER_BY_SLUG = {r[0]: r for r in PLAYABLE_ROSTER}
# Legacy manuscript speaker labels from Restoration_of_Grado-Design@7dbecc6c13 preserved as
# --import-design aliases while PLAYABLE_ROSTER retains canonical live in-game display names (#623).
LEGACY_ZH_SPEAKER_ALIASES: dict[str, str] = {
    "阿米莉亚": "AMELIA",
    "库格":     "CORMAG",
    "杰里克":   "GERIK",
    "蒂蒂丝":   "TETHYS",
    "玛丽莎":   "MARISA",
    "温妮莎":   "VANESSA",
    "弗兰兹":   "FRANZ",
    "内美":     "NEIMI",
    "寇尔姆":   "COLM",
    "萨雷":     "SALEH",
    "尤安":     "EWAN",
    "亚瑟":     "ARTUR",
    "德兹拉":   "DOZLA",
}
ZH_SPEAKER_TO_SLUG = {
    **LEGACY_ZH_SPEAKER_ALIASES,
    **{r[7]: r[0] for r in PLAYABLE_ROSTER},
}
# Prose normalizations applied during --import-design so re-importing upstream manuscripts
# emits canonical live in-game character/location names matching adapter.py (#623).
_IMPORT_TEXT_NORMALIZATIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "zh-Hans": (
        ("阿米莉亚", "阿米莉娅"),
        ("库格", "科玛古"),
        ("里昂", "利昂"),
        ("巴尔德里克", "巴德里克"),
        ("弗兰兹", "弗朗茨"),
        ("温妮莎", "瓦内萨"),
        ("内美", "梅米"),
        ("寇尔姆", "科曼"),
        ("亚瑟", "阿斯雷"),
        ("杰里克", "杰斯特"),
        ("蒂蒂丝", "特缇斯"),
        ("玛丽莎", "玛莉卡"),
        ("萨雷", "塞勒夫"),
        ("尤安", "尤恩"),
        ("德兹拉", "多兹拉"),
        ("卡尔佩里恩", "珀卡拉"),
    ),
    "ja": (
        ("レヴァ", "レーヴァ"),
        ("ロデリヒ", "ローデリヒ"),
        ("バルドリック", "バルド"),
        ("バルドリク", "バルド"),
        ("サレハ", "サレフ"),
        ("シルヴァ", "シルバ"),
    ),
}


def _normalize_imported_text(text: str, loc: str) -> str:
    out = text
    for old, new in _IMPORT_TEXT_NORMALIZATIONS.get(loc, ()):
        out = out.replace(old, new)
    return out

# Explicitly reserved / excluded SUP IDs (DOC-GD-SUPPORT §2, TEST-SUPPORT-RESERVED)
RESERVED_SUPPORT_IDS: tuple[str, ...] = (
    "SUP-004", "SUP-005", "SUP-018", "SUP-021", "SUP-022", "SUP-035", "SUP-045",
)

# Exact 44 adopted support pairs from DOC-GD-SUPPORT §2 (7 core-core + 10 core-other + 27 other-other):
#   (sup_id, slugA, slugB, relation, romantic_ok, canon_policy, theme_en, theme_ja, theme_zh)
ADOPTED_SUPPORT_PAIRS: list[tuple[str, str, str, str, bool, str, str, str, str]] = [
    # 2.1 Core x Core (7)
    ("SUP-001", "AMELIA",  "DUESSEL",  "mentor",    False, "platonic-canon-safe", "duty and self-rule",    "導きと自立",   "指导与自立"),
    ("SUP-002", "AMELIA",  "CORMAG",   "comrades",  False, "platonic-canon-safe", "fighting for Grado",    "戦う理由",     "为民而战"),
    ("SUP-003", "AMELIA",  "NATASHA",  "friends",   False, "platonic-canon-safe", "action and mercy",      "行動と癒やし", "行动与治愈"),
    ("SUP-006", "DUESSEL", "NATASHA",  "comrades",  False, "platonic-canon-safe", "order and relief",      "秩序と救済",   "秩序与救济"),
    ("SUP-007", "KNOLL",   "NATASHA",  "friends",   False, "platonic-canon-safe", "truth and healing",     "真実と癒やし", "真相与治愈"),
    ("SUP-008", "CORMAG",  "NATASHA",  "comrades",  False, "platonic-canon-safe", "grief and care",        "悲しみと看護", "守护与照护"),
    ("SUP-009", "CORMAG",  "DUESSEL",  "comrades",  False, "platonic-canon-safe", "honor and loyalty",     "忠誠と誇り",   "荣耀与忠义"),
    # 2.2 Core x Non-Core (10)
    ("SUP-010", "AMELIA",  "REVA",     "friends",   False, "platonic-canon-safe", "home village vows",     "故郷への誓い", "故乡之誓"),
    ("SUP-011", "AMELIA",  "PERRIN",   "comrades",  False, "platonic-canon-safe", "border peace",          "国境の平穏",   "边境安宁"),
    ("SUP-012", "DUESSEL", "ODO",      "comrades",  False, "platonic-canon-safe", "old posts, new law",    "旧任と新法",   "旧职与新法"),
    ("SUP-013", "DUESSEL", "GERIK",    "comrades",  False, "platonic-canon-safe", "veterans' respect",     "老兵の敬意",   "老兵之敬"),
    ("SUP-014", "KNOLL",   "VERA",     "friends",   False, "platonic-canon-safe", "recording truth",       "真実の記録",   "记录真相"),
    ("SUP-015", "KNOLL",   "SALEH",    "comrades",  False, "platonic-canon-safe", "guarding knowledge",    "知識の節度",   "守护知识"),
    ("SUP-016", "KNOLL",   "LARACHEL", "comrades",  False, "platonic-canon-safe", "trust and seals",       "封印と信頼",   "封印与信任"),
    ("SUP-017", "CORMAG",  "FALK",     "comrades",  False, "platonic-canon-safe", "wyvern rebirth",        "飛竜の新生",   "飞龙新生"),
    ("SUP-019", "CORMAG",  "TANA",     "comrades",  False, "canon-neutral-open",  "shared skies",          "共に飛ぶ空",   "共飞长空"),
    ("SUP-020", "NATASHA", "ELNA",     "friends",   False, "platonic-canon-safe", "faith in care",         "看護の信念",   "照护之信"),
    # 2.3 Non-Core x Non-Core (27)
    ("SUP-023", "GERIK",   "MARISA",   "mentor",    False, "canon-neutral-open",  "blade discipline",      "剣の鍛錬",     "剑道修习"),
    ("SUP-024", "MARISA",  "TETHYS",   "family",    False, "platonic-canon-safe", "sisters in arms",       "姉妹の絆",     "姐妹情谊"),
    ("SUP-025", "MARISA",  "TANA",     "comrades",  False, "platonic-canon-safe", "equal footing",         "対等な敬意",   "平等相待"),
    ("SUP-026", "NEIMI",   "COLM",     "friends",   False, "canon-neutral-open",  "lifelong scouts",       "幼なじみの絆", "青梅竹马"),
    ("SUP-027", "FRANZ",   "NEIMI",    "comrades",  False, "canon-neutral-open",  "Renais escort",         "護衛の信頼",   "护送之信"),
    ("SUP-028", "FRANZ",   "VANESSA",  "comrades",  False, "canon-neutral-open",  "land and sky",          "地上と空の連携","地空协同"),
    ("SUP-029", "FRANZ",   "PERRIN",   "comrades",  False, "platonic-canon-safe", "knightly code",         "騎士の誇り",   "骑士风骨"),
    ("SUP-030", "COLM",    "REIN",     "friends",   False, "platonic-canon-safe", "rogues' craft",         "斥候の流儀",   "斥候门道"),
    ("SUP-031", "ODO",     "HALRIC",   "comrades",  False, "platonic-canon-safe", "guard and worker",      "衛兵と労役",   "卫兵与民夫"),
    ("SUP-032", "REVA",    "HALRIC",   "friends",   False, "original-platonic",   "town neighbors",        "町の仲間",     "乡里相助"),
    ("SUP-033", "REIN",    "REVA",     "ambiguous", True,  "original-romantic-open", "saltroad bond",      "塩の道の絆",   "盐路情缘"),
    ("SUP-034", "ELNA",    "VERA",     "friends",   False, "original-platonic",   "faith and study",       "信仰と学問",   "信仰与求知"),
    ("SUP-036", "FALK",    "VANESSA",  "comrades",  False, "platonic-canon-safe", "former sky rivals",     "空の好敵手",   "昔日空敌"),
    ("SUP-037", "ELNA",    "ARTUR",    "comrades",  False, "platonic-canon-safe", "clinic clerics",        "診療の祈り",   "医馆同行"),
    ("SUP-038", "ARTUR",   "LARACHEL", "comrades",  False, "platonic-canon-safe", "light and bounds",      "光と節度",     "圣光之道"),
    ("SUP-039", "SALEH",   "EWAN",     "mentor",    False, "platonic-canon-safe", "master and pupil",      "師弟の歩み",   "师徒传承"),
    ("SUP-040", "EWAN",    "VERA",     "friends",   False, "platonic-canon-safe", "young mages",           "若き魔道士",   "年轻法师"),
    ("SUP-041", "LARACHEL","DOZLA",    "family",    False, "platonic-canon-safe", "sworn retainer",        "主従の誓い",   "主从相随"),
    ("SUP-042", "DOZLA",   "GERIK",    "comrades",  False, "platonic-canon-safe", "broad shoulders",       "背を預ける仲", "并肩硬汉"),
    ("SUP-043", "DOZLA",   "HALRIC",   "friends",   False, "platonic-canon-safe", "axe brothers",          "斧の兄弟分",   "斧头兄弟"),
    ("SUP-044", "SALEH",   "ARTUR",    "comrades",  False, "platonic-canon-safe", "warding echoes",        "残響の清め",   "清扫残响"),
    ("SUP-046", "TANA",    "REIN",     "comrades",  False, "platonic-canon-safe", "gray relief routes",    "救援路の約束", "救援之约"),
    ("SUP-047", "FALK",    "ODO",      "comrades",  False, "platonic-canon-safe", "Grado soldiers",        "グラド兵の務め","古拉德军魂"),
    ("SUP-048", "PERRIN",  "VANESSA",  "comrades",  False, "platonic-canon-safe", "swift outriders",       "機動の戦友",   "机动先锋"),
    ("SUP-049", "KNOLL",   "EWAN",     "mentor",    False, "platonic-canon-safe", "dark-magic discipline", "闇魔道の規律", "暗魔自律"),
    ("SUP-050", "TETHYS",  "COLM",     "friends",   False, "platonic-canon-safe", "dancer and thief",      "踊り子と盗賊", "舞者与斥候"),
    ("SUP-051", "NEIMI",   "TETHYS",   "family",    False, "platonic-canon-safe", "warm encouragement",    "励まし合う絆", "情同姐妹"),
]

# State-dependent paired ending overlays from #324 ENDING_SCRIPTS.md / ENDING_PAIRS.md:
#   (sup_id, suffix, design_cond_key, typed_condition)
PAIRED_ENDING_VARIANTS: list[tuple[str, str, str, dict[str, Any]]] = [
    ("SUP-010", "SELF", "STATE-VILLAGE=SELF_RULE",
     {"kind": "state_equals", "field": "GRADO_STATE_VILLAGE", "alias": "GRADO_FLAG_CH14_SELF", "value": 1}),
    ("SUP-016", "MED-REFUSE", "STATE-RAUSTEN-MED=REFUSE",
     {"kind": "state_equals", "field": "GRADO_STATE_RAUSTEN_MED", "alias": "GRADO_FLAG_CH15_MED_REFUSE", "value": 3}),
    ("SUP-017", "WYVERN-SHIELD", "STATE-WYVERN=SHIELD",
     {"kind": "state_equals", "field": "GRADO_STATE_WYVERN", "alias": "GRADO_FLAG_CH13_SHIELD", "value": 1}),
    ("SUP-019", "FOREIGN", "STATE-DIRECTION=FOREIGN",
     {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_FOREIGN", "value": 3}),
    ("SUP-033", "AUTONOMY", "STATE-SALTROAD=AUTONOMY",
     {"kind": "state_equals", "field": "GRADO_STATE_SALTROAD", "alias": "GRADO_FLAG_CH08_AUTONOMY", "value": 3}),
    ("SUP-038", "MED-FULL", "STATE-RAUSTEN-MED=FULL",
     {"kind": "state_equals", "field": "GRADO_STATE_RAUSTEN_MED", "alias": "GRADO_FLAG_CH15_MED_FULL", "value": 1}),
    ("SUP-046", "AUTONOMY", "STATE-SALTROAD=AUTONOMY",
     {"kind": "state_equals", "field": "GRADO_STATE_SALTROAD", "alias": "GRADO_FLAG_CH08_AUTONOMY", "value": 3}),
]

# State-dependent & core-retirement solo ending variants from #324 ENDING_SCRIPTS.md / ENDING_CHARACTERS.md:
#   (slug, suffix, mode, design_cond_keys, typed_condition)
#   mode == "overlay": base living lines + overlay lines for design_cond_keys
#   mode == "replace": only lines matching design_cond_keys (4 core retirement cards)
SOLO_ENDING_STATE_VARIANTS: list[tuple[str, str, str, tuple[str, ...], dict[str, Any]]] = [
    ("AMELIA", "CH18X", "overlay", ("FLAG-CH18X-OPEN 在",),
     {"kind": "flag_set", "field": "GRADO_FLAG_CH18X_OPEN"}),
    ("DUESSEL", "RETIRED", "replace", ("STATE-RETREAT-DUESSEL 已置",),
     {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_DUESSEL"}),
    ("KNOLL", "RETIRED", "replace", ("STATE-RETREAT-KNOLL 已置",),
     {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_KNOLL"}),
    ("CORMAG", "RETIRED", "replace", ("STATE-RETREAT-CORMAG 已置",),
     {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_CORMAG"}),
    ("NATASHA", "FOREIGN", "overlay", ("STATE-RETREAT-NATASHA 未置 & STATE-DIRECTION=FOREIGN",),
     {"kind": "all_of", "predicates": [
         {"kind": "flag_clear", "field": "GRADO_STATE_RETREAT_NATASHA"},
         {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_FOREIGN", "value": 3},
     ]}),
    ("NATASHA", "RETIRED", "replace", ("STATE-RETREAT-NATASHA 已置",),
     {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_NATASHA"}),
    ("ODO", "CENTRAL", "overlay", ("STATE-DIRECTION=CENTRAL",),
     {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_CENTRAL", "value": 1}),
    ("ODO", "RECKONING", "overlay", ("STATE-DIRECTION=RECKONING",),
     {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_RECKONING", "value": 4}),
    ("REVA", "SELF", "overlay", ("STATE-VILLAGE=SELF_RULE",),
     {"kind": "state_equals", "field": "GRADO_STATE_VILLAGE", "alias": "GRADO_FLAG_CH14_SELF", "value": 1}),
    ("REVA", "GARRISON", "overlay", ("STATE-VILLAGE=GARRISON",),
     {"kind": "state_equals", "field": "GRADO_STATE_VILLAGE", "alias": "GRADO_FLAG_CH14_GARRISON", "value": 2}),
    ("REIN", "AUTONOMY", "overlay", ("STATE-SALTROAD=AUTONOMY",),
     {"kind": "state_equals", "field": "GRADO_STATE_SALTROAD", "alias": "GRADO_FLAG_CH08_AUTONOMY", "value": 3}),
    ("ELNA", "NATASHA-RETIRED", "overlay", ("STATE-RETREAT-NATASHA 已置",),
     {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_NATASHA"}),
    ("FALK", "SHIELD", "overlay", ("STATE-WYVERN=SHIELD",),
     {"kind": "state_equals", "field": "GRADO_STATE_WYVERN", "alias": "GRADO_FLAG_CH13_SHIELD", "value": 1}),
    ("FALK", "DISBAND", "overlay", ("STATE-WYVERN=DISBAND_MIN",),
     {"kind": "state_equals", "field": "GRADO_STATE_WYVERN", "alias": "GRADO_FLAG_CH13_DISBAND", "value": 3}),
    ("PERRIN", "CENTRAL", "overlay", ("STATE-DIRECTION=CENTRAL",),
     {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_CENTRAL", "value": 1}),
    ("PERRIN", "AUTONOMY", "overlay", ("STATE-DIRECTION=AUTONOMY",),
     {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_AUTONOMY", "value": 2}),
    ("VERA", "TRUTH", "overlay", ("STATE-TRUTH=FULL_PUBLIC",),
     {"kind": "state_equals", "field": "GRADO_STATE_TRUTH", "alias": "GRADO_FLAG_CH10_FULL", "value": 1}),
    ("VERA", "KNOLL-RETIRED", "overlay", ("STATE-RETREAT-KNOLL 已置",),
     {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_KNOLL"}),
    ("VERA", "TRUTH-KNOLL-RETIRED", "overlay", ("STATE-TRUTH=FULL_PUBLIC", "STATE-RETREAT-KNOLL 已置"),
     {"kind": "all_of", "predicates": [
         {"kind": "state_equals", "field": "GRADO_STATE_TRUTH", "alias": "GRADO_FLAG_CH10_FULL", "value": 1},
         {"kind": "flag_set", "field": "GRADO_STATE_RETREAT_KNOLL"},
     ]}),
    ("HALRIC", "SUPPRESS", "overlay", ("STATE-SALTROAD=SUPPRESS",),
     {"kind": "state_equals", "field": "GRADO_STATE_SALTROAD", "alias": "GRADO_FLAG_CH08_SUPPRESS", "value": 1}),
    ("VANESSA", "FOREIGN", "overlay", ("STATE-DIRECTION=FOREIGN",),
     {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_FOREIGN", "value": 3}),
    ("LARACHEL", "MED-FULL", "overlay", ("STATE-RAUSTEN-MED=FULL",),
     {"kind": "state_equals", "field": "GRADO_STATE_RAUSTEN_MED", "alias": "GRADO_FLAG_CH15_MED_FULL", "value": 1}),
    ("LARACHEL", "MED-REFUSE", "overlay", ("STATE-RAUSTEN-MED=REFUSE",),
     {"kind": "state_equals", "field": "GRADO_STATE_RAUSTEN_MED", "alias": "GRADO_FLAG_CH15_MED_REFUSE", "value": 3}),
    ("TANA", "FOREIGN", "overlay", ("STATE-DIRECTION=FOREIGN",),
     {"kind": "state_equals", "field": "GRADO_STATE_DIRECTION", "alias": "GRADO_FLAG_CH18_DIR_FOREIGN", "value": 3}),
]

CORE_RETREAT_BASE_CONDITIONS: dict[str, dict[str, Any]] = {
    "DUESSEL": {"kind": "flag_clear", "field": "GRADO_STATE_RETREAT_DUESSEL"},
    "KNOLL":   {"kind": "flag_clear", "field": "GRADO_STATE_RETREAT_KNOLL"},
    "CORMAG":  {"kind": "flag_clear", "field": "GRADO_STATE_RETREAT_CORMAG"},
    "NATASHA": {"kind": "flag_clear", "field": "GRADO_STATE_RETREAT_NATASHA"},
}

NO_START_CJK = frozenset("。、，！？；：」』）…—・,.!?;:")


def build_supports_document() -> dict[str, Any]:
    """Build deterministic fe8.supports.v1 JSON document for all 26 playable characters."""
    adj: dict[str, list[tuple[str, int, int]]] = {r[0]: [] for r in PLAYABLE_ROSTER}
    for sup_id, a, b, _rel, _rom, _pol, _te, _tj, _tz in ADOPTED_SUPPORT_PAIRS:
        if a not in adj or b not in adj or a == b:
            raise ValueError(f"invalid pair {sup_id}: {a} x {b}")
        earliest = max(ROSTER_BY_SLUG[a][8], ROSTER_BY_SLUG[b][8])
        # Late-joining pairs (CH-12+) gain faster EXP so C/B/A are always reachable before CH-FINAL!
        base = 25 if earliest >= 12 else 15
        growth = 15 if earliest >= 12 else 8
        adj[a].append((b, base, growth))
        adj[b].append((a, base, growth))

    records: list[dict[str, Any]] = []
    for slug, fe8_char, symbol, role, *_rest in PLAYABLE_ROSTER:
        partners = adj[slug]
        expected_deg = 5 if role == "core" else 3
        if len(partners) != expected_deg:
            raise ValueError(f"{slug} ({role}) degree {len(partners)} != {expected_deg}")
        records.append({
            "owner": fe8_char,
            "symbol": symbol,
            "characters": [ROSTER_BY_SLUG[p[0]][1] for p in partners],
            "supportExpBase": [p[1] for p in partners],
            "supportExpGrowth": [p[2] for p in partners],
            "supportCount": len(partners),
        })
    return {"$schema": "fe8.supports.v1", "records": records}


def build_policy_document() -> dict[str, Any]:
    """Build machine-readable M7 support & paired-ending policy manifest."""
    return {
        "schemaVersion": 1,
        "issue": 335,
        "adopted_pair_count": len(ADOPTED_SUPPORT_PAIRS),
        "conversation_count": len(ADOPTED_SUPPORT_PAIRS) * 3,
        "playable_character_count": len(PLAYABLE_ROSTER),
        "reserved_support_ids": list(RESERVED_SUPPORT_IDS),
        "national_ending_overlay_only": True,
        "true_ending_forbidden": True,
        "pairs": [
            {
                "support_id": sid,
                "unit_a": ROSTER_BY_SLUG[a][1],
                "unit_b": ROSTER_BY_SLUG[b][1],
                "slug_a": a,
                "slug_b": b,
                "relation": rel,
                "allows_romantic_ambiguity": rom,
                "canon_policy": pol,
                "earliest_shared_chapter": max(ROSTER_BY_SLUG[a][8], ROSTER_BY_SLUG[b][8]),
                "has_paired_ending": True,
            }
            for sid, a, b, rel, rom, pol, *_t in ADOPTED_SUPPORT_PAIRS
        ],
    }


def _load_width_tables(repo_root: pathlib.Path) -> tuple[dict[str, dict[int, int]], dict[tuple[str, str], dict[int, int]]]:
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from scripts.localization.game_locales.width_contract import load_width_metrics

    en_root = repo_root if (repo_root / "src").is_dir() else REPO_ROOT
    cjk_root = repo_root if (repo_root / "graphics/fonts/grado").is_dir() else REPO_ROOT

    en_w = {
        "system": dict(load_width_metrics(en_root, locale="en", style="system").ascii_widths),
        "talk": dict(load_width_metrics(en_root, locale="en", style="talk").ascii_widths),
    }
    from scripts.fonttools.muzaipixel import (
        default_muzaipixel_fallback_enabled,
        load_muzaipixel_override_blobs,
    )
    muzai_blobs = (
        load_muzaipixel_override_blobs(cjk_root, target="grado")
        if default_muzaipixel_fallback_enabled(cjk_root)
        else {}
    )
    cjk_w: dict[tuple[str, str], dict[int, int]] = {}
    for loc in ("ja", "zh-Hans"):
        for st in ("system", "talk"):
            cp_raw = (cjk_root / f"graphics/fonts/grado/{loc}.{st}.codepoints.u32le").read_bytes()
            w_raw = (cjk_root / f"graphics/fonts/grado/{loc}.{st}.widths.u8").read_bytes()
            cps = struct.unpack(f"<{len(w_raw)}I", cp_raw)
            w_map = {cp: int(w) for cp, w in zip(cps, w_raw)}
            override = muzai_blobs.get(f"{loc}.{st}")
            if override is not None:
                m_cp, m_w, _m_bm = override
                m_scalars = struct.unpack(f"<{len(m_w)}I", m_cp)
                w_map.update({cp: int(w) for cp, w in zip(m_scalars, m_w)})
            cjk_w[(loc, st)] = w_map
    return en_w, cjk_w


def _measure_ending_line_px(
    text: str,
    loc: str,
    en_w: dict[str, dict[int, int]],
    cjk_w: dict[tuple[str, str], dict[int, int]],
) -> int:
    best = 0
    for st in ("system", "talk"):
        tot = 0
        for ch in text:
            o = ord(ch)
            if o < 128:
                tot += en_w[st].get(o, 0)
            else:
                if loc == "en":
                    raise ValueError(f"non-ASCII character in en ending: {ch!r} (U+{o:04X})")
                w = cjk_w[(loc, st)].get(o)
                if w is None:
                    raise ValueError(f"missing glyph {loc}/{st}: {ch} (U+{o:04X})")
                tot += w
        if tot > best:
            best = tot
    return best


def validate_ending_card_payload(
    seg_id: str,
    payload: str,
    loc: str,
    max_lines: int,
    en_w: dict[str, dict[int, int]],
    cjk_w: dict[tuple[str, str], dict[int, int]],
) -> list[str]:
    """Fail closed if an ending payload exceeds max_lines or 192px in System/Talk fonts."""
    if not payload.endswith("[X]"):
        raise ValueError(f"{loc}:{seg_id}: ending payload must end with [X]")
    if "[A]" in payload or "[NL2]" in payload:
        raise ValueError(f"{loc}:{seg_id}: ending payload forbids [A]/[NL2]")
    body = payload[:-3]
    lines = body.split("[NL]")
    if len(lines) > max_lines:
        raise ValueError(
            f"{loc}:{seg_id}: ending has {len(lines)} lines, exceeding {max_lines}-line card limit: {payload!r}"
        )
    for idx, ln in enumerate(lines, start=1):
        plain = re.sub(r"\[[^\]]+\]", "", ln)
        px = _measure_ending_line_px(plain, loc, en_w, cjk_w)
        if px > 192:
            raise ValueError(
                f"{loc}:{seg_id}: line {idx} exceeds 192px ending card width ({px}px): {ln!r}"
            )
    return lines


def _parse_fenced_scenes(path: pathlib.Path, *, is_zh: bool = False) -> dict[str, list[str]]:
    scenes: dict[str, list[str]] = {}
    cur: str | None = None
    in_fence = False
    buf: list[str] = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^###\s+`(SCN-[^`]+)`", ln)
        if m:
            cur = m.group(1)
            continue
        if ln.strip().startswith("```"):
            if in_fence:
                if cur is not None:
                    scenes[cur] = list(buf)
                buf = []
                in_fence = False
            else:
                in_fence = True
                buf = []
            continue
        if in_fence:
            buf.append(ln)
    if not is_zh:
        return scenes
    out: dict[str, list[str]] = {}
    for sid, lines in scenes.items():
        dl: list[str] = []
        in_d = False
        for ln in lines:
            if ln.startswith("对白："):
                in_d = True
                continue
            if in_d:
                if ln.startswith(("选项与分支：", "事件效果：", "设置／清除旗标：")):
                    break
                if ln.strip():
                    dl.append(ln.strip())
        out[sid] = dl
    return out


def _parse_manuscript_line(ln: str) -> tuple[str | None, str, str]:
    s = ln.strip()
    cond: str | None = None
    m = re.match(r"^〔条件:([^〕]+)〕(.*)$", s)
    if m:
        cond = m.group(1).strip()
        s = m.group(2).strip()
    if s.startswith("（旁白）"):
        return cond, "NARRATION", s[len("（旁白）"):]
    m2 = re.match(r"^([^：:\[]+)\[肖像:[^\]]+\][：:](.*)$", s)
    if m2:
        zh_name = m2.group(1).strip()
        if zh_name not in ZH_SPEAKER_TO_SLUG:
            raise RuntimeError(f"unknown manuscript speaker {zh_name!r} in line: {ln!r}")
        return cond, ZH_SPEAKER_TO_SLUG[zh_name], m2.group(2)
    raise RuntimeError(f"unparsed manuscript line: {ln!r}")


def _convert_support_scene(
    slug_a: str,
    slug_b: str,
    lines_by_loc: dict[str, list[str]],
) -> tuple[list[str], dict[str, str]]:
    """Convert reviewed trilingual C/B/A support dialogue into native FE8 talk_dialogue_240 payloads."""
    parsed = {loc: [_parse_manuscript_line(l) for l in lines_by_loc[loc]] for loc in ("en", "ja", "zh-Hans")}
    spoken = {
        loc: [(spk, body) for cond, spk, body in parsed[loc] if spk != "NARRATION"]
        for loc in ("en", "ja", "zh-Hans")
    }
    seq_en = [spk for spk, _ in spoken["en"]]
    seq_ja = [spk for spk, _ in spoken["ja"]]
    seq_zh = [spk for spk, _ in spoken["zh-Hans"]]
    if not (seq_en == seq_ja == seq_zh):
        raise RuntimeError(f"speaker sequence mismatch for {slug_a} x {slug_b}: {seq_en} / {seq_ja} / {seq_zh}")
    if len(seq_en) < 2:
        raise RuntimeError(f"too few spoken lines for {slug_a} x {slug_b}: {len(seq_en)}")

    first_slug = seq_en[0]
    second_slug = slug_b if first_slug == slug_a else slug_a
    if set(seq_en) != {first_slug, second_slug}:
        raise RuntimeError(f"unexpected speakers {set(seq_en)} for pair ({slug_a}, {slug_b})")

    fid_left = ROSTER_BY_SLUG[first_slug][4]
    fid_right = ROSTER_BY_SLUG[second_slug][4]
    slot_for = {first_slug: "[OpenMidLeft]", second_slug: "[OpenMidRight]"}

    payloads: dict[str, str] = {}
    for loc in ("en", "ja", "zh-Hans"):
        chunks: list[str] = [f"[OpenMidLeft][LoadFace][{fid_left}][OpenMidRight][LoadFace][{fid_right}][OpenMidLeft]"]
        prev_spk: str | None = None
        for spk, raw_body in spoken[loc]:
            body = _normalize_imported_text(raw_body.strip(), loc)
            while body.endswith("<分页>"):
                body = body[:-len("<分页>")].strip()
            body = body.replace("<分页>", "[A][NL2]").replace("<换行>", "[NL]").replace("<停顿>", "[....]")
            if prev_spk is not None:
                if spk == prev_spk:
                    chunks.append("[A][NL2]")
                else:
                    chunks.append(f"[A]{slot_for[spk]}")
            chunks.append(body)
            prev_spk = spk
        chunks.append("[A][X]")
        payloads[loc] = "".join(chunks)

    return [f"CHAR-{first_slug}", f"CHAR-{second_slug}"], payloads


def _format_ending_card(
    base_bodies: list[str],
    overlay_bodies: list[str],
    loc: str,
    max_lines: int,
    en_w: dict[str, dict[int, int]],
    cjk_w: dict[tuple[str, str], dict[int, int]],
) -> str:
    """Wrap reviewed #324 ending sentences into <= max_lines lines at <= 192px; fail closed on overflow."""

    def mbox(text: str) -> int:
        return _measure_ending_line_px(text, loc, en_w, cjk_w)

    def clean_part(raw: str) -> str:
        sep = " " if loc == "en" else ""
        s = _normalize_imported_text(raw, loc).replace("<停顿>", "").replace("<分页>", sep).replace("<换行>", sep).strip()
        return re.sub(r"\s+", " ", s) if loc == "en" else re.sub(r"\s+", "", s)

    def wrap(text: str) -> list[str]:
        if loc == "en":
            lines: list[str] = []
            cur = ""
            for w in text.split(" "):
                cand = w if not cur else f"{cur} {w}"
                if mbox(cand) <= 192:
                    cur = cand
                else:
                    if cur:
                        lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
            return lines
        lines = []
        cur = ""
        for ch in text:
            cand = cur + ch
            if mbox(cand) <= 192:
                cur = cand
            else:
                if ch in NO_START_CJK and len(cur) > 1:
                    lines.append(cur[:-1])
                    cur = cur[-1] + ch
                else:
                    lines.append(cur)
                    cur = ch
        if cur:
            lines.append(cur)
        return lines

    base_clean = [clean_part(b) for b in base_bodies if clean_part(b)]
    over_clean = [clean_part(b) for b in overlay_bodies if clean_part(b)]
    joiner = " " if loc == "en" else ""
    combined = joiner.join(base_clean + over_clean)
    wrapped = wrap(combined)
    if len(wrapped) > max_lines:
        raise ValueError(
            f"ending overflow ({loc}): {len(wrapped)} lines exceeds {max_lines}-line card limit "
            f"(refusing to drop sentences): {combined!r}"
        )
    for ln in wrapped:
        px = mbox(ln)
        if px > 192:
            raise ValueError(f"ending line exceeds 192px ({loc}, {px}px): {ln!r}")
    return "[NL]".join(wrapped) + "[X]"


def import_design_corpus(design_repo: pathlib.Path, repo_root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    """Import all 254 reviewed trilingual support & ending segments from Restoration_of_Grado-Design."""
    scripts = design_repo / "docs/05_scripts"
    en_w, cjk_w = _load_width_tables(repo_root)
    segments: list[dict[str, Any]] = []

    # 1. All 44 x 3 = 132 C/B/A support conversations (#322 / #323)
    for sid, a, b, *_rest in ADOPTED_SUPPORT_PAIRS:
        fa, fb = sorted((a, b))
        fname = f"SUPPORT_{fa}_{fb}.md"
        zh_s = _parse_fenced_scenes(scripts / "supports" / fname, is_zh=True)
        en_s = _parse_fenced_scenes(scripts / "locales/en/supports" / fname)
        ja_s = _parse_fenced_scenes(scripts / "locales/ja/supports" / fname)
        for rank in ("C", "B", "A"):
            scn_id = f"SCN-{sid}-{rank}"
            speakers, payloads = _convert_support_scene(
                a, b,
                {"en": en_s[scn_id], "ja": ja_s[scn_id], "zh-Hans": zh_s[scn_id]},
            )
            segments.append({
                "segment_id": f"{sid}-{rank}",
                "kind": "support",
                "chapter": "CH-SUP",
                "renderer": "talk_dialogue_240",
                "condition": None,
                "speakers": speakers,
                "source_ref": f"laqieer/Restoration_of_Grado-Design@{DESIGN_REVISION_SHORT}:docs/05_scripts/supports/{fname}#{scn_id}",
                "lqa_status": "ai-lqa-accepted",
                "en": payloads["en"],
                "ja": payloads["ja"],
                "zh-Hans": payloads["zh-Hans"],
            })

    zh_endings = _parse_fenced_scenes(scripts / "ENDING_SCRIPTS.md", is_zh=True)
    en_chars = _parse_fenced_scenes(scripts / "locales/en/ENDING_CHARACTERS.md")
    ja_chars = _parse_fenced_scenes(scripts / "locales/ja/ENDING_CHARACTERS.md")
    en_pairs = _parse_fenced_scenes(scripts / "locales/en/ENDING_PAIRS.md")
    ja_pairs = _parse_fenced_scenes(scripts / "locales/ja/ENDING_PAIRS.md")

    # 2. All 44 base paired endings (#324)
    for sid, _a, _b, *_rest in ADOPTED_SUPPORT_PAIRS:
        num = sid.split("-")[1]
        scn_id = f"SCN-ENDING-PAIR-{num}"
        loc_payloads: dict[str, str] = {}
        for loc, raw_lines in (("en", en_pairs[scn_id]), ("ja", ja_pairs[scn_id]), ("zh-Hans", zh_endings[scn_id])):
            parsed = [_parse_manuscript_line(l) for l in raw_lines]
            base = [body for cond, _spk, body in parsed if cond is None]
            loc_payloads[loc] = _format_ending_card(base, [], loc, 5, en_w, cjk_w)
        segments.append({
            "segment_id": f"END-PAIR-{sid}",
            "kind": "ending",
            "chapter": "CH-FINAL",
            "renderer": "box_dialogue_192",
            "condition": None,
            "speakers": ["SYSTEM"],
            "source_ref": f"laqieer/Restoration_of_Grado-Design@{DESIGN_REVISION_SHORT}:docs/05_scripts/ENDING_SCRIPTS.md#{scn_id}",
            "lqa_status": "ai-lqa-accepted",
            **loc_payloads,
        })

    # 3. All 26 base solo endings (#324)
    for slug, *_rest in PLAYABLE_ROSTER:
        scn_id = f"SCN-ENDING-CHAR-{slug}"
        loc_payloads = {}
        for loc, raw_lines in (("en", en_chars[scn_id]), ("ja", ja_chars[scn_id]), ("zh-Hans", zh_endings[scn_id])):
            parsed = [_parse_manuscript_line(l) for l in raw_lines]
            base = [
                body for cond, _spk, body in parsed
                if cond is None or (cond.endswith("未置") and "&" not in cond)
            ]
            loc_payloads[loc] = _format_ending_card(base, [], loc, 5, en_w, cjk_w)
        segments.append({
            "segment_id": f"END-SOLO-{slug}",
            "kind": "ending",
            "chapter": "CH-FINAL",
            "renderer": "box_dialogue_192",
            "condition": CORE_RETREAT_BASE_CONDITIONS.get(slug),
            "speakers": ["SYSTEM"],
            "source_ref": f"laqieer/Restoration_of_Grado-Design@{DESIGN_REVISION_SHORT}:docs/05_scripts/ENDING_SCRIPTS.md#{scn_id}",
            "lqa_status": "ai-lqa-accepted",
            **loc_payloads,
        })

    # 4. All 7 state-dependent paired ending variants (#324)
    for sid, suffix, cond_key, typed_cond in PAIRED_ENDING_VARIANTS:
        num = sid.split("-")[1]
        scn_id = f"SCN-ENDING-PAIR-{num}"
        loc_payloads = {}
        for loc, raw_lines in (("en", en_pairs[scn_id]), ("ja", ja_pairs[scn_id]), ("zh-Hans", zh_endings[scn_id])):
            parsed = [_parse_manuscript_line(l) for l in raw_lines]
            base = [body for cond, _spk, body in parsed if cond is None]
            overlay = [body for cond, _spk, body in parsed if cond == cond_key]
            if not overlay:
                raise RuntimeError(f"missing overlay {cond_key!r} in {loc}:{scn_id}")
            loc_payloads[loc] = _format_ending_card(base, overlay, loc, 5, en_w, cjk_w)
        segments.append({
            "segment_id": f"END-PAIR-{sid}-{suffix}",
            "kind": "ending",
            "chapter": "CH-FINAL",
            "renderer": "box_dialogue_192",
            "condition": typed_cond,
            "speakers": ["SYSTEM"],
            "source_ref": f"laqieer/Restoration_of_Grado-Design@{DESIGN_REVISION_SHORT}:docs/05_scripts/ENDING_SCRIPTS.md#{scn_id}",
            "lqa_status": "ai-lqa-accepted",
            **loc_payloads,
        })

    # 5. All 24 state-dependent & core-retirement solo ending variants (#324)
    for slug, suffix, mode, cond_keys, typed_cond in SOLO_ENDING_STATE_VARIANTS:
        scn_id = f"SCN-ENDING-CHAR-{slug}"
        loc_payloads = {}
        for loc, raw_lines in (("en", en_chars[scn_id]), ("ja", ja_chars[scn_id]), ("zh-Hans", zh_endings[scn_id])):
            parsed = [_parse_manuscript_line(l) for l in raw_lines]
            base = (
                [] if mode == "replace"
                else [
                    body for cond, _spk, body in parsed
                    if cond is None or (cond.endswith("未置") and "&" not in cond)
                ]
            )
            overlay: list[str] = []
            for ck in cond_keys:
                matched = [body for cond, _spk, body in parsed if cond == ck]
                if not matched:
                    raise RuntimeError(f"missing solo condition {ck!r} in {loc}:{scn_id}")
                overlay.extend(matched)
            loc_payloads[loc] = _format_ending_card(base, overlay, loc, 5, en_w, cjk_w)
        segments.append({
            "segment_id": f"END-SOLO-{slug}-{suffix}",
            "kind": "ending",
            "chapter": "CH-FINAL",
            "renderer": "box_dialogue_192",
            "condition": typed_cond,
            "speakers": ["SYSTEM"],
            "source_ref": f"laqieer/Restoration_of_Grado-Design@{DESIGN_REVISION_SHORT}:docs/05_scripts/ENDING_SCRIPTS.md#{scn_id}",
            "lqa_status": "ai-lqa-accepted",
            **loc_payloads,
        })

    # 6. All 21 permanent-death solo epitaphs (#324) — strictly <= 2 lines for GetPidDefeatedEndingString
    for slug, _fe8, _sym, role, *_rest in PLAYABLE_ROSTER:
        if role == "core":
            continue
        scn_id = f"SCN-ENDING-CHAR-{slug}"
        dead_key = f"CHAR-{slug} 已亡"
        loc_payloads = {}
        for loc, raw_lines in (("en", en_chars[scn_id]), ("ja", ja_chars[scn_id]), ("zh-Hans", zh_endings[scn_id])):
            parsed = [_parse_manuscript_line(l) for l in raw_lines]
            ep = [body for cond, _spk, body in parsed if cond == dead_key]
            if not ep:
                raise RuntimeError(f"missing permadeath epitaph {dead_key!r} in {loc}:{scn_id}")
            loc_payloads[loc] = _format_ending_card([], ep, loc, 2, en_w, cjk_w)
        segments.append({
            "segment_id": f"END-SOLO-{slug}-DEAD",
            "kind": "ending",
            "chapter": "CH-FINAL",
            "renderer": "box_dialogue_192",
            "condition": {"kind": "unit_defeated", "unit": f"CHAR-{slug}"},
            "speakers": ["SYSTEM"],
            "source_ref": f"laqieer/Restoration_of_Grado-Design@{DESIGN_REVISION_SHORT}:docs/05_scripts/ENDING_SCRIPTS.md#{scn_id}",
            "lqa_status": "ai-lqa-accepted",
            **loc_payloads,
        })

    return {
        "schemaVersion": 1,
        "design_revision": DESIGN_REVISION_FULL,
        "segment_count": len(segments),
        "segments": segments,
    }


def write_corpus_file(doc: dict[str, Any], path: pathlib.Path = CORPUS_PATH) -> None:
    """Write deterministic compact one-segment-per-line reviewed corpus JSON."""
    lines = [
        "{",
        f'  "schemaVersion": {doc["schemaVersion"]},',
        f'  "design_revision": {json.dumps(doc["design_revision"])},',
        f'  "segment_count": {len(doc["segments"])},',
        '  "segments": [',
    ]
    segs = doc["segments"]
    for idx, seg in enumerate(segs):
        comma = "," if idx + 1 < len(segs) else ""
        lines.append("    " + json.dumps(seg, ensure_ascii=False) + comma)
    lines.extend(["  ]", "}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_reviewed_corpus(repo_root: pathlib.Path = REPO_ROOT) -> list[dict[str, Any]]:
    candidate = repo_root / "examples/restoration-of-grado/data/m7_reviewed_corpus.json"
    path = candidate if candidate.is_file() else CORPUS_PATH
    if not path.is_file():
        raise RuntimeError(
            f"missing reviewed M7 corpus at {path}; run with --import-design <Restoration_of_Grado-Design>"
        )
    doc = json.loads(path.read_text(encoding="utf-8"))
    segs = doc["segments"]
    if len(segs) != doc.get("segment_count"):
        raise RuntimeError(f"{path}: segment_count header mismatch")
    return segs


def emit_m7_catalog_segments(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, int]:
    """Emit all 254 reviewed trilingual support & ending segments into bindings + catalogs."""
    tdir = repo_root / "examples/restoration-of-grado/text"

    def load_cps(loc: str, style: str) -> set[int]:
        raw = (repo_root / f"graphics/fonts/grado/{loc}.{style}.codepoints.u32le").read_bytes()
        return set(struct.unpack(f"<{len(raw)//4}I", raw))

    cps = {(l, st): load_cps(l, st) for l in ("ja", "zh-Hans") for st in ("system", "talk")}
    bpath = tdir / "bindings.json"
    bdoc = json.loads(bpath.read_text(encoding="utf-8"))
    cats = {loc: json.loads((tdir / f"catalog.{loc}.json").read_text(encoding="utf-8")) for loc in ("en", "ja", "zh-Hans")}

    # Ensure every playable character exists in bindings.json speakers
    td_txt = (tdir / "textdefs.txt").read_text(encoding="utf-8")
    sp = bdoc["speakers"]
    for slug, _fe8, _sym, role, fid, *_rest in PLAYABLE_ROSTER:
        sk = f"CHAR-{slug}"
        if sk not in sp:
            m = re.search(rf"\[{fid}\]\s*=\s*(0x[0-9a-fA-F]+|\d+)", td_txt)
            pid = int(m.group(1), 0) if m else 1
            sp[sk] = {
                "fid_token": fid,
                "portrait_id": pid,
                "portrait_status": "authored-original" if role == "original" else "provisional-standin",
                "slot": "OpenMidLeft",
            }

    corpus_segs = load_reviewed_corpus(repo_root)
    en_w, cjk_w = _load_width_tables(repo_root)

    # Fail closed on ending card line/width bounds AND verify 100% in-font CJK glyphs BEFORE writing!
    missing = []
    for seg in corpus_segs:
        seg_id = seg["segment_id"]
        rnd = seg["renderer"]
        if seg.get("kind") == "ending":
            max_lines = 2 if seg_id.endswith("-DEAD") else 5
            for loc in ("en", "ja", "zh-Hans"):
                validate_ending_card_payload(seg_id, seg[loc], loc, max_lines, en_w, cjk_w)
        styles = ("system", "talk") if rnd == "box_dialogue_192" else ("talk",)
        for loc in ("ja", "zh-Hans"):
            for ch in re.sub(r"\[[^\]]+\]", "", seg[loc]):
                if ord(ch) >= 0x80:
                    for st in styles:
                        if ord(ch) not in cps[(loc, st)]:
                            missing.append((seg_id, loc, st, ch, f"U+{ord(ch):04X}"))
    if missing:
        raise RuntimeError(f"M7 missing CJK glyphs ({len(missing)}): {missing[:15]}")

    retired_entries = bdoc.get("retired_identities", [])
    retired_seg_ids = {r["segment_id"] for r in retired_entries}
    retired_ids = {int(r["msg_id"], 16) for r in retired_entries}
    retired_conflicts = sorted({seg["segment_id"] for seg in corpus_segs if seg["segment_id"] in retired_seg_ids})
    if retired_conflicts:
        raise ValueError(
            f"refusing to regenerate retired M7 segment(s): {', '.join(retired_conflicts)}"
        )

    existing_by_id = {s["segment_id"]: s for s in bdoc["segments"]}
    used_ids = {int(k, 16) for k in bdoc.get("required_slots", {})} | {
        int(s["msg_id"], 16) for s in bdoc["segments"]
    }
    max_used = max(used_ids, default=0)
    next_id = max(int(bdoc.get("target_count", 1)), max_used + 1)
    added = 0
    for seg in corpus_segs:
        seg_id = seg["segment_id"]
        cats["en"]["strings"][seg_id] = seg["en"]
        cats["ja"]["strings"][seg_id] = seg["ja"]
        cats["zh-Hans"]["strings"][seg_id] = seg["zh-Hans"]
        if seg_id in existing_by_id:
            # Preserve stable msg_id while updating reviewed kind, condition, speakers, source_ref, lqa_status
            cur = existing_by_id[seg_id]
            cur["kind"] = seg["kind"]
            cur["chapter"] = seg["chapter"]
            cur["renderer"] = seg["renderer"]
            cur["continuations"] = 0
            cur["condition"] = seg["condition"]
            cur["speakers"] = list(seg["speakers"])
            cur["source_ref"] = seg["source_ref"]
            cur["lqa_status"] = seg["lqa_status"]
            continue
        while next_id in used_ids or next_id in retired_ids:
            next_id += 1
        mid = f"0x{next_id:04X}"
        used_ids.add(next_id)
        next_id += 1
        bdoc["segments"].append({
            "segment_id": seg_id,
            "kind": seg["kind"],
            "chapter": seg["chapter"],
            "msg_id": mid,
            "macro": "GRADO_MSG_" + seg_id.replace("-", "_"),
            "renderer": seg["renderer"],
            "continuations": 0,
            "condition": seg["condition"],
            "speakers": list(seg["speakers"]),
            "source_ref": seg["source_ref"],
            "lqa_status": seg["lqa_status"],
        })
        added += 1

    bdoc["target_count"] = next_id
    bpath.write_text(json.dumps(bdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for loc, cdoc in cats.items():
        cdoc["segment_count"] = len(cdoc["strings"])
        (tdir / f"catalog.{loc}.json").write_text(json.dumps(cdoc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Also generate C include table for gSupportTalkList & gCharacterEndings!
    inc_lines = ["/* Auto-generated by data/build_grado_supports.py -- DO NOT HAND-EDIT. */", ""]
    inc_lines.append("#ifdef GRADO_EMIT_SUPPORT_TALK_LIST")
    for sid, a, b, *_r in ADOPTED_SUPPORT_PAIRS:
        ca, cb = ROSTER_BY_SLUG[a][1], ROSTER_BY_SLUG[b][1]
        m = sid.replace("-", "_")
        inc_lines.append(f"    {{ {ca}, {cb}, {{ GRADO_MSG_{m}_C, GRADO_MSG_{m}_B, GRADO_MSG_{m}_A }}, 0, 0, 0 }},")
    inc_lines.append("#endif")
    inc_lines.append("")
    inc_lines.append("#ifdef GRADO_EMIT_CHARACTER_ENDINGS")
    for sid, a, b, *_r in ADOPTED_SUPPORT_PAIRS:
        ca, cb = ROSTER_BY_SLUG[a][1], ROSTER_BY_SLUG[b][1]
        m = sid.replace("-", "_")
        inc_lines.append(f"    {{ CHARACTER_ENDING_PAIRED, {ca}, {cb}, GRADO_MSG_END_PAIR_{m} }},")
    for slug, fe8_c, *_r in PLAYABLE_ROSTER:
        inc_lines.append(f"    {{ CHARACTER_ENDING_SOLO, {fe8_c}, CHARACTER_NONE, GRADO_MSG_END_SOLO_{slug} }},")
    inc_lines.append("#endif")
    (repo_root / "examples/restoration-of-grado/providers/grado_support_tables.inc").write_text(
        "\n".join(inc_lines) + "\n", encoding="ascii"
    )

    return {"added": added, "total_segments": len(bdoc["segments"]), "target_count": next_id}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build Restoration of Grado M7 supports and endings.")
    ap.add_argument(
        "--import-design",
        type=pathlib.Path,
        default=None,
        help="Path to clean Restoration_of_Grado-Design checkout (@ 7dbecc6c13) to refresh m7_reviewed_corpus.json.",
    )
    args = ap.parse_args(argv)
    if args.import_design is not None:
        corpus_doc = import_design_corpus(args.import_design, REPO_ROOT)
        write_corpus_file(corpus_doc, CORPUS_PATH)
        print(f"OK: imported {corpus_doc['segment_count']} reviewed segments into {CORPUS_PATH}")

    sup_doc = build_supports_document()
    sup_path = REPO_ROOT / "examples/restoration-of-grado/data/supports.json"
    sup_path.write_text(json.dumps(sup_doc, indent=2) + "\n", encoding="utf-8")
    pol_doc = build_policy_document()
    pol_path = REPO_ROOT / "examples/restoration-of-grado/data/support_policy.json"
    pol_path.write_text(json.dumps(pol_doc, indent=2) + "\n", encoding="utf-8")
    res = emit_m7_catalog_segments(REPO_ROOT)
    print(f"OK: supports.json ({len(sup_doc['records'])} owners, {len(ADOPTED_SUPPORT_PAIRS)} pairs), segments={res}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
