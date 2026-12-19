"""Host, configuration, preprocessor, and compiled-C tests for issue #558 flashcart-safety gates."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "modernize"))
sys.path.insert(0, str(ROOT / "tools" / "gba-playtest" / "tests"))

import expansion_config as ec  # noqa: E402
from host_mode import host_only_enabled  # noqa: E402

HOST_CC = shutil.which("gcc") or shutil.which("cc")
ARM_CC = shutil.which(os.environ.get("MODERN_CC") or "arm-none-eabi-gcc")
ARM_NM = shutil.which(os.environ.get("MODERN_NM") or "arm-none-eabi-nm")


def _build_scratch() -> Path:
    path = ROOT / "build" / "test-tmp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _run(cmd: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("MAKEFLAGS", None)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)


def _preprocess(header: str, *defines: str, body: str = "") -> subprocess.CompletedProcess[str]:
    compiler = ARM_CC or HOST_CC
    if compiler is None:
        raise unittest.SkipTest("no C compiler available for preprocessing")
    cmd = [
        compiler,
        "-std=c89",
        "-pedantic-errors",
        "-Wno-undef",
        "-fsyntax-only",
        "-I",
        str(ROOT / "include"),
        "-I",
        str(ROOT),
        *(f"-D{item}" for item in defines),
        "-x",
        "c",
        "-",
    ]
    return subprocess.run(
        cmd,
        cwd=ROOT,
        input=f'#include "{header}"\n{body}\ntypedef int FlashcartConfigUnit;\n',
        capture_output=True,
        text=True,
        check=False,
    )


class FlashcartConfigurationTests(unittest.TestCase):
    def test_defaults_are_zero_and_preserve_vanilla_identity(self) -> None:
        identity = ec.load_identity(
            ROOT / "config.mk", "release", "aapcs", "16M", repo_root=ROOT
        )
        self.assertEqual(identity.disable_autosave, 0)
        self.assertEqual(identity.flashcart_safe_header, 0)
        self.assertEqual(identity.ezflash_omega, 0)
        self.assertEqual(identity.rom_title, "FIREEMBLEM2E")
        self.assertEqual(identity.rom_game_code, "BE8E")
        self.assertFalse(identity.rom_title_masked)
        self.assertFalse(identity.rom_game_code_masked)

    def test_each_flag_changes_fingerprint_without_touching_save_epoch(self) -> None:
        base = ec.load_identity(ROOT / "config.mk", "release", "aapcs", "16M", repo_root=ROOT)
        no_auto = ec.load_identity(
            ROOT / "config.mk", "release", "aapcs", "16M", repo_root=ROOT, disable_autosave=1
        )
        safe_hdr = ec.load_identity(
            ROOT / "config.mk", "release", "aapcs", "16M", repo_root=ROOT, flashcart_safe_header=1
        )
        omega = ec.load_identity(
            ROOT / "config.mk", "release", "aapcs", "16M", repo_root=ROOT, ezflash_omega=1
        )

        self.assertEqual(omega.disable_autosave, 1)
        self.assertEqual(omega.flashcart_safe_header, 1)
        self.assertEqual(omega.ezflash_omega, 1)
        self.assertEqual(safe_hdr.rom_title, "FE8EXPANSION")
        self.assertEqual(safe_hdr.rom_game_code, "BE8X")
        self.assertEqual(omega.rom_title, "FE8EXPANSION")
        self.assertEqual(omega.rom_game_code, "BE8X")

        fingerprints = {
            base.config_fingerprint,
            no_auto.config_fingerprint,
            safe_hdr.config_fingerprint,
            omega.config_fingerprint,
        }
        self.assertEqual(len(fingerprints), 4)
        for item in (base, no_auto, safe_hdr, omega):
            self.assertEqual(item.save_compat_epoch, base.save_compat_epoch)

    def test_invalid_flag_values_and_contradictions_rejected(self) -> None:
        for flag_kwarg in ("disable_autosave", "flashcart_safe_header", "ezflash_omega"):
            for bad in ("-1", "2", "yes"):
                with self.subTest(flag=flag_kwarg, bad=bad):
                    with self.assertRaises(ec.ConfigError):
                        ec.load_identity(
                            ROOT / "config.mk",
                            "release",
                            "aapcs",
                            "16M",
                            repo_root=ROOT,
                            **{flag_kwarg: bad},
                        )

        for contradiction in (
            {"ezflash_omega": 1, "disable_autosave": 0},
            {"ezflash_omega": 1, "flashcart_safe_header": 0},
        ):
            with self.subTest(contradiction=contradiction):
                with self.assertRaises(ec.ConfigError):
                    ec.load_identity(
                        ROOT / "config.mk",
                        "release",
                        "aapcs",
                        "16M",
                        repo_root=ROOT,
                        **contradiction,
                    )

    def test_safe_header_rejects_vanilla_fe_codes_and_titles_but_preserves_custom_and_project_titles(
        self,
    ) -> None:
        for bad_code in (*ec.FLASHCART_VANILLA_FE_GAME_CODES, "FE8X", "FXYZ"):
            with self.subTest(bad_code=bad_code):
                with self.assertRaises(ec.ConfigError):
                    ec.load_identity(
                        ROOT / "config.mk",
                        "release",
                        "aapcs",
                        "16M",
                        repo_root=ROOT,
                        flashcart_safe_header=1,
                        rom_game_code=bad_code,
                    )

        for vanilla_title in ec.FLASHCART_VANILLA_FE_ROM_TITLES:
            with self.subTest(vanilla_title=vanilla_title):
                with self.assertRaises(ec.ConfigError):
                    ec.load_identity(
                        ROOT / "config.mk",
                        "release",
                        "aapcs",
                        "16M",
                        repo_root=ROOT,
                        flashcart_safe_header=1,
                        rom_title=vanilla_title,
                    )

        custom = ec.load_identity(
            ROOT / "config.mk",
            "release",
            "aapcs",
            "16M",
            repo_root=ROOT,
            flashcart_safe_header=1,
            rom_title="MY CUSTOM",
            rom_game_code="MY01",
        )
        self.assertEqual(custom.rom_title, "MY CUSTOM")
        self.assertEqual(custom.rom_game_code, "MY01")
        self.assertFalse(custom.rom_title_masked)
        self.assertFalse(custom.rom_game_code_masked)

        grado = ec.load_identity(
            ROOT / "config.mk",
            "release",
            "aapcs",
            "32M",
            repo_root=ROOT,
            project="restoration-of-grado",
            project_profile="primary",
            ezflash_omega=1,
        )
        self.assertEqual(grado.rom_title, "GRADO RESTOR")
        self.assertEqual(grado.rom_game_code, "BE8X")
        self.assertEqual(grado.disable_autosave, 1)
        self.assertEqual(grado.flashcart_safe_header, 1)
        self.assertEqual(grado.ezflash_omega, 1)

    def test_configure_help_persistence_and_contradiction_rejection(self) -> None:
        help_res = _run([str(ROOT / "configure"), "--help"])
        self.assertEqual(help_res.returncode, 0, help_res.stderr)
        for option in (
            "--enable-disable-autosave",
            "--enable-flashcart-safe-header",
            "--enable-ezflash-omega",
        ):
            self.assertIn(option, help_res.stdout)

        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            work = Path(tmp)
            ok = _run([str(ROOT / "configure"), "--enable-ezflash-omega"], cwd=work)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            fragment = (work / "config.autotools.mk").read_text(encoding="utf-8")
            self.assertIn("EXPANSION_EZFLASH_OMEGA := 1", fragment)

            make_contradict = _run(
                [
                    "make",
                    "-f",
                    str(work / "GNUmakefile"),
                    "-n",
                    "expansion-modern-cohort",
                    "EXPANSION_DISABLE_AUTOSAVE=0",
                ],
                cwd=work,
            )
            self.assertNotEqual(make_contradict.returncode, 0)
            self.assertIn("EXPANSION_EZFLASH_OMEGA=1", make_contradict.stdout + make_contradict.stderr)

        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            work = Path(tmp)
            bad = _run(
                [
                    str(ROOT / "configure"),
                    "--enable-ezflash-omega",
                    "--disable-disable-autosave",
                ],
                cwd=work,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("EXPANSION_EZFLASH_OMEGA=1", bad.stdout + bad.stderr)

        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            work = Path(tmp)
            explicit_no = _run(
                [str(ROOT / "configure"), "--disable-flashcart-safe-header"],
                cwd=work,
            )
            self.assertEqual(explicit_no.returncode, 0, explicit_no.stdout + explicit_no.stderr)
            make_contradict = _run(
                [
                    "make",
                    "-f",
                    str(work / "GNUmakefile"),
                    "-n",
                    "expansion-modern-cohort",
                    "EXPANSION_EZFLASH_OMEGA=1",
                ],
                cwd=work,
            )
            self.assertNotEqual(make_contradict.returncode, 0)
            self.assertIn("EXPANSION_EZFLASH_OMEGA=1", make_contradict.stdout + make_contradict.stderr)

    def test_make_dry_run_threads_resolved_macros_and_rejects_archival(self) -> None:
        dry = _run(
            [
                "make",
                "--no-print-directory",
                "-n",
                "expansion-modern-cohort",
                "EXPANSION_EZFLASH_OMEGA=1",
            ]
        )
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("-DFE8_EXPANSION_DISABLE_AUTOSAVE=1", dry.stdout)
        self.assertIn("-DFE8_EXPANSION_FLASHCART_SAFE_HEADER=1", dry.stdout)
        self.assertIn("-DFE8_EXPANSION_EZFLASH_OMEGA=1", dry.stdout)
        self.assertIn("FE8EXPANSION", dry.stdout)
        self.assertIn("BE8X", dry.stdout)

        for var in (
            "EXPANSION_DISABLE_AUTOSAVE=1",
            "EXPANSION_FLASHCART_SAFE_HEADER=1",
            "EXPANSION_EZFLASH_OMEGA=1",
        ):
            with self.subTest(var=var):
                legacy = _run(["make", "-n", "legacy", "MAKE=:", var])
                self.assertNotEqual(legacy.returncode, 0)
                self.assertIn("unsupported by the archival lane", legacy.stdout + legacy.stderr)

        # Isolated flashcart check targets must ignore ambient/configured overrides.
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            work = Path(tmp)
            cfg = _run(
                [
                    str(ROOT / "configure"),
                    "--disable-disable-autosave",
                    "--disable-flashcart-safe-header",
                ],
                cwd=work,
            )
            self.assertEqual(cfg.returncode, 0, cfg.stdout + cfg.stderr)
            isolated = _run(
                [
                    "make",
                    "-f",
                    str(work / "GNUmakefile"),
                    "--no-print-directory",
                    "-n",
                    "expansion-modern-flashcart-check",
                ],
                cwd=work,
            )
            self.assertEqual(isolated.returncode, 0, isolated.stdout + isolated.stderr)
            self.assertIn("EXPANSION_DISABLE_AUTOSAVE=1", isolated.stdout)
            self.assertIn("EXPANSION_FLASHCART_SAFE_HEADER=1", isolated.stdout)
            self.assertIn("EXPANSION_EZFLASH_OMEGA=1", isolated.stdout)
            self.assertIn("EXPANSION_ROM_GAME_CODE=BE8X", isolated.stdout)
            self.assertIn("EXPANSION_ROM_GAME_CODE=BE8E", isolated.stdout)

        for target, overrides in (
            (
                "expansion-modern-flashcart-enabled-rom",
                ("EXPANSION_DISABLE_AUTOSAVE=0", "EXPANSION_FLASHCART_SAFE_HEADER=0", "EXPANSION_ROM_TITLE=FIREEMBLEM2E", "EXPANSION_ROM_GAME_CODE=BE8E"),
            ),
            (
                "expansion-modern-flashcart-disabled-rom",
                ("EXPANSION_EZFLASH_OMEGA=1", "EXPANSION_ROM_TITLE=FE8EXPANSION", "EXPANSION_ROM_GAME_CODE=BE8X"),
            ),
        ):
            with self.subTest(target=target):
                isolated = _run(["make", "--no-print-directory", "-n", target, *overrides])
                self.assertEqual(isolated.returncode, 0, isolated.stdout + isolated.stderr)

    def test_c_preprocessor_defaults_and_contradiction_guards(self) -> None:
        default = _preprocess(
            "expansion_config.h",
            body=(
                "#if FE8_EXPANSION_DISABLE_AUTOSAVE || FE8_EXPANSION_FLASHCART_SAFE_HEADER || FE8_EXPANSION_EZFLASH_OMEGA\n"
                "#error expected zero defaults\n"
                "#endif\n"
            ),
        )
        self.assertEqual(default.returncode, 0, default.stderr)

        for bad_defs in (
            ("FE8_EXPANSION_EZFLASH_OMEGA=1", "FE8_EXPANSION_DISABLE_AUTOSAVE=0", "FE8_EXPANSION_FLASHCART_SAFE_HEADER=1"),
            ("FE8_EXPANSION_EZFLASH_OMEGA=1", "FE8_EXPANSION_DISABLE_AUTOSAVE=1", "FE8_EXPANSION_FLASHCART_SAFE_HEADER=0"),
            ("FE8_EXPANSION_DISABLE_AUTOSAVE=2",),
            ("FE8_EXPANSION_FLASHCART_SAFE_HEADER=bad",),
            ("FE8_EXPANSION_EZFLASH_OMEGA=-1",),
        ):
            with self.subTest(bad_defs=bad_defs):
                res = _preprocess("expansion_config.h", *bad_defs)
                self.assertNotEqual(res.returncode, 0)

        derived = _preprocess(
            "expansion_config.h",
            "FE8_EXPANSION_EZFLASH_OMEGA=1",
            body=(
                "#if !FE8_EXPANSION_DISABLE_AUTOSAVE || !FE8_EXPANSION_FLASHCART_SAFE_HEADER\n"
                "#error expected FE8_EXPANSION_EZFLASH_OMEGA=1 to imply both sub-gates\n"
                "#endif\n"
            ),
        )
        self.assertEqual(derived.returncode, 0, derived.stderr)

    def test_config_mk_opt_in_reaches_modern_and_rejects_archival(self) -> None:
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            # Verify Makefile reads config.mk before fallback defaults & archival guards.
            cfg_mk = Path(tmp) / "config.mk"
            cfg_text, count = re.subn(
                r"^EXPANSION_EZFLASH_OMEGA\s*\?=\s*0\s*$",
                "EXPANSION_EZFLASH_OMEGA ?= 1",
                (ROOT / "config.mk").read_text(encoding="utf-8"),
                flags=re.MULTILINE,
            )
            self.assertEqual(count, 1)
            cfg_mk.write_text(cfg_text, encoding="utf-8")
            probe_mk = Path(tmp) / "probe.mk"
            probe_mk.write_text(
                (ROOT / "Makefile")
                .read_text(encoding="utf-8")
                .replace("-include config.mk", f"-include {cfg_mk}")
                .replace("include project_selection.mk", f"include {ROOT / 'project_selection.mk'}"),
                encoding="utf-8",
            )
            legacy = _run(["make", "-f", str(probe_mk), "-n", "legacy", "MAKE=:"])
            self.assertNotEqual(legacy.returncode, 0)
            self.assertIn("unsupported by the archival lane", legacy.stdout + legacy.stderr)

            # Also verify an edited config.mk in a standalone worktree reaches modern.mk.
            tree = Path(tmp) / "tree"
            tree.mkdir()
            for entry in ROOT.iterdir():
                if entry.name in ("build", "config.mk", "config.autotools.mk", "GNUmakefile"):
                    continue
                (tree / entry.name).symlink_to(entry)
            (tree / "config.mk").write_text(cfg_text, encoding="utf-8")
            modern = _run(
                ["make", "--no-print-directory", "-n", "expansion-modern-cohort"],
                cwd=tree,
            )
            self.assertEqual(modern.returncode, 0, modern.stdout + modern.stderr)
            self.assertIn("-DFE8_EXPANSION_EZFLASH_OMEGA=1", modern.stdout)
            self.assertIn("-DFE8_EXPANSION_DISABLE_AUTOSAVE=1", modern.stdout)
            self.assertIn("-DFE8_EXPANSION_FLASHCART_SAFE_HEADER=1", modern.stdout)
            self.assertIn("FE8EXPANSION", modern.stdout)
            self.assertIn("BE8X", modern.stdout)

    def test_project_header_verification_accepts_selected_project_title(self) -> None:
        sys.path.insert(0, str(ROOT / "tools" / "gba-playtest"))
        import finalize_rom_header as frh
        import run_flashcart_checks as rfc

        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            work = Path(tmp)
            en_id = ec.load_identity(
                ROOT / "config.mk",
                "release",
                "aapcs",
                "32M",
                repo_root=ROOT,
                project="restoration-of-grado",
                project_profile="primary",
                ezflash_omega=1,
            )
            dis_id = ec.load_identity(
                ROOT / "config.mk",
                "release",
                "aapcs",
                "32M",
                repo_root=ROOT,
                project="restoration-of-grado",
                project_profile="primary",
                ezflash_omega=0,
            )
            for label, identity in (("enabled", en_id), ("disabled", dis_id)):
                meta_path = work / f"{label}.json"
                rom_path = work / f"{label}.gba"
                meta_dict = identity.to_dict()
                meta_path.write_text(json.dumps(meta_dict), encoding="utf-8")
                rom = bytearray(b"\x00" * identity.rom_size_bytes)
                rom[0xB2] = 0x96
                # Embed a matching ExpansionMetadata record at 0x200.
                import verify_rom_header as vrh

                packed_meta = vrh.EXPANSION_METADATA_STRUCT.pack(
                    vrh.EXPANSION_METADATA_MAGIC,
                    identity.version_major,
                    identity.version_minor,
                    identity.version_patch,
                    0,
                    identity.version_packed,
                    identity.version_string.encode("ascii"),
                    identity.build_commit.encode("ascii"),
                    identity.config_fingerprint.encode("ascii"),
                    identity.config_preset.encode("ascii"),
                    identity.abi.encode("ascii"),
                    identity.rom_title.encode("ascii"),
                    identity.rom_game_code.encode("ascii"),
                    identity.rom_maker_code.encode("ascii"),
                    identity.rom_revision,
                    identity.rom_size_bytes,
                    identity.enabled_locale_mask,
                    identity.default_locale_id,
                    identity.pseudo_locale_enabled,
                    b"\x00\x00",
                )
                rom[0x200 : 0x200 + len(packed_meta)] = packed_meta
                rom_path.write_bytes(bytes(rom))
                frh.finalize_rom_header(
                    rom_path,
                    title=identity.rom_title,
                    game_code=identity.rom_game_code,
                    maker_code=identity.rom_maker_code,
                    revision=identity.rom_revision,
                )

            en_meta, dis_meta = rfc._verify_headers_and_metadata(
                work / "enabled.gba",
                work / "enabled.json",
                work / "disabled.gba",
                work / "disabled.json",
                "release",
            )
            self.assertEqual(en_meta["rom_title"], "GRADO RESTOR")
            self.assertEqual(en_meta["rom_game_code"], "BE8X")
            self.assertEqual(dis_meta["rom_title"], "GRADO RESTOR")
            self.assertEqual(dis_meta["rom_game_code"], "BE8E")

            # Seed SRAM built from metadata honors resolved epoch (e.g. Grado 256) and locale.
            import save_format_tool as sft
            from scripts.localization import schema as locale_schema

            seed_path = work / "seed.sav"
            rfc._write_seed_sram(seed_path, en_meta)
            seed_bytes = seed_path.read_bytes()
            self.assertEqual(sft.classify_image(seed_bytes, en_meta["save_compat_epoch"]), sft.SAVE_COMPAT_CURRENT)
            prefs_start = sft.META_OFFSET + sft.META_CHECKSUM_DOMAIN + 2 + sft.EXPANSION_USER_PREFS_META_OFFSET
            prefs_raw = seed_bytes[prefs_start : prefs_start + sft.EXPANSION_USER_PREFS_SIZE]
            prefs_state, _ = sft.classify_user_prefs_bytes(
                prefs_raw, locale_schema.LOCALE_COUNT, en_meta["enabled_locale_mask"]
            )
            self.assertEqual(prefs_state, sft.EXPANSION_USER_PREFS_VALID)

            # Supplemental Makefile overrides outside config.mk must reach both metadata and C.
            supp_mk = Path(tmp) / "supp.mk"
            supp_mk.write_text(
                "\n".join(
                    (
                        "EXPANSION_ROM_TITLE := MYHACK",
                        "EXPANSION_ROM_GAME_CODE := MY01",
                        "EXPANSION_DISABLE_AUTOSAVE := 1",
                        f"include {ROOT / 'Makefile'}",
                    )
                )
                + "\n",
                encoding="utf-8",
            )
            supp_off = _run(
                [
                    "make",
                    "-f",
                    str(supp_mk),
                    "--no-print-directory",
                    "-n",
                    "expansion-modern-cohort",
                ]
            )
            self.assertEqual(supp_off.returncode, 0, supp_off.stdout + supp_off.stderr)
            self.assertIn("MYHACK", supp_off.stdout)
            self.assertIn("MY01", supp_off.stdout)
            self.assertIn("-DFE8_EXPANSION_DISABLE_AUTOSAVE=1", supp_off.stdout)

            supp_on = _run(
                [
                    "make",
                    "-f",
                    str(supp_mk),
                    "--no-print-directory",
                    "-n",
                    "expansion-modern-cohort",
                    "EXPANSION_FLASHCART_SAFE_HEADER=1",
                ]
            )
            self.assertEqual(supp_on.returncode, 0, supp_on.stdout + supp_on.stderr)
            self.assertIn("MYHACK", supp_on.stdout)
            self.assertIn("MY01", supp_on.stdout)
            self.assertIn("-DFE8_EXPANSION_FLASHCART_SAFE_HEADER=1", supp_on.stdout)

            # Verify runtime scope rejects non-default project explicitly instead of running vanilla 15x10 map assertions.
            with self.assertRaisesRegex(rfc.FlashcartCheckError, "FE8_PROJECT=default"):
                rfc._verify_runtime(
                    work / "enabled.gba",
                    work / "enabled.gba",
                    en_meta,
                    work / "disabled.gba",
                    work / "disabled.gba",
                    "release",
                    work,
                )

    def test_invalid_configured_subgates_rejected_even_when_omega_enabled(self) -> None:
        base_text = (ROOT / "config.mk").read_text(encoding="utf-8")
        for key in ("EXPANSION_DISABLE_AUTOSAVE", "EXPANSION_FLASHCART_SAFE_HEADER"):
            for bad in ("2", "bad"):
                with self.subTest(key=key, bad=bad):
                    with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
                        cfg_mk = Path(tmp) / "config.mk"
                        cfg_text, count = re.subn(
                            rf"^{key}\s*\?=\s*0\s*$",
                            f"{key} ?= {bad}",
                            base_text,
                            flags=re.MULTILINE,
                        )
                        self.assertEqual(count, 1)
                        cfg_mk.write_text(cfg_text, encoding="utf-8")
                        with self.assertRaises(ec.ConfigError):
                            ec.load_identity(
                                cfg_mk,
                                "release",
                                "aapcs",
                                "16M",
                                repo_root=ROOT,
                                ezflash_omega=1,
                            )


class FlashcartAutosaveBehaviorTests(unittest.TestCase):
    def test_pid_stats_record_lose_data_skips_sram_writes_when_autosave_disabled(self) -> None:
        if HOST_CC is None:
            self.skipTest("no host C compiler available")

        driver_c = r"""
#include <stdio.h>
#include <string.h>
#include "global.h"
#include "worldmap.h"
#include "bmbattle.h"
#include "bmsave.h"
#include "bm.h"

struct BmSt gBmSt;
struct PlaySt gPlaySt;
struct GMapData gGMData;
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
u8 gGenericBuffer[0x2000];
struct SaveBlocks *gSram = (struct SaveBlocks *)0x0E000000;

static struct SaveBlocks sFakeSram;
static int sSramWriteCalls = 0;
static int sBlockInfoWriteCalls = 0;

void CpuSet(const void *src, void *dst, u32 mode) {
    u32 count = mode & 0x1FFFFFu;
    size_t bytes = (mode & (1u << 26)) ? count * 4 : count * 2;
    if (mode & (1u << 24)) {
        if (mode & (1u << 26)) {
            u32 val = *(const u32 *)src;
            u32 *d = (u32 *)dst;
            u32 i;
            for (i = 0; i < count; ++i)
                d[i] = val;
        } else {
            u16 val = *(const u16 *)src;
            u16 *d = (u16 *)dst;
            u32 i;
            for (i = 0; i < count; ++i)
                d[i] = val;
        }
    } else {
        memcpy(dst, src, bytes);
    }
}
bool IsSramWorking(void) { return true; }
const struct CharacterData *GetCharacterData(int id) {
    static struct CharacterData chars[4];
    chars[1].number = 1;
    chars[1].affinity = 1;
    return &chars[id];
}
u32 GetBattleMapKind(void) { return 0; }
int GetLastSuspendSaveId(void) { return 0; }
void *GetSaveWriteAddr(int index) {
    if (index >= SAVE_ID_SUSPEND)
        return &sFakeSram.suspendSaveBlocks[index - SAVE_ID_SUSPEND];
    return &sFakeSram.gameSaveBlocks[index];
}
u32 WriteAndVerifySramFast(void const *src, void *dest, u32 size) {
    (void)src;
    (void)dest;
    (void)size;
    sSramWriteCalls++;
    return 0;
}
bool ReadSaveBlockInfo(struct SaveBlockInfo *buf, int index) {
    (void)index;
    memset(buf, 0, sizeof(*buf));
    return true;
}
void WriteSaveBlockInfo(struct SaveBlockInfo *buf, int index) {
    (void)buf;
    (void)index;
    sBlockInfoWriteCalls++;
}
int GetPartyTotalGoldValue(void) { return 0; }
void SetPartyGoldAmount(s32 amount) { (void)amount; }
int GetUnitCurrentHp(struct Unit *unit) { return unit ? unit->curHP : 0; }
bool IsSaveValid(int index) { (void)index; return false; }
void ReadGameSavePlaySt(int slot, struct PlaySt *buf) { (void)slot; memset(buf, 0, sizeof(*buf)); }
bool EnsureGlobalSaveInfoLoaded(struct GlobalSaveInfo *buf) { memset(buf, 0, sizeof(*buf)); return true; }
bool CheckFlag(int flag) { (void)flag; return false; }
u32 GetGameClock(void) { return 0; }
bool DebugToolsPhaseControl_GetSerializedSuspendTurn(u16 *turn) { (void)turn; return false; }
void DebugToolsPhaseControl_RestorePersistentTurnForChapterTransition(void) {}
void ReadSramFast(void const *src, void *dest, u32 size) { memset(dest, 0, size); (void)src; }
bool ReadGlobalSaveInfo(struct GlobalSaveInfo *buf) { memset(buf, 0, sizeof(*buf)); return true; }
void WriteGlobalSaveInfo(struct GlobalSaveInfo *header) { (void)header; }

int main(void) {
    struct UnitUsageStats *bwl;
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    ClearPidStats();
    bwl = GetPidStats(1);
    if (bwl == NULL) {
        fprintf(stderr, "missing BWL entry\n");
        return 1;
    }
    PidStatsRecordLoseData(1);
    if (bwl->lossAmt != 1) {
        fprintf(stderr, "lossAmt=%u expected 1\n", bwl->lossAmt);
        return 1;
    }
#if FE8_EXPANSION_DISABLE_AUTOSAVE
    if (sSramWriteCalls != 0 || sBlockInfoWriteCalls != 0) {
        fprintf(stderr, "unexpected SRAM writes when disabled: sram=%d info=%d\n",
                sSramWriteCalls, sBlockInfoWriteCalls);
        return 1;
    }
#else
    if (sSramWriteCalls != 2 || sBlockInfoWriteCalls != 2) {
        fprintf(stderr, "expected vanilla SRAM writes: sram=%d info=%d\n",
                sSramWriteCalls, sBlockInfoWriteCalls);
        return 1;
    }
#endif
    printf("BWL_AUTOSAVE_TEST: PASS\n");
    return 0;
}
"""
        for disabled in (0, 1):
            with self.subTest(disabled=disabled):
                with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
                    work = Path(tmp)
                    driver_path = work / "driver.c"
                    driver_path.write_text(driver_c, encoding="utf-8")
                    exe = work / "bwl_test"
                    res = _run(
                        [
                            HOST_CC,
                            "-std=gnu11",
                            "-Wall",
                            "-Wextra",
                            "-I",
                            str(ROOT / "include"),
                            "-I",
                            str(ROOT),
                            f"-DFE8_EXPANSION_DISABLE_AUTOSAVE={disabled}",
                            str(ROOT / "src" / "bmsave-bwl.c"),
                            str(driver_path),
                            "-o",
                            str(exe),
                        ]
                    )
                    self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                    run_res = _run([str(exe)])
                    self.assertEqual(run_res.returncode, 0, run_res.stdout + run_res.stderr)
                    self.assertIn("BWL_AUTOSAVE_TEST: PASS", run_res.stdout)

    def test_arm_objects_drop_auto_write_suspend_save_but_keep_manual_suspend(self) -> None:
        if host_only_enabled() or ARM_CC is None or ARM_NM is None:
            self.skipTest("ARM cross-compiler/nm required (skipped in host-only mode)")

        auto_sources = (
            "src/bm.c",
            "src/playerphase.c",
            "src/cp_decide.c",
            "src/bmbattle.c",
            "src/bmarena.c",
            "src/bmtrap.c",
        )
        manual_source = "src/uiarena.c"

        for disabled in (0, 1):
            with self.subTest(disabled=disabled):
                with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
                    work = Path(tmp)
                    (work / "expansion_msg_ids.h").write_text(
                        "#define EXP_MSG_RAW_SURFACE_UNIT_ACTION_SUMMON 33u\n"
                        "#define EXP_MSG_RAW_SURFACE_UNIT_ACTION_CALL_MONSTER 34u\n",
                        encoding="utf-8",
                    )
                    for rel in (*auto_sources, manual_source):
                        obj = work / (Path(rel).stem + ".o")
                        res = _run(
                            [
                                ARM_CC,
                                "-mcpu=arm7tdmi",
                                "-mthumb",
                                "-mthumb-interwork",
                                "-std=gnu11",
                                "-fgnu89-inline",
                                "-ffreestanding",
                                "-O2",
                                "-Wall",
                                "-Wextra",
                                "-Werror=implicit-function-declaration",
                                "-Werror=strict-prototypes",
                                "-I",
                                str(work),
                                "-I",
                                str(ROOT / "include"),
                                "-I",
                                str(ROOT),
                                "-DMODERN=1",
                                "-DNONMATCHING=1",
                                "-DBUGFIX=1",
                                "-DFE8_EXPANSION_MODERN_BUILD=1",
                                f"-DFE8_EXPANSION_DISABLE_AUTOSAVE={disabled}",
                                "-c",
                                str(ROOT / rel),
                                "-o",
                                str(obj),
                            ]
                        )
                        self.assertEqual(res.returncode, 0, f"{rel}:\n{res.stdout}{res.stderr}")
                        nm_res = _run([ARM_NM, "-u", str(obj)])
                        self.assertEqual(nm_res.returncode, 0, nm_res.stderr)
                        undefs = {line.split()[-1] for line in nm_res.stdout.splitlines() if line.split()}
                        if rel == manual_source:
                            self.assertIn("WriteSuspendSave", undefs, f"{rel} must retain manual WriteSuspendSave")
                        elif disabled:
                            self.assertNotIn("WriteSuspendSave", undefs, f"{rel} must drop WriteSuspendSave when disabled")
                        else:
                            self.assertIn("WriteSuspendSave", undefs, f"{rel} must keep WriteSuspendSave when enabled")


if __name__ == "__main__":
    unittest.main()
