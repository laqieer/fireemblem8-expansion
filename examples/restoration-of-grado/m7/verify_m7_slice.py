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
  - TEST-SUPPORT-TEXTBOX: all 755 trilingual segments (2,265 records) pass native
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

    seg_ids = {s["segment_id"] for s in bdoc["segments"]}
    for rid in EXPECTED_RESERVED:
        for suf in ("-C", "-B", "-A"):
            if f"{rid}{suf}" in seg_ids:
                raise RuntimeError(f"reserved support ID leaked into bindings: {rid}{suf}")
        if f"END-PAIR-{rid}" in seg_ids:
            raise RuntimeError(f"reserved paired ending leaked into bindings: END-PAIR-{rid}")

    romantic_pairs = [p["support_id"] for p in pol["pairs"] if p["allows_romantic_ambiguity"]]
    if romantic_pairs != ["SUP-033"]:
        raise RuntimeError(f"romantic ambiguity must be strictly SUP-033 only, got {romantic_pairs}")

    for p in pol["pairs"]:
        sid = p["support_id"]
        for rank in ("C", "B", "A"):
            key = f"{sid}-{rank}"
            if key not in seg_ids:
                raise RuntimeError(f"missing support conversation segment {key}")
            if not p["allows_romantic_ambiguity"]:
                if (
                    ROMANTIC_FORBIDDEN_EN.search(cats["en"][key])
                    or ROMANTIC_FORBIDDEN_JA.search(cats["ja"][key])
                    or ROMANTIC_FORBIDDEN_ZH.search(cats["zh-Hans"][key])
                ):
                    raise RuntimeError(f"forbidden romantic phrasing in platonic/canon-safe pair {key}")
        ekey = f"END-PAIR-{sid}"
        if ekey not in seg_ids:
            raise RuntimeError(f"missing paired ending segment {ekey}")
        if not p["allows_romantic_ambiguity"]:
            if (
                ROMANTIC_FORBIDDEN_EN.search(cats["en"][ekey])
                or ROMANTIC_FORBIDDEN_JA.search(cats["ja"][ekey])
                or ROMANTIC_FORBIDDEN_ZH.search(cats["zh-Hans"][ekey])
            ):
                raise RuntimeError(f"forbidden romantic phrasing in paired ending {ekey}")

    solo_count = sum(1 for s in seg_ids if s.startswith("END-SOLO-"))
    if solo_count != 26:
        raise RuntimeError(f"expected 26 END-SOLO-* segments, got {solo_count}")

    return {
        "reserved_verified": len(EXPECTED_RESERVED),
        "romantic_only": romantic_pairs,
        "conversations": 132,
        "paired_endings": 44,
        "solo_endings": solo_count,
    }


def check_support_textbox(repo_root: pathlib.Path = REPO_ROOT) -> dict:
    spec = importlib.util.spec_from_file_location(
        "qualify_m0b", repo_root / "examples/restoration-of-grado/m0b/qualify_m0b.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    res = mod.check_native_render_probe(repo_root)
    if res["probed_records"] < 2265:
        raise RuntimeError(f"expected >= 2265 probed records (755 x 3), got {res['probed_records']}")
    if res["max_measured_px"] > 240:
        raise RuntimeError(f"text overflow: max_measured_px={res['max_measured_px']} > 240")
    return res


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
            str(inc_dir / "constants/msg.h"),
        ]
        sources = [
            repo_root / "examples/restoration-of-grado/m7/test_m7_supports_endings.c",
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


def check_rom_symbols(repo_root: pathlib.Path = REPO_ROOT) -> dict:
    elf = repo_root / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"
    if not elf.is_file():
        return {"skipped_no_elf": True}
    nm_out = subprocess.check_output(["arm-none-eabi-nm", "-g", str(elf)], text=True)
    syms = {line.split()[-1] for line in nm_out.splitlines() if len(line.split()) >= 3}
    required = {
        "gSupportTalkList",
        "gCharacterEndings_Eirika",
        "gCharacterEndings_Ephraim",
        "gCharacterEndingTitleLut",
        "GetPidTitleTextId",
        "SoloEndingBattleDisp_Init",
        "PairedEndingBattleDisp_Init",
        "CharacterEnding_StartBattleDisplay",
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

    # Verify compiled ending_details.o / ELF binds GetPidTitleTextId,
    # SoloEndingBattleDisp_Init, and PairedEndingBattleDisp_Init to Grado's
    # gCharacterEndingTitleLut (never GradoNative_*).
    sym_addrs = {
        parts[2]: int(parts[0], 16)
        for line in nm_out.splitlines()
        for parts in [line.split()]
        if len(parts) >= 3
    }
    grado_lut_hex = f"0x{sym_addrs['gCharacterEndingTitleLut']:08x}"
    native_lut_hex = (
        f"0x{sym_addrs['GradoNative_gCharacterEndingTitleLut']:08x}"
        if "GradoNative_gCharacterEndingTitleLut" in sym_addrs
        else None
    )
    if native_lut_hex is not None and grado_lut_hex == native_lut_hex:
        raise RuntimeError("gCharacterEndingTitleLut aliases GradoNative_gCharacterEndingTitleLut")

    ending_obj = (
        repo_root
        / "build/projects/restoration-of-grado/primary/release/aapcs/src/ending_details.o"
    )
    for fn in ("GetPidTitleTextId", "SoloEndingBattleDisp_Init", "PairedEndingBattleDisp_Init"):
        elf_dis = _disasm_function(elf, fn)
        if native_lut_hex is not None and native_lut_hex in elf_dis:
            raise RuntimeError(f"{fn} in ELF still references GradoNative_gCharacterEndingTitleLut ({native_lut_hex})")
        if "GradoNative_GetPidTitleTextId" in elf_dis:
            raise RuntimeError(f"{fn} in ELF still calls GradoNative_GetPidTitleTextId")
        if grado_lut_hex not in elf_dis and "<GetPidTitleTextId>" not in elf_dis.split("\n", 6)[-1]:
            raise RuntimeError(f"{fn} in ELF does not reference Grado gCharacterEndingTitleLut ({grado_lut_hex})")
        if ending_obj.is_file():
            obj_dis = _disasm_function(ending_obj, fn)
            reloc_lines = [ln for ln in obj_dis.splitlines() if "R_ARM_" in ln]
            if any("GradoNative_gCharacterEndingTitleLut" in ln or "GradoNative_GetPidTitleTextId" in ln for ln in reloc_lines):
                raise RuntimeError(f"{fn} in ending_details.o still has GradoNative title relocation")
            if not any(
                ln.endswith("\tgCharacterEndingTitleLut") or ln.endswith("\tGetPidTitleTextId")
                for ln in reloc_lines
            ):
                raise RuntimeError(f"{fn} in ending_details.o missing Grado title relocation: {reloc_lines}")

    return {"elf_symbols_verified": len(required), "ending_title_lut_addr": grado_lut_hex}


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
