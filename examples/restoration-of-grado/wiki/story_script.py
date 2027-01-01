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

RAW_CONTROL_TAG_RE = re.compile(
    r"\[(?:LoadFace|ClearFace|BreakTalk|NL2?|A|X|Open[A-Za-z]+|Move[A-Za-z]+|FID_[A-Za-z0-9_]+|\.{4,7})\]"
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

FLAG_LABELS: dict[str, dict[bool, dict[str, str]]] = {
    "GRADO_FLAG_CH00_CORTEGE_LOST": {
        True:  {"zh-Hans": "送葬队列全员阵亡", "en": "Funeral cortege lost", "ja": "葬列が全滅"},
        False: {"zh-Hans": "送葬队列有幸存者", "en": "Funeral cortege survived", "ja": "葬列に生存者あり"},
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


def _strip_duplicate_inline_speaker(text: str, speaker_name: str | None) -> str:
    if not speaker_name:
        return text
    for sep in ("：", ":"):
        prefix = f"{speaker_name}{sep}"
        if text.startswith(prefix):
            stripped = text[len(prefix) :].lstrip()
            if stripped:
                return stripped
    return text


def parse_fe8_script(
    raw: str,
    locale: str,
    bindings_speakers: dict[str, dict[str, Any]],
    seg_speakers: list[str],
    resolve_name: Callable[[str], str],
) -> list[ScriptTurn]:
    """Parse an FE8 dialogue/narration script string into structured speaker turns.

    Models FE8's active face slots (``OpenMidLeft``, ``OpenMidRight``, etc.),
    ``[LoadFace][FID_*]``, ``[Move*]``, ``[ClearFace]``, ``[BreakTalk]``, and
    timing pauses (``[....]``..``[.......]``) without losing source words.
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
    tokens = re.split(r"(\[[^\]]+\])", raw)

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
        nonlocal cur_speaker_id
        _flush_paragraph()
        if cur_paragraphs:
            spk_name = resolve_name(cur_speaker_id) if cur_speaker_id else None
            deduped = list(cur_paragraphs)
            deduped[0] = _strip_duplicate_inline_speaker(deduped[0], spk_name)
            turns.append(ScriptTurn(cur_speaker_id, spk_name, tuple(deduped)))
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
        if not tok:
            continue
        if tok.startswith("[") and tok.endswith("]"):
            tag = tok[1:-1]
            if expect_fid:
                slot_key = active_slot or "__default__"
                slot_faces[slot_key] = tag
                if active_slot is None:
                    active_slot = slot_key
                expect_fid = False
                new_spk = _active_speaker()
                if new_spk != cur_speaker_id:
                    _flush_turn()
                    cur_speaker_id = new_spk
                continue

            if tag == "LoadFace":
                _flush_paragraph()
                expect_fid = True
                continue

            if tag.startswith("Open"):
                _flush_turn()
                active_slot = tag
                cur_speaker_id = _active_speaker()
                continue

            if tag.startswith("Move"):
                dest_slot = "Open" + tag[4:]
                moved_face = slot_faces.pop(active_slot, None) if active_slot else None
                _flush_turn()
                slot_faces[dest_slot] = moved_face
                active_slot = dest_slot
                cur_speaker_id = _active_speaker()
                continue

            if tag == "ClearFace":
                _flush_turn()
                if active_slot is not None:
                    slot_faces[active_slot] = None
                cur_speaker_id = None
                continue

            if tag == "BreakTalk":
                _flush_paragraph()
                continue

            if tag == "X":
                _flush_turn()
                continue

            if tag == "NL2":
                # Check for explicit paragraph break `[NL2][NL]` (used in World Map prologue narration)
                if i < n and tokens[i] == "[NL]":
                    i += 1
                    _flush_paragraph()
                elif cur_chunks and nl_join:
                    cur_chunks.append(nl_join)
                continue

            if tag == "NL":
                if cur_chunks and nl_join:
                    cur_chunks.append(nl_join)
                continue

            if tag == "A":
                # Mid-turn `[A]` followed by more text in the same bubble continues the sentence;
                # only add English spacing when the next non-tag text does not start with punctuation.
                if cur_chunks and nl_join and i < n:
                    nxt = tokens[i]
                    if nxt and not nxt.startswith("["):
                        cur_chunks.append(nl_join)
                continue

            if re.fullmatch(r"\.{4,7}", tag):
                # GBA FE8 pause control (0x04..0x07): timing wait only, no printed ellipsis.
                if locale == "en" and cur_chunks and i < n:
                    prev_ch = cur_chunks[-1][-1:]
                    nxt_tok = tokens[i]
                    if prev_ch.isalnum() and nxt_tok and not nxt_tok.startswith("[") and nxt_tok[:1].isalnum():
                        cur_chunks.append(" ")
                continue

            # Ignore any other non-printing FE8 control tag (e.g. [ToggleSmile], [SendToBack])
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

    return f"`{kind}`"


def _scan_chapter_c_macro_order(g: data_loader.GradoGameData, ch: data_loader.ChapterData) -> dict[str, int]:
    """Return first line-number occurrence of each ``GRADO_MSG_*`` macro in the chapter's C source."""
    c_path = g.repo_root / "examples/restoration-of-grado/src" / ch.event_file
    if not c_path.is_file():
        return {}
    order: dict[str, int] = {}
    for lineno, line in enumerate(c_path.read_text(encoding="utf-8").splitlines(), 1):
        for m in re.finditer(r"\b(GRADO_MSG_[A-Z0-9_]+)\b", line):
            mac = m.group(1)
            if mac not in order:
                order[mac] = lineno
    return order


def _classify_segment(ch_key: str, seg: dict[str, Any]) -> tuple[str, tuple[int, int]]:
    """Assign ``(section_key, (group_rank, sub_rank))`` for chronological chapter playback."""
    sid = seg["segment_id"]
    kind = seg["kind"]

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

    # Strategic choices (labels, confirmations, prompts, outcomes)
    if (
        kind in ("choice_label", "choice_confirm")
        or "-CHOICE-" in sid
        or sid.startswith("SCN-CH18-DIR-")
    ):
        if "PROMPT" in sid:
            return ("choices", (0, 0))
        if sid in ("CHOICE-CONFIRM-YES", "CHOICE-CONFIRM-NO"):
            return ("choices", (2, 0 if sid.endswith("YES") else 1))
        if kind in ("choice_label", "choice_confirm") or sid.endswith("-CONFIRM"):
            return ("choices", (1, 0 if kind == "choice_label" else 1))
        return ("choices", (3, 0))

    # Battle, boss defeat/withdraw (combat), ally retreat, ordinary death, Game Over
    if "-BATTLE-" in sid:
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

    # Chapter clear endings & post-chapter world-map transitions
    if sid.startswith("SCN-WM-"):
        return ("ending", (3, 0))
    if "-END-KNOLL" in sid or sid == "UI-NOTICE-SCN-CH02-END-KNOLL":
        return ("ending", (0, 1 if sid.endswith("NOTICE") or sid.startswith("UI-NOTICE") else 0))
    if "-END-" in sid:
        sub = 0
        if "WITHDRAW_NARRATION" in sid:
            sub = 0
        elif "PART1" in sid:
            sub = 1
        elif "CLOSE" in sid or "PART10" in sid:
            sub = 5
        else:
            sub = 2
        return ("ending", (1, sub))

    # Opening narration, talk, conditional open lines, objective notice, opening stipend/unit intro
    if "-OPEN-" in sid:
        if "INTRO_NARRATION" in sid:
            sub = 0
        elif "NARRATION" in sid and "BANNER" not in sid:
            sub = 1
        elif "PART1" in sid:
            sub = 1
        elif sid == "SCN-CH00-OPEN-01":
            sub = 2
        elif "BANNER_NARRATION" in sid:
            sub = 3
        elif "TALK" in sid:
            sub = 4
        elif "DUESSEL" in sid or "NATASHA" in sid or "LOCAL" in sid:
            sub = 5
        elif "OBJECTIVE_NOTICE" in sid or "PART4" in sid:
            sub = 6
        else:
            sub = 7
        return ("opening", (0, sub))

    # Everything else is a mid-chapter event (talks, recruitments, visits, chests, omens, waves, etc.)
    if "-RODERICH-CHALLENGE" in sid:
        return ("mid_events", (0, 0))
    if "-OMEN-" in sid or sid.endswith("-OMEN"):
        return ("mid_events", (1, 0))
    if "-RODERICH-WITHDRAW" in sid:
        return ("mid_events", (2, 0))
    if "-SHOP-" in sid or "ARMORY-OPEN" in sid:
        return ("mid_events", (3, 0))
    if "-TALK-" in sid or "-JOIN" in sid or "-TANA-JOIN" in sid or "-FACTION-" in sid:
        sub = 1 if (sid.startswith("UI-NOTICE-") or sid.endswith(".PART3")) else 0
        return ("mid_events", (4, sub))
    if "-VISIT-" in sid or "-VILLAGE" in sid or "-CHEST" in sid or "-LYONBOX" in sid or "-LETTER" in sid:
        return ("mid_events", (5, 0))
    if "-REINFORCE-" in sid or "-SUMMON-" in sid or "-WAVE-" in sid:
        return ("mid_events", (6, 0))
    if "-BOSS-AGGRO" in sid:
        return ("mid_events", (6, 1))
    return ("mid_events", (7, 0))


def organize_chapter_segments(
    g: data_loader.GradoGameData,
    ch: data_loader.ChapterData,
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Group and chronologically sort every story segment for ``ch``."""
    raw_segs = chapter_story_segments(g, ch.key)
    c_order = _scan_chapter_c_macro_order(g, ch)
    base_macro_by_sid = {s["segment_id"]: s["macro"] for s in raw_segs}
    buckets: dict[str, list[tuple[tuple[int, int, int, int], dict[str, Any]]]] = {
        sec: [] for sec in SECTION_ORDER
    }

    for bind_idx, seg in enumerate(raw_segs):
        sec_key, (grp_rank, sub_rank) = _classify_segment(ch.key, seg)
        # Preserve exact bindings.json order for national endings / character epilogues & choice blocks
        # where C uses macro expansion or menus; use C script order for in-chapter event scripts.
        if sec_key in ("national_endings", "character_epilogues", "choices"):
            c_rank = bind_idx
        elif seg["macro"] in c_order:
            c_rank = c_order[seg["macro"]]
        else:
            base_sid = seg["segment_id"].split(".", 1)[0]
            base_mac = base_macro_by_sid.get(base_sid)
            c_rank = c_order.get(base_mac, 100_000 + bind_idx) if base_mac else 100_000 + bind_idx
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

    # Hard invariant: 100% lossless, duplicate-free coverage of bindings.json for this chapter
    expected_ids = [s["segment_id"] for s in raw_segs]
    if len(seen_ids) != len(expected_ids) or set(seen_ids) != set(expected_ids):
        raise AssertionError(
            f"{ch.key}: story segment partitioning mismatch "
            f"(expected {len(expected_ids)}, got {len(seen_ids)})"
        )
    return ordered_sections


def _render_segment_block(
    g: data_loader.GradoGameData,
    seg: dict[str, Any],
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
    cond_str = format_condition(g, seg.get("condition"), locale)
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

    sections = organize_chapter_segments(g, ch)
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
                    lines.extend(_render_segment_block(g, seg, locale, heading_level=4))
        elif sec_key == "character_epilogues":
            solo_segs = [s for s in segs if s["segment_id"].startswith("END-SOLO-")]
            pair_segs = [s for s in segs if not s["segment_id"].startswith("END-SOLO-")]
            if solo_segs:
                lines.extend([f"### {lbl['solo_endings']}", ""])
                for seg in solo_segs:
                    extra = _epilogue_title(g, seg["segment_id"], locale)
                    lines.extend(_render_segment_block(g, seg, locale, heading_level=4, extra_title=extra))
            if pair_segs:
                lines.extend([f"### {lbl['paired_endings']}", ""])
                for seg in pair_segs:
                    extra = _epilogue_title(g, seg["segment_id"], locale)
                    lines.extend(_render_segment_block(g, seg, locale, heading_level=4, extra_title=extra))
        else:
            for seg in segs:
                lines.extend(_render_segment_block(g, seg, locale, heading_level=3))

    lines.extend(["---", "", nav_bar, "", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"
