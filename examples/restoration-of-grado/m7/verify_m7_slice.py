#!/usr/bin/env python3
"""Authoritative M7 (#335 / TC-GRADO-M7-001) verifier:
  - TEST-SUPPORT-ALL: 26 playable owners, 44 exact reciprocal pairs (88 edges),
    Core 5 degree 5, 21 others degree 3, 132 C/B/A conversations, 44 paired +
    26 solo endings, zero stale support links on other 230 characters.
  - TEST-SUPPORT-POLICY: platonic/professional policy on all returning-character
    pairs, romantic ambiguity strictly limited to original x original SUP-033
    (Rein x Reva), overlaid cleanly on all 4 parallel national endings with zero
    true-ending unlock, and disqualified by partner death or 4-axis core retirement.
  - TEST-SUPPORT-RESERVED: all 7 reserved SUP-* IDs (004, 005, 018, 021, 022,
    035, 045) remain unassigned and absent from supports.json / gSupportTalkList /
    gCharacterEndings_*.
  - TEST-SUPPORT-TEXTBOX: all 807 trilingual segments (2,421 records) pass native
    C pixel render probes (<= 240px) with 100% #326 CJK glyph coverage and 0 leakage.
  - Native C test compilation & execution against real generated data_supports.c,
    real generated data_characters.c, real grado_support_tables.inc, real
    grado_ending_rules.h, and real Grado campaign_state.c!
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]

EXPECTED_RESERVED = [
    "SUP-004", "SUP-005", "SUP-018", "SUP-021", "SUP-022", "SUP-035", "SUP-045",
]

ROMANTIC_FORBIDDEN_EN = re.compile(
    r"\b(marry|married|wedding|husband|wife|lover|lovers|beloved|kiss|romance|romantic)\b",
    re.IGNORECASE,
)
ROMANTIC_FORBIDDEN_JA = re.compile(r"(結婚|夫婦|恋人|愛して|婚礼|プロポーズ)")
ROMANTIC_FORBIDDEN_ZH = re.compile(r"(结婚|成婚|夫妻|恋人|爱人|婚礼|求婚)")


def check_support_graph(repo_root: pathlib.Path = REPO_ROOT) -> dict:
    sup = json.loads((repo_root / "examples/restoration-of-grado/data/supports.json").read_text(encoding="utf-8"))
    chars = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    pol = json.loads((repo_root / "examples/restoration-of-grado/data/support_policy.json").read_text(encoding="utf-8"))

    if sup.get("$schema") != "fe8.supports.v1":
        raise RuntimeError(f"unexpected supports $schema: {sup.get('$schema')}")
    recs = sup["records"]
    if len(recs) != 26:
        raise RuntimeError(f"expected 26 playable support owners, got {len(recs)}")

    by_owner = {r["owner"]: r for r in recs}
    core5 = {
        "CHARACTER_AMELIA", "CHARACTER_DUESSEL", "CHARACTER_KNOLL",
        "CHARACTER_CORMAG", "CHARACTER_NATASHA",
    }

    directed = set()
    for owner, r in by_owner.items():
        exp_deg = 5 if owner in core5 else 3
        if r["supportCount"] != exp_deg or len(r["characters"]) != exp_deg:
            raise RuntimeError(f"{owner} degree mismatch: got {r['supportCount']}, expected {exp_deg}")
        for partner in r["characters"]:
            if partner not in by_owner or partner == owner:
                raise RuntimeError(f"invalid partner {partner} for {owner}")
            directed.add((owner, partner))

    if len(directed) != 88:
        raise RuntimeError(f"expected 88 directed edges (44 reciprocal pairs), got {len(directed)}")
    for a, b in directed:
        if (b, a) not in directed:
            raise RuntimeError(f"non-reciprocal support edge: {a} -> {b}")

    bound = {}
    for row in chars["characters"]:
        sd = row.get("supportData")
        if sd is not None:
            ck = row.get("character")
            if ck not in by_owner or by_owner[ck]["symbol"] != sd:
                raise RuntimeError(f"stale or mismatched supportData on {row.get('characterId')} ({ck}): {sd}")
            bound[ck] = sd
    if len(bound) != 26:
        raise RuntimeError(f"expected 26 characters bound to supportData, got {len(bound)}")

    if pol["adopted_pair_count"] != 44 or pol["conversation_count"] != 132:
        raise RuntimeError(f"policy counts mismatch: {pol['adopted_pair_count']} / {pol['conversation_count']}")

    return {"owners": 26, "reciprocal_pairs": 44, "directed_edges": 88, "stale_links": 0}


def check_support_policy_and_reserved(repo_root: pathlib.Path = REPO_ROOT) -> dict:
    pol = json.loads((repo_root / "examples/restoration-of-grado/data/support_policy.json").read_text(encoding="utf-8"))
    bdoc = json.loads((repo_root / "examples/restoration-of-grado/text/bindings.json").read_text(encoding="utf-8"))
    cats = {
        loc: json.loads((repo_root / f"examples/restoration-of-grado/text/catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
        for loc in ("en", "ja", "zh-Hans")
    }

    if pol["reserved_support_ids"] != EXPECTED_RESERVED:
        raise RuntimeError(f"reserved IDs mismatch: {pol['reserved_support_ids']}")
    if not pol["national_ending_overlay_only"] or not pol["true_ending_forbidden"]:
        raise RuntimeError("ending overlay / no-true-ending contract violated")

    seg_by_id = {s["segment_id"]: s for s in bdoc["segments"]}
    seg_ids = set(seg_by_id)
    for rid in EXPECTED_RESERVED:
        for suf in ("-C", "-B", "-A"):
            if f"{rid}{suf}" in seg_ids:
                raise RuntimeError(f"reserved support ID leaked into bindings: {rid}{suf}")
        if f"END-PAIR-{rid}" in seg_ids:
            raise RuntimeError(f"reserved paired ending leaked into bindings: END-PAIR-{rid}")

    romantic_pairs = [p["support_id"] for p in pol["pairs"] if p["allows_romantic_ambiguity"]]
    if romantic_pairs != ["SUP-033"]:
        raise RuntimeError(f"romantic ambiguity must be strictly SUP-033 only, got {romantic_pairs}")

    conv_texts: dict[str, set[str]] = {"en": set(), "ja": set(), "zh-Hans": set()}
    for p in pol["pairs"]:
        sid = p["support_id"]
        for rank in ("C", "B", "A"):
            key = f"{sid}-{rank}"
            if key not in seg_by_id:
                raise RuntimeError(f"missing support conversation segment {key}")
            smeta = seg_by_id[key]
            if smeta.get("kind") != "support":
                raise RuntimeError(f"{key}: expected kind='support', got {smeta.get('kind')!r}")
            if "docs/05_scripts/supports/SUPPORT_" not in smeta.get("source_ref", ""):
                raise RuntimeError(f"{key}: source_ref must point to reviewed support script: {smeta.get('source_ref')!r}")
            for loc in ("en", "ja", "zh-Hans"):
                conv_texts[loc].add(cats[loc][key])
            if not p["allows_romantic_ambiguity"]:
                if (
                    ROMANTIC_FORBIDDEN_EN.search(cats["en"][key])
                    or ROMANTIC_FORBIDDEN_JA.search(cats["ja"][key])
                    or ROMANTIC_FORBIDDEN_ZH.search(cats["zh-Hans"][key])
                ):
                    raise RuntimeError(f"forbidden romantic phrasing in platonic/canon-safe pair {key}")
        ekey = f"END-PAIR-{sid}"
        if ekey not in seg_by_id:
            raise RuntimeError(f"missing paired ending segment {ekey}")
        if seg_by_id[ekey].get("kind") != "ending":
            raise RuntimeError(f"{ekey}: expected kind='ending', got {seg_by_id[ekey].get('kind')!r}")
        if "docs/05_scripts/ENDING_SCRIPTS.md#SCN-ENDING-PAIR-" not in seg_by_id[ekey].get("source_ref", ""):
            raise RuntimeError(f"{ekey}: source_ref must point to reviewed ENDING_SCRIPTS.md")
        if not p["allows_romantic_ambiguity"]:
            if (
                ROMANTIC_FORBIDDEN_EN.search(cats["en"][ekey])
                or ROMANTIC_FORBIDDEN_JA.search(cats["ja"][ekey])
                or ROMANTIC_FORBIDDEN_ZH.search(cats["zh-Hans"][ekey])
            ):
                raise RuntimeError(f"forbidden romantic phrasing in paired ending {ekey}")

    for loc, texts in conv_texts.items():
        if len(texts) != 132:
            raise RuntimeError(f"{loc}: expected 132 distinct support conversations, got {len(texts)}")

    # Verify all 26 base solo endings + 52 conditional ending variants (7 paired + 24 solo state/retreat + 21 dead epitaphs)
    paired_segs = [s for s in bdoc["segments"] if s["segment_id"].startswith("END-PAIR-")]
    solo_segs = [s for s in bdoc["segments"] if s["segment_id"].startswith("END-SOLO-")]
    base_paired = [s for s in paired_segs if re.fullmatch(r"END-PAIR-SUP-\d{3}", s["segment_id"])]
    cond_paired = [s for s in paired_segs if not re.fullmatch(r"END-PAIR-SUP-\d{3}", s["segment_id"])]
    base_solo = [s for s in solo_segs if re.fullmatch(r"END-SOLO-[A-Z]+", s["segment_id"])]
    dead_solo = [s for s in solo_segs if s["segment_id"].endswith("-DEAD")]
    cond_solo = [s for s in solo_segs if s not in base_solo and s not in dead_solo]

    if len(base_paired) != 44 or len(cond_paired) != 7:
        raise RuntimeError(f"paired ending counts mismatch: base={len(base_paired)}, variants={len(cond_paired)}")
    if len(base_solo) != 26 or len(cond_solo) != 24 or len(dead_solo) != 21:
        raise RuntimeError(
            f"solo ending counts mismatch: base={len(base_solo)}, state_variants={len(cond_solo)}, dead={len(dead_solo)}"
        )

    ending_texts: dict[str, set[str]] = {"en": set(), "ja": set(), "zh-Hans": set()}
    for seg in paired_segs + solo_segs:
        sid = seg["segment_id"]
        if seg.get("kind") != "ending":
            raise RuntimeError(f"{sid}: expected kind='ending', got {seg.get('kind')!r}")
        if "docs/05_scripts/ENDING_SCRIPTS.md#SCN-ENDING-" not in seg.get("source_ref", ""):
            raise RuntimeError(f"{sid}: source_ref must point to ENDING_SCRIPTS.md")
        if seg in cond_paired or seg in cond_solo or seg in dead_solo:
            if not isinstance(seg.get("condition"), dict):
                raise RuntimeError(f"{sid}: conditional ending variant missing typed condition object")
        is_sup033 = sid.startswith("END-PAIR-SUP-033")
        max_nl = 1 if sid.endswith("-DEAD") else 4
        for loc in ("en", "ja", "zh-Hans"):
            payload = cats[loc][sid]
            ending_texts[loc].add(payload)
            nl_count = payload.count("[NL]")
            if nl_count > max_nl:
                raise RuntimeError(f"{loc}:{sid}: {nl_count + 1} lines exceeds FE8 ending card limit ({max_nl + 1})")
            if "[A]" in payload or "[NL2]" in payload:
                raise RuntimeError(f"{loc}:{sid}: FE8 EndingBattleText_Loop forbids [A]/[NL2]")
            if not is_sup033:
                if (
                    (loc == "en" and ROMANTIC_FORBIDDEN_EN.search(payload))
                    or (loc == "ja" and ROMANTIC_FORBIDDEN_JA.search(payload))
                    or (loc == "zh-Hans" and ROMANTIC_FORBIDDEN_ZH.search(payload))
                ):
                    raise RuntimeError(f"forbidden romantic phrasing in ending {loc}:{sid}")

    for loc, texts in ending_texts.items():
        if len(texts) != 122:
            raise RuntimeError(f"{loc}: expected 122 distinct ending segments, got {len(texts)}")

    return {
        "reserved_verified": len(EXPECTED_RESERVED),
        "romantic_only": romantic_pairs,
        "conversations": 132,
        "paired_endings": len(base_paired),
        "paired_ending_variants": len(cond_paired),
        "solo_endings": len(base_solo),
        "solo_ending_state_variants": len(cond_solo),
        "solo_ending_dead_epitaphs": len(dead_solo),
    }


def check_support_textbox(repo_root: pathlib.Path = REPO_ROOT) -> dict:
    spec = importlib.util.spec_from_file_location(
        "qualify_m0b", repo_root / "examples/restoration-of-grado/m0b/qualify_m0b.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    res = mod.check_native_render_probe(repo_root)
    if res["probed_records"] < 2421:
        raise RuntimeError(f"expected >= 2421 probed records (807 x 3), got {res['probed_records']}")
    if res["max_measured_px"] > 240:
        raise RuntimeError(f"text overflow: max_measured_px={res['max_measured_px']} > 240")
    return res


def _emit_host_locale_messages_inc(repo_root: pathlib.Path, out_path: pathlib.Path) -> None:
    """Emit real Huffman-round-tripped ja and zh-Hans encoded messages for native host tests."""
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from scripts.localization.game_catalog.english_source import (
        encode_english_source_text,
        load_english_definitions,
    )
    from scripts.texttools.multilang_codec import build_catalog

    text_dir = repo_root / "examples/restoration-of-grado/text"
    defs = load_english_definitions(text_dir / "textdefs.txt")
    mapping = json.loads((text_dir / "release_mapping.json").read_text(encoding="utf-8"))
    base_defeat_ids = {"0x0022", "0x07D1", "0x07D3", "0x07D4"}

    lines: list[str] = [
        "/* Auto-generated by verify_m7_slice.py -- real Huffman-decoded ja/zh-Hans release messages. */",
        "struct HostLocaleMsgEnt { int msgId; const char * text; };",
        "",
    ]
    for loc, c_suffix, authored_name in (
        ("ja", "ja", "release_authored_ja.json"),
        ("zh-Hans", "zh", "release_authored_zh_hans.json"),
    ):
        # 1. Base FE8U localized defeat strings from committed authored shards
        base_cat = json.loads(
            (repo_root / f"texts/locales/authored/catalog.{loc}.json").read_text(encoding="utf-8")
        )
        raw_by_id: dict[int, str] = {}
        for shard_info in base_cat["shards"]:
            shard = json.loads((repo_root / shard_info["path"]).read_text(encoding="utf-8"))
            for row in shard.get("translations", ()):
                tid = row.get("target_id")
                if tid in base_defeat_ids:
                    raw_by_id[int(tid, 16)] = row["text"]
        missing_base = [h for h in sorted(base_defeat_ids) if int(h, 16) not in raw_by_id]
        if missing_base:
            raise RuntimeError(f"{loc}: missing base defeat messages in authored shards: {missing_base}")

        # 2. Grado release authored strings (chapter titles + all ending cards & epitaphs)
        authored = json.loads((text_dir / authored_name).read_text(encoding="utf-8"))["strings"]
        for row in mapping["rows"]:
            tkey = row.get("source", {}).get("translation_key", "")
            if tkey in ("UI-TITLE-CH-00", "UI-TITLE-CH-02") or tkey.startswith("END-"):
                raw_by_id[int(row["target_id"], 16)] = authored[tkey]

        sorted_ids = sorted(raw_by_id)
        encoded = [
            encode_english_source_text(raw_by_id[mid], defs, source_name=f"{loc}:0x{mid:04X}")
            for mid in sorted_ids
        ]
        # Round-trip through real production Huffman catalog codec so host tests use exact runtime bytes.
        huff = build_catalog(tuple(encoded), suffix_share=True, bit_framed=True)
        for idx, mid in enumerate(sorted_ids):
            decoded = huff.decode_entry(idx)
            if not decoded or decoded[-1] != 0:
                raise RuntimeError(f"{loc}:0x{mid:04X}: decoded payload missing NUL terminator")
            arr = ", ".join(f"0x{b:02X}" for b in decoded)
            lines.append(f"static const u8 sHostMsg_{c_suffix}_{mid:04X}[] = {{ {arr} }};")
        lines.append(f"static const struct HostLocaleMsgEnt sHostLocaleMsgs_{c_suffix}[] = {{")
        for mid in sorted_ids:
            lines.append(f"    {{ 0x{mid:04X}, (const char *)sHostMsg_{c_suffix}_{mid:04X} }},")
        lines.append("    { -1, NULL },")
        lines.append("};")
        lines.append("")

    out_path.write_text("\n".join(lines) + "\n", encoding="ascii")


def check_native_tests(repo_root: pathlib.Path = REPO_ROOT) -> dict:
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m7_native_", dir=build_dir) as tmp:
        td = pathlib.Path(tmp)
        gen_dir = td / "gen"
        inc_dir = td / "inc"
        (inc_dir / "constants").mkdir(parents=True)
        gen_dir.mkdir(parents=True)

        subprocess.check_call(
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
            cwd=str(repo_root),
            stdout=subprocess.DEVNULL,
        )

        for tbl in ("supports", "characters"):
            subprocess.check_call(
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
                cwd=str(repo_root),
                stdout=subprocess.DEVNULL,
            )

        (inc_dir / "grado_m7_generated_tables.inc").write_text(
            '#include "data_supports.c"\n#include "data_characters.c"\n',
            encoding="ascii",
        )
        host_prelude = inc_dir / "grado_m7_host_prelude.h"
        host_prelude.write_text(
            '#include "global.h"\n#undef CONST_DATA\n#define CONST_DATA\n',
            encoding="ascii",
        )
        _emit_host_locale_messages_inc(repo_root, inc_dir / "grado_m7_locale_msgs.inc")

        common = [
            "gcc",
            "-std=gnu11",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Wno-unused-parameter",
            "-Wno-unused-variable",
            "-Wno-unused-but-set-variable",
            "-Wno-missing-field-initializers",
            "-Wno-missing-braces",
            "-Wno-unused-value",
            "-Wno-override-init",
            "-Wno-sign-compare",
            "-Wno-return-type",
            "-Wno-pointer-to-int-cast",
            "-Wno-int-to-pointer-cast",
            "-Wno-address-of-packed-member",
            "-Wno-pointer-sign",
            "-Wno-array-bounds",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DBUGFIX=1",
            f"-I{inc_dir}",
            f"-I{gen_dir}",
            f"-I{repo_root / 'include'}",
            f"-I{repo_root / 'examples/restoration-of-grado/include'}",
            f"-I{repo_root}",
            "-include",
            str(host_prelude),
            "-include",
            str(inc_dir / "constants/msg.h"),
        ]
        sources = [
            repo_root / "examples/restoration-of-grado/m7/test_m7_supports_endings.c",
            repo_root / "examples/restoration-of-grado/providers/ending_details.c",
            repo_root / "src/sysutil.c",
            gen_dir / "msg_data.c",
            repo_root / "src/bmreliance.c",
            repo_root / "src/bmreliance-data.c",
            repo_root / "src/bmtarget.c",
            repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c",
            repo_root / "examples/restoration-of-grado/src/native_flags.c",
            repo_root / "examples/restoration-of-grado/src/state.c",
            repo_root / "examples/restoration-of-grado/src/values.c",
            repo_root / "examples/restoration-of-grado/src/campaign_state.c",
        ]
        objs: list[str] = []
        for idx, src in enumerate(sources):
            obj = td / f"o{idx}.o"
            subprocess.check_call(common + ["-c", str(src), "-o", str(obj)], cwd=str(repo_root))
            objs.append(str(obj))

        bin_path = td / "test_m7_supports_endings"
        subprocess.check_call(
            common + objs + ["-Wl,--gc-sections", "-o", str(bin_path)],
            cwd=str(repo_root),
        )
        out = subprocess.check_output([str(bin_path)], text=True)
        if "ALL M7 NATIVE SUPPORT & PAIRED-ENDING TESTS PASSED!" not in out:
            raise RuntimeError(f"unexpected native test output:\n{out}")
        return {"native_output_lines": len(out.strip().splitlines())}


def _disasm_function(path: pathlib.Path, func_name: str) -> str:
    return subprocess.check_output(
        ["arm-none-eabi-objdump", "-dr", f"--disassemble={func_name}", str(path)],
        text=True,
    )


def _read_elf_bytes(elf: pathlib.Path, start_addr: int, size: int) -> bytes:
    out = subprocess.check_output(
        [
            "arm-none-eabi-objdump",
            "-s",
            f"--start-address=0x{start_addr:08x}",
            f"--stop-address=0x{start_addr + size:08x}",
            str(elf),
        ],
        text=True,
    )
    buf = bytearray()
    for line in out.splitlines():
        m = re.match(r"^\s*[0-9a-fA-F]+\s+((?:[0-9a-fA-F]{8}\s+){1,4})", line)
        if m:
            for chunk in m.group(1).split():
                buf.extend(bytes.fromhex(chunk))
    return bytes(buf[:size])


def _disasm_references_addr(disasm: str, target_addr: int) -> bool:
    """Check whether ARM/Thumb disassembly loads target_addr directly or via section-anchor + imm offset."""
    direct = f"0x{target_addr:08x}"
    if direct in disasm:
        return True
    words = [int(m.group(1), 16) for m in re.finditer(r"\.word\s+0x([0-9a-fA-F]{8})", disasm)]
    imms = [int(m.group(1), 0) for m in re.finditer(r"#(0x[0-9a-fA-F]+|\d+)", disasm)]
    for w in words:
        delta = target_addr - w
        if delta == 0 or (0 < delta <= 0xFF and delta in imms):
            return True
    return False


def check_rom_symbols(
    repo_root: pathlib.Path = REPO_ROOT,
    *,
    elf_path: pathlib.Path | None = None,
) -> dict:
    elf = (
        elf_path.resolve()
        if elf_path is not None
        else repo_root / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"
    )
    if not elf.is_file():
        raise RuntimeError(
            f"missing primary ARM ELF at {elf}; build prerequisite required: "
            "run `make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary` first"
        )
    nm_out = subprocess.check_output(["arm-none-eabi-nm", "-g", str(elf)], text=True)
    syms = {line.split()[-1] for line in nm_out.splitlines() if len(line.split()) >= 3}
    required = {
        "gSupportTalkList",
        "gCharacterEndings_Eirika",
        "gCharacterEndings_Ephraim",
        "gCharacterEndingTitleLut",
        "gCharacterEndingDefeatLut",
        "GetPidTitleTextId",
        "GetPidDefeatType",
        "GetPidDefeatedEndingString",
        "SoloEndingBattleDisp_Init",
        "PairedEndingBattleDisp_Init",
        "CharacterEnding_0",
        "CharacterEnding_StartBattleDisplay",
        "CharacterEnding_StartBattleDisplayText",
        "CharacterEnding_End",
        "EndingBattleInitText",
        "gProcScr_CharacterEndings",
        "gProcScr_EndingBattleDisplay_Text",
        "StartEndingBattleText",
        "EndEndingBattleText",
        "DoesUnitHavePairedEnding",
        "LoadNextCharacterEnding",
        "SupportData_Amelia",
        "SupportData_Duessel",
        "SupportData_Knoll",
        "SupportData_Cormag",
        "SupportData_Natasha",
        "SupportData_Gilliam",
        "SupportData_Ross",
        "SupportData_Innes",
    }
    missing = sorted(required - syms)
    if missing:
        raise RuntimeError(f"missing M7 symbols in primary ARM ELF: {missing}")

    sym_addrs = {
        parts[2]: int(parts[0], 16)
        for line in nm_out.splitlines()
        for parts in [line.split()]
        if len(parts) >= 3
    }
    grado_lut_addr = sym_addrs["gCharacterEndingTitleLut"]
    grado_lut_hex = f"0x{grado_lut_addr:08x}"
    native_lut_addr = sym_addrs.get("GradoNative_gCharacterEndingTitleLut")
    if native_lut_addr is not None and grado_lut_addr == native_lut_addr:
        raise RuntimeError("gCharacterEndingTitleLut aliases GradoNative_gCharacterEndingTitleLut")

    grado_defeat_addr = sym_addrs["gCharacterEndingDefeatLut"]
    grado_defeat_hex = f"0x{grado_defeat_addr:08x}"
    native_defeat_addr = sym_addrs.get("GradoNative_gCharacterEndingDefeatLut")
    if native_defeat_addr is not None and grado_defeat_addr == native_defeat_addr:
        raise RuntimeError("gCharacterEndingDefeatLut aliases GradoNative_gCharacterEndingDefeatLut")

    grado_text_proc_addr = sym_addrs["gProcScr_EndingBattleDisplay_Text"]
    grado_text_proc_hex = f"0x{grado_text_proc_addr:08x}"
    native_text_proc_addr = sym_addrs.get("GradoNative_gProcScr_EndingBattleDisplay_Text")
    if native_text_proc_addr is not None and grado_text_proc_addr == native_text_proc_addr:
        raise RuntimeError("gProcScr_EndingBattleDisplay_Text aliases GradoNative_gProcScr_EndingBattleDisplay_Text")

    ending_obj = elf.parent / "src/ending_details.o"
    # 1. Verify title lookup bindings
    for fn in ("GetPidTitleTextId", "SoloEndingBattleDisp_Init", "PairedEndingBattleDisp_Init"):
        elf_dis = _disasm_function(elf, fn)
        body = "\n".join(elf_dis.splitlines()[6:])
        if native_lut_addr is not None and f"0x{native_lut_addr:08x}" in body:
            raise RuntimeError(f"{fn} in ELF still references GradoNative_gCharacterEndingTitleLut")
        if "GradoNative_GetPidTitleTextId" in body:
            raise RuntimeError(f"{fn} in ELF still calls GradoNative_GetPidTitleTextId")
        if not _disasm_references_addr(body, grado_lut_addr) and "<GetPidTitleTextId>" not in body:
            raise RuntimeError(f"{fn} in ELF does not reference Grado gCharacterEndingTitleLut ({grado_lut_hex})")
        if ending_obj.is_file():
            obj_dis = _disasm_function(ending_obj, fn)
            reloc_lines = [ln for ln in obj_dis.splitlines() if "R_ARM_" in ln]
            if any("GradoNative_" in ln for ln in reloc_lines):
                raise RuntimeError(f"{fn} in ending_details.o still has GradoNative relocation: {reloc_lines}")

    # 2. Verify defeat/retirement/state-dependent text bindings (Findings 4937647487 & 4937647638)
    for fn in ("GetPidDefeatType", "GetPidDefeatedEndingString"):
        elf_dis = _disasm_function(elf, fn)
        body = "\n".join(elf_dis.splitlines()[6:])
        if "GradoNative_" in body:
            raise RuntimeError(f"{fn} in ELF still references GradoNative_* symbol")
        if native_defeat_addr is not None and _disasm_references_addr(body, native_defeat_addr):
            raise RuntimeError(f"{fn} in ELF still references GradoNative_gCharacterEndingDefeatLut")
        if not _disasm_references_addr(body, grado_defeat_addr) and "<GetPidDefeatType>" not in body:
            raise RuntimeError(f"{fn} in ELF does not bind Grado gCharacterEndingDefeatLut ({grado_defeat_hex})")

    ebit_dis = _disasm_function(elf, "EndingBattleInitText")
    ebit_body = "\n".join(ebit_dis.splitlines()[6:])
    if "GradoNative_" in ebit_body:
        raise RuntimeError("EndingBattleInitText in ELF still references GradoNative_* symbol")
    if "<GetPidDefeatedEndingString>" not in ebit_body:
        raise RuntimeError("EndingBattleInitText in ELF does not call Grado GetPidDefeatedEndingString")
    if "<GradoState_ReadSymbol>" not in ebit_body:
        raise RuntimeError("EndingBattleInitText in ELF does not query GradoState_ReadSymbol")

    for fn in (
        "StartEndingBattleText",
        "EndEndingBattleText",
        "CharacterEnding_StartBattleDisplayText",
        "CharacterEnding_0",
        "CharacterEnding_End",
    ):
        elf_dis = _disasm_function(elf, fn)
        body = "\n".join(elf_dis.splitlines()[6:])
        if "GradoNative_" in body:
            raise RuntimeError(f"{fn} in ELF still references GradoNative_* symbol")
        if native_text_proc_addr is not None and f"0x{native_text_proc_addr:08x}" in body:
            raise RuntimeError(f"{fn} in ELF still references GradoNative_gProcScr_EndingBattleDisplay_Text")
        if not _disasm_references_addr(body, grado_text_proc_addr) and "<StartEndingBattleText>" not in body and "<EndEndingBattleText>" not in body:
            raise RuntimeError(f"{fn} in ELF does not bind Grado gProcScr_EndingBattleDisplay_Text ({grado_text_proc_hex})")

    # 3. Verify linked ELF binary tables: gProcScr_EndingBattleDisplay_Text, gProcScr_CharacterEndings,
    #    and gCharacterEndingDefeatLut (exact Thumb pointers and core-4 vs Rein/L'Arachel defeat types).
    text_proc_bytes = _read_elf_bytes(elf, grado_text_proc_addr, 32)
    text_proc_words = [int.from_bytes(text_proc_bytes[i : i + 4], "little") for i in range(0, len(text_proc_bytes), 4)]
    expected_ebit_ptr = sym_addrs["EndingBattleInitText"] | 1
    if expected_ebit_ptr not in text_proc_words:
        raise RuntimeError(f"gProcScr_EndingBattleDisplay_Text in ELF does not call Grado EndingBattleInitText (0x{expected_ebit_ptr:08x})")
    if "GradoNative_EndingBattleInitText" in sym_addrs and (sym_addrs["GradoNative_EndingBattleInitText"] | 1) in text_proc_words:
        raise RuntimeError("gProcScr_EndingBattleDisplay_Text in ELF still calls GradoNative_EndingBattleInitText")

    char_end_bytes = _read_elf_bytes(elf, sym_addrs["gProcScr_CharacterEndings"], 176)
    char_end_words = [int.from_bytes(char_end_bytes[i : i + 4], "little") for i in range(0, len(char_end_bytes), 4)]
    for req_cb in (
        "CharacterEnding_Init",
        "LoadNextCharacterEnding",
        "CharacterEnding_0",
        "CharacterEnding_StartBattleDisplay",
        "CharacterEnding_StartBattleDisplayText",
        "CharacterEnding_End",
    ):
        if (sym_addrs[req_cb] | 1) not in char_end_words:
            raise RuntimeError(f"gProcScr_CharacterEndings in ELF missing Grado callback {req_cb}")

    defeat_lut_bytes = _read_elf_bytes(elf, grado_defeat_addr, 27 * 2)
    defeat_map: dict[int, int] = {}
    for i in range(0, len(defeat_lut_bytes), 2):
        pid, dtype = defeat_lut_bytes[i], defeat_lut_bytes[i + 1]
        if pid == 0:
            break
        defeat_map[pid] = dtype
    if len(defeat_map) != 26:
        raise RuntimeError(f"gCharacterEndingDefeatLut in ELF expected 26 entries, got {len(defeat_map)}")
    core_retreat_pids = {0x1D, 0x0D, 0x1F, 0x0E}  # Duessel, Natasha, Knoll, Cormag
    for pid, dtype in defeat_map.items():
        exp = 2 if pid in core_retreat_pids else 0  # DEFEAT_WOUNDED_REMAINED=2, DEFEAT_DIED=0
        if dtype != exp:
            raise RuntimeError(f"gCharacterEndingDefeatLut pid 0x{pid:02X} has defeatType={dtype}, expected {exp}")
    # Explicitly assert Rein (CHARACTER_INNES=0x0B) & L'Arachel (CHARACTER_LARACHEL=0x19) are DEFEAT_DIED (0)!
    if defeat_map.get(0x0B) != 0 or defeat_map.get(0x19) != 0:
        raise RuntimeError(f"Rein (0x0B) or L'Arachel (0x19) not DEFEAT_DIED in ELF: {defeat_map}")

    return {
        "elf_symbols_verified": len(required),
        "ending_title_lut_addr": grado_lut_hex,
        "ending_defeat_lut_addr": grado_defeat_hex,
        "ending_text_proc_addr": grado_text_proc_hex,
        "defeat_lut_entries": len(defeat_map),
    }


def check_all(repo_root: pathlib.Path = REPO_ROOT) -> dict:
    return {
        "support_graph": check_support_graph(repo_root),
        "support_policy_reserved": check_support_policy_and_reserved(repo_root),
        "support_textbox": check_support_textbox(repo_root),
        "native_tests": check_native_tests(repo_root),
        "rom_symbols": check_rom_symbols(repo_root),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "command",
        choices=[
            "check-all",
            "check-support-graph",
            "check-support-policy",
            "check-support-textbox",
            "check-native-tests",
            "check-rom-symbols",
        ],
    )
    args = ap.parse_args()
    dispatch = {
        "check-all": check_all,
        "check-support-graph": check_support_graph,
        "check-support-policy": check_support_policy_and_reserved,
        "check-support-textbox": check_support_textbox,
        "check-native-tests": check_native_tests,
        "check-rom-symbols": check_rom_symbols,
    }
    res = dispatch[args.command](REPO_ROOT)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
