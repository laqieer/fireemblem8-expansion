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
  3. All 202 trilingual (en/ja/zh-Hans) support & ending segments (132 C/B/A
     conversations + 44 paired endings + 26 solo endings) in text/bindings.json
     and text/catalog.{en,ja,zh-Hans}.json, verified against #326 CJK fonts.
"""

from __future__ import annotations

import json
import pathlib
import re
import struct
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]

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
    ("REVA",     "CHARACTER_ROSS",     "SupportData_Ross",     "original",  "FID_GradoReva",   "Reva",     "レヴァ",     "蕾娃",     1),
    ("REIN",     "CHARACTER_INNES",    "SupportData_Innes",    "original",  "FID_GradoRein",   "Rein",     "ライン",     "莱因",     4),
    ("ELNA",     "CHARACTER_MOULDER",  "SupportData_Moulder",  "original",  "FID_GradoElna",   "Elna",     "エルナ",     "艾尔娜",   10),
    ("FALK",     "CHARACTER_KYLE",     "SupportData_Kyle",     "original",  "FID_GradoFalk",   "Falk",     "ファルク",   "法尔克",   8),
    ("PERRIN",   "CHARACTER_FORDE",    "SupportData_Forde",    "original",  "FID_GradoPerrin", "Perrin",   "ペラン",     "佩兰",     2),
    ("VERA",     "CHARACTER_SYRENE",   "SupportData_Syrene",   "original",  "FID_GradoVera",   "Vera",     "ヴェラ",     "薇拉",     5),
    ("HALRIC",   "CHARACTER_GARCIA",   "SupportData_Garcia",   "original",  "FID_GradoHalric", "Halric",   "ハルリク",   "哈里克",   9),
    # Returning 13 (degree 3 each)
    ("GERIK",    "CHARACTER_GERIK",    "SupportData_Gerik",    "returning", "FID_Gerik",       "Gerik",    "ジスト",     "杰里克",   6),
    ("TETHYS",   "CHARACTER_TETHYS",   "SupportData_Tethys",   "returning", "FID_Tethys",      "Tethys",   "テティス",   "蒂蒂丝",   6),
    ("MARISA",   "CHARACTER_MARISA",   "SupportData_Marisa",   "returning", "FID_Marisa",      "Marisa",   "マリカ",     "玛丽莎",   6),
    ("VANESSA",  "CHARACTER_VANESSA",  "SupportData_Vanessa",  "returning", "FID_Vanessa",     "Vanessa",  "ヴァネッサ", "温妮莎",   7),
    ("FRANZ",    "CHARACTER_FRANZ",    "SupportData_Franz",    "returning", "FID_Franz",       "Franz",    "フランツ",   "弗兰兹",   7),
    ("NEIMI",    "CHARACTER_NEIMI",    "SupportData_Neimi",    "returning", "FID_Neimi",       "Neimi",    "ネイミー",   "内美",     7),
    ("COLM",     "CHARACTER_COLM",     "SupportData_Colm",     "returning", "FID_Colm",        "Colm",     "コーマ",     "寇尔姆",   7),
    ("SALEH",    "CHARACTER_SALEH",    "SupportData_Saleh",    "returning", "FID_Saleh",       "Saleh",    "サレフ",     "萨雷",     13),
    ("EWAN",     "CHARACTER_EWAN",     "SupportData_Ewan",     "returning", "FID_Ewan",        "Ewan",     "ユアン",     "尤安",     13),
    ("ARTUR",    "CHARACTER_ARTUR",    "SupportData_Artur",    "returning", "FID_Artur",       "Artur",    "アスレイ",   "亚瑟",     10),
    ("LARACHEL", "CHARACTER_LARACHEL", "SupportData_LArachel", "returning", "FID_LArachel",    "L'Arachel","ラーチェル", "拉切尔",   16),
    ("DOZLA",    "CHARACTER_DOZLA",    "SupportData_Dozla",    "returning", "FID_Dozla",       "Dozla",    "ドズラ",     "德兹拉",   16),
    ("TANA",     "CHARACTER_TANA",     "SupportData_Tana",     "returning", "FID_Tana",        "Tana",     "ターナ",     "塔娜",     14),
]

ROSTER_BY_SLUG = {r[0]: r for r in PLAYABLE_ROSTER}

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


def emit_m7_catalog_segments(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, int]:
    """Emit all 132 C/B/A support conversations + 44 paired + 26 solo endings."""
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

    segs_to_add: list[tuple[str, str, str, list[str], str, str, str]] = []

    # 1. All 44 x 3 = 132 C/B/A support conversations (talk_dialogue_240)
    for sid, a, b, _rel, rom, _pol, te, tj, tz in ADOPTED_SUPPORT_PAIRS:
        ra, rb = ROSTER_BY_SLUG[a], ROSTER_BY_SLUG[b]
        fa, ena, jaa, zha = ra[4], ra[5], ra[6], ra[7]
        fb, enb, jab, zhb = rb[4], rb[5], rb[6], rb[7]
        spk = [f"CHAR-{a}", f"CHAR-{b}"]

        # Rank C
        segs_to_add.append((
            f"{sid}-C", "CH-SUP", "talk_dialogue_240", spk,
            f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
            f"{ena}: Steady on, {enb}. We still[NL]have {te} to sort out.[A][NL]"
            f"[OpenMidRight]{enb}: Fair enough, {ena}. Let us[NL]talk once the dust settles.[A][X]",
            f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
            f"{jaa}：{jab}、少し話せるか。[NL]{tj}について聞いておきたい。[A][NL]"
            f"[OpenMidRight]{jab}：いいぞ、{jaa}。[NL]戦の合間にゆっくり語ろう。[A][X]",
            f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
            f"{zha}：{zhb}，趁着战隙我想和你[NL]谈谈{tz}的事。[A][NL]"
            f"[OpenMidRight]{zhb}：好，{zha}。等风声平息，[NL]我们好好聊聊。[A][X]",
        ))
        # Rank B
        segs_to_add.append((
            f"{sid}-B", "CH-SUP", "talk_dialogue_240", spk,
            f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
            f"{ena}: I doubted myself over {te},[NL]{enb}. Yet you kept standing.[A][NL]"
            f"[OpenMidRight]{enb}: Neither of us walks[NL]alone anymore, {ena}.[A][X]",
            f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
            f"{jaa}：{tj}のことで迷っていたが、[NL]{jab}の言葉に救われた。[A][NL]"
            f"[OpenMidRight]{jab}：お互い様だ、{jaa}。[NL]これからも背中を預けよう。[A][X]",
            f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
            f"{zha}：面对{tz}，我曾动摇过，[NL]多亏了你一直站在身旁，{zhb}。[A][NL]"
            f"[OpenMidRight]{zhb}：彼此彼此，{zha}。[NL]今后也一起扛下去吧。[A][X]",
        ))
        # Rank A
        if rom:
            en_a = (
                f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
                f"{ena}: When peace returns, {enb},[NL]walk the saltroad beside me?[A][NL]"
                f"[OpenMidRight]{enb}: Only if you keep up,[NL]{ena}. Deal.[A][X]"
            )
            ja_a = (
                f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
                f"{jaa}：戦が終わったら、{jab}。[NL]塩の道を共に歩いてくれるか？[A][NL]"
                f"[OpenMidRight]{jab}：置いていかないでよ、{jaa}。[NL]約束ね。[A][X]"
            )
            zh_a = (
                f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
                f"{zha}：等和平到来，{zhb}，[NL]愿与我同行盐路么？[A][NL]"
                f"[OpenMidRight]{zhb}：只要你别走太快，{zha}。[NL]一言为定。[A][X]"
            )
        else:
            en_a = (
                f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
                f"{ena}: Whatever Grado becomes, {enb},[NL]our bond in {te} stands firm.[A][NL]"
                f"[OpenMidRight]{enb}: To the end of the war[NL]and beyond, {ena}![A][X]"
            )
            ja_a = (
                f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
                f"{jaa}：グラドがどの道を選んでも、[NL]{tj}で結んだ絆は変わらぬ。[A][NL]"
                f"[OpenMidRight]{jab}：ああ、{jaa}！[NL]戦の後も互いの道を敬おう。[A][X]"
            )
            zh_a = (
                f"[OpenMidLeft][LoadFace][{fa}][OpenMidRight][LoadFace][{fb}][OpenMidLeft]"
                f"{zha}：无论古拉德走向哪条路，[NL]我们在{tz}中结下的情谊不变。[A][NL]"
                f"[OpenMidRight]{zhb}：说得好，{zha}！[NL]战后也要继续并肩前行。[A][X]"
            )
        segs_to_add.append((f"{sid}-A", "CH-SUP", "talk_dialogue_240", spk, en_a, ja_a, zh_a))

    # 2. All 44 Paired Ending Overlays (box_dialogue_192 — concise <= 192px)
    for sid, a, b, _rel, rom, _pol, _te, _tj, _tz in ADOPTED_SUPPORT_PAIRS:
        ra, rb = ROSTER_BY_SLUG[a], ROSTER_BY_SLUG[b]
        ena, jaa, zha = ra[5], ra[6], ra[7]
        enb, jab, zhb = rb[5], rb[6], rb[7]
        if rom:
            en_e = f"{ena} and {enb} stayed close[NL]along Grado's roads in peace.[X]"
            ja_e = f"{jaa}と{jab}は戦後も[NL]塩の道で寄り添い歩んだ。[X]"
            zh_e = f"{zha}与{zhb}战后在盐路[NL]相伴同行，情谊长存。[X]"
        else:
            en_e = f"{ena} and {enb} remained trusted[NL]allies as Grado rebuilt.[X]"
            ja_e = f"{jaa}と{jab}は戦後も[NL]信頼し合う仲間であり続けた。[X]"
            zh_e = f"{zha}与{zhb}战后仍是[NL]彼此信赖的同行伙伴。[X]"
        segs_to_add.append((f"END-PAIR-{sid}", "CH-FINAL", "box_dialogue_192", ["SYSTEM"], en_e, ja_e, zh_e))

    # 3. All 26 Solo Endings (box_dialogue_192 — concise <= 192px)
    for slug, _fe8, _sym, _role, _fid, en_n, ja_n, zh_n, _ech in PLAYABLE_ROSTER:
        segs_to_add.append((
            f"END-SOLO-{slug}", "CH-FINAL", "box_dialogue_192", ["SYSTEM"],
            f"{en_n} carried Grado's hard[NL]peace forward with quiet resolve.[X]",
            f"{ja_n}は戦後も自らの務めを[NL]果たし、静かに歩み続けた。[X]",
            f"{zh_n}战后守望古拉德，[NL]沉稳走完余生之路。[X]",
        ))

    # Verify 100% in-font CJK glyphs BEFORE writing!
    missing = []
    for seg_id, _ch, rnd, _spk, _en, ja, zh in segs_to_add:
        styles = ("system", "talk") if rnd == "box_dialogue_192" else ("talk",)
        for loc, txt in (("ja", ja), ("zh-Hans", zh)):
            for ch in re.sub(r"\[[^\]]+\]", "", txt):
                if ord(ch) >= 0x80:
                    for st in styles:
                        if ord(ch) not in cps[(loc, st)]:
                            missing.append((seg_id, loc, st, ch, f"U+{ord(ch):04X}"))
    if missing:
        raise RuntimeError(f"M7 missing CJK glyphs ({len(missing)}): {missing[:15]}")

    retired_entries = bdoc.get("retired_identities", [])
    retired_seg_ids = {r["segment_id"] for r in retired_entries}
    retired_ids = {int(r["msg_id"], 16) for r in retired_entries}
    retired_conflicts = sorted({seg_id for seg_id, *_ in segs_to_add if seg_id in retired_seg_ids})
    if retired_conflicts:
        raise ValueError(
            f"refusing to regenerate retired M7 segment(s): {', '.join(retired_conflicts)}"
        )

    existing = {s["segment_id"] for s in bdoc["segments"]}
    used_ids = {int(k, 16) for k in bdoc.get("required_slots", {})} | {
        int(s["msg_id"], 16) for s in bdoc["segments"]
    }
    max_used = max(used_ids, default=0)
    next_id = max(int(bdoc.get("target_count", 1)), max_used + 1)
    added = 0
    for seg_id, ch, rnd, spk, en, ja, zh in segs_to_add:
        cats["en"]["strings"][seg_id] = en
        cats["ja"]["strings"][seg_id] = ja
        cats["zh-Hans"]["strings"][seg_id] = zh
        if seg_id in existing:
            continue
        while next_id in used_ids or next_id in retired_ids:
            next_id += 1
        mid = f"0x{next_id:04X}"
        used_ids.add(next_id)
        next_id += 1
        bdoc["segments"].append({
            "segment_id": seg_id,
            "kind": "scene",
            "chapter": ch,
            "msg_id": mid,
            "macro": "GRADO_MSG_" + seg_id.replace("-", "_"),
            "renderer": rnd,
            "continuations": 0,
            "condition": None,
            "speakers": spk,
            "source_ref": f"laqieer/Restoration_of_Grado-Design@7dbecc6c13:docs/02_game_design/SUPPORT_AND_PAIRED_ENDING_PLAN.md#{seg_id}",
            "lqa_status": "ai-lqa-accepted",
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


def main() -> int:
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
