"""Source-driven per-chapter Story & Dialogue Wiki page renderer for Restoration of Grado.

Extracts 100% of chapter narrative scenes, dialogues, narrations, system notices,
strategic choice prompts/labels/confirmations/outcomes, battle/retreat/death/Game Over
quotes, world-map transitions, and Ch.Final national + character endings directly from
``examples/restoration-of-grado/text/bindings.json``, ``catalog.{zh-Hans,en,ja}.json``,
and the live chapter C event scripts. Pure Python stdlib (no Pillow/NumPy required).
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Callable

import data_loader
import i18n
import wiki_slugs

STORY_EXCLUDED_KINDS: frozenset[str] = frozenset({
    "ui_name",
    "ui_desc",
    "ui_title",
    "ui_objective",
})

OPEN_SLOT_TAGS: frozenset[str] = frozenset({
    "OpenFarLeft",
    "OpenMidLeft",
    "OpenLeft",
    "OpenRight",
    "OpenMidRight",
    "OpenFarRight",
    "OpenFarFarLeft",
    "OpenFarFarRight",
})

MOVE_SLOT_TO_OPEN: dict[str, str] = {
    "MoveFarLeft": "OpenFarLeft",
    "MoveMidLeft": "OpenMidLeft",
    "MoveLeft": "OpenLeft",
    "MoveRight": "OpenRight",
    "MoveMidRight": "OpenMidRight",
    "MoveFarRight": "OpenFarRight",
    "MoveFarFarLeft": "OpenFarFarLeft",
    "MoveFarFarRight": "OpenFarFarRight",
}

PRINTABLE_FE8_TOKENS: dict[str, str] = {
    "HASH": "#",
    "LQuote": "“",
    "RQuote": "”",
    "AccentedE": "é",
    "DashedLine": "—",
    "TAB": " ",
}

# Complete FE8 control-token vocabulary (from examples/restoration-of-grado/text/textdefs.txt
# and scripts/texttools/textdeparser.py) used to reject any raw control-tag leakage in story pages.
RAW_CONTROL_TAG_RE = re.compile(
    r"\[(?:"
    r"X|NL2?|LF|CR|A|\.|"
    r"\.{4,7}|"
    r"Open(?:FarFarLeft|FarFarRight|FarLeft|MidLeft|Left|Right|MidRight|FarRight)|"
    r"Move(?:FarFarLeft|FarFarRight|FarLeft|MidLeft|Left|Right|MidRight|FarRight)|"
    r"LoadFace|ClearFace|LoadOverworldFaces|BreakTalk|"
    r"NormalPrint|FastPrint|CloseSpeechFast|CloseSpeechSlow|"
    r"ToggleMouthMove|ToggleSmile|Yes|No|BuySell|ShopContinue|SendToBack|"
    r"HASH|DashedLine|G|TAB|LQuote|RQuote|AccentedE|"
    r"EnableBlinking|Unknown8017|DelayBlinking|PauseBlinking|DisableBlinking|"
    r"OpenEyes|CloseEyes|HalfCloseEyes|Wink|Tact|ToggleRed|Item|SetName|ToggleColorInvert|"
    r"Unused800\d|Unknown8006|"
    r"FID_[A-Za-z0-9_]+|0x[0-9A-Fa-f]+"
    r")\](?!\()"
)

GENERIC_SPEAKER_NAMES: dict[str, dict[str, str]] = {
    "NARRATION": {
        "zh-Hans": "旁白",
        "en": "Narration",
        "ja": "ナレーション",
    },
    "SYSTEM": {
        "zh-Hans": "系统提示",
        "en": "System Notice",
        "ja": "システムメッセージ",
    },
    "NPC-HERALD": {
        "zh-Hans": "礼官 / 长老",
        "en": "Herald / Elder",
        "ja": "礼官・長老",
    },
    "NPC-DELEGATE": {
        "zh-Hans": "地方代表",
        "en": "Regional Delegate",
        "ja": "地方代表",
    },
    "NPC-MERCHANT": {
        "zh-Hans": "店主 / 商人",
        "en": "Shopkeeper / Merchant",
        "ja": "店主・商人",
    },
    "NPC-CITIZEN": {
        "zh-Hans": "市民 / 村民",
        "en": "Citizen / Villager",
        "ja": "市民・村人",
    },
    "NPC-VISITOR": {
        "zh-Hans": "访问单位（当前行动角色）",
        "en": "Visiting Unit (Active Ally)",
        "ja": "訪問ユニット（行動中の味方）",
    },
    "NPC-CH01-RESIDUE": {
        "zh-Hans": "旧帝国残兵",
        "en": "Imperial Remnant Soldier",
        "ja": "旧帝国残党兵",
    },
    "NPC-RENAIS-COURIER": {
        "zh-Hans": "鲁内斯信使",
        "en": "Renais Courier",
        "ja": "ルネスの使者",
    },
    "ANY_OTHER_ALLY": {
        "zh-Hans": "其他我方单位",
        "en": "Any Other Ally",
        "ja": "その他の味方",
    },
}

# Maps (GRADO_STATE_*, numeric_value) -> (localized state title, CHOICE-*-LABEL segment_id)
STATE_FIELD_META: dict[str, tuple[dict[str, str], dict[int, str]]] = {
    "GRADO_STATE_LEGITIMACY": (
        {"zh-Hans": "第2章·正统性抉择", "en": "Ch.2 Legitimacy Choice", "ja": "第2章・正統性選択"},
        {
            1: "CHOICE-CH02-LEGITIMACY.CENTRAL.LABEL",
            2: "CHOICE-CH02-LEGITIMACY.COUNCIL.LABEL",
            3: "CHOICE-CH02-LEGITIMACY.LOCAL.LABEL",
        },
    ),
    "GRADO_STATE_RENAIS": (
        {"zh-Hans": "第6章·鲁内斯援助抉择", "en": "Ch.6 Renais Aid Choice", "ja": "第6章・ルネス支援選択"},
        {
            1: "CHOICE-CH06-RENAIS-FULL-LABEL",
            2: "CHOICE-CH06-RENAIS-LIMITED-LABEL",
            3: "CHOICE-CH06-RENAIS-DECLINE-LABEL",
        },
    ),
    "GRADO_STATE_SALTROAD": (
        {"zh-Hans": "第8章·盐路治理抉择", "en": "Ch.8 Salt Road Choice", "ja": "第8章・塩の道選択"},
        {
            1: "CHOICE-CH08-SALTROAD-SUPPRESS-LABEL",
            2: "CHOICE-CH08-SALTROAD-CONCEDE-LABEL",
            3: "CHOICE-CH08-SALTROAD-AUTONOMY-LABEL",
        },
    ),
    "GRADO_STATE_TRUTH": (
        {"zh-Hans": "第10章·真相公开抉择", "en": "Ch.10 Truth Disclosure Choice", "ja": "第10章・真相公開選択"},
        {
            1: "CHOICE-CH10-TRUTH.FULL.LABEL",
            2: "CHOICE-CH10-TRUTH.LIMITED.LABEL",
            3: "CHOICE-CH10-TRUTH.SEALED.LABEL",
        },
    ),
    "GRADO_STATE_RATION": (
        {"zh-Hans": "第11章·粮草配给抉择", "en": "Ch.11 Grain Rationing Choice", "ja": "第11章・糧食配給選択"},
        {
            1: "CHOICE-CH11-RATION.CAPITAL.LABEL",
            2: "CHOICE-CH11-RATION.FRONTIER.LABEL",
            3: "CHOICE-CH11-RATION.EVEN.LABEL",
        },
    ),
    "GRADO_STATE_WYVERN": (
        {"zh-Hans": "第13章·飞龙军团抉择", "en": "Ch.13 Wyvern Corps Choice", "ja": "第13章・竜騎士団選択"},
        {
            1: "CHOICE-CH13-WYVERN-SHIELD-LABEL",
            2: "CHOICE-CH13-WYVERN-ARMY-LABEL",
            3: "CHOICE-CH13-WYVERN-DISBAND-LABEL",
        },
    ),
    "GRADO_STATE_VILLAGE": (
        {"zh-Hans": "第14章·边境村庄抉择", "en": "Ch.14 Frontier Village Choice", "ja": "第14章・辺境村選択"},
        {
            1: "CHOICE-CH14-VILLAGE-SELF-LABEL",
            2: "CHOICE-CH14-VILLAGE-GARRISON-LABEL",
            3: "CHOICE-CH14-VILLAGE-MEDIATE-LABEL",
        },
    ),
    "GRADO_STATE_RAUSTEN_MED": (
        {"zh-Hans": "第15章·罗斯顿医疗抉择", "en": "Ch.15 Rausten Medical Choice", "ja": "第15章・ロストン医療選択"},
        {
            1: "CHOICE-CH15-MED-FULL-LABEL",
            2: "CHOICE-CH15-MED-LIMITED-LABEL",
            3: "CHOICE-CH15-MED-REFUSE-LABEL",
        },
    ),
    "GRADO_STATE_RAUSTEN_DATA": (
        {"zh-Hans": "第15章·研究资料抉择", "en": "Ch.15 Research Data Choice", "ja": "第15章・研究資料選択"},
        {
            1: "CHOICE-CH15-DATA-SURRENDER-LABEL",
            2: "CHOICE-CH15-DATA-JOINT-LABEL",
            3: "CHOICE-CH15-DATA-RETAIN-LABEL",
        },
    ),
    "GRADO_STATE_DIRECTION": (
        {"zh-Hans": "第18章·国家政体抉择", "en": "Ch.18 National Direction Choice", "ja": "第18章・国家方針選択"},
        {
            1: "CHOICE-CH18-DIR-CENTRAL-LABEL",
            2: "CHOICE-CH18-DIR-AUTONOMY-LABEL",
            3: "CHOICE-CH18-DIR-FOREIGN-LABEL",
            4: "CHOICE-CH18-DIR-RECKONING-LABEL",
        },
    ),
}

# Reverse index: CHOICE-*-LABEL segment_id -> (GRADO_STATE_*, numeric_value)
CHOICE_LABEL_TO_STATE: dict[str, tuple[str, int]] = {
    seg_id: (field, val)
    for field, (_title, val_map) in STATE_FIELD_META.items()
    for val, seg_id in val_map.items()
}

FLAG_LABELS: dict[str, dict[bool, dict[str, str]]] = {
    "GRADO_FLAG_CH00_CORTEGE_LOST": {
        True:  {"zh-Hans": "送葬队列全员阵亡", "en": "Funeral cortege lost", "ja": "葬列が全滅"},
        False: {"zh-Hans": "送葬队列有幸存者", "en": "Funeral cortege survived", "ja": "葬列に生存者あり"},
    },
    "GRADO_FLAG_CH05X_OPEN": {
        True:  {"zh-Hans": "已抢救利昂私钥书箱（解锁第5章外传）", "en": "Lyon's private box salvaged (Ch.5x unlocked)", "ja": "リオンの私文書箱を回収済み（第5章外伝解放）"},
        False: {"zh-Hans": "未抢救利昂私钥书箱（跳过第5章外传）", "en": "Lyon's private box missed (Ch.5x skipped)", "ja": "リオンの私文書箱が未回収（第5章外伝未解放）"},
    },
    "GRADO_FLAG_CH18X_OPEN": {
        True:  {"zh-Hans": "已解锁第18章外传", "en": "Ch.18x unlocked", "ja": "第18章外伝を解放済み"},
        False: {"zh-Hans": "未解锁第18章外传", "en": "Ch.18x not unlocked", "ja": "第18章外伝が未解放"},
    },
    "GRADO_STATE_RETREAT_DUESSEL": {
        True:  {"zh-Hans": "杜塞尔已负伤隐退", "en": "Duessel retired wounded", "ja": "デュッセルが負傷離脱済み"},
        False: {"zh-Hans": "杜塞尔健在出阵", "en": "Duessel active", "ja": "デュッセル健在"},
    },
    "GRADO_STATE_RETREAT_NATASHA": {
        True:  {"zh-Hans": "娜塔莎已负伤隐退", "en": "Natasha retired wounded", "ja": "ナターシャが負傷離脱済み"},
        False: {"zh-Hans": "娜塔莎健在出阵", "en": "Natasha active", "ja": "ナターシャ健在"},
    },
    "GRADO_STATE_RETREAT_KNOLL": {
        True:  {"zh-Hans": "克诺鲁已负伤隐退", "en": "Knoll retired wounded", "ja": "ノールが負傷離脱済み"},
        False: {"zh-Hans": "克诺鲁健在出阵", "en": "Knoll active", "ja": "ノール健在"},
    },
    "GRADO_STATE_RETREAT_CORMAG": {
        True:  {"zh-Hans": "科玛古已负伤隐退", "en": "Cormag retired wounded", "ja": "クーガーが負傷離脱済み"},
        False: {"zh-Hans": "科玛古健在出阵", "en": "Cormag active", "ja": "クーガー健在"},
    },
}

# Structured descriptions for live C event-guard predicates that test numeric counters or sub-states
EVENT_GUARD_LABELS: dict[str, tuple[str, dict[str, str]]] = {
    "ch00_duessel_active": (
        "GradoCh00_IsDuesselActive() == 1",
        {"zh-Hans": "杜塞尔在场出战（未隐退、未阵亡且已出击）", "en": "Duessel active on map (not retired, dead, or benched)", "ja": "デュッセル出撃中・健在（未離脱・生存・出撃中）"},
    ),
    "ch00_duessel_unavailable": (
        "GradoCh00_IsDuesselActive() == 0",
        {"zh-Hans": "杜塞尔不在场（已隐退、未出击、阵亡或缺失）", "en": "Duessel unavailable on map (retired, benched, dead, or missing)", "ja": "デュッセル不在（離脱・未出撃・戦死・不在）"},
    ),
    "ch01_duessel_active": (
        "GradoCh01_IsDuesselActive() == 1",
        {"zh-Hans": "杜塞尔在场出战（未隐退、未阵亡且已出击）", "en": "Duessel active on map (not retired, dead, or benched)", "ja": "デュッセル出撃中・健在（未離脱・生存・出撃中）"},
    ),
    "ch01_duessel_unavailable": (
        "GradoCh01_IsDuesselActive() == 0",
        {"zh-Hans": "杜塞尔不在场（已隐退、未出击、阵亡或缺失）", "en": "Duessel unavailable on map (retired, benched, dead, or missing)", "ja": "デュッセル不在（離脱・未出撃・戦死・不在）"},
    ),
    "ch01_natasha_active": (
        "GradoCh01_IsNatashaActive() == 1",
        {"zh-Hans": "娜塔莎在场出战（未隐退、未阵亡且已出击）", "en": "Natasha active on map (not retired, dead, or benched)", "ja": "ナターシャ出撃中・健在（未離脱・生存・出撃中）"},
    ),
    "ch01_natasha_unavailable": (
        "GradoCh01_IsNatashaActive() == 0",
        {"zh-Hans": "娜塔莎不在场（已隐退、未出击、阵亡或缺失）", "en": "Natasha unavailable on map (retired, benched, dead, or missing)", "ja": "ナターシャ不在（離脱・未出撃・戦死・不在）"},
    ),
    "ch02_duessel_active": (
        "GradoCh02_IsDuesselActive() == 1",
        {"zh-Hans": "杜塞尔在场出战（未隐退、未阵亡且已出击）", "en": "Duessel active on map (not retired, dead, or benched)", "ja": "デュッセル出撃中・健在（未離脱・生存・出撃中）"},
    ),
    "ch02_duessel_unavailable": (
        "GradoCh02_IsDuesselActive() == 0",
        {"zh-Hans": "杜塞尔不在场（已隐退、未出击、阵亡或缺失）", "en": "Duessel unavailable on map (retired, benched, dead, or missing)", "ja": "デュッセル不在（離脱・未出撃・戦死・不在）"},
    ),
    "ch07_cormag_active": (
        "GradoCh07_IsCormagActive() == 1",
        {"zh-Hans": "科玛古在队且健在（未隐退、未阵亡）", "en": "Cormag active in roster (not retired, dead, or missing)", "ja": "クーガー健在（未離脱・生存・在籍）"},
    ),
    "ch07_cormag_unavailable": (
        "GradoCh07_IsCormagActive() == 0",
        {"zh-Hans": "科玛古不在队（已隐退、阵亡或缺失）", "en": "Cormag unavailable in roster (retired, dead, or missing)", "ja": "クーガー不在（離脱・戦死・不在）"},
    ),
    "ch00_cortege_all_intact": (
        "GradoCh00_SlotCCortegeSurvivors == 3",
        {"zh-Hans": "送葬队列 3 人全员生还（获特效药）", "en": "All 3 funeral cortege members survived (Elixir reward)", "ja": "葬列3名全員が生存（特効薬獲得）"},
    ),
    "ch00_cortege_partial": (
        "1 <= GradoCh00_SlotCCortegeSurvivors <= 2",
        {"zh-Hans": "送葬队列部分生还（1–2 人存活，获伤药）", "en": "1–2 funeral cortege members survived (Vulnerary reward)", "ja": "葬列が一部生存（1〜2名生存・傷薬獲得）"},
    ),
    "ch03_faction_switch": (
        "GRADO_FLAG_CH03_FACTION_SWITCH",
        {"zh-Hans": "动摇飞龙队触发倒戈/撤离", "en": "Wavering wyvern squad switches sides", "ja": "動揺飛竜隊が戦線離脱"},
    ),
    "ch03_kahn_alive": (
        "GRADO_FLAG_CH03_KAHN_ALIVE",
        {"zh-Hans": "卡恩存活", "en": "Kahn alive", "ja": "カーン生存"},
    ),
    "ch03_kahn_fallen": (
        "GRADO_FLAG_CH03_KAHN_FALLEN",
        {"zh-Hans": "夺旗时卡恩已阵亡", "en": "Kahn already fallen when banner captured", "ja": "軍旗奪取時にカーン戦死済み"},
    ),
    "ch03_wyverns_high": (
        "GRADO_FLAG_CH03_WYVERN_KEPT >= 2",
        {"zh-Hans": "保住至少 2 名动摇飞龙骑", "en": "At least 2 wavering wyverns spared", "ja": "動揺飛竜隊を2体以上温存"},
    ),
    "ch03_wyverns_low": (
        "GRADO_FLAG_CH03_WYVERN_KEPT < 2",
        {"zh-Hans": "保住的动摇飞龙骑不足 2 名", "en": "Fewer than 2 wavering wyverns spared", "ja": "動揺飛竜隊の温存が2体未満"},
    ),
    "ch04_evac_high": (
        "GRADO_FLAG_CH04_EVAC_COUNT >= 3",
        {"zh-Hans": "至少 3 名村民安全撤离", "en": "At least 3 civilians evacuated safely", "ja": "村人を3名以上避難成功"},
    ),
    "ch04_evac_mid": (
        "1 <= GRADO_FLAG_CH04_EVAC_COUNT <= 2",
        {"zh-Hans": "1–2 名村民安全撤离", "en": "1–2 civilians evacuated safely", "ja": "村人を1〜2名避難成功"},
    ),
    "ch04_evac_zero": (
        "GRADO_FLAG_CH04_EVAC_COUNT == 0",
        {"zh-Hans": "无村民撤离", "en": "0 civilians evacuated", "ja": "村人の避難成功0名"},
    ),
    "ch07_guard_kept": (
        "GRADO_FLAG_CH07_GUARD_KEPT == 1",
        {"zh-Hans": "保住动摇守军（奥兰停战/守军生还）", "en": "Wavering garrison preserved", "ja": "動揺守備隊を温存"},
    ),
    "ch07_guard_low": (
        "GRADO_FLAG_CH07_GUARD_KEPT != 1",
        {"zh-Hans": "未能保住动摇守军", "en": "Wavering garrison not preserved", "ja": "動揺守備隊を温存できず"},
    ),
    "ch10_witnesses_alive": (
        "GradoCh10_SlotCAliveWitnesses > 0",
        {"zh-Hans": "至少 1 名证人生还", "en": "At least 1 witness alive", "ja": "証人が1名以上生存"},
    ),
    "ch10_witnesses_lost": (
        "GradoCh10_SlotCAliveWitnesses == 0",
        {"zh-Hans": "全部证人阵亡（强制封存档案）", "en": "All witnesses fallen (forced sealed archive)", "ja": "証人全滅（強制的に記録封印）"},
    ),
    "ch18_roderich_captured": (
        "GRADO_STATE_RODERICH == CAPTURED",
        {"zh-Hans": "选择非致命捕缚罗德里希", "en": "Chose non-lethal capture of Roderich", "ja": "ローデリヒの非殺傷捕縛を選択"},
    ),
    "ch18_roderich_continue": (
        "GRADO_STATE_RODERICH != CAPTURED",
        {"zh-Hans": "放弃捕缚、继续交战", "en": "Declined capture and continued battle", "ja": "捕縛せず戦闘続行を選択"},
    ),
    "ch18_lund_abandoned": (
        "GRADO_STATE_LUND == ABANDONED",
        {"zh-Hans": "埃尔文获救导致伦德失援受阻", "en": "Elwin freed; Lund abandoned at escape", "ja": "エルウィン救出済みでルンドが孤立"},
    ),
    "ch18_lund_escaped": (
        "GRADO_STATE_LUND == ESCAPED",
        {"zh-Hans": "埃尔文未获救，伦德趁乱逃脱", "en": "Elwin not freed; Lund escapes", "ja": "エルウィン未救出でルンドが逃亡"},
    ),
    "chfinal_transition_smooth": (
        "GRADO_FLAG_CH18_TRANSITION_SMOOTH == 1",
        {"zh-Hans": "政体过渡平稳", "en": "Smooth transition", "ja": "体制移行：円滑"},
    ),
    "chfinal_transition_mixed": (
        "GRADO_FLAG_CH18_TRANSITION_MIXED == 1",
        {"zh-Hans": "政体过渡摩擦与妥协并存", "en": "Mixed transition", "ja": "体制移行：折衷"},
    ),
    "chfinal_transition_conflict": (
        "GRADO_FLAG_CH18_TRANSITION_CONFLICT == 1",
        {"zh-Hans": "政体过渡冲突剧烈", "en": "Conflict-ridden transition", "ja": "体制移行：対立"},
    ),
    "chfinal_roderich_killed": (
        "GRADO_STATE_RODERICH == 1",
        {"zh-Hans": "第18章击杀罗德里希", "en": "Roderich killed in Ch.18", "ja": "第18章でローデリヒを討伐"},
    ),
    "chfinal_roderich_captured": (
        "GRADO_STATE_RODERICH == 2",
        {"zh-Hans": "第18章生擒罗德里希", "en": "Roderich captured in Ch.18", "ja": "第18章でローデリヒを捕縛"},
    ),
    "chfinal_roderich_exiled": (
        "GRADO_STATE_RODERICH == 3",
        {"zh-Hans": "罗德里希被流放", "en": "Roderich exiled", "ja": "ローデリヒを追放"},
    ),
    "chfinal_lund_exposed": (
        "GRADO_STATE_LUND == 1",
        {"zh-Hans": "第18章捕缚伦德（阴谋败露受审）", "en": "Count Lund captured in Ch.18 (stood trial)", "ja": "第18章でルンド伯を捕縛（裁かれる）"},
    ),
    "chfinal_lund_escaped": (
        "GRADO_STATE_LUND == 2",
        {"zh-Hans": "第18章伦德逃脱", "en": "Count Lund escaped in Ch.18", "ja": "第18章でルンド伯が逃亡"},
    ),
    "chfinal_lund_abandoned": (
        "GRADO_STATE_LUND == 3",
        {"zh-Hans": "第18章伦德失援失势", "en": "Count Lund abandoned in Ch.18", "ja": "第18章でルンド伯が孤立・失脚"},
    ),
    "ch18x_duessel_present": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_DUESSEL) == 1",
        {"zh-Hans": "杜塞尔参战在场（未隐退且已出击）", "en": "Duessel present on Ch.18x map (active, deployed blue unit)", "ja": "デュッセルが第18章外伝に出撃中（未離脱・出撃中）"},
    ),
    "ch18x_duessel_absent": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_DUESSEL) == 0",
        {"zh-Hans": "杜塞尔未参战/不在场（已隐退、未出击或不在队中）", "en": "Duessel absent from Ch.18x map (retired, benched, or unavailable)", "ja": "デュッセルが第18章外伝に不在（離脱・未出撃・不在）"},
    ),
    "ch18x_knoll_present": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_KNOLL) == 1",
        {"zh-Hans": "克诺鲁参战在场（未隐退且已出击）", "en": "Knoll present on Ch.18x map (active, deployed blue unit)", "ja": "ノールが第18章外伝に出撃中（未離脱・出撃中）"},
    ),
    "ch18x_knoll_absent": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_KNOLL) == 0",
        {"zh-Hans": "克诺鲁未参战/不在场（已隐退、未出击或不在队中）", "en": "Knoll absent from Ch.18x map (retired, benched, or unavailable)", "ja": "ノールが第18章外伝に不在（離脱・未出撃・不在）"},
    ),
    "ch18x_cormag_present": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_CORMAG) == 1",
        {"zh-Hans": "科玛古参战在场（未隐退且已出击）", "en": "Cormag present on Ch.18x map (active, deployed blue unit)", "ja": "クーガーが第18章外伝に出撃中（未離脱・出撃中）"},
    ),
    "ch18x_cormag_absent": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_CORMAG) == 0",
        {"zh-Hans": "科玛古未参战/不在场（已隐退、未出击或不在队中）", "en": "Cormag absent from Ch.18x map (retired, benched, or unavailable)", "ja": "クーガーが第18章外伝に不在（離脱・未出撃・不在）"},
    ),
    "ch18x_natasha_present": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_NATASHA) == 1",
        {"zh-Hans": "娜塔莎参战在场（未隐退且已出击）", "en": "Natasha present on Ch.18x map (active, deployed blue unit)", "ja": "ナターシャが第18章外伝に出撃中（未離脱・出撃中）"},
    ),
    "ch18x_natasha_absent": (
        "GradoCh18x_IsCompanionPresent(GRADO_CHAR_NATASHA) == 0",
        {"zh-Hans": "娜塔莎未参战/不在场（已隐退、未出击或不在队中）", "en": "Natasha absent from Ch.18x map (retired, benched, or unavailable)", "ja": "ナターシャが第18章外伝に不在（離脱・未出撃・不在）"},
    ),
}

_VISUAL_ASMC_HELPERS: frozenset[str] = frozenset({
    "Grado_SlotCIsUnitVisibleOnMap",
    "GradoCh02_EnsureDisplayVisible",
    "GradoCh06_EnsureDisplayVisible",
    "GradoCh08_EnsureDisplayVisible",
    "GradoCh10_EnsureDisplayVisible",
    "GradoCh11_EnsureDisplayVisible",
    "GradoCh13_EnsureVisible",
    "GradoCh14_EnsureVisible",
    "GradoCh15_EnsureVisible",
    "GradoCh18_EnsureVisible",
    # Pure area/trigger/idempotency/victory-eligibility checks (not narrative branch predicates)
    "GradoCh00_CanTriggerOmenAltar",
    "GradoCh02_CanTriggerCivicArea",
    "GradoCh03_CanActiveBlueCaptureBanner",
    "GradoCh05x_CanActiveBlueReadDesk",
    "GradoCh09_CanActiveBlueRetakeDepot",
    "GradoCh11_CheckConvoyLoss",
    "GradoCh11_CheckGrainDelivered",
    "GradoCh15_CheckMedCommitted",
    "GradoCh15_CheckDataCommitted",
})


def _state_cond(field: str, value: int, kind: str = "state_equals") -> dict[str, Any]:
    return {"kind": kind, "field": field, "value": value}


def _flag_cond(field: str, is_set: bool) -> dict[str, Any]:
    return {"kind": "flag_set" if is_set else "flag_clear", "field": field}


def _unit_cond(kind: str, unit: str) -> dict[str, Any]:
    return {"kind": kind, "unit": unit}


def _guard_cond(guard_id: str) -> dict[str, Any]:
    return {"kind": "event_guard", "guard": guard_id}


# Availability event guards whose live C helper checks deployment/roster state in addition to the
# retirement flag; when present, they supersede coarser retirement-only binding predicates.
SUPERSEDED_BINDING_FLAGS: dict[str, str] = {
    "ch00_duessel_active":      "GRADO_STATE_RETREAT_DUESSEL",
    "ch00_duessel_unavailable": "GRADO_STATE_RETREAT_DUESSEL",
    "ch01_duessel_active":      "GRADO_STATE_RETREAT_DUESSEL",
    "ch01_duessel_unavailable": "GRADO_STATE_RETREAT_DUESSEL",
    "ch01_natasha_active":      "GRADO_STATE_RETREAT_NATASHA",
    "ch01_natasha_unavailable": "GRADO_STATE_RETREAT_NATASHA",
    "ch02_duessel_active":      "GRADO_STATE_RETREAT_DUESSEL",
    "ch02_duessel_unavailable": "GRADO_STATE_RETREAT_DUESSEL",
    "ch07_cormag_active":       "GRADO_STATE_RETREAT_CORMAG",
    "ch07_cormag_unavailable":  "GRADO_STATE_RETREAT_CORMAG",
}

LIVE_C_GUARD_MAP: dict[tuple[str, str], dict[str, Any]] = {
    ("GradoCh00_SlotCDuesselActive", "nonzero"):  _guard_cond("ch00_duessel_active"),
    ("GradoCh00_SlotCDuesselActive", "zero"):     _guard_cond("ch00_duessel_unavailable"),
    ("GradoCh00_CheckCortegeStatus", "nonzero"):  _flag_cond("GRADO_FLAG_CH00_CORTEGE_LOST", True),
    ("GradoCh00_SlotCCortegeLost", "nonzero"):    _flag_cond("GRADO_FLAG_CH00_CORTEGE_LOST", True),
    ("GradoCh00_SlotCCortegeLost", "zero"):       _flag_cond("GRADO_FLAG_CH00_CORTEGE_LOST", False),
    ("GradoCh00_SlotCCortegeSurvivors", "==3"):   _guard_cond("ch00_cortege_all_intact"),
    ("GradoCh00_SlotCCortegeSurvivors", "else"):  _guard_cond("ch00_cortege_partial"),
    ("GradoCh01_SlotCDuesselActive", "nonzero"):  _guard_cond("ch01_duessel_active"),
    ("GradoCh01_SlotCDuesselActive", "zero"):     _guard_cond("ch01_duessel_unavailable"),
    ("GradoCh01_SlotCNatashaActive", "nonzero"):  _guard_cond("ch01_natasha_active"),
    ("GradoCh01_SlotCNatashaActive", "zero"):     _guard_cond("ch01_natasha_unavailable"),
    ("GradoCh01_VisitVillage2Recruit", "nonzero"): _unit_cond("unit_match", "CHAR-AMELIA"),
    ("GradoCh01_VisitVillage2Recruit", "zero"):    _unit_cond("unit_match", "ANY_OTHER_ALLY"),
    ("GradoCh02_SlotCDuesselActive", "nonzero"):  _guard_cond("ch02_duessel_active"),
    ("GradoCh02_SlotCDuesselActive", "zero"):     _guard_cond("ch02_duessel_unavailable"),
    ("GradoCh02_SlotCIngridAlive", "nonzero"):    _unit_cond("unit_alive", "NPC-CH02-INGRID"),
    ("GradoCh02_SlotCIngridAlive", "zero"):       _unit_cond("unit_unavailable", "NPC-CH02-INGRID"),
    ("GradoCh02_SlotCPendingLegitimacy", "==1"):  _state_cond("GRADO_STATE_LEGITIMACY", 1, "choice_option"),
    ("GradoCh02_SlotCPendingLegitimacy", "==3"):  _state_cond("GRADO_STATE_LEGITIMACY", 3, "choice_option"),
    ("GradoCh02_SlotCPendingLegitimacy", "else"): _state_cond("GRADO_STATE_LEGITIMACY", 2, "choice_option"),
    ("GradoCh02_EnsureLegitimacyResolved", "==1"): _state_cond("GRADO_STATE_LEGITIMACY", 1),
    ("GradoCh02_EnsureLegitimacyResolved", "==3"): _state_cond("GRADO_STATE_LEGITIMACY", 3),
    ("GradoCh02_EnsureLegitimacyResolved", "else"): _state_cond("GRADO_STATE_LEGITIMACY", 2),
    ("GradoCh02_SlotCLegitimacy", "==1"):         _state_cond("GRADO_STATE_LEGITIMACY", 1),
    ("GradoCh02_SlotCLegitimacy", "==3"):         _state_cond("GRADO_STATE_LEGITIMACY", 3),
    ("GradoCh02_SlotCLegitimacy", "else"):        _state_cond("GRADO_STATE_LEGITIMACY", 2),
    ("GradoCh03_SlotCIsLocal", "nonzero"):        _state_cond("GRADO_STATE_LEGITIMACY", 3),
    ("GradoCh03_ApplyFactionSwitch", "slot7_nonzero"): _guard_cond("ch03_faction_switch"),
    ("GradoCh03_ApplyFactionSwitch", "nonzero"):  _guard_cond("ch03_kahn_alive"),
    ("GradoCh03_ApplyFactionSwitch", "zero"):     _guard_cond("ch03_kahn_fallen"),
    ("GradoCh03_SlotCWyvernsHigh", "nonzero"):    _guard_cond("ch03_wyverns_high"),
    ("GradoCh03_SlotCWyvernsHigh", "zero"):       _guard_cond("ch03_wyverns_low"),
    ("GradoCh04_SlotCEvacTier", "==2"):           _guard_cond("ch04_evac_high"),
    ("GradoCh04_SlotCEvacTier", "==1"):           _guard_cond("ch04_evac_mid"),
    ("GradoCh04_SlotCEvacTier", "else"):          _guard_cond("ch04_evac_zero"),
    ("GradoCh05_RecordClear", "nonzero"):         _flag_cond("GRADO_FLAG_CH05X_OPEN", True),
    ("GradoCh05_RecordClear", "zero"):            _flag_cond("GRADO_FLAG_CH05X_OPEN", False),
    ("GradoCh06_SlotCFranzAlive", "nonzero"):     _unit_cond("unit_alive", "CHAR-FRANZ"),
    ("GradoCh06_SlotCFranzAlive", "zero"):        _unit_cond("unit_unavailable", "CHAR-FRANZ"),
    ("GradoCh06_SlotCPendingRenais", "==1"):      _state_cond("GRADO_STATE_RENAIS", 1, "choice_option"),
    ("GradoCh06_SlotCPendingRenais", "==3"):      _state_cond("GRADO_STATE_RENAIS", 3, "choice_option"),
    ("GradoCh06_SlotCPendingRenais", "else"):     _state_cond("GRADO_STATE_RENAIS", 2, "choice_option"),
    ("GradoCh06_EnsureRenaisResolved", "==1"):    _state_cond("GRADO_STATE_RENAIS", 1),
    ("GradoCh06_EnsureRenaisResolved", "==3"):    _state_cond("GRADO_STATE_RENAIS", 3),
    ("GradoCh06_EnsureRenaisResolved", "else"):   _state_cond("GRADO_STATE_RENAIS", 2),
    ("GradoCh07_SlotCCormagActive", "nonzero"):   _guard_cond("ch07_cormag_active"),
    ("GradoCh07_SlotCCormagActive", "zero"):      _guard_cond("ch07_cormag_unavailable"),
    ("GradoCh07_TryRecruitFalk", "nonzero"):      _unit_cond("unit_match", "CHAR-CORMAG"),
    ("GradoCh07_TryRecruitFalk", "zero"):         _unit_cond("unit_match", "ANY_OTHER_ALLY"),
    ("GradoCh07_SlotCCormagRetired", "nonzero"):  _flag_cond("GRADO_STATE_RETREAT_CORMAG", True),
    ("GradoCh07_SlotCCormagRetired", "zero"):     _flag_cond("GRADO_STATE_RETREAT_CORMAG", False),
    ("GradoCh07_PrepareEnding", "nonzero"):       _guard_cond("ch07_guard_kept"),
    ("GradoCh07_PrepareEnding", "zero"):          _guard_cond("ch07_guard_low"),
    ("GradoCh08_SlotCHalricAlive", "nonzero"):    _unit_cond("unit_alive", "CHAR-HALRIC"),
    ("GradoCh08_SlotCHalricAlive", "zero"):       _unit_cond("unit_unavailable", "CHAR-HALRIC"),
    ("GradoCh08_SlotCPendingSaltroad", "==1"):    _state_cond("GRADO_STATE_SALTROAD", 1, "choice_option"),
    ("GradoCh08_SlotCPendingSaltroad", "==3"):    _state_cond("GRADO_STATE_SALTROAD", 3, "choice_option"),
    ("GradoCh08_SlotCPendingSaltroad", "else"):   _state_cond("GRADO_STATE_SALTROAD", 2, "choice_option"),
    ("GradoCh08_EnsureSaltroadResolved", "==1"):  _state_cond("GRADO_STATE_SALTROAD", 1),
    ("GradoCh08_EnsureSaltroadResolved", "==3"):  _state_cond("GRADO_STATE_SALTROAD", 3),
    ("GradoCh08_EnsureSaltroadResolved", "else"): _state_cond("GRADO_STATE_SALTROAD", 2),
    ("GradoCh10_SlotCAliveWitnesses", "nonzero"): _guard_cond("ch10_witnesses_alive"),
    ("GradoCh10_SlotCAliveWitnesses", "zero"):    _guard_cond("ch10_witnesses_lost"),
    ("GradoCh10_SlotCPendingTruth", "==1"):       _state_cond("GRADO_STATE_TRUTH", 1, "choice_option"),
    ("GradoCh10_SlotCPendingTruth", "==3"):       _state_cond("GRADO_STATE_TRUTH", 3, "choice_option"),
    ("GradoCh10_SlotCPendingTruth", "else"):      _state_cond("GRADO_STATE_TRUTH", 2, "choice_option"),
    ("GradoCh10_ReadCommittedTruth", "==1"):      _state_cond("GRADO_STATE_TRUTH", 1),
    ("GradoCh10_ReadCommittedTruth", "==3"):      _state_cond("GRADO_STATE_TRUTH", 3),
    ("GradoCh10_ReadCommittedTruth", "else"):     _state_cond("GRADO_STATE_TRUTH", 2),
    ("GradoCh11_ClaimPostPrepSubsidy", "nonzero"): _state_cond("GRADO_STATE_RENAIS", 1),
    ("GradoCh11_SlotCPendingRation", "==1"):      _state_cond("GRADO_STATE_RATION", 1, "choice_option"),
    ("GradoCh11_SlotCPendingRation", "==2"):      _state_cond("GRADO_STATE_RATION", 2, "choice_option"),
    ("GradoCh11_SlotCPendingRation", "else"):     _state_cond("GRADO_STATE_RATION", 3, "choice_option"),
    ("GradoCh11_ReadCommittedRation", "==1"):     _state_cond("GRADO_STATE_RATION", 1),
    ("GradoCh11_ReadCommittedRation", "==2"):     _state_cond("GRADO_STATE_RATION", 2),
    ("GradoCh11_ReadCommittedRation", "else"):    _state_cond("GRADO_STATE_RATION", 3),
    ("GradoCh13_CheckCormagRetired", "zero"):     _flag_cond("GRADO_STATE_RETREAT_CORMAG", False),
    ("GradoCh13_CheckCormagRetired", "nonzero"):  _flag_cond("GRADO_STATE_RETREAT_CORMAG", True),
    ("GradoCh13_ReadPending", "==1"):             _state_cond("GRADO_STATE_WYVERN", 1, "choice_option"),
    ("GradoCh13_ReadPending", "==2"):             _state_cond("GRADO_STATE_WYVERN", 2, "choice_option"),
    ("GradoCh13_ReadPending", "else"):            _state_cond("GRADO_STATE_WYVERN", 3, "choice_option"),
    ("GradoCh13_ReadCommitted", "==1"):           _state_cond("GRADO_STATE_WYVERN", 1),
    ("GradoCh13_ReadCommitted", "==2"):           _state_cond("GRADO_STATE_WYVERN", 2),
    ("GradoCh13_ReadCommitted", "else"):          _state_cond("GRADO_STATE_WYVERN", 3),
    ("GradoCh14_ReadPending", "==1"):             _state_cond("GRADO_STATE_VILLAGE", 1, "choice_option"),
    ("GradoCh14_ReadPending", "==2"):             _state_cond("GRADO_STATE_VILLAGE", 2, "choice_option"),
    ("GradoCh14_ReadPending", "else"):            _state_cond("GRADO_STATE_VILLAGE", 3, "choice_option"),
    ("GradoCh14_ReadCommitted", "==1"):           _state_cond("GRADO_STATE_VILLAGE", 1),
    ("GradoCh14_ReadCommitted", "==2"):           _state_cond("GRADO_STATE_VILLAGE", 2),
    ("GradoCh14_ReadCommitted", "else"):          _state_cond("GRADO_STATE_VILLAGE", 3),
    ("GradoCh15_CheckNatRet", "zero"):            _flag_cond("GRADO_STATE_RETREAT_NATASHA", False),
    ("GradoCh15_CheckNatRet", "nonzero"):         _flag_cond("GRADO_STATE_RETREAT_NATASHA", True),
    ("GradoCh15_ReadPendingMed", "==1"):          _state_cond("GRADO_STATE_RAUSTEN_MED", 1, "choice_option"),
    ("GradoCh15_ReadPendingMed", "==3"):          _state_cond("GRADO_STATE_RAUSTEN_MED", 3, "choice_option"),
    ("GradoCh15_ReadPendingMed", "else"):         _state_cond("GRADO_STATE_RAUSTEN_MED", 2, "choice_option"),
    ("GradoCh15_ReadCommittedMed", "==1"):        _state_cond("GRADO_STATE_RAUSTEN_MED", 1),
    ("GradoCh15_ReadCommittedMed", "==3"):        _state_cond("GRADO_STATE_RAUSTEN_MED", 3),
    ("GradoCh15_ReadCommittedMed", "else"):       _state_cond("GRADO_STATE_RAUSTEN_MED", 2),
    ("GradoCh15_CheckKnollRet", "zero"):          _flag_cond("GRADO_STATE_RETREAT_KNOLL", False),
    ("GradoCh15_CheckKnollRet", "nonzero"):       _flag_cond("GRADO_STATE_RETREAT_KNOLL", True),
    ("GradoCh15_ReadPendingData", "==1"):         _state_cond("GRADO_STATE_RAUSTEN_DATA", 1, "choice_option"),
    ("GradoCh15_ReadPendingData", "==3"):         _state_cond("GRADO_STATE_RAUSTEN_DATA", 3, "choice_option"),
    ("GradoCh15_ReadPendingData", "else"):        _state_cond("GRADO_STATE_RAUSTEN_DATA", 2, "choice_option"),
    ("GradoCh15_ReadCommittedData", "==1"):       _state_cond("GRADO_STATE_RAUSTEN_DATA", 1),
    ("GradoCh15_ReadCommittedData", "==3"):       _state_cond("GRADO_STATE_RAUSTEN_DATA", 3),
    ("GradoCh15_ReadCommittedData", "else"):      _state_cond("GRADO_STATE_RAUSTEN_DATA", 2),
    ("GradoCh16_ClaimOpeningBonus", "nonzero"):   _state_cond("GRADO_STATE_WYVERN", 1),
    ("GradoCh18_StartCaptureMenu", "nonzero"):    _guard_cond("ch18_roderich_captured"),
    ("GradoCh18_StartCaptureMenu", "zero"):       _guard_cond("ch18_roderich_continue"),
    ("GradoCh18_ShouldLundFailEscape", "nonzero"): _guard_cond("ch18_lund_abandoned"),
    ("GradoCh18_LundAreaHook", "==1"):            _guard_cond("ch18_lund_abandoned"),
    ("GradoCh18_LundAreaHook", "else"):           _guard_cond("ch18_lund_escaped"),
    ("GradoCh18_ReadPending", "==1"):             _state_cond("GRADO_STATE_DIRECTION", 1, "choice_option"),
    ("GradoCh18_ReadPending", "==2"):             _state_cond("GRADO_STATE_DIRECTION", 2, "choice_option"),
    ("GradoCh18_ReadPending", "==3"):             _state_cond("GRADO_STATE_DIRECTION", 3, "choice_option"),
    ("GradoCh18_ReadPending", "else"):            _state_cond("GRADO_STATE_DIRECTION", 4, "choice_option"),
    ("GradoCh18_ReadCommitted", "==1"):           _state_cond("GRADO_STATE_DIRECTION", 1),
    ("GradoCh18_ReadCommitted", "==2"):           _state_cond("GRADO_STATE_DIRECTION", 2),
    ("GradoCh18_ReadCommitted", "==3"):           _state_cond("GRADO_STATE_DIRECTION", 3),
    ("GradoCh18_ReadCommitted", "else"):          _state_cond("GRADO_STATE_DIRECTION", 4),
    ("GradoCh18x_Prep1", "==1"):                  _guard_cond("ch18x_duessel_present"),
    ("GradoCh18x_Prep1", "else"):                 _guard_cond("ch18x_duessel_absent"),
    ("GradoCh18x_Prep2", "==1"):                  _guard_cond("ch18x_knoll_present"),
    ("GradoCh18x_Prep2", "else"):                 _guard_cond("ch18x_knoll_absent"),
    ("GradoCh18x_Prep3", "==1"):                  _guard_cond("ch18x_cormag_present"),
    ("GradoCh18x_Prep3", "else"):                 _guard_cond("ch18x_cormag_absent"),
    ("GradoCh18x_Prep4", "==1"):                  _guard_cond("ch18x_natasha_present"),
    ("GradoCh18x_Prep4", "else"):                 _guard_cond("ch18x_natasha_absent"),
    ("GradoChFinal_ReadTransition", "==1"):       _guard_cond("chfinal_transition_smooth"),
    ("GradoChFinal_ReadTransition", "==2"):       _guard_cond("chfinal_transition_mixed"),
    ("GradoChFinal_ReadTransition", "==3"):       _guard_cond("chfinal_transition_conflict"),
    ("GradoChFinal_ReadRoderich", "==1"):         _guard_cond("chfinal_roderich_killed"),
    ("GradoChFinal_ReadRoderich", "==2"):         _guard_cond("chfinal_roderich_captured"),
    ("GradoChFinal_ReadRoderich", "==3"):         _guard_cond("chfinal_roderich_exiled"),
    ("GradoChFinal_ReadLund", "==1"):             _guard_cond("chfinal_lund_exposed"),
    ("GradoChFinal_ReadLund", "==2"):             _guard_cond("chfinal_lund_escaped"),
    ("GradoChFinal_ReadLund", "==3"):             _guard_cond("chfinal_lund_abandoned"),
}

SECTION_ORDER: tuple[str, ...] = (
    "wm_prologue",
    "opening",
    "mid_events",
    "choices",
    "battle_defeat",
    "ending",
    "national_endings",
    "character_epilogues",
)

SECTION_TITLES: dict[str, dict[str, str]] = {
    "wm_prologue": {
        "zh-Hans": "序幕：世界地图开篇旁白",
        "en": "Prologue: World Map Opening",
        "ja": "プロローグ：ワールドマップ導入",
    },
    "opening": {
        "zh-Hans": "开场剧情与对话",
        "en": "Opening Story & Dialogue",
        "ja": "オープニング会話・導入",
    },
    "mid_events": {
        "zh-Hans": "战斗中事件、对话、访问与触发剧情",
        "en": "Mid-Chapter Events, Talks, Visits & Triggers",
        "ja": "章中イベント・会話・訪問・発生台詞",
    },
    "choices": {
        "zh-Hans": "本章重大抉择、确认文本与分支反响",
        "en": "Strategic Choices, Confirmations & Outcomes",
        "ja": "重大選択・確認テキスト・分岐反応",
    },
    "battle_defeat": {
        "zh-Hans": "战斗交锋、Boss 击破、撤退、阵亡与 Game Over 台词",
        "en": "Battle, Boss Defeat, Retreat, Death & Game Over Quotes",
        "ja": "戦闘前会話・ボス撃破・離脱・戦死・ゲームオーバー台詞",
    },
    "ending": {
        "zh-Hans": "过关剧情与战后过渡",
        "en": "Chapter Clear & Post-Battle Transition",
        "ja": "章クリア後会話・幕間ナレーション",
    },
    "national_endings": {
        "zh-Hans": "国家结局全文（4 大路线与共通终章条款）",
        "en": "National Endings (4 Parallel Routes & Shared Clauses)",
        "ja": "国家エンディング全文（4ルート・共通後日談）",
    },
    "character_epilogues": {
        "zh-Hans": "角色后日谈全文（个人结局与双人结局）",
        "en": "Character Epilogues (Solo & Paired Endings)",
        "ja": "キャラクター後日談全文（個人ED・ペアED）",
    },
}

NATIONAL_ENDING_SUBGROUPS: tuple[tuple[str, str | None, dict[str, str]], ...] = (
    (
        "SCN-ENDING-CENTRAL-",
        "CHOICE-CH18-DIR-CENTRAL-LABEL",
        {"zh-Hans": "中央路线", "en": "Central Route", "ja": "中央ルート"},
    ),
    (
        "SCN-ENDING-AUTONOMY-",
        "CHOICE-CH18-DIR-AUTONOMY-LABEL",
        {"zh-Hans": "自治路线", "en": "Autonomy Route", "ja": "自治ルート"},
    ),
    (
        "SCN-ENDING-FOREIGN-",
        "CHOICE-CH18-DIR-FOREIGN-LABEL",
        {"zh-Hans": "周边协约路线", "en": "Foreign Compact Route", "ja": "周辺協約ルート"},
    ),
    (
        "SCN-ENDING-RECKONING-",
        "CHOICE-CH18-DIR-RECKONING-LABEL",
        {"zh-Hans": "真相清算路线", "en": "Reckoning Route", "ja": "真相清算ルート"},
    ),
    (
        "SCN-ENDING-",
        None,
        {"zh-Hans": "全路线共通终章条款", "en": "Shared Epilogue Clauses (All Routes)", "ja": "全ルート共通エピローグ条項"},
    ),
)

KIND_BADGES: dict[str, dict[str, str]] = {
    "scene":          {"zh-Hans": "剧情", "en": "Scene", "ja": "イベント"},
    "branch":         {"zh-Hans": "条件分支", "en": "Branch", "ja": "分岐"},
    "choice_label":   {"zh-Hans": "选项标签", "en": "Choice Option", "ja": "選択肢"},
    "choice_confirm": {"zh-Hans": "选项确认", "en": "Choice Confirm", "ja": "選択確認"},
    "ui_notice":      {"zh-Hans": "系统提示", "en": "Notice", "ja": "システム通知"},
    "ending":         {"zh-Hans": "结局文本", "en": "Ending", "ja": "エンディング"},
}

STORY_LABELS: dict[str, dict[str, str]] = {
    "zh-Hans": {
        "toc": "本页目录",
        "stats_bar": "共 **{total}** 段源码文本（含主线与条件分支）",
        "cond_label": "条件",
        "and_join": " 且 ",
        "or_join": " 或 ",
        "unit_match": "交战/触发角色：{name}",
        "unit_alive": "{name} 存活",
        "unit_defeated": "{name} 阵亡时",
        "unit_unavailable": "{name} 不在场（已阵亡或隐退）",
        "choice_opt": "选择「{opt}」时",
        "solo_endings": "个人结局（`END-SOLO-*`）",
        "paired_endings": "双人结局（`END-PAIR-*`）",
        "colon": "：",
    },
    "en": {
        "toc": "Contents",
        "stats_bar": "**{total}** source script segments (including conditional branches)",
        "cond_label": "Condition",
        "and_join": " AND ",
        "or_join": " OR ",
        "unit_match": "Triggered by {name}",
        "unit_alive": "{name} alive",
        "unit_defeated": "When {name} is defeated",
        "unit_unavailable": "{name} unavailable (fallen or retired)",
        "choice_opt": "Option \"{opt}\"",
        "solo_endings": "Solo Endings (`END-SOLO-*`)",
        "paired_endings": "Paired Endings (`END-PAIR-*`)",
        "colon": ":",
    },
    "ja": {
        "toc": "目次",
        "stats_bar": "全 **{total}** 件のソース収録テキスト（条件分岐を含む）",
        "cond_label": "条件",
        "and_join": " かつ ",
        "or_join": " または ",
        "unit_match": "交戦・発生ユニット：{name}",
        "unit_alive": "{name}が生存",
        "unit_defeated": "{name}撃破時",
        "unit_unavailable": "{name}が不在（戦死または離脱）",
        "choice_opt": "選択肢「{opt}」",
        "solo_endings": "個人エンディング（`END-SOLO-*`）",
        "paired_endings": "ペアエンディング（`END-PAIR-*`）",
        "colon": "：",
    },
}


@dataclass(frozen=True)
class ScriptTurn:
    speaker_id: str | None
    speaker_name: str | None
    paragraphs: tuple[str, ...]


@dataclass(frozen=True)
class OccurrenceGuard:
    conjunction: tuple[dict[str, Any], ...]
    complete: bool


@dataclass(frozen=True)
class ChapterCContext:
    opening_order: dict[str, int]
    ending_order: dict[str, int]
    c_line_order: dict[str, int]
    battle_talk_macros: frozenset[str]
    live_guards: dict[str, list[OccurrenceGuard]]


def chapter_key_to_binding_chapter(ch_key: str) -> str:
    """Convert wiki chapter key (e.g. ``CH00``, ``CH05X``, ``CHFINAL``) to bindings chapter (``CH-00``, ...)."""
    if not ch_key.startswith("CH"):
        raise ValueError(f"Unexpected chapter key: {ch_key!r}")
    return f"CH-{ch_key[2:]}"


def chapter_story_segments(g: data_loader.GradoGameData, ch_key: str) -> list[dict[str, Any]]:
    """Return every story/dialogue/choice/notice/ending segment bound to ``ch_key``."""
    binding_ch = chapter_key_to_binding_chapter(ch_key)
    return [
        seg
        for seg in g.resolver.bindings["segments"]
        if seg.get("chapter") == binding_ch and seg.get("kind") not in STORY_EXCLUDED_KINDS
    ]


def resolve_speaker_name(g: data_loader.GradoGameData, speaker_id: str, locale: str) -> str:
    """Resolve a bindings speaker ID (``CHAR-*``, ``BOSS-*``, ``NPC-*``, etc.) into localized text."""
    if speaker_id in GENERIC_SPEAKER_NAMES:
        return GENERIC_SPEAKER_NAMES[speaker_id][locale]
    ui_seg = f"UI-NAME-{speaker_id}"
    if ui_seg in g.resolver.grado_catalogs[locale]:
        name = data_loader.clean_fe8_text(g.resolver.grado_catalogs[locale][ui_seg], locale)
        if name:
            return name
    if speaker_id.startswith("CHAR-"):
        slug = speaker_id[5:]
        pc = g.playable_by_slug.get(slug)
        if pc is not None:
            return pc.names[locale]
    return speaker_id


def unmapped_speakers(g: data_loader.GradoGameData) -> list[tuple[str, str]]:
    """Return any ``(locale, speaker_id)`` pairs that failed to resolve to a human-readable name."""
    missing: list[tuple[str, str]] = []
    for spk in g.resolver.bindings.get("speakers", {}):
        for loc in wiki_slugs.GRADO_LOCALES:
            if resolve_speaker_name(g, spk, loc) == spk:
                missing.append((loc, spk))
    return missing


def _normalize_paragraph(chunks: list[str], locale: str) -> str:
    raw = "".join(chunks)
    if locale in ("zh-Hans", "ja"):
        # Collapse multi-space runs introduced by joining pauses, keep CJK crisp.
        raw = re.sub(r"[ \t]+", " ", raw).strip()
    else:
        raw = re.sub(r"[ \t]+", " ", raw).strip()
    return raw


def _match_inline_speaker_prefix(
    text: str,
    candidate_speakers: list[tuple[str, str]],
) -> tuple[str, str, str] | None:
    """Match a leading ``<Name>:`` / ``<Name>：`` against candidate ``(speaker_id, speaker_name)`` pairs."""
    for spk_id, spk_name in sorted(candidate_speakers, key=lambda pair: -len(pair[1])):
        if not spk_name:
            continue
        for sep in ("：", ":"):
            prefix = f"{spk_name}{sep}"
            if text.startswith(prefix):
                rest = text[len(prefix) :].lstrip()
                if rest:
                    return (spk_id, spk_name, rest)
    return None


def parse_fe8_script(
    raw: str,
    locale: str,
    bindings_speakers: dict[str, dict[str, Any]],
    seg_speakers: list[str],
    resolve_name: Callable[[str], str],
) -> list[ScriptTurn]:
    """Parse an FE8 dialogue/narration script string into structured speaker turns.

    Models FE8's active face slots (``OpenMidLeft``, ``OpenMidRight``, etc.),
    ``[LoadFace][FID_*]``, ``[Move*]``, ``[ClearFace]``, ``[BreakTalk]``,
    explicit ``[NL2][NL]`` paragraph breaks, and timing pauses (``[....]``..``[.......]``)
    without losing source words. Also detects explicit inline ``Name:`` / ``Name：``
    prefixes matching another loaded/declared speaker when two portraits are loaded
    consecutively before the first speaker speaks.
    """
    fid_to_speakers: dict[str, list[str]] = {}
    for spk, info in bindings_speakers.items():
        ft = info.get("fid_token")
        if ft:
            fid_to_speakers.setdefault(ft, []).append(spk)

    def _speaker_for_fid(fid_tok: str) -> str | None:
        cands = fid_to_speakers.get(fid_tok, [])
        if not cands:
            return None
        for spk in seg_speakers:
            if spk in cands:
                return spk
        return cands[0]

    nl_join = "" if locale in ("zh-Hans", "ja") else " "
    tokens = [tok for tok in re.split(r"(\[[^\]]+\])", raw) if tok]

    slot_faces: dict[str, str | None] = {}
    active_slot: str | None = None
    expect_fid = False

    turns: list[ScriptTurn] = []
    cur_speaker_id: str | None = None
    cur_paragraphs: list[str] = []
    cur_chunks: list[str] = []

    def _flush_paragraph() -> None:
        if not cur_chunks:
            return
        para = _normalize_paragraph(cur_chunks, locale)
        cur_chunks.clear()
        if para:
            cur_paragraphs.append(para)

    def _flush_turn() -> None:
        _flush_paragraph()
        if not cur_paragraphs:
            return
        effective_spk_id = cur_speaker_id
        effective_spk_name = resolve_name(effective_spk_id) if effective_spk_id else None
        deduped = list(cur_paragraphs)

        cand_ids: list[str] = []
        if effective_spk_id:
            cand_ids.append(effective_spk_id)
        for fid in slot_faces.values():
            if fid:
                spk = _speaker_for_fid(fid)
                if spk and spk not in cand_ids:
                    cand_ids.append(spk)
        for spk in seg_speakers:
            if spk not in ("NARRATION", "SYSTEM") and spk not in cand_ids:
                cand_ids.append(spk)

        if cand_ids:
            cand_pairs = [(sid, resolve_name(sid)) for sid in cand_ids]
            matched = _match_inline_speaker_prefix(deduped[0], cand_pairs)
            if matched is not None:
                effective_spk_id, effective_spk_name, deduped[0] = matched

        turns.append(ScriptTurn(effective_spk_id, effective_spk_name, tuple(deduped)))
        cur_paragraphs.clear()

    def _active_speaker() -> str | None:
        if active_slot is None:
            return None
        fid = slot_faces.get(active_slot)
        if not fid:
            return None
        return _speaker_for_fid(fid)

    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        i += 1
        if tok.startswith("[") and tok.endswith("]"):
            tag = tok[1:-1]
            if expect_fid:
                slot_key = active_slot or "__default__"
                new_spk = _speaker_for_fid(tag)
                if new_spk != cur_speaker_id:
                    # Flush previous turn BEFORE replacing slot_faces[slot_key] so the previous
                    # speaker's loaded portrait remains visible during inline-prefix attribution.
                    _flush_turn()
                    cur_speaker_id = new_spk
                slot_faces[slot_key] = tag
                if active_slot is None:
                    active_slot = slot_key
                expect_fid = False
                continue

            if tag == "LoadFace":
                _flush_paragraph()
                expect_fid = True
                continue

            if tag in OPEN_SLOT_TAGS:
                _flush_turn()
                active_slot = tag
                cur_speaker_id = _active_speaker()
                continue

            if tag in MOVE_SLOT_TO_OPEN:
                dest_slot = MOVE_SLOT_TO_OPEN[tag]
                _flush_turn()
                if active_slot is not None and active_slot != dest_slot:
                    # Mirror GBA FE8 TalkMoveFace: moving onto an occupied slot swaps portraits.
                    src_face = slot_faces.get(active_slot)
                    dst_face = slot_faces.get(dest_slot)
                    slot_faces[dest_slot] = src_face
                    slot_faces[active_slot] = dst_face
                active_slot = dest_slot
                cur_speaker_id = _active_speaker()
                continue

            if tag == "ClearFace":
                _flush_turn()
                if active_slot is not None:
                    slot_faces[active_slot] = None
                cur_speaker_id = None
                continue

            if tag in ("BreakTalk", "LoadOverworldFaces"):
                _flush_paragraph()
                continue

            if tag == "X":
                _flush_turn()
                continue

            if tag in ("NL2", "CR"):
                # Check for explicit paragraph break `[NL2][NL]` / `[CR][LF]` (used in World Map prologue narration)
                if i < n and tokens[i] in ("[NL]", "[LF]"):
                    i += 1
                    _flush_paragraph()
                elif cur_chunks and nl_join:
                    cur_chunks.append(nl_join)
                continue

            if tag in ("NL", "LF"):
                if cur_chunks and nl_join:
                    cur_chunks.append(nl_join)
                continue

            if tag == "A":
                # Mid-turn `[A]` followed by more text (possibly after non-slot expression tags like
                # `[OpenEyes]`) continues the same bubble; insert spacing in EN.
                if cur_chunks and nl_join:
                    j = i
                    while j < n and tokens[j].startswith("[") and tokens[j].endswith("]"):
                        nt = tokens[j][1:-1]
                        if (
                            nt in OPEN_SLOT_TAGS
                            or nt in MOVE_SLOT_TO_OPEN
                            or nt in ("LoadFace", "ClearFace", "BreakTalk", "LoadOverworldFaces", "X", "NL", "NL2", "LF", "CR")
                        ):
                            break
                        if nt in PRINTABLE_FE8_TOKENS:
                            cur_chunks.append(nl_join)
                            break
                        j += 1
                    else:
                        if j < n and not tokens[j].startswith("["):
                            cur_chunks.append(nl_join)
                continue

            if tag == "." or re.fullmatch(r"\.{4,7}", tag):
                # GBA FE8 pause control (0x04..0x07, 0x1F): timing wait only, no printed ellipsis.
                if locale == "en" and cur_chunks and i < n:
                    prev_ch = cur_chunks[-1][-1:]
                    nxt_tok = tokens[i]
                    if prev_ch.isalnum() and not nxt_tok.startswith("[") and nxt_tok[:1].isalnum():
                        cur_chunks.append(" ")
                continue

            if tag in PRINTABLE_FE8_TOKENS:
                cur_chunks.append(PRINTABLE_FE8_TOKENS[tag])
                continue

            # Ignore any other non-printing FE8 control tag (e.g. [OpenEyes], [ToggleSmile], [SendToBack])
            continue

        # Plain text chunk
        cur_chunks.append(tok)

    _flush_turn()
    return turns


def format_condition(
    g: data_loader.GradoGameData,
    cond: dict[str, Any] | None,
    locale: str,
) -> str | None:
    """Format a bindings segment condition into human-readable localized text."""
    if not cond:
        return None
    lbl = STORY_LABELS[locale]
    kind = cond.get("kind")

    if kind == "all_of":
        parts = [format_condition(g, p, locale) for p in cond.get("predicates", [])]
        parts = [p for p in parts if p]
        return lbl["and_join"].join(parts) if parts else None

    if kind == "any_of":
        parts = []
        for p in cond.get("predicates", []):
            rendered = format_condition(g, p, locale)
            if not rendered:
                continue
            if p.get("kind") == "all_of":
                rendered = f"({rendered})"
            parts.append(rendered)
        return lbl["or_join"].join(parts) if parts else None

    if kind in ("state_equals", "choice_option"):
        field = cond.get("field", "")
        value = cond.get("value")
        meta = STATE_FIELD_META.get(field)
        if meta is not None and value in meta[1]:
            state_title = meta[0][locale]
            opt_seg = meta[1][value]
            opt_label = g.resolver.text_segment(opt_seg, locale)
            if kind == "choice_option":
                return f"{lbl['choice_opt'].format(opt=opt_label)} (`{field} = {value}`)"
            opt_quoted = f"「{opt_label}」" if locale in ("zh-Hans", "ja") else f'"{opt_label}"'
            return f"{state_title} = {opt_quoted} (`{field} = {value}`)"
        return f"`{field} = {value}`"

    if kind in ("flag_set", "flag_clear"):
        field = cond.get("field", "")
        is_set = kind == "flag_set"
        fmeta = FLAG_LABELS.get(field)
        if fmeta is not None:
            flag_val = 1 if is_set else 0
            return f"{fmeta[is_set][locale]} (`{field} = {flag_val}`)"
        return f"`{field} = {1 if is_set else 0}`"

    if kind in ("unit_match", "unit_alive", "unit_defeated", "unit_unavailable"):
        unit = cond.get("unit", "")
        uname = resolve_speaker_name(g, unit, locale)
        return lbl[kind].format(name=uname)

    if kind == "event_guard":
        guard_id = cond.get("guard", "")
        gmeta = EVENT_GUARD_LABELS.get(guard_id)
        if gmeta is not None:
            code, label_map = gmeta
            return f"{label_map[locale]} (`{code}`)"
        return f"`{guard_id}`"

    return f"`{kind}`"


def _extract_battle_quote_guards(g: data_loader.GradoGameData) -> dict[str, list[OccurrenceGuard]]:
    """Parse ``providers/data_battlequotes.c`` to derive live attacker guards for boss battle quotes."""
    bq_path = g.repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c"
    if not bq_path.is_file():
        return {}
    clean = data_loader._strip_c_comments(bq_path.read_text(encoding="utf-8"))
    m = re.search(r"gBattleTalkList\[\]\s*=\s*\{", clean)
    if not m:
        return {}
    body, _ = data_loader._extract_balanced_braces(clean, m.end() - 1)

    pair_allies: dict[str, list[str]] = {}
    single_side: set[str] = set()
    idx = 0
    while idx < len(body):
        brace = body.find("{", idx)
        if brace < 0:
            break
        entry, idx = data_loader._extract_balanced_braces(body, brace)
        mm = re.search(r"\.msg\s*=\s*(GRADO_MSG_[A-Z0-9_]+)", entry)
        if not mm:
            continue
        mac = mm.group(1)
        pa = re.search(r"\.pidA\s*=\s*(GRADO_CHAR_\w+|CHARACTER_\w+)", entry)
        pb = re.search(r"\.pidB\s*=\s*(GRADO_CHAR_\w+|CHARACTER_\w+)", entry)
        if pa and pb:
            for sym in (pa.group(1), pb.group(1)):
                if sym.startswith("GRADO_CHAR_"):
                    slug = sym[len("GRADO_CHAR_") :]
                    if slug in g.playable_by_slug:
                        pair_allies.setdefault(mac, []).append(f"CHAR-{slug}")
        else:
            single_side.add(mac)

    guards: dict[str, list[OccurrenceGuard]] = {}
    for mac, allies in pair_allies.items():
        if allies:
            guards[mac] = [OccurrenceGuard((_unit_cond("unit_match", allies[0]),), True)]
    for mac in single_side:
        if mac not in guards:
            guards[mac] = [OccurrenceGuard((_unit_cond("unit_match", "ANY_OTHER_ALLY"),), True)]
    return guards


def _strip_c_comments_preserve_lines(text: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        s = match.group(0)
        return "".join("\n" if ch == "\n" else " " for ch in s)

    text = re.sub(r"/\*.*?\*/", _repl, text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _parse_grado_state_enum_constants(repo_root: Any) -> dict[str, int]:
    """Parse ``GRADO_* = <int>`` enum constants from ``include/grado_roster.h``."""
    roster_path = repo_root / "examples/restoration-of-grado/include/grado_roster.h"
    if not roster_path.is_file():
        return {}
    clean = data_loader._strip_c_comments(roster_path.read_text(encoding="utf-8"))
    out: dict[str, int] = {}
    for m in re.finditer(r"\b(GRADO_[A-Z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)", clean):
        out[m.group(1)] = int(m.group(2), 0)
    return out


def _extract_event_script_guards_from_body(
    body: str,
    out: dict[str, list[OccurrenceGuard]],
    enum_consts: dict[str, int],
) -> None:
    """Walk one GBA FE8 EventScr body and record ALL enclosing guards per ``TEXTSHOW`` occurrence.

    Records every ``TEXTSHOW`` occurrence (including unconditional or partially-unmapped paths)
    so alternative trigger paths are combined faithfully with OR rather than falsely treating
    one call site's guard as a global prerequisite.
    """
    cmd_pat = re.compile(
        r"\b(ASMC|CHECK_EVBIT|SVAL|BEQ|BNE|GOTO|LABEL|TEXTSHOW|GRADO_END_3WAY)\s*\(([^)]*)\)"
    )

    last_asmc: str | None = None
    last_slot1: int | None = None
    # Active guard stack entries: (end_label, asmc_fn, sense)
    active_guards: list[tuple[int, str, str]] = []
    pending_else: dict[int, tuple[str, str]] = {}
    seen_labels: set[int] = set()
    just_goto_label: int | None = None

    def _parse_int(tok: str) -> int | None:
        tok = tok.strip()
        if tok in enum_consts:
            return enum_consts[tok]
        try:
            return int(tok, 0)
        except ValueError:
            return None

    for m in cmd_pat.finditer(body):
        op = m.group(1)
        args = [a.strip() for a in m.group(2).split(",")]

        if op == "GRADO_END_3WAY" and len(args) >= 4:
            fn_name = args[0]
            for val_idx, mac in enumerate(args[1:4], 1):
                if mac.startswith("GRADO_MSG_"):
                    cond = LIVE_C_GUARD_MAP.get((fn_name, f"=={val_idx}"))
                    if cond is not None:
                        out.setdefault(mac, []).append(OccurrenceGuard((cond,), True))
                    else:
                        out.setdefault(mac, []).append(OccurrenceGuard((), False))
            just_goto_label = None
            continue

        if op == "ASMC" and args:
            fn_name = args[0]
            if fn_name in _VISUAL_ASMC_HELPERS:
                last_asmc = None
                last_slot1 = None
            else:
                last_asmc = fn_name
                last_slot1 = None
            just_goto_label = None
            continue

        if op == "CHECK_EVBIT":
            last_asmc = None
            last_slot1 = None
            just_goto_label = None
            continue

        if op == "SVAL" and len(args) >= 2:
            if args[0] == "EVT_SLOT_1":
                last_slot1 = _parse_int(args[1])
            just_goto_label = None
            continue

        if op in ("BEQ", "BNE") and len(args) >= 3:
            lbl = _parse_int(args[0])
            lhs, rhs = args[1], args[2]
            # Ignore backward jumps (e.g. Yes/No confirmation retry loops back to an earlier LABEL).
            if lbl is not None and lbl not in seen_labels:
                if lhs == "EVT_SLOT_C" and rhs == "EVT_SLOT_0":
                    if last_asmc is not None:
                        sense = "nonzero" if op == "BEQ" else "zero"
                        else_sense = "zero" if op == "BEQ" else "nonzero"
                        active_guards.append((lbl, last_asmc, sense))
                        pending_else[lbl] = (last_asmc, else_sense)
                elif lhs == "EVT_SLOT_7" and rhs == "EVT_SLOT_0" and op == "BEQ":
                    if last_asmc is not None:
                        active_guards.append((lbl, last_asmc, "slot7_nonzero"))
                elif lhs == "EVT_SLOT_8" and rhs == "EVT_SLOT_0":
                    active_guards.append((lbl, last_asmc or "__slot8__", "slot8_guard"))
                elif lhs == "EVT_SLOT_C" and rhs == "EVT_SLOT_1" and last_slot1 is not None:
                    if last_asmc is not None:
                        # In an `else if (x == k)` chain for the same ASMC, replace the temporary
                        # outer `(fn, "else")` guard with the specific `==k` comparison.
                        if active_guards and active_guards[-1][1] == last_asmc and active_guards[-1][2] == "else":
                            active_guards.pop()
                        if op == "BNE":
                            active_guards.append((lbl, last_asmc, f"=={last_slot1}"))
                            pending_else[lbl] = (last_asmc, "else")
                        else:
                            active_guards.append((lbl, last_asmc, "else"))
                            pending_else[lbl] = (last_asmc, f"=={last_slot1}")
            just_goto_label = None
            continue

        if op == "GOTO" and args:
            just_goto_label = _parse_int(args[0])
            if active_guards:
                active_guards.pop()
            continue

        if op == "LABEL" and args:
            lbl = _parse_int(args[0])
            if lbl is not None:
                seen_labels.add(lbl)
                active_guards = [g for g in active_guards if g[0] != lbl]
                if lbl in pending_else and just_goto_label is not None and just_goto_label not in seen_labels:
                    fn_name, else_sense = pending_else.pop(lbl)
                    # Entering an else/else-if target skipped the preceding branch body, so
                    # EVT_SLOT_C still holds `fn_name`'s return value for chained comparisons.
                    last_asmc = fn_name
                    active_guards.append((just_goto_label, fn_name, else_sense))
                else:
                    pending_else.pop(lbl, None)
            just_goto_label = None
            continue

        if op == "TEXTSHOW" and args:
            mac = args[0]
            if mac.startswith("GRADO_MSG_"):
                # If an outer `(fn, "nonzero")` guard is refined by an inner value-comparison guard
                # for the exact same `fn` (e.g. Prep1..4 / LundAreaHook returning 0 to skip, 1/2 to branch),
                # the inner guard strictly implies `nonzero`.
                refined_fns = {
                    fn_name
                    for _end_lbl, fn_name, sense in active_guards
                    if sense != "nonzero"
                }
                conj: list[dict[str, Any]] = []
                seen_keys: set[tuple[Any, ...]] = set()
                complete = True
                for _end_lbl, fn_name, sense in active_guards:
                    if sense == "nonzero" and fn_name in refined_fns:
                        continue
                    cond = LIVE_C_GUARD_MAP.get((fn_name, sense))
                    if cond is None:
                        complete = False
                    else:
                        pkey = _predicate_key(cond)
                        if pkey not in seen_keys:
                            seen_keys.add(pkey)
                            conj.append(cond)
                out.setdefault(mac, []).append(OccurrenceGuard(tuple(conj), complete))
            just_goto_label = None


def _extract_chfinal_direction_macro_guards(
    clean_c: str,
    out: dict[str, list[OccurrenceGuard]],
    enum_consts: dict[str, int],
) -> None:
    """Expand ``GRADO_DEFINE_NATIONAL_ENDING_SCRIPT(fnName, DIR)`` in ``chfinal_events.c`` for live 3-way guards."""
    macro_m = re.search(
        r"#define\s+GRADO_DEFINE_NATIONAL_ENDING_SCRIPT\([^)]*\)\s*(.*?)\n\s*\n",
        clean_c,
        re.S,
    )
    if not macro_m:
        return
    template = macro_m.group(1).replace("\\\n", "\n")
    dirs = re.findall(
        r"\bGRADO_DEFINE_NATIONAL_ENDING_SCRIPT\s*\(\s*\w+\s*,\s*([A-Z0-9_]+)\s*\)",
        clean_c,
    )
    for d in dirs:
        if d == "DIR":
            continue
        expanded = template.replace("##DIR##", d)
        _extract_event_script_guards_from_body(expanded, out, enum_consts)


def _analyze_chapter_c_scripts(
    g: data_loader.GradoGameData,
    ch: data_loader.ChapterData,
    battle_guards: dict[str, list[OccurrenceGuard]],
) -> ChapterCContext:
    """Parse ``src/<ch.event_file>`` for live Opening/Ending playback order and event guards."""
    c_path = g.repo_root / "examples/restoration-of-grado/src" / ch.event_file
    battle_talk_macros = frozenset(battle_guards.keys())
    if not c_path.is_file():
        return ChapterCContext({}, {}, {}, battle_talk_macros, {k: list(v) for k, v in battle_guards.items()})

    raw_c = c_path.read_text(encoding="utf-8")
    clean_c = _strip_c_comments_preserve_lines(raw_c)
    enum_consts = _parse_grado_state_enum_constants(g.repo_root)

    c_line_order: dict[str, int] = {}
    c_last_line: dict[str, int] = {}
    for lineno, line in enumerate(clean_c.splitlines(), 1):
        for m in re.finditer(r"\b(GRADO_MSG_[A-Z0-9_]+)\b", line):
            mac = m.group(1)
            if mac not in c_line_order:
                c_line_order[mac] = lineno
            c_last_line[mac] = lineno
    for mac, last_ln in c_last_line.items():
        if mac.endswith("_PART3") and "_TALK_" in mac:
            c_line_order[mac] = last_ln

    scripts_by_name: dict[str, str] = {}
    scr_pat = re.compile(
        r"(?:static\s+)?(?:const\s+)?(?:CONST_DATA\s+)?Event(?:List)?Scr\s+(?:CONST_DATA\s+)?(\w+)\[\]\s*=\s*\{"
    )
    for m in scr_pat.finditer(clean_c):
        sym = m.group(1)
        body, _ = data_loader._extract_balanced_braces(clean_c, m.end() - 1)
        scripts_by_name[sym] = body

    beg_sym: str | None = None
    end_sym: str | None = None
    mid_event_scripts: set[str] = set()
    grp_m = re.search(r"struct\s+ChapterEventGroup\s+(?:CONST_DATA\s+)?\w+\s*=\s*\{", clean_c)
    if grp_m:
        grp_body, _ = data_loader._extract_balanced_braces(clean_c, grp_m.end() - 1)
        bm = re.search(r"\.beginningSceneEvents\s*=\s*(\w+)", grp_body)
        em = re.search(r"\.endingSceneEvents\s*=\s*(\w+)", grp_body)
        if bm:
            beg_sym = bm.group(1)
        if em:
            end_sym = em.group(1)
        # Identify scripts registered on turn/character/location/misc event tables so catch-up
        # CALLs from Ending (e.g. Ch.16 Turn4Quake) do not misplace mid-chapter events into Ending.
        for tbl_field in ("turnBasedEvents", "characterBasedEvents", "locationBasedEvents", "miscBasedEvents"):
            tm_tbl = re.search(rf"\.{tbl_field}\s*=\s*(\w+)", grp_body)
            if tm_tbl and tm_tbl.group(1) in scripts_by_name:
                tbl_body = scripts_by_name[tm_tbl.group(1)]
                for ev_ref in re.findall(r"\b(EventScr_\w+)\b", tbl_body):
                    if ev_ref not in (beg_sym, end_sym):
                        mid_event_scripts.add(ev_ref)

    def _collect_script_macros(sym: str | None, visited: set[str] | None = None) -> dict[str, int]:
        if not sym or sym not in scripts_by_name:
            return {}
        if visited is None:
            visited = set()
        if sym in visited:
            return {}
        visited.add(sym)
        ordered: dict[str, int] = {}
        body = scripts_by_name[sym]
        for tm in re.finditer(r"\b(?:CALL\s*\(\s*(\w+)\s*\)|(GRADO_MSG_[A-Z0-9_]+))", body):
            called, mac = tm.group(1), tm.group(2)
            if mac:
                if mac not in ordered:
                    ordered[mac] = len(ordered)
            elif called and called in scripts_by_name and called not in mid_event_scripts:
                for sub_mac in _collect_script_macros(called, visited):
                    if sub_mac not in ordered:
                        ordered[sub_mac] = len(ordered)
        return ordered

    opening_order = _collect_script_macros(beg_sym)
    ending_order = _collect_script_macros(end_sym)

    live_guards: dict[str, list[OccurrenceGuard]] = {k: list(v) for k, v in battle_guards.items()}
    for body in scripts_by_name.values():
        _extract_event_script_guards_from_body(body, live_guards, enum_consts)
    if ch.key == "CHFINAL":
        _extract_chfinal_direction_macro_guards(clean_c, live_guards, enum_consts)

    return ChapterCContext(
        opening_order=opening_order,
        ending_order=ending_order,
        c_line_order=c_line_order,
        battle_talk_macros=battle_talk_macros,
        live_guards=live_guards,
    )


def _flatten_predicates(cond: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not cond:
        return []
    if cond.get("kind") == "all_of":
        out: list[dict[str, Any]] = []
        for p in cond.get("predicates", []):
            out.extend(_flatten_predicates(p))
        return out
    return [cond]


def _predicate_key(pred: dict[str, Any]) -> tuple[Any, ...]:
    kind = pred.get("kind")
    if kind in ("state_equals", "choice_option"):
        return ("state", pred.get("field"), pred.get("value"))
    if kind in ("flag_set", "flag_clear"):
        return (kind, pred.get("field"))
    if kind in ("unit_match", "unit_alive", "unit_defeated", "unit_unavailable"):
        return (kind, pred.get("unit"))
    if kind == "event_guard":
        return (kind, pred.get("guard"))
    if kind in ("all_of", "any_of"):
        return (kind, tuple(_predicate_key(p) for p in pred.get("predicates", [])))
    return (kind, pred.get("field"), pred.get("value"), pred.get("unit"))


def _make_conjunction(preds: list[dict[str, Any]]) -> dict[str, Any] | None:
    deduped: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for p in preds:
        key = _predicate_key(p)
        if key not in seen:
            seen.add(key)
            deduped.append(p)
    if not deduped:
        return None
    if len(deduped) == 1:
        return deduped[0]
    return {"kind": "all_of", "predicates": deduped}


def effective_condition(
    seg: dict[str, Any],
    ctx: ChapterCContext,
) -> dict[str, Any] | None:
    """Return the combined condition for ``seg`` from ``bindings.json`` plus live C event/battle guards.

    Preserves all enclosing predicates for every occurrence as a conjunction, and combines
    distinct completely-mapped trigger paths with ``any_of`` (OR). If any live occurrence is
    unconditional or guarded by an unmapped condition, incomplete inferred C guards are omitted
    rather than publishing one call site's prerequisite as a false global requirement.
    """
    base_preds = _flatten_predicates(seg.get("condition"))
    sid = seg["segment_id"]
    if not base_preds and sid in CHOICE_LABEL_TO_STATE:
        field, val = CHOICE_LABEL_TO_STATE[sid]
        base_preds = [_state_cond(field, val, "choice_option")]

    occurrences = ctx.live_guards.get(seg["macro"], [])
    if occurrences and all(occ.complete and occ.conjunction for occ in occurrences):
        unique_paths: list[dict[str, Any]] = []
        seen_paths: set[tuple[Any, ...]] = set()
        for occ in occurrences:
            superseded_flags = {
                SUPERSEDED_BINDING_FLAGS[p["guard"]]
                for p in occ.conjunction
                if p.get("kind") == "event_guard" and p.get("guard") in SUPERSEDED_BINDING_FLAGS
            }
            filtered_base = [
                p for p in base_preds
                if not (p.get("kind") in ("flag_set", "flag_clear") and p.get("field") in superseded_flags)
            ]
            merged = _make_conjunction(filtered_base + list(occ.conjunction))
            if merged is None:
                continue
            pkey = _predicate_key(merged)
            if pkey not in seen_paths:
                seen_paths.add(pkey)
                unique_paths.append(merged)
        if len(unique_paths) == 1:
            return unique_paths[0]
        if len(unique_paths) > 1:
            return {"kind": "any_of", "predicates": unique_paths}

    return _make_conjunction(base_preds)


def _is_choice_segment(seg: dict[str, Any]) -> bool:
    sid = seg["segment_id"]
    kind = seg["kind"]
    return (
        kind in ("choice_label", "choice_confirm")
        or "-CHOICE-" in sid
        or sid.startswith("SCN-CH18-DIR-")
    )


def _decision_group_key(seg: dict[str, Any]) -> str:
    """Extract the decision key for a choice segment so multi-decision chapters stay cleanly separated."""
    sid = seg["segment_id"]
    if sid in ("CHOICE-CONFIRM-YES", "CHOICE-CONFIRM-NO"):
        return "LEGITIMACY"
    m = re.match(r"^(?:CHOICE|SCN)-CH[0-9A-Z]+-(?:CHOICE-)?([A-Z]+)", sid)
    return m.group(1) if m else sid


def _is_choice_prompt(sid: str) -> bool:
    if "PROMPT" in sid:
        return True
    if sid.startswith("SCN-CH02-CHOICE-LEGITIMACY.") and ".OUTCOME_" not in sid:
        return True
    return False


def _classify_segment(
    seg: dict[str, Any],
    ctx: ChapterCContext,
    decision_order: dict[str, int],
) -> tuple[str, tuple[int, int]]:
    """Assign ``(section_key, (group_rank, sub_rank))`` for chronological chapter playback."""
    sid = seg["segment_id"]
    kind = seg["kind"]
    mac = seg["macro"]

    if sid == "SCN-WM-PROLOGUE-OP":
        return ("wm_prologue", (0, 0))

    if kind == "ending":
        if sid.startswith("SCN-ENDING-"):
            if sid.startswith("SCN-ENDING-CENTRAL-"):
                return ("national_endings", (0, 0))
            if sid.startswith("SCN-ENDING-AUTONOMY-"):
                return ("national_endings", (1, 0))
            if sid.startswith("SCN-ENDING-FOREIGN-"):
                return ("national_endings", (2, 0))
            if sid.startswith("SCN-ENDING-RECKONING-"):
                return ("national_endings", (3, 0))
            return ("national_endings", (4, 0))
        if sid.startswith("END-SOLO-"):
            return ("character_epilogues", (0, 0))
        return ("character_epilogues", (1, 0))

    # Strategic choices (grouped per decision first, then Prompt -> Labels -> Confirmations -> Yes/No -> Outcomes)
    if _is_choice_segment(seg):
        dec_key = _decision_group_key(seg)
        dec_rank = decision_order.get(dec_key, 99)
        if _is_choice_prompt(sid):
            sub = 0
        elif sid in ("CHOICE-CONFIRM-YES", "CHOICE-CONFIRM-NO"):
            sub = 3
        elif kind == "choice_label":
            sub = 1
        elif kind == "choice_confirm" or sid.endswith("-CONFIRM"):
            sub = 2
        else:
            sub = 4
        return ("choices", (dec_rank, sub))

    # Opening: driven directly by the chapter's live `beginningSceneEvents` script!
    if mac in ctx.opening_order:
        return ("opening", (1, ctx.opening_order[mac]))
    if "-OPEN-" in sid:
        if "INTRO_NARRATION" in sid:
            return ("opening", (0, 0))
        if "BANNER_NARRATION" in sid:
            base_idx = ctx.opening_order.get("GRADO_MSG_SCN_CH00_OPEN_01", 0)
            return ("opening", (1, base_idx))
        return ("opening", (2, 0))

    # Battle, boss defeat/withdraw (combat), ally retreat, ordinary death, Game Over
    if mac in ctx.battle_talk_macros or "-BATTLE-" in sid:
        sub = 2 if (sid.endswith(".DEFEAT") or sid.endswith("-DEFEAT") or sid.endswith(".PART3")) else 0
        return ("battle_defeat", (0, sub))
    if (
        sid.endswith("-DEFEAT")
        or sid.endswith(".DEFEAT")
        or sid in (
            "SCN-CH03-BALDRIC-WITHDRAW",
            "SCN-CH07-BALDRIC-WITHDRAW",
            "SCN-CH08-KRAHL-WITHDRAW",
            "SCN-CH10-WEISS-WITHDRAW",
            "SCN-CH17-RODERICH-WITHDRAW",
        )
    ):
        return ("battle_defeat", (1, 0))
    if "-RETREAT-" in sid:
        return ("battle_defeat", (2, 0))
    if "-DEATH-" in sid:
        return ("battle_defeat", (3, 0))
    if "-GAMEOVER-" in sid:
        return ("battle_defeat", (4, 0))

    # Ending: driven directly by the chapter's live `endingSceneEvents` script!
    if mac in ctx.ending_order:
        return ("ending", (1, ctx.ending_order[mac]))
    if sid.startswith("SCN-WM-"):
        return ("ending", (3, 0))
    if "-END-KNOLL" in sid or sid == "UI-NOTICE-SCN-CH02-END-KNOLL":
        knoll_idx = ctx.ending_order.get("GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE", 0)
        return ("ending", (1, knoll_idx))
    if "-END-" in sid:
        if sid.endswith(".PART1"):
            return ("ending", (0, 0))
        if "WITHDRAW_NARRATION" in sid:
            return ("ending", (0, 1))
        if sid.endswith(".CLOSE") or sid.endswith(".PART10"):
            return ("ending", (2, 5))
        return ("ending", (2, 2))

    # All remaining in-chapter events follow their exact live C event-script order.
    return ("mid_events", (0, 0))


def _resolve_c_rank(
    seg: dict[str, Any],
    ctx: ChapterCContext,
    base_macro_by_sid: dict[str, str],
    bind_idx: int,
) -> int:
    """Resolve live C line order for ``seg``, anchoring unreferenced companion/notice segments to their parent."""
    mac = seg["macro"]
    if mac in ctx.c_line_order:
        return ctx.c_line_order[mac]
    sid = seg["segment_id"]
    if sid.startswith("UI-NOTICE-"):
        target_sid = sid[len("UI-NOTICE-") :]
        for cand in (target_sid, f"{target_sid}.PART3", f"{target_sid}.RECRUIT_NOTICE"):
            cand_mac = base_macro_by_sid.get(cand)
            if cand_mac and cand_mac in ctx.c_line_order:
                return ctx.c_line_order[cand_mac] + 1
    if "." in sid:
        base_sid = sid.split(".", 1)[0]
        base_mac = base_macro_by_sid.get(base_sid)
        if base_mac and base_mac in ctx.c_line_order:
            return ctx.c_line_order[base_mac]
    return 100_000 + bind_idx


def organize_chapter_segments(
    g: data_loader.GradoGameData,
    ch: data_loader.ChapterData,
    ctx: ChapterCContext | None = None,
) -> tuple[list[tuple[str, list[dict[str, Any]]]], ChapterCContext]:
    """Group and chronologically sort every story segment for ``ch`` using its live C event scripts."""
    if ctx is None:
        battle_guards = _extract_battle_quote_guards(g)
        ctx = _analyze_chapter_c_scripts(g, ch, battle_guards)

    raw_segs = chapter_story_segments(g, ch.key)
    base_macro_by_sid = {s["segment_id"]: s["macro"] for s in raw_segs}

    # Determine per-chapter decision order directly from live C prompt appearance order
    decision_first_pos: dict[str, tuple[int, int, int]] = {}
    for bind_idx, seg in enumerate(raw_segs):
        if not _is_choice_segment(seg):
            continue
        dec_key = _decision_group_key(seg)
        c_line = ctx.c_line_order.get(seg["macro"], 100_000 + bind_idx)
        is_prompt = 0 if _is_choice_prompt(seg["segment_id"]) else 1
        cand_pos = (is_prompt, c_line, bind_idx)
        if dec_key not in decision_first_pos or cand_pos < decision_first_pos[dec_key]:
            decision_first_pos[dec_key] = cand_pos
    decision_order = {
        dec_key: rank
        for rank, (dec_key, _pos) in enumerate(sorted(decision_first_pos.items(), key=lambda kv: kv[1]))
    }

    buckets: dict[str, list[tuple[tuple[int, int, int, int], dict[str, Any]]]] = {
        sec: [] for sec in SECTION_ORDER
    }

    for bind_idx, seg in enumerate(raw_segs):
        sec_key, (grp_rank, sub_rank) = _classify_segment(seg, ctx, decision_order)
        if sec_key in ("national_endings", "character_epilogues"):
            c_rank = bind_idx
        elif sec_key == "choices":
            if seg["kind"] == "choice_label":
                c_rank = bind_idx
            else:
                c_rank = ctx.c_line_order.get(seg["macro"], 100_000 + bind_idx)
        else:
            c_rank = _resolve_c_rank(seg, ctx, base_macro_by_sid, bind_idx)
        buckets[sec_key].append(((grp_rank, sub_rank, c_rank, bind_idx), seg))

    ordered_sections: list[tuple[str, list[dict[str, Any]]]] = []
    seen_ids: list[str] = []
    for sec_key in SECTION_ORDER:
        items = buckets[sec_key]
        if not items:
            continue
        items.sort(key=lambda pair: pair[0])
        segs = [seg for _sort_key, seg in items]
        ordered_sections.append((sec_key, segs))
        seen_ids.extend(seg["segment_id"] for seg in segs)

    expected_ids = [s["segment_id"] for s in raw_segs]
    if len(seen_ids) != len(expected_ids) or set(seen_ids) != set(expected_ids):
        raise AssertionError(
            f"{ch.key}: story segment partitioning mismatch "
            f"(expected {len(expected_ids)}, got {len(seen_ids)})"
        )
    return ordered_sections, ctx


def _render_segment_block(
    g: data_loader.GradoGameData,
    seg: dict[str, Any],
    ctx: ChapterCContext,
    locale: str,
    heading_level: int = 3,
    extra_title: str | None = None,
) -> list[str]:
    sid = seg["segment_id"]
    kind = seg["kind"]
    badge = KIND_BADGES.get(kind, {}).get(locale, kind)
    lbl = STORY_LABELS[locale]
    hashes = "#" * heading_level

    title_prefix = f"{extra_title} — " if extra_title else ""
    lines: list[str] = [f"{hashes} {title_prefix}`{sid}` · {badge}", ""]

    colon = lbl["colon"]
    cond_str = format_condition(g, effective_condition(seg, ctx), locale)
    if cond_str:
        lines.append(f"**{lbl['cond_label']}{colon}** {cond_str}")
        lines.append("")

    raw = g.resolver.raw_segment(sid, locale)
    turns = parse_fe8_script(
        raw=raw,
        locale=locale,
        bindings_speakers=g.resolver.bindings.get("speakers", {}),
        seg_speakers=list(seg.get("speakers") or []),
        resolve_name=lambda spk_id: resolve_speaker_name(g, spk_id, locale),
    )

    for turn in turns:
        if turn.speaker_name:
            first_para = turn.paragraphs[0]
            lines.append(f"**{turn.speaker_name}{colon}** {first_para}")
            for extra_para in turn.paragraphs[1:]:
                lines.append("")
                lines.append(extra_para)
            lines.append("")
        else:
            for para in turn.paragraphs:
                lines.append(f"> {para}")
                lines.append("")

    return lines


def _epilogue_title(g: data_loader.GradoGameData, sid: str, locale: str) -> str | None:
    if sid.startswith("END-SOLO-"):
        rest = sid[len("END-SOLO-") :]
        slug = rest.split("-", 1)[0]
        pc = g.playable_by_slug.get(slug)
        if pc is not None:
            return pc.names[locale]
    elif sid.startswith("END-PAIR-"):
        m = re.match(r"^END-PAIR-(SUP-\d+)", sid)
        if m:
            sup_id = m.group(1)
            for pair in g.support_policy["pairs"]:
                if pair["support_id"] == sup_id:
                    na = g.playable_by_slug[pair["slug_a"]].names[locale]
                    nb = g.playable_by_slug[pair["slug_b"]].names[locale]
                    return f"{na} × {nb}"
    return None


def _github_anchor_slug(heading_text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading_text)
    text = re.sub(r"[`*_~]", "", text).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s", "-", text)
    return text


def render_chapter_story(
    g: data_loader.GradoGameData,
    ch: data_loader.ChapterData,
    idx: int,
    locale: str,
    lang_switcher_fn: Callable[[str, str], str],
    esc_md_fn: Callable[[str], str],
) -> str:
    """Render one standalone chapter Story & Dialogue Markdown page."""
    u = i18n.UI[locale]
    lbl = STORY_LABELS[locale]
    story_suffix = wiki_slugs.grado_story_slug(ch.slug)

    nav_parts: list[str] = []
    if idx > 0:
        prev_ch = g.chapters[idx - 1]
        nav_parts.append(
            f"⬅️ [{u['prev_ch_story']}: {esc_md_fn(prev_ch.titles[locale])}]"
            f"({wiki_slugs.grado_page_name(locale, wiki_slugs.grado_story_slug(prev_ch.slug))})"
        )
    nav_parts.append(f"🏠 [{u['back_to_portal']}]({wiki_slugs.grado_page_name(locale)})")
    nav_parts.append(
        f"🗺️ [{u['link_walkthrough']}]({wiki_slugs.grado_page_name(locale, ch.slug)})"
    )
    if idx + 1 < len(g.chapters):
        next_ch = g.chapters[idx + 1]
        nav_parts.append(
            f"[{u['next_ch_story']}: {esc_md_fn(next_ch.titles[locale])}]"
            f"({wiki_slugs.grado_page_name(locale, wiki_slugs.grado_story_slug(next_ch.slug))}) ➡️"
        )
    nav_bar = " · ".join(nav_parts)

    sections, ctx = organize_chapter_segments(g, ch)
    total_segs = sum(len(segs) for _sec, segs in sections)

    lines: list[str] = [
        f"# {ch.titles[locale]} — {u['story_page_suffix']}",
        "",
        lang_switcher_fn(locale, story_suffix),
        "",
        nav_bar,
        "",
        f"> {u['story_page_intro']}",
        ">",
        f"> {lbl['stats_bar'].format(total=total_segs)}",
        "",
        f"## {lbl['toc']}",
        "",
    ]

    for sec_key, segs in sections:
        sec_title = SECTION_TITLES[sec_key][locale]
        anchor = _github_anchor_slug(sec_title)
        lines.append(f"- [{sec_title}](#{anchor}) ({len(segs)})")

    for sec_key, segs in sections:
        sec_title = SECTION_TITLES[sec_key][locale]
        lines.extend(["", f"## {sec_title}", ""])

        if sec_key == "national_endings":
            # Sub-group into the 4 parallel national routes + shared clauses
            assigned: set[str] = set()
            for prefix, lbl_seg, fallback_map in NATIONAL_ENDING_SUBGROUPS:
                sub_segs = [
                    s for s in segs
                    if s["segment_id"].startswith(prefix) and s["segment_id"] not in assigned
                ]
                if not sub_segs:
                    continue
                for s in sub_segs:
                    assigned.add(s["segment_id"])
                sub_heading = (
                    g.resolver.text_segment(lbl_seg, locale)
                    if lbl_seg and lbl_seg in g.resolver.grado_catalogs[locale]
                    else fallback_map[locale]
                )
                lines.extend([f"### {sub_heading}", ""])
                for seg in sub_segs:
                    lines.extend(_render_segment_block(g, seg, ctx, locale, heading_level=4))
        elif sec_key == "character_epilogues":
            solo_segs = [s for s in segs if s["segment_id"].startswith("END-SOLO-")]
            pair_segs = [s for s in segs if not s["segment_id"].startswith("END-SOLO-")]
            if solo_segs:
                lines.extend([f"### {lbl['solo_endings']}", ""])
                for seg in solo_segs:
                    extra = _epilogue_title(g, seg["segment_id"], locale)
                    lines.extend(_render_segment_block(g, seg, ctx, locale, heading_level=4, extra_title=extra))
            if pair_segs:
                lines.extend([f"### {lbl['paired_endings']}", ""])
                for seg in pair_segs:
                    extra = _epilogue_title(g, seg["segment_id"], locale)
                    lines.extend(_render_segment_block(g, seg, ctx, locale, heading_level=4, extra_title=extra))
        else:
            for seg in segs:
                lines.extend(_render_segment_block(g, seg, ctx, locale, heading_level=3))

    lines.extend(["---", "", nav_bar, "", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"
