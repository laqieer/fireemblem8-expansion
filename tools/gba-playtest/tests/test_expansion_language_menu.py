"""Issue #18 sprint 3 host tests -- first-start language selector /
settings submenu runtime glue (include/expansion_language_menu.h,
src/expansion_language_menu.c) and its guarded integration points
(src/gamecontrol.c, src/uiconfig.c, src/save_compat_menu.c,
src/debugtools_registry.c).

Two kinds of proof, both executable with no ARM/GBA/mgba environment:

1. Behavioral -- compiles and *executes* the real pure startup and
   settings-row decision functions against startup state combinations
   and the 1/2/3/4/>4-locale inline/More thresholds.

2. Semantic integration -- executes the production locale-name formatter
   and startup initializer, compiles the real modern/default Config
   objects, parses generated catalog data, and binds the five-locale More
   route to deterministic scenario state. Structural checks remain only
   for the explicitly documented ABI and legacy-rendering boundaries.

Full runtime behavior (blocking selector, inline Config choices, More
submenu lifecycle, cache invalidation) is proven separately by
tools/gba-playtest scenarios.
"""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
INCLUDE_DIRS = [REPO_ROOT / "include", REPO_ROOT / "include" / "generated"]
C_FIXTURES_DIR = Path(__file__).resolve().parent / "c"
LOCALE_REGISTRY = REPO_ROOT / "texts" / "expansion" / "registry.json"

LANGUAGE_MENU_HEADER = REPO_ROOT / "include" / "expansion_language_menu.h"
LANGUAGE_MENU_SRC = REPO_ROOT / "src" / "expansion_language_menu.c"
LANGUAGE_MENU_HOST_STUBS = C_FIXTURES_DIR / "debugtools_lifecycle_host_stubs.c"
GAMECONTROL_SRC = REPO_ROOT / "src" / "gamecontrol.c"
UICONFIG_HEADER = REPO_ROOT / "include" / "uiconfig.h"
UICONFIG_SRC = REPO_ROOT / "src" / "uiconfig.c"
SAVE_COMPAT_MENU_SRC = REPO_ROOT / "src" / "save_compat_menu.c"
DEBUGTOOLS_REGISTRY_SRC = REPO_ROOT / "src" / "debugtools_registry.c"
DEBUGTOOLS_HEADER = REPO_ROOT / "include" / "expansion_debugtools.h"
CJK_SETTINGS_SCENARIO = (
    REPO_ROOT / "tools" / "gba-playtest" / "scenarios"
    / "locale-cjk-settings-inline-modern-debug.json"
)
CJK_SETTINGS_FINGERPRINT = (
    REPO_ROOT / "tools" / "gba-playtest" / "fingerprints"
    / "locale-cjk-settings-inline-modern-debug.json"
)
MORE_SETTINGS_SCENARIO = (
    REPO_ROOT / "tools" / "gba-playtest" / "scenarios"
    / "locale-settings-more-eu-modern-debug.json"
)
MORE_SETTINGS_FINGERPRINT = (
    REPO_ROOT / "tools" / "gba-playtest" / "fingerprints"
    / "locale-settings-more-eu-modern-debug.json"
)
TEST_WORK_ROOT = REPO_ROOT / ".test-work"

CC = shutil.which("gcc") or shutil.which("cc")
ARM_CC = shutil.which("arm-none-eabi-gcc")
NM = shutil.which("nm")
HOST_C_STANDARD_FLAGS = ("-std=gnu11",)
ARM_AAPCS_CFLAGS = (
    "-mcpu=arm7tdmi",
    "-mthumb",
    "-mthumb-interwork",
    "-mabi=aapcs",
    "-std=gnu11",
    "-fgnu89-inline",
    "-ffreestanding",
)
STRICT_ABI_WARNING_FLAGS = (
    "-Wall",
    "-Wextra",
    "-Werror",
    "-Werror=missing-field-initializers",
    "-Werror=incompatible-pointer-types",
    "-Werror=pointer-sign",
    "-Werror=int-conversion",
)
HOST_C_RUNTIME_SYMBOLS = {"memset"}
XMAP_POISON_SYMBOL = "fe8_xmap_dependency_forbidden"
XMAP_DEPENDENCY_TOKENS = (
    "XMAP_MAGIC", "SAVEMAGIC32_XMAP", "SAVE_ID_XMAP", "SAVEBLOCK_KIND_XMAP",
    "SRAM_SIZE_XMAP", "SRAM_OFFSET_XMAP", "EWRAM_XMAP_SIZE", "xmap",
    "gExtraMapSaveHead", "gExtraMapInfo", "gpSramExtraData",
    "ReadExtraMapSaveHead", "GetExtraMapMapReadAddr", "GetExtraMapMapSize",
    "GetExtraMapInfoReadAddr", "GetExtraMapInfoSize", "ExtraMapChecksum",
    "IsExtraMapAvailable", "ReadExtraMapInfo", "IsValidExtraMapAvilable",
)


def _skip_if_no_host_compiler():
    if CC is None:
        raise unittest.SkipTest("no host C compiler (gcc/cc) available")


def _include_flags():
    flags = []
    for d in INCLUDE_DIRS:
        flags += ["-I", str(d)]
    return flags


def _compile(
    work_dir: Path,
    src: Path,
    obj_name: str,
    defines=(),
    *,
    extra_include_dirs=(),
    extra_includes=(),
    extra_cflags=(),
    compiler=None,
    base_cflags=None,
    suppress_warnings=True,
):
    obj = work_dir / obj_name
    cc = CC if compiler is None else compiler
    std_flags = HOST_C_STANDARD_FLAGS if base_cflags is None else base_cflags
    cmd = [cc, *std_flags, "-c"]
    if suppress_warnings:
        cmd.append("-w")
    cmd += _include_flags() + list(extra_cflags)
    for directory in (*extra_include_dirs, *extra_includes):
        cmd += ["-I", str(directory)]
    for d in defines:
        cmd += ["-D", d]
    cmd += [str(src), "-o", str(obj)]
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr, obj


def _generate_locale_catalog(work_dir: Path) -> Path:
    generated = work_dir / "generated"
    completed = subprocess.run(
        [sys.executable, "-m", "scripts.localization.cli", "generate", "--out-dir", str(generated)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    return generated


def _link(work_dir: Path, objects, exe_name: str, extra_ldflags=()):
    exe = work_dir / exe_name
    cmd = [CC] + [str(o) for o in objects] + list(extra_ldflags) + ["-o", str(exe)]
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr, exe


def _run(exe: Path):
    proc = subprocess.run([str(exe)], capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def _undefined_symbols(obj: Path) -> set[str]:
    completed = subprocess.run(
        [NM, "--undefined-only", str(obj)], capture_output=True, text=True
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    return {line.split()[-1] for line in completed.stdout.splitlines() if line.split()}


def _defined_symbols(obj: Path) -> set[str]:
    completed = subprocess.run(
        [NM, "--extern-only", "--defined-only", str(obj)],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    return {line.split()[-1] for line in completed.stdout.splitlines() if line.split()}


def _compile_with_xmap_poison(work_dir: Path, source: Path, generated: Path, inject=False):
    wrapper = work_dir / (source.stem + ("-xmap-injected.c" if inject else "-xmap-clean.c"))
    text = (
        '#include "global.h"\n#include "bmsave.h"\n'
        f"extern int {XMAP_POISON_SYMBOL};\n"
        + "".join(
            f"#define {token} {XMAP_POISON_SYMBOL}\n"
            for token in XMAP_DEPENDENCY_TOKENS
        )
        + f'#include "{source}"\n'
    )
    if inject:
        text += "int fe8_xmap_adversary(void) { return XMAP_MAGIC; }\n"
    wrapper.write_text(text, encoding="ascii")
    return _compile(
        work_dir,
        wrapper,
        wrapper.stem + ".o",
        ["MODERN=1"],
        extra_include_dirs=[generated],
    )


def _temporary_directory():
    import tempfile

    TEST_WORK_ROOT.mkdir(exist_ok=True)
    return tempfile.TemporaryDirectory(dir=str(TEST_WORK_ROOT))


def _strip_c_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", " ", text)
    return text


class ExpansionLanguageMenuDecisionHostTests(unittest.TestCase):
    """Compiles and executes the real unguarded startup/settings decisions."""

    @classmethod
    def setUpClass(cls):
        _skip_if_no_host_compiler()

    def test_decision_table_matches_every_real_input_combination(self):
        with _temporary_directory() as tmp:
            work = Path(tmp)

            rc, out, impl_obj = _compile(work, LANGUAGE_MENU_SRC, "impl.o")
            self.assertEqual(rc, 0, f"compiling src/expansion_language_menu.c (host, no -DMODERN) failed:\n{out}")

            rc, out, driver_obj = _compile(
                work, C_FIXTURES_DIR / "expansion_language_menu_decision_driver.c", "driver.o"
            )
            self.assertEqual(rc, 0, f"compiling expansion_language_menu_decision_driver.c failed:\n{out}")

            rc, out, exe = _link(work, [impl_obj, driver_obj], "test_exe")
            self.assertEqual(rc, 0, f"linking host decision-table test failed:\n{out}")

            rc, out = _run(exe)
            self.assertEqual(rc, 0, out)


@unittest.skipIf(CC is None or NM is None, "no host compiler/nm")
class ExpansionLanguageMenuProductionBehaviorTests(unittest.TestCase):
    """Execute the public host seams and inspect compiled integration edges."""

    def test_formatter_and_initializer_ignore_vanilla_language_and_xmap_state(self):
        defines = [
            "MODERN=1",
            "FE8_EXPANSION_ENABLED_LOCALE_MASK=0x79u",
            "FE8_EXPANSION_DEFAULT_LOCALE_ID=0",
        ]
        section_flags = [
            "-ffunction-sections",
            "-fdata-sections",
            "-fno-stack-protector",
            "-fno-pie",
        ]
        with _temporary_directory() as tmp:
            work = Path(tmp)
            generated = _generate_locale_catalog(work)
            rc, out, impl_obj = _compile(
                work,
                LANGUAGE_MENU_SRC,
                "language-menu-modern.o",
                defines,
                extra_include_dirs=[generated],
                extra_cflags=section_flags,
            )
            self.assertEqual(rc, 0, out)
            rc, out, driver_obj = _compile(
                work,
                C_FIXTURES_DIR / "expansion_language_menu_runtime_driver.c",
                "language-menu-runtime-driver.o",
                defines,
                extra_include_dirs=[generated],
                extra_cflags=section_flags,
            )
            self.assertEqual(rc, 0, out)
            rc, out, stubs_obj = _compile(
                work,
                LANGUAGE_MENU_HOST_STUBS,
                "language-menu-host-stubs.o",
                [
                    *defines,
                    "DEBUGTOOLS_LIFECYCLE_LANGUAGE_MENU_SUPPORT=1",
                ],
                extra_include_dirs=[generated],
                extra_cflags=section_flags,
            )
            self.assertEqual(rc, 0, out)

            provided_symbols = (
                _defined_symbols(driver_obj)
                | _defined_symbols(stubs_obj)
                | HOST_C_RUNTIME_SYMBOLS
            )
            self.assertEqual(
                _undefined_symbols(impl_obj) - provided_symbols,
                set(),
                "every production language-menu dependency must have an "
                "explicit host provider",
            )

            rc, out, exe = _link(
                work,
                [impl_obj, driver_obj, stubs_obj],
                "language-menu-runtime-test",
                ["-Wl,--gc-sections", "-no-pie"],
            )
            self.assertEqual(rc, 0, out)
            rc, out = _run(exe)
            self.assertEqual(rc, 0, out)

    def test_modern_config_calls_public_more_menu_decisions(self):
        required = {
            "ExpansionLanguageMenu_DecideSettingsAction",
            "ExpansionLanguageMenu_IsMoreSelected",
            "ExpansionLanguageMenu_OpenSettings",
            "ExpansionLanguageMenu_SelectSettingsLocale",
        }
        with _temporary_directory() as tmp:
            work = Path(tmp)
            generated = _generate_locale_catalog(work)
            rc, out, enabled = _compile(
                work,
                UICONFIG_SRC,
                "uiconfig-modern.o",
                ["MODERN=1"],
                extra_include_dirs=[generated],
            )
            self.assertEqual(rc, 0, out)
            rc, out, disabled = _compile(work, UICONFIG_SRC, "uiconfig-legacy.o")
            self.assertEqual(rc, 0, out)
            enabled_refs = _undefined_symbols(enabled)
            disabled_refs = _undefined_symbols(disabled)
        self.assertTrue(
            required.issubset(enabled_refs),
            "modern Config object must retain all public inline/More selection paths",
        )
        self.assertFalse(
            required & disabled_refs,
            "legacy Config object must not acquire language-menu references",
        )

    def test_owned_locale_objects_reject_vanilla_language_and_xmap_dependencies(self):
        forbidden_relocations = {"GetLang", "SetLang", "gLanguageMode"}
        sources = (
            REPO_ROOT / "src" / "expansion_locale.c",
            REPO_ROOT / "src" / "expansion_save_prefs.c",
            LANGUAGE_MENU_SRC,
            UICONFIG_SRC,
        )
        with _temporary_directory() as tmp:
            work = Path(tmp)
            generated = _generate_locale_catalog(work)
            for source in sources:
                with self.subTest(source=source.name):
                    rc, out, obj = _compile(
                        work,
                        source,
                        source.stem + ".o",
                        ["MODERN=1"],
                        extra_include_dirs=[generated],
                    )
                    self.assertEqual(rc, 0, out)
                    self.assertFalse(
                        forbidden_relocations & _undefined_symbols(obj),
                        "%s must remain independent of vanilla language state" % source.name,
                    )
                    rc, out, clean = _compile_with_xmap_poison(
                        work, source, generated
                    )
                    self.assertEqual(rc, 0, out)
                    self.assertNotIn(XMAP_POISON_SYMBOL, _undefined_symbols(clean))
                    rc, out, injected = _compile_with_xmap_poison(
                        work, source, generated, inject=True
                    )
                    self.assertEqual(rc, 0, out)
                    self.assertIn(XMAP_POISON_SYMBOL, _undefined_symbols(injected))


class ExpansionLanguageMenuGeneratedRegistryTests(unittest.TestCase):
    """Bind the five-locale profile to parsed source and generated catalogs."""

    def test_generated_registry_covers_every_more_profile_locale_name(self):
        registry = json.loads(LOCALE_REGISTRY.read_text(encoding="utf-8"))
        active = {
            entry["key"]: entry["id"]
            for entry in registry["messages"]
            if entry["status"] == "active"
        }
        locale_keys = {
            f"framework.locale_{kind}.{locale}"
            for kind in ("name", "short_name")
            for locale in ("en", "fr", "de", "es", "it")
        }
        self.assertEqual(locale_keys - active.keys(), set())

        with _temporary_directory() as tmp:
            generated = _generate_locale_catalog(Path(tmp))
            budget = json.loads((generated / "budget.json").read_text(encoding="utf-8"))

        self.assertEqual(budget["active_message_count"], len(active))
        self.assertTrue(
            {"en", "fr", "de", "es", "it"}.issubset(budget["locales_generated"])
        )

    def test_archival_debugtools_build_uses_private_language_rows(self):
        from scripts.localization.catalog import load_catalog
        from scripts.localization.generate import build_msg_ids_header

        with _temporary_directory() as tmp:
            work = Path(tmp)
            (work / "expansion_msg_ids.h").write_text(
                build_msg_ids_header(load_catalog()),
                encoding="utf-8",
            )
            rc, out, _ = _compile(
                work,
                LANGUAGE_MENU_SRC,
                "archival_debugtools.o",
                defines=(
                    "MODERN=1",
                    "FE8_EXPANSION_DEBUGTOOLS_ENABLED=1",
                    "FE8_ARCHIVAL_BUILD=1",
                ),
                extra_include_dirs=(work,),
            )
            self.assertEqual(
                rc,
                0,
                "archival debugtools build must not reference the omitted "
                f"shared debug menu buffer:\n{out}",
            )


class ExpansionLanguageMenuHeaderHostCompileTests(unittest.TestCase):
    """include/expansion_language_menu.h must stay strict-C89/agbcc
    (legacy) compilable on its own -- no generated-header
    (expansion_msg_ids.h) dependency at file scope -- exactly like
    include/expansion_locale.h/include/expansion_save_prefs.h."""

    @classmethod
    def setUpClass(cls):
        _skip_if_no_host_compiler()

    def test_header_compiles_standalone_without_modern_define(self):
        with _temporary_directory() as tmp:
            work = Path(tmp)
            probe = work / "probe.c"
            probe.write_text(f'#include "{LANGUAGE_MENU_HEADER}"\nint unused_probe_symbol;\n')

            rc, out, _ = _compile(work, probe, "probe.o")
            self.assertEqual(
                rc, 0,
                "expansion_language_menu.h must compile without -DMODERN "
                f"(no expansion_msg_ids.h dependency at file scope):\n{out}",
            )



class RowSelectedPreferenceRepairStructureTests(unittest.TestCase):
    """Issue #18 sprint 6 (runtime blocker fix) structural proof, by
    scanning the real shipped src/expansion_language_menu.c and
    include/expansion_language_menu.h: needsPreferenceRepair is appended
    (never inserted) as the struct's last field; RuntimeInit sets it
    unconditionally from Normalize()'s own requiresPrompt output before
    branching on the startup action; only the AUTO_SELECT branch clears
    it, and only inside the Store()-succeeded guard; RowSelected's own
    mustRepair guard is derived from (active && needsPreferenceRepair)
    and is only cleared inside its own Store()-succeeded guard; and
    ExpansionLanguageMenu_OpenSettings never sets `active` (so the
    settings submenu's unconditional "same locale = no-op" contract is
    never affected by the first-start selector's repair path)."""

    @classmethod
    def setUpClass(cls):
        cls.header_text = LANGUAGE_MENU_HEADER.read_text(encoding="utf-8")
        cls.src_text = LANGUAGE_MENU_SRC.read_text(encoding="utf-8")
        cls.stripped_header = _strip_c_comments(cls.header_text)
        cls.stripped_src = _strip_c_comments(cls.src_text)

    def test_probe_field_is_last_and_appended(self):
        match = re.search(
            r"struct ExpansionLanguageMenuProbe\s*\{(.*?)\};", self.stripped_header, re.DOTALL
        )
        self.assertIsNotNone(match)
        field_lines = [l.strip() for l in match.group(1).splitlines() if l.strip()]
        self.assertTrue(field_lines, "struct ExpansionLanguageMenuProbe must not be empty")
        self.assertEqual(
            field_lines[-1], "u8 needsPreferenceRepair;",
            "needsPreferenceRepair must be the last (appended, never inserted) field "
            "so every pre-sprint-6 scenario's symbolic probe field offsets stay valid",
        )

    def test_runtime_init_sets_flag_from_requires_prompt_before_branching(self):
        match = re.search(
            r"static void ExpansionLanguageMenu_RuntimeInitCore\(ProcPtr procPtr\)\s*\{(.*?)\n\}",
            self.stripped_src, re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)

        set_idx = body.index("gExpansionLanguageMenuProbe.needsPreferenceRepair = requiresPrompt;")
        switch_idx = body.index("switch (action)")
        self.assertLess(
            set_idx, switch_idx,
            "needsPreferenceRepair must be set from requiresPrompt before the "
            "startup action switch, unconditionally of which action fires",
        )

    def test_runtime_init_applies_saved_ui_prefs_before_every_fast_return(self):
        match = re.search(
            r"static void ExpansionLanguageMenu_RuntimeInitCore\(ProcPtr procPtr\)\s*\{(.*?)\n\}",
            self.stripped_src, re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        apply_idx = body.index("ExpansionUiPrefs_ApplySaved();")
        first_return_idx = body.index("return;")
        self.assertLess(
            apply_idx,
            first_return_idx,
            "saved UI preferences must be initialized before the single-locale "
            "and compatibility-gate early returns",
        )

    def test_auto_select_clears_flag_only_inside_store_succeeded_guard(self):
        match = re.search(
            r"case EXPANSION_LANGUAGE_STARTUP_AUTO_SELECT:\s*\{(.*?)\n        \}"
            r"\n\n        if \(procPtr != NULL\)",
            self.stripped_src, re.DOTALL,
        )
        self.assertIsNotNone(match, "could not locate the AUTO_SELECT case body")
        body = match.group(1)

        store_if_match = re.search(
            r"if\s*\(ExpansionUserPrefs_Store\([^)]*\)\)\s*\{(.*?)\n            \}", body, re.DOTALL
        )
        self.assertIsNotNone(store_if_match, "AUTO_SELECT must guard its repair-clear on a successful Store()")
        guarded_body = store_if_match.group(1)
        self.assertIn("gExpansionLanguageMenuProbe.needsPreferenceRepair = FALSE;", guarded_body)

        after_guard = body[store_if_match.end():]
        self.assertNotIn(
            "needsPreferenceRepair = FALSE", after_guard,
            "AUTO_SELECT must not clear needsPreferenceRepair outside the Store()-succeeded guard",
        )

    def test_row_selected_routes_repair_state_through_store_helper(self):
        match = re.search(
            r"static u8 ExpansionLanguageMenu_RowSelected\(struct MenuProc \*menu, "
            r"struct MenuItemProc \*item\)\s*\{(.*?)\n\}",
            self.stripped_src, re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)

        must_repair_match = re.search(
            r"mustRepair\s*=\s*\(bool8\)\(gExpansionLanguageMenuProbe\.active\s*"
            r"&&\s*gExpansionLanguageMenuProbe\.needsPreferenceRepair\);",
            body,
        )
        self.assertIsNotNone(
            must_repair_match,
            "mustRepair must be derived from (active && needsPreferenceRepair), "
            "gating the repair-write path on the first-start selector's own liveness",
        )
        self.assertIn("ExpansionLanguageMenu_StoreSelection(", body)
        self.assertIn("gExpansionLanguageMenuProbe.settingsActive", body)

        store_match = re.search(
            r"static bool8 ExpansionLanguageMenu_StoreSelection\(.*?\)\s*\{(.*?)\n\}",
            self.stripped_src,
            re.DOTALL,
        )
        self.assertIsNotNone(store_match)
        store_body = store_match.group(1)

        if_match = re.search(
            r"if\s*\(locale != previous \|\| mustRepair\)\s*\{(.*?)\n    \}",
            store_body,
            re.DOTALL,
        )
        self.assertIsNotNone(
            if_match,
            "StoreSelection must commit when locale changed OR mustRepair is set",
        )
        guarded_body = if_match.group(1)

        store_if_match = re.search(
            r"if\s*\(ExpansionUserPrefs_Store\([^)]*\)\)\s*\{(.*?)\n        \}", guarded_body, re.DOTALL
        )
        self.assertIsNotNone(
            store_if_match,
            "StoreSelection must guard its repair-clear on a successful Store()",
        )
        self.assertIn(
            "gExpansionLanguageMenuProbe.needsPreferenceRepair = FALSE;",
            store_if_match.group(1),
        )

        after_guard = guarded_body[store_if_match.end():]
        self.assertNotIn(
            "needsPreferenceRepair = FALSE", after_guard,
            "StoreSelection must not clear needsPreferenceRepair outside the Store()-succeeded guard",
        )

    def test_open_settings_never_sets_active(self):
        match = re.search(
            r"void ExpansionLanguageMenu_OpenSettings\(ProcPtr parent\)\s*\{(.*?)\n\}",
            self.stripped_src, re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertNotIn(
            "gExpansionLanguageMenuProbe.active = TRUE;", body,
            "OpenSettings must never set `active` -- that flag is exclusive to the "
            "blocking first-start selector's own ShowSelector, so the settings "
            "submenu's unconditional same-locale no-op contract stays unaffected "
            "by the first-start repair path (RowSelected's mustRepair is gated on "
            "`active`)",
        )


class GameControlIntegrationStructureTests(unittest.TestCase):
    """Proves the blocking first-start selector is spliced between
    ProcScr_GameEarlyStartUI and the OpAnim label, is entirely
    #ifdef MODERN-guarded, and that this sprint never touched Title_IDLE
    or any issue #11 debug hotkey mask check in src/gamecontrol.c."""

    @classmethod
    def setUpClass(cls):
        cls.text = GAMECONTROL_SRC.read_text(encoding="utf-8")

    def test_selector_call_site_is_modern_guarded_and_singular(self):
        matches = re.findall(
            r"PROC_START_CHILD_BLOCKING\(ProcScr_ExpansionLanguageSelector\)", self.text
        )
        self.assertEqual(len(matches), 1, "expected exactly one selector call site")

        selector_idx = self.text.index("PROC_START_CHILD_BLOCKING(ProcScr_ExpansionLanguageSelector)")
        preceding = self.text[:selector_idx]

        last_ifdef = preceding.rfind("#ifdef")
        last_endif = preceding.rfind("#endif")
        self.assertGreater(
            last_ifdef, last_endif,
            "selector call site must be inside an open #ifdef block (no intervening #endif)",
        )
        self.assertTrue(
            preceding[last_ifdef:].startswith("#ifdef MODERN"),
            "selector call site's enclosing guard must be #ifdef MODERN",
        )

    def test_selector_is_spliced_between_early_startup_and_opanim(self):
        early_ui_idx = self.text.index("PROC_START_CHILD_BLOCKING(ProcScr_GameEarlyStartUI)")
        selector_idx = self.text.index("PROC_START_CHILD_BLOCKING(ProcScr_ExpansionLanguageSelector)")
        opanim_idx = self.text.index("PROC_START_CHILD_BLOCKING(ProcScr_OpAnim)")

        self.assertLess(early_ui_idx, selector_idx,
            "selector must run after ProcScr_GameEarlyStartUI")
        self.assertLess(selector_idx, opanim_idx,
            "selector must run before ProcScr_OpAnim")

_ORIGINAL_GAME_OPTION_ENUM_VALUES = (
    ("GAME_OPTION_ANIMATION", 0),
    ("GAME_OPTION_TERRAIN", 1),
    ("GAME_OPTION_UNIT", 2),
    ("GAME_OPTION_AUTOCURSOR", 3),
    ("GAME_OPTION_TEXT_SPEED", 4),
    ("GAME_OPTION_GAME_SPEED", 5),
    ("GAME_OPTION_MUSIC", 6),
    ("GAME_OPTION_SOUND_EFFECTS", 7),
    ("GAME_OPTION_WINDOW_COLOR", 8),
    ("GAME_OPTION_CPU_LEVEL", 9),
    ("GAME_OPTION_COMBAT", 10),
    ("GAME_OPTION_SUBTITLE_HELP", 11),
    ("GAME_OPTION_AUTOEND_TURNS", 12),
    ("GAME_OPTION_UNIT_COLOR", 13),
    ("GAME_OPTION_OBJECTIVE", 14),
    ("GAME_OPTION_CONTROLLER", 15),
    ("GAME_OPTION_RANK_DISPLAY", 16),
)

_GAME_OPTION_FIELD_CONTRACT_C = """\
static bool DummyOptionHandler(ProcPtr proc)
{
    (void)proc;
    return false;
}

static void VerifySelectorAndGameOptionFieldContracts(void)
{
    struct Selector sel = { (u16)0, (u16)0, (u8)0, (u8)0, { 0, 0 } };
    struct GameOption opt = {
        (u16)0,
        { { 0 }, { 0 }, { 0 }, { 0 } },
        (u8)0,
        DummyOptionHandler,
    };
    #pragma GCC diagnostic push
    #pragma GCC diagnostic error "-Wpedantic"
    struct Selector selArray[2];
    struct GameOption optArray[2];
    #pragma GCC diagnostic pop
    u16 *checkHelpTextId = &sel.helpTextId;
    u16 *checkOptionTextId = &sel.optionTextId;
    u8 *checkXPos = &sel.xPos;
    u8 *checkUnk05 = &sel.unk_05;
    u16 *checkMsgId = &opt.msgId;
    struct Selector (*checkSelectors)[4] = &opt.selectors;
    u8 *checkIcon = &opt.icon;
    bool (**checkFunc)(ProcPtr) = &opt.func;

    (void)selArray;
    (void)optArray;
    (void)checkHelpTextId;
    (void)checkOptionTextId;
    (void)checkXPos;
    (void)checkUnk05;
    (void)checkMsgId;
    (void)checkSelectors;
    (void)checkIcon;
    (void)checkFunc;
}

_Static_assert(
    offsetof(struct Selector, helpTextId) < offsetof(struct Selector, optionTextId),
    "Selector.helpTextId must precede optionTextId");
_Static_assert(
    offsetof(struct Selector, optionTextId) < offsetof(struct Selector, xPos),
    "Selector.optionTextId must precede xPos");
_Static_assert(
    offsetof(struct Selector, xPos) < offsetof(struct Selector, unk_05),
    "Selector.xPos must precede unk_05");
_Static_assert(
    offsetof(struct GameOption, msgId) < offsetof(struct GameOption, selectors),
    "GameOption.msgId must precede selectors");
_Static_assert(
    offsetof(struct GameOption, selectors) < offsetof(struct GameOption, icon),
    "GameOption.selectors must precede icon");
_Static_assert(
    offsetof(struct GameOption, icon) < offsetof(struct GameOption, func),
    "GameOption.icon must precede func");
"""


_GAME_OPTION_COMMON_ABI_ASSERTS_C = """\
_Static_assert(sizeof(struct Selector) == 8, "Selector must remain 8 bytes");
_Static_assert(offsetof(struct Selector, helpTextId) == 0, "Selector.helpTextId offset");
_Static_assert(offsetof(struct Selector, optionTextId) == 2, "Selector.optionTextId offset");
_Static_assert(offsetof(struct Selector, xPos) == 4, "Selector.xPos offset");
_Static_assert(offsetof(struct Selector, unk_05) == 5, "Selector.unk_05 offset");
_Static_assert(sizeof(((struct Selector *)0)->helpTextId) == 2, "Selector.helpTextId size");
_Static_assert(sizeof(((struct Selector *)0)->optionTextId) == 2, "Selector.optionTextId size");
_Static_assert(sizeof(((struct Selector *)0)->xPos) == 1, "Selector.xPos size");
_Static_assert(sizeof(((struct Selector *)0)->unk_05) == 1, "Selector.unk_05 size");
_Static_assert(offsetof(struct GameOption, msgId) == 0, "GameOption.msgId offset");
_Static_assert(sizeof(((struct GameOption *)0)->msgId) == 2, "GameOption.msgId size");
_Static_assert(sizeof(((struct GameOption *)0)->selectors) == 32,
    "GameOption.selectors must remain 32 bytes (4 * 8)");
_Static_assert(sizeof(((struct GameOption *)0)->selectors) / sizeof(struct Selector) == 4,
    "GameOption.selectors must remain fixed length 4");
_Static_assert(offsetof(struct GameOption, icon) ==
    offsetof(struct GameOption, selectors) + 32,
    "GameOption.icon must follow 32-byte selectors");
_Static_assert(sizeof(((struct GameOption *)0)->icon) == 1, "GameOption.icon size");
"""


def _align_up(value: int, alignment: int) -> int:
    return ((value + alignment - 1) // alignment) * alignment


class GameOptionAbiUnchangedTests(unittest.TestCase):
    """struct Selector and struct GameOption's ABI (sizes, field offsets,
    field order/types, and fixed 4-element selectors bound) must stay
    unchanged -- the language settings entry is a real Config Screen row
    (GAME_OPTION_LANGUAGE), never an expansion of selectors[]."""

    def test_game_option_struct_field_count_and_order_unchanged(self):
        _skip_if_no_host_compiler()
        source_text = (
            '#include "global.h"\n'
            '#include <stddef.h>\n'
            '#include "fontgrp.h"\n'
            '#include "uiconfig.h"\n\n'
            + _GAME_OPTION_FIELD_CONTRACT_C
            + "\nint GameOptionFieldContractProbe(void)\n"
            "{\n"
            "    VerifySelectorAndGameOptionFieldContracts();\n"
            "    return 0;\n"
            "}\n"
        )
        with _temporary_directory() as tmp:
            work = Path(tmp)
            probe = work / "field_contract_probe.c"
            probe.write_text(source_text, encoding="ascii")
            header_includes = (
                '#include "global.h"\n'
                '#include "fontgrp.h"\n'
                '#include "uiconfig.h"\n\n'
            )
            extra_arg_probe = work / "func_extra_arg_probe.c"
            extra_arg_probe.write_text(
                header_includes
                + "void RejectExtraArg(struct GameOption *opt)\n"
                "{\n"
                "    (void)opt->func((ProcPtr)0, 0);\n"
                "}\n",
                encoding="ascii",
            )
            zero_arg_probe = work / "func_zero_arg_probe.c"
            zero_arg_probe.write_text(
                header_includes
                + "void RejectZeroArgs(struct GameOption *opt)\n"
                "{\n"
                "    (void)opt->func();\n"
                "}\n",
                encoding="ascii",
            )
            for label, defines in (("legacy", ()), ("modern", ("MODERN=1",))):
                with self.subTest(mode=label):
                    rc, out, _ = _compile(
                        work,
                        probe,
                        f"field_contract_{label}.o",
                        defines=defines,
                        extra_cflags=STRICT_ABI_WARNING_FLAGS,
                        suppress_warnings=False,
                    )
                    self.assertEqual(rc, 0, out)
                    rc_extra, out_extra, _ = _compile(
                        work,
                        extra_arg_probe,
                        f"func_extra_arg_{label}.o",
                        defines=defines,
                        extra_cflags=STRICT_ABI_WARNING_FLAGS,
                        suppress_warnings=False,
                    )
                    self.assertNotEqual(
                        rc_extra,
                        0,
                        f"GameOption.func must have a 1-arg prototype (rejected extra arg): {out_extra}",
                    )
                    rc_zero, out_zero, _ = _compile(
                        work,
                        zero_arg_probe,
                        f"func_zero_arg_{label}.o",
                        defines=defines,
                        extra_cflags=STRICT_ABI_WARNING_FLAGS,
                        suppress_warnings=False,
                    )
                    self.assertNotEqual(
                        rc_zero,
                        0,
                        f"GameOption.func must have a 1-arg prototype (rejected 0 args): {out_zero}",
                    )

    def test_game_option_language_is_appended_after_every_original_value(self):
        # GAME_OPTION_LANGUAGE must be a strictly-new, MODERN-guarded
        # appended enum value (17) -- never renumbering/displacing any
        # pre-existing option (which would silently break gPlaySt.config's
        # persisted save-state field mapping via GetGameOption/SetGameOption).
        _skip_if_no_host_compiler()
        original_asserts = "".join(
            f'_Static_assert({name} == {value}, "{name} must equal {value}");\n'
            for name, value in _ORIGINAL_GAME_OPTION_ENUM_VALUES
        )
        header_includes = (
            '#include "global.h"\n'
            '#include "fontgrp.h"\n'
            '#include "uiconfig.h"\n\n'
        )
        with _temporary_directory() as tmp:
            work = Path(tmp)

            legacy_probe = work / "enum_legacy.c"
            legacy_probe.write_text(
                header_includes + original_asserts + "int enum_legacy_ok;\n",
                encoding="ascii",
            )
            rc, out, _ = _compile(
                work,
                legacy_probe,
                "enum_legacy.o",
                extra_cflags=STRICT_ABI_WARNING_FLAGS,
                suppress_warnings=False,
            )
            self.assertEqual(rc, 0, out)

            modern_probe = work / "enum_modern.c"
            modern_probe.write_text(
                header_includes
                + original_asserts
                + '_Static_assert(GAME_OPTION_LANGUAGE == 17, '
                  '"GAME_OPTION_LANGUAGE must be appended at 17");\n'
                + "int enum_modern_ok;\n",
                encoding="ascii",
            )
            rc, out, _ = _compile(
                work,
                modern_probe,
                "enum_modern.o",
                defines=("MODERN=1",),
                extra_cflags=STRICT_ABI_WARNING_FLAGS,
                suppress_warnings=False,
            )
            self.assertEqual(rc, 0, out)

            legacy_guard_probe = work / "enum_legacy_guard.c"
            legacy_guard_probe.write_text(
                header_includes
                + "int legacy_language_enum_must_be_undeclared = GAME_OPTION_LANGUAGE;\n",
                encoding="ascii",
            )
            rc, out, _ = _compile(
                work,
                legacy_guard_probe,
                "enum_legacy_guard.o",
                extra_cflags=STRICT_ABI_WARNING_FLAGS,
                suppress_warnings=False,
            )
            self.assertNotEqual(
                rc,
                0,
                "GAME_OPTION_LANGUAGE must not be declared when MODERN is undefined",
            )
            self.assertIn("GAME_OPTION_LANGUAGE", out)

    def test_language_row_never_added_to_selectors_or_struct_size(self):
        # Compile and execute a host probe against the real header using an
        # independent primitive ReferenceSelector/ReferenceGameOption layout
        # (never reusing production struct Selector as its own size reference).
        # Explicitly distinguishes host function-pointer size/alignment
        # (48 bytes / func@40 on 64-bit LP64 hosts; 40 bytes / func@36 on
        # 32-bit ILP32 hosts) from the ARM7TDMI AAPCS target check below.
        _skip_if_no_host_compiler()
        probe_source = (
            '#include "global.h"\n'
            '#include <stddef.h>\n'
            '#include <stdio.h>\n'
            '#include "fontgrp.h"\n'
            '#include "uiconfig.h"\n\n'
            "struct ReferenceSelector\n"
            "{\n"
            "    u16 helpTextId;\n"
            "    u16 optionTextId;\n"
            "    u8 xPos;\n"
            "    u8 unk_05;\n"
            "    u8 pad[2];\n"
            "};\n\n"
            "struct ReferenceGameOption\n"
            "{\n"
            "    u16 msgId;\n"
            "    struct ReferenceSelector selectors[4];\n"
            "    u8 icon;\n"
            "    bool (*func)(ProcPtr);\n"
            "};\n\n"
            '_Static_assert(sizeof(struct ReferenceSelector) == 8, "reference Selector must be 8 bytes");\n'
            + _GAME_OPTION_COMMON_ABI_ASSERTS_C
            + '_Static_assert(_Alignof(struct Selector) == _Alignof(struct ReferenceSelector), '
            '"Selector alignment changed");\n'
            '_Static_assert(offsetof(struct GameOption, selectors) == '
            'offsetof(struct ReferenceGameOption, selectors), "GameOption.selectors offset");\n'
            '_Static_assert(offsetof(struct GameOption, icon) == '
            'offsetof(struct ReferenceGameOption, icon), "GameOption.icon offset");\n'
            '_Static_assert(offsetof(struct GameOption, func) == '
            'offsetof(struct ReferenceGameOption, func), "GameOption.func offset");\n'
            '_Static_assert(sizeof(((struct GameOption *)0)->func) == sizeof(bool (*)(ProcPtr)), '
            '"GameOption.func size");\n'
            '_Static_assert(sizeof(struct GameOption) == sizeof(struct ReferenceGameOption), '
            '"GameOption size must match independent reference layout");\n'
            '_Static_assert(_Alignof(struct GameOption) == _Alignof(struct ReferenceGameOption), '
            '"GameOption alignment changed");\n\n'
            + _GAME_OPTION_FIELD_CONTRACT_C
            + "\nint main(void)\n"
            "{\n"
            "    VerifySelectorAndGameOptionFieldContracts();\n"
            '    printf("selector_size=%lu\\n", (unsigned long)sizeof(struct Selector));\n'
            '    printf("selector_align=%lu\\n", (unsigned long)_Alignof(struct Selector));\n'
            '    printf("selector_helpTextId=%lu\\n", (unsigned long)offsetof(struct Selector, helpTextId));\n'
            '    printf("selector_optionTextId=%lu\\n", (unsigned long)offsetof(struct Selector, optionTextId));\n'
            '    printf("selector_xPos=%lu\\n", (unsigned long)offsetof(struct Selector, xPos));\n'
            '    printf("selector_unk_05=%lu\\n", (unsigned long)offsetof(struct Selector, unk_05));\n'
            '    printf("game_option_size=%lu\\n", (unsigned long)sizeof(struct GameOption));\n'
            '    printf("game_option_align=%lu\\n", (unsigned long)_Alignof(struct GameOption));\n'
            '    printf("reference_game_option_size=%lu\\n", (unsigned long)sizeof(struct ReferenceGameOption));\n'
            '    printf("game_option_msgId=%lu\\n", (unsigned long)offsetof(struct GameOption, msgId));\n'
            '    printf("game_option_selectors=%lu\\n", (unsigned long)offsetof(struct GameOption, selectors));\n'
            '    printf("selectors_bytes=%lu\\n", (unsigned long)sizeof(((struct GameOption *)0)->selectors));\n'
            '    printf("selector_count=%lu\\n",\n'
            '        (unsigned long)(sizeof(((struct GameOption *)0)->selectors) / sizeof(struct Selector)));\n'
            '    printf("game_option_icon=%lu\\n", (unsigned long)offsetof(struct GameOption, icon));\n'
            '    printf("game_option_func=%lu\\n", (unsigned long)offsetof(struct GameOption, func));\n'
            '    printf("func_size=%lu\\n", (unsigned long)sizeof(((struct GameOption *)0)->func));\n'
            '    printf("func_align=%lu\\n", (unsigned long)_Alignof(bool (*)(ProcPtr)));\n'
            "    return 0;\n"
            "}\n"
        )
        observed_layouts = {}
        with _temporary_directory() as tmp:
            work = Path(tmp)
            probe = work / "host_abi_probe.c"
            probe.write_text(probe_source, encoding="ascii")
            for label, defines in (("legacy", ()), ("modern", ("MODERN=1",))):
                with self.subTest(mode=label):
                    rc, out, obj = _compile(
                        work,
                        probe,
                        f"host_abi_probe_{label}.o",
                        defines=defines,
                        extra_cflags=STRICT_ABI_WARNING_FLAGS,
                        suppress_warnings=False,
                    )
                    self.assertEqual(rc, 0, out)
                    rc, out, exe = _link(work, [obj], f"host_abi_probe_{label}")
                    self.assertEqual(rc, 0, out)
                    rc, out = _run(exe)
                    self.assertEqual(rc, 0, out)

                    layout = {}
                    for line in out.strip().splitlines():
                        key, _, value = line.partition("=")
                        layout[key] = int(value)

                    self.assertEqual(layout["selector_size"], 8)
                    self.assertEqual(layout["selector_helpTextId"], 0)
                    self.assertEqual(layout["selector_optionTextId"], 2)
                    self.assertEqual(layout["selector_xPos"], 4)
                    self.assertEqual(layout["selector_unk_05"], 5)
                    self.assertEqual(layout["game_option_msgId"], 0)
                    self.assertEqual(layout["selectors_bytes"], 32)
                    self.assertEqual(layout["selector_count"], 4)

                    expected_selectors_offset = _align_up(2, layout["selector_align"])
                    expected_icon_offset = expected_selectors_offset + 32
                    expected_func_offset = _align_up(
                        expected_icon_offset + 1, layout["func_align"]
                    )
                    expected_struct_align = max(
                        2, layout["selector_align"], layout["func_align"]
                    )
                    expected_game_option_size = _align_up(
                        expected_func_offset + layout["func_size"],
                        expected_struct_align,
                    )

                    self.assertEqual(
                        layout["game_option_selectors"], expected_selectors_offset
                    )
                    self.assertEqual(layout["game_option_icon"], expected_icon_offset)
                    self.assertEqual(layout["game_option_func"], expected_func_offset)
                    self.assertEqual(
                        layout["game_option_align"], expected_struct_align
                    )
                    self.assertEqual(
                        layout["game_option_size"], expected_game_option_size
                    )
                    self.assertEqual(
                        layout["game_option_size"],
                        layout["reference_game_option_size"],
                    )
                    observed_layouts[label] = layout

        if "legacy" in observed_layouts and "modern" in observed_layouts:
            self.assertEqual(observed_layouts["modern"], observed_layouts["legacy"])

    def test_arm_aapcs_selector_and_game_option_layout_unchanged(self):
        # Verify the exact supported ARM7TDMI AAPCS target ABI directly when
        # arm-none-eabi-gcc is installed (skips cleanly in host-only CI jobs).
        if ARM_CC is None:
            self.skipTest("arm-none-eabi-gcc not available")

        arm_probe_source = (
            '#include "global.h"\n'
            '#include <stddef.h>\n'
            '#include "fontgrp.h"\n'
            '#include "uiconfig.h"\n\n'
            + _GAME_OPTION_COMMON_ABI_ASSERTS_C
            + '_Static_assert(sizeof(void *) == 4, "ARM7TDMI AAPCS pointer size must be 4");\n'
            '_Static_assert(sizeof(bool (*)(ProcPtr)) == 4, "ARM7TDMI AAPCS func pointer size must be 4");\n'
            '_Static_assert(_Alignof(bool (*)(ProcPtr)) == 4, "ARM7TDMI AAPCS func pointer align must be 4");\n'
            '_Static_assert(_Alignof(struct Selector) == 2, "ARM AAPCS Selector alignment must be 2");\n'
            '_Static_assert(sizeof(struct GameOption) == 40, "ARM AAPCS GameOption must be 40 bytes");\n'
            '_Static_assert(_Alignof(struct GameOption) == 4, "ARM AAPCS GameOption alignment must be 4");\n'
            '_Static_assert(offsetof(struct GameOption, selectors) == 2, "ARM AAPCS GameOption.selectors offset");\n'
            '_Static_assert(offsetof(struct GameOption, icon) == 34, "ARM AAPCS GameOption.icon offset");\n'
            '_Static_assert(offsetof(struct GameOption, func) == 36, "ARM AAPCS GameOption.func offset");\n'
            '_Static_assert(sizeof(((struct GameOption *)0)->func) == 4, "ARM AAPCS GameOption.func size");\n\n'
            + _GAME_OPTION_FIELD_CONTRACT_C
            + "\nint ArmAapcsGameOptionLayoutProbe(void)\n"
            "{\n"
            "    VerifySelectorAndGameOptionFieldContracts();\n"
            "    return 0;\n"
            "}\n"
        )
        with _temporary_directory() as tmp:
            work = Path(tmp)
            probe = work / "arm_aapcs_abi_probe.c"
            probe.write_text(arm_probe_source, encoding="ascii")
            for label, defines in (("legacy", ()), ("modern", ("MODERN=1",))):
                with self.subTest(mode=label):
                    rc, out, _ = _compile(
                        work,
                        probe,
                        f"arm_aapcs_abi_probe_{label}.o",
                        defines=defines,
                        compiler=ARM_CC,
                        base_cflags=ARM_AAPCS_CFLAGS,
                        extra_cflags=STRICT_ABI_WARNING_FLAGS,
                        suppress_warnings=False,
                    )
                    self.assertEqual(rc, 0, out)


class UiConfigLanguageEntryStructureTests(unittest.TestCase):
    """Proves GAME_OPTION_LANGUAGE's Config-screen wiring in
    src/uiconfig.c is entirely #ifdef MODERN-guarded (never referenced
    from a legacy-reachable code path) and that
    LanguageOptionEntryHandler is the row's .func (opened via Left/Right,
    never a hidden debug-only path)."""

    @classmethod
    def setUpClass(cls):
        cls.text = UICONFIG_SRC.read_text(encoding="utf-8")

    def test_ui_order_entry_is_modern_guarded(self):
        match = re.search(
            r"\[12\] = GAME_OPTION_WINDOW_COLOR,\n(#ifdef MODERN\n)?\s*\[13\] = GAME_OPTION_LANGUAGE,",
            self.text,
        )
        self.assertIsNotNone(match)
        self.assertIsNotNone(match.group(1), "gGameOptionsUiOrder's GAME_OPTION_LANGUAGE row must be #ifdef MODERN-guarded")

    def test_game_options_entry_is_modern_guarded_and_uses_entry_handler(self):
        entry_idx = self.text.index("[GAME_OPTION_LANGUAGE] =")
        preceding = self.text[:entry_idx]
        subtitle_idx = self.text.index("[GAME_OPTION_SUBTITLE_HELP] =")
        subtitle_end = self.text.index("[GAME_OPTION_AUTOEND_TURNS] =", subtitle_idx)

        last_ifdef = preceding.rfind("#ifdef")
        last_endif = preceding.rfind("#endif")
        self.assertGreater(
            last_ifdef, last_endif,
            "gGameOptions[GAME_OPTION_LANGUAGE] must be inside an open #ifdef block",
        )
        self.assertTrue(
            preceding[last_ifdef:].startswith("#ifdef MODERN"),
            "gGameOptions[GAME_OPTION_LANGUAGE]'s enclosing guard must be #ifdef MODERN",
        )

        following = self.text[entry_idx:self.text.index("#endif", entry_idx)]
        subtitle_following = self.text[subtitle_idx:subtitle_end]
        self.assertIn("LanguageOptionEntryHandler", following)
        self.assertIn(".icon = 0x22", following)
        self.assertNotIn(".icon = 0x16", following)
        self.assertIn(".icon = 0x16", subtitle_following)
        self.assertNotIn(".icon = 0x22", subtitle_following)
        self.assertIn("{ MSG_000, MSG_000, 112, 0 }", following)
        self.assertIn("{ MSG_000, MSG_000, 136, 0 }", following)
        self.assertIn("{ MSG_000, MSG_000, 160, 0 }", following)
        self.assertIn("{ MSG_000, MSG_000, 184, 0 }", following)
        positions = re.findall(r"\{\s*MSG_000,\s*MSG_000,\s*(\d+),\s*0\s*\}", following)
        self.assertEqual(positions, ["112", "136", "160", "184"])

    def test_entry_handler_selects_inline_or_opens_more_submenu(self):
        match = re.search(
            r"bool LanguageOptionEntryHandler\(ProcPtr proc\)\s*\{(.*?)\n\}",
            self.text, re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertIn("ExpansionLanguageMenu_DecideSettingsAction", body)
        self.assertIn("ExpansionLanguageMenu_SelectSettingsLocale", body)
        self.assertIn("ExpansionLanguageMenu_OpenSettings(proc)", body)
        self.assertIn("EXPANSION_LANGUAGE_SETTINGS_OPEN_MENU", body)

    def test_a_routes_to_more_only_for_virtual_more_slot(self):
        match = re.search(
            r"void Config_Loop_KeyHandler\(struct ConfigProc \* proc\)\s*\{(.*?)\n\}",
            self.text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        language_idx = body.index("GAME_OPTION_LANGUAGE")
        generic_idx = body.index("GetGameOption(GAME_OPTION_ANIMATION)")
        self.assertLess(language_idx, generic_idx)
        self.assertIn("ExpansionLanguageMenu_IsMoreSelected", body)
        self.assertIn("ExpansionLanguageMenu_OpenSettings(proc)", body)

    def test_language_render_slots_follow_selector_positions(self):
        match = re.search(
            r"static void DrawLanguageOptionValueTexts\(struct Text \*text\)\s*\{(.*?)\n\}",
            self.text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertIn("selectors[i].xPos - baseX", body)
        self.assertNotIn("Text_SetCursor(text, i * 40)", body)

    def test_scrolled_config_does_not_reapply_parent_bg1_while_more_is_active(self):
        match = re.search(
            r"void Config_Loop_KeyHandler\(struct ConfigProc \* proc\)\s*\{(.*?)\n\}",
            self.text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertRegex(
            body,
            r"if\s*\(!gExpansionLanguageMenuProbe\.settingsActive\)\s*"
            r"#endif\s*"
            r"BG_SetPosition\(BG_1, 0, gConfigUiState->bg1YOffset\)",
        )
        self.assertLess(
            body.index("ExpansionLanguageMenu_OpenSettings(proc)"),
            body.index("BG_SetPosition(BG_1, 0, gConfigUiState->bg1YOffset)"),
        )

    def test_config_hands_are_hidden_while_more_submenu_is_active(self):
        match = re.search(
            r"void DrawConfigUiSprites\(void\)\s*\{(.*?)\n\}",
            self.text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertIn(
            "if (!gExpansionLanguageMenuProbe.settingsActive)",
            body,
        )
        self.assertNotRegex(
            body,
            r"if\s*\(gExpansionLanguageMenuProbe\.settingsActive\)\s*return",
        )
        self.assertLess(
            body.index("gSprite_ConfigurationUiHeader"),
            body.index("if (!gExpansionLanguageMenuProbe.settingsActive)"),
        )
        self.assertGreater(
            body.index("UpdateMenuScrollBarConfig("),
            body.index("DisplayUiHand("),
        )


class CjkSettingsFingerprintContractTests(unittest.TestCase):
    """Binds the CJK settings oracle to the dedicated language icon surface."""

    def test_cjk_settings_fingerprint_covers_globe_icon_and_locale_states(self):
        scenario = json.loads(CJK_SETTINGS_SCENARIO.read_text(encoding="utf-8"))
        fingerprint = json.loads(CJK_SETTINGS_FINGERPRINT.read_text(encoding="utf-8"))

        expected_framebuffer_hashes = [
            "fnv1a64-rgb24:9995888dd9db25cb",
            "fnv1a64-rgb24:c09b54be7f4497ac",
            "fnv1a64-rgb24:f72f30067ef23674",
        ]
        expected_region_hashes = [
            "fnv1a64-region:c6a3e45929fb9ee0",
            "fnv1a64-region:f2f1700ad46cc8cb",
            "fnv1a64-region:7ec5a6117001fcc8",
        ]
        expected_region = {
            "name": "language-globe-icon",
            "x": 16,
            "y": 120,
            "width": 16,
            "height": 16,
        }

        self.assertEqual(fingerprint["scenario"], scenario["name"])
        self.assertEqual(
            [checkpoint["framebuffer_hash"] for checkpoint in fingerprint["checkpoints"]],
            expected_framebuffer_hashes,
        )
        for index, (scenario_checkpoint, fingerprint_checkpoint) in enumerate(
            zip(scenario["checkpoints"], fingerprint["checkpoints"], strict=True)
        ):
            self.assertEqual(scenario_checkpoint["regions"], [expected_region])
            self.assertEqual(
                fingerprint_checkpoint["regions"],
                [{**expected_region, "hash": expected_region_hashes[index]}],
            )


class MoreSettingsFingerprintContractTests(unittest.TestCase):
    """The five-locale profile must exercise the full More lifecycle live."""

    def test_more_opens_selects_closes_and_redraws(self):
        scenario = json.loads(MORE_SETTINGS_SCENARIO.read_text(encoding="utf-8"))
        fingerprint = json.loads(MORE_SETTINGS_FINGERPRINT.read_text(encoding="utf-8"))
        self.assertEqual(scenario["name"], fingerprint["scenario"])
        self.assertEqual(
            [checkpoint["name"] for checkpoint in scenario["checkpoints"]],
            [
                "five-locale-row-ready",
                "more-open-after-third-inline-slot",
                "more-selected-parent-redrawn",
            ],
        )
        self.assertEqual(
            [checkpoint["frame"] for checkpoint in fingerprint["checkpoints"]],
            [5550, 6400, 7000],
        )
        self.assertTrue(
            all(checkpoint["framebuffer_hash"] for checkpoint in fingerprint["checkpoints"])
        )
        values = {
            checkpoint["name"]: {
                probe["address"]: probe["value"]
                for probe in checkpoint["probes"]
            }
            for checkpoint in fingerprint["checkpoints"]
        }
        self.assertEqual(
            values["five-locale-row-ready"]["gExpansionLanguageMenuProbe+0x08"],
            "0x05",
        )
        self.assertEqual(
            values["more-open-after-third-inline-slot"]["gExpansionLanguageMenuProbe+0x01"],
            "0x01",
        )
        self.assertEqual(
            values["more-selected-parent-redrawn"]["gExpansionLanguageMenuProbe+0x01"],
            "0x00",
        )
        self.assertEqual(
            values["more-selected-parent-redrawn"]["gExpansionLanguageMenuProbe+0x07"],
            "0x06",
        )


class LanguageSettingsLifecycleStructureTests(unittest.TestCase):
    """The settings submenu shares Configuration's BG0/BG1 surfaces, so it
    needs a real terminator and a redraw after MenuProc's final clear."""

    @classmethod
    def setUpClass(cls):
        cls.language_text = LANGUAGE_MENU_SRC.read_text(encoding="utf-8")
        cls.uiconfig_text = UICONFIG_SRC.read_text(encoding="utf-8")

    def test_settings_rows_reserve_back_and_terminator_slots(self):
        self.assertRegex(
            self.language_text,
            r"#define\s+EXPANSION_LANGUAGE_MENU_MAX_ROWS\s+\\?\s*"
            r"\(FE8_EXPANSION_ENABLED_LOCALE_COUNT\s*\+\s*2\)",
        )

    def test_settings_open_clears_the_shared_configuration_backgrounds(self):
        match = re.search(
            r"void ExpansionLanguageMenu_OpenSettings\(ProcPtr parent\)\s*\{(.*?)\n\}",
            self.language_text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertLess(body.index("BG_Fill(gBG0TilemapBuffer, 0)"), body.index("StartMenu"))
        self.assertLess(body.index("BG_Fill(gBG1TilemapBuffer, 0)"), body.index("StartMenu"))
        self.assertLess(body.index("ResetTextFont()"), body.index("StartMenu"))
        self.assertLess(body.index("LockMenuScrollBar()"), body.index("StartMenu"))

    def test_settings_expands_and_restores_configuration_window(self):
        open_match = re.search(
            r"void ExpansionLanguageMenu_OpenSettings\(ProcPtr parent\)\s*\{(.*?)\n\}",
            self.language_text,
            re.DOTALL,
        )
        self.assertIsNotNone(open_match)
        self.assertIn(
            "SetWin0Box(0, 40, DISPLAY_WIDTH, DISPLAY_HEIGHT);",
            open_match.group(1),
        )

        redraw_match = re.search(
            r"void Config_RedrawAfterLanguageMenu\(void\)\s*\{(.*?)\n\}",
            self.uiconfig_text,
            re.DOTALL,
        )
        self.assertIsNotNone(redraw_match)
        self.assertIn(
            "SetWin0Box(0, 40, DISPLAY_WIDTH, 136);",
            redraw_match.group(1),
        )

    def test_more_submenu_defaults_cursor_to_current_locale(self):
        match = re.search(
            r"void ExpansionLanguageMenu_OpenSettings\(ProcPtr parent\)\s*\{(.*?)\n\}",
            self.language_text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertIn("current = ExpansionLocale_GetCurrent();", body)
        self.assertIn("menu->itemCurrent = itemIndex;", body)

    def test_settings_end_defers_configuration_redraw_past_menu_clear(self):
        self.assertRegex(
            self.language_text,
            r"(?s)gProcScr_RedrawConfigAfterLanguageMenu\[\].*?"
            r"PROC_SLEEP\(1\).*?"
            r"PROC_CALL\(UnlockMenuScrollBar\).*?"
            r"PROC_CALL\(Config_RedrawAfterLanguageMenu\)",
        )
        match = re.search(
            r"static void ExpansionLanguageMenu_SettingsOnEnd\(struct MenuProc \*proc\)"
            r"\s*\{(.*?)\n\}",
            self.language_text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        self.assertIn(
            "Proc_Start(gProcScr_RedrawConfigAfterLanguageMenu, proc->proc_parent)",
            match.group(1),
        )
        self.assertIn("Config_RedrawAfterLanguageMenu", self.uiconfig_text)

    def test_locale_menu_geometry_preserves_fitting_layout_and_centers_tall_menus(self):
        self.assertIn("return (u8)(rowCount * 2 + 2);", self.language_text)
        self.assertIn("if (6 + height <= 20)", self.language_text)
        self.assertIn("return (u8)((20 - height) / 2);", self.language_text)
        self.assertRegex(
            self.language_text,
            r"rect\.y\s*=\s*ExpansionLanguageMenu_GetMenuTop\(rowCount\)",
        )
        self.assertRegex(
            self.language_text,
            r"rect\.h\s*=\s*ExpansionLanguageMenu_GetMenuHeight\(rowCount\)",
        )
        self.assertEqual(self.language_text.count("StartMenuAt("), 2)


class FrameworkUtf8DrawingTests(unittest.TestCase):
    """Every framework string resolved from the expansion catalog must use
    the UTF-8-aware renderer; clipping must advance whole rendered
    characters instead of splitting a multibyte scalar."""

    @classmethod
    def setUpClass(cls):
        cls.sources = {
            "language": LANGUAGE_MENU_SRC.read_text(encoding="utf-8"),
            "uiconfig": UICONFIG_SRC.read_text(encoding="utf-8"),
            "save_compat": SAVE_COMPAT_MENU_SRC.read_text(encoding="utf-8"),
            "debugtools": DEBUGTOOLS_REGISTRY_SRC.read_text(encoding="utf-8"),
        }

    def test_framework_locale_surfaces_do_not_use_ascii_only_draws(self):
        for name, text in self.sources.items():
            with self.subTest(source=name):
                self.assertNotIn("Text_DrawStringASCII", text)

    def test_framework_locale_surfaces_use_utf8_draws(self):
        for name, text in self.sources.items():
            with self.subTest(source=name):
                if "ExpansionLocale_Resolve" in text:
                    self.assertIn("Text_DrawString", text)

    def test_config_value_clipping_advances_complete_characters(self):
        text = self.sources["uiconfig"]
        match = re.search(
            r"static void DrawLanguageOptionLabel\(.*?\)\s*\{(.*?)\n\}",
            text,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)
        self.assertIn("GetCharTextLen(cursor, &charWidth)", body)
        self.assertIn("byteCount = (int)(next - cursor);", body)
        self.assertIn("Text_DrawString(text, clipped);", body)
        self.assertNotIn("GetStringTextLenASCII", body)


class SaveCompatMenuLegacyPathUnchangedTests(unittest.TestCase):
    """The legacy (#else) branch of gSaveCompatMenuItems must keep the
    exact original vanilla MSG_SAVE_COMPAT_BACK/MSG_SAVE_COMPAT_ERASE_ALL
    literals unchanged -- only the #ifdef MODERN branch may resolve
    through the expansion catalog."""

    @classmethod
    def setUpClass(cls):
        cls.text = SAVE_COMPAT_MENU_SRC.read_text(encoding="utf-8")

    def test_legacy_branch_keeps_original_vanilla_labels(self):
        match = re.search(
            r"CONST_DATA struct MenuItemDef gSaveCompatMenuItems\[\]\s*=\s*\{(.*?)MenuItemsEnd",
            self.text, re.DOTALL,
        )
        self.assertIsNotNone(match)
        body = match.group(1)

        else_match = re.search(r"#else\b(.*?)#endif", body, re.DOTALL)
        self.assertIsNotNone(else_match, "expected a legacy #else branch")
        legacy_body = else_match.group(1)

        self.assertIn(
            '{"", MSG_SAVE_COMPAT_BACK, 0, 0, 121, MenuAlwaysEnabled, 0, SaveCompatMenu_SelectBack, 0, 0, 0},',
            legacy_body,
        )
        self.assertIn(
            '{"", MSG_SAVE_COMPAT_ERASE_ALL, 0, 0, 122, MenuAlwaysEnabled, 0, SaveCompatMenu_SelectErase, 0, 0, 0},',
            legacy_body,
        )


class DebugToolsRegistryAbiUnchangedAfterLocalizationTests(unittest.TestCase):
    """Localization must not change DebugToolsAction's ABI or permit
    contributor IDs to select built-in labels. Capacity may grow only via
    separate bounded storage and paginated rendering."""

    @classmethod
    def setUpClass(cls):
        cls.header_text = DEBUGTOOLS_HEADER.read_text(encoding="utf-8")
        cls.registry_text = DEBUGTOOLS_REGISTRY_SRC.read_text(encoding="utf-8")

    def test_debug_tools_action_struct_unchanged(self):
        stripped = _strip_c_comments(self.header_text)
        match = re.search(r"struct DebugToolsAction\s*\{(.*?)\};", stripped, re.DOTALL)
        self.assertIsNotNone(match)
        field_lines = [l.strip() for l in match.group(1).splitlines() if l.strip()]
        self.assertEqual(
            field_lines,
            [
                "u16 id;",
                "const char* label;",
                "u8 (*onSelected)(struct MenuProc* menu, struct MenuItemProc* item);",
            ],
        )

    def test_debugtools_capacity_is_separate_and_paginated(self):
        self.assertIn("DEBUGTOOLS_BUILTIN_ACTION_MAX = 11,", self.header_text)
        self.assertIn("DEBUGTOOLS_CONTRIBUTOR_ACTION_MAX = 9,", self.header_text)
        self.assertIn("DEBUGTOOLS_ACTION_MAX = 20,", self.header_text)
        self.assertIn("DEBUGTOOLS_HUB_PAGE_ACTION_MAX = 7,", self.header_text)
        self.assertIn("DEBUGTOOLS_HUB_PAGE_MAX = 3,", self.header_text)

    def test_builtin_label_mapping_is_modern_guarded_and_third_party_fallback_intact(self):
        guard_match = re.search(
            r"#ifdef MODERN\n(.*?sBuiltinActionLabelMsgIds.*?)#endif /\* MODERN \*/",
            self.registry_text, re.DOTALL,
        )
        self.assertIsNotNone(guard_match, "builtin label mapping table must be #ifdef MODERN-guarded")

        # The unconditional fallback (every registration, third-party
        # included) must still set def->name/onDraw = NULL first, before
        # any guarded builtin-only override.
        build_match = re.search(
            r"static void DebugToolsHub_BuildMenuItems\(void\)\s*\{(.*?)\n\}",
            self.registry_text, re.DOTALL,
        )
        self.assertIsNotNone(build_match)
        body = build_match.group(1)
        name_idx = body.index("def->name = action->label;")
        ondraw_null_idx = body.index("def->onDraw = NULL;")
        guarded_override_idx = body.index("def->onDraw = DebugToolsHub_BuiltinActionRowDraw;")
        self.assertLess(name_idx, guarded_override_idx)
        self.assertLess(ondraw_null_idx, guarded_override_idx)
