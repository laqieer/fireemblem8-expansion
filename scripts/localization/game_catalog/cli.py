"""CLI for deterministic full-game localized catalog generation."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shlex
import struct
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.localization.game_locales.authored import (
    AuthoredCatalogError,
    check_authored_catalogs,
)
from scripts.localization.game_locales.fixed_width_labels import ALIASES_PATH
from scripts.localization.game_locales.coverage import load_fe8u_target_ids
from scripts.localization.game_locales.mapping import MappingError
from scripts.localization.game_locales.width_contract import DEFAULT_WIDTH_REGISTRY_PATH

from .build import (
    DEFAULT_AUTHORED_PATHS,
    DEFAULT_ENGLISH_DEFINITIONS_PATH,
    DEFAULT_ENGLISH_TEXTS_PATH,
    DEFAULT_EU_MAPPING_PATH,
    DEFAULT_JA_INDEXED_PATH,
    DEFAULT_JA_RAW_PATH,
    DEFAULT_MAPPING_PATH,
    DEFAULT_TARGET_HEADER_PATH,
    DEFAULT_ZH_INDEXED_PATH,
    DEFAULT_ZH_RAW_PATH,
    GameCatalogError,
    admit_english_catalog,
    build_game_catalog,
    write_build,
    _normalize_enabled_locales,
)
from .c_emitter import render_declarations
from .compiled_fonts import measure_selected_fonts
from .compiled_inputs import load_compile_context, observe_all_units, write_unit_observation
from .constants import CJK_LOCALE_IDS, LOCALE_IDS
from .english_source import load_english_definitions
from .leakage import (
    DEFAULT_RAW_CLOSURE_PATH,
    DEFAULT_REVIEW_PATH,
    DEFAULT_REPORT_PATH,
    DEFAULT_SCRIPT_REVIEW_PATH,
    OUTPUT_REPORT_NAME,
    build_leakage_report,
    canonical_json_bytes,
    input_record,
    load_expansion_catalogs,
    load_raw_closure,
    load_review,
    load_script_review,
)


def _locale_path_map(values):
    if values is None:
        return None
    result = {}
    for value in values:
        locale, separator, path = value.partition("=")
        if not separator or not locale or not path:
            raise GameCatalogError(f"invalid locale mapping {value!r}; expected LOCALE=PATH")
        if locale in result:
            raise GameCatalogError(f"duplicate locale mapping for {locale!r}")
        result[locale] = Path(path)
    return result


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--english-texts", type=Path, default=DEFAULT_ENGLISH_TEXTS_PATH
    )
    parser.add_argument(
        "--english-definitions",
        type=Path,
        default=DEFAULT_ENGLISH_DEFINITIONS_PATH,
    )
    parser.add_argument("--ja-indexed", type=Path, default=DEFAULT_JA_INDEXED_PATH)
    parser.add_argument("--ja-raw", type=Path, default=DEFAULT_JA_RAW_PATH)
    parser.add_argument("--zh-indexed", type=Path, default=DEFAULT_ZH_INDEXED_PATH)
    parser.add_argument("--zh-raw", type=Path, default=DEFAULT_ZH_RAW_PATH)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING_PATH)
    parser.add_argument("--target-header", type=Path, default=DEFAULT_TARGET_HEADER_PATH)
    parser.add_argument(
        "--compile-context", type=Path,
        help="observe selected native inputs and fonts through the Make compile context",
    )
    parser.add_argument(
        "--observations-dir", type=Path,
        help="directory containing pre-built per-unit .textobs.json native observations",
    )
    parser.add_argument("--eu-mapping", type=Path, default=DEFAULT_EU_MAPPING_PATH)
    parser.add_argument("--eu-indexed", action="append", metavar="LOCALE=PATH")
    parser.add_argument("--eu-authored", action="append", metavar="LOCALE=PATH")
    parser.add_argument("--fixed-width-aliases", type=Path, default=ALIASES_PATH)
    parser.add_argument(
        "--width-registry",
        type=Path,
        default=DEFAULT_WIDTH_REGISTRY_PATH,
        help="typed UI/scene rendered-width registry",
    )
    parser.add_argument(
        "--authored",
        action="append",
        default=None,
        metavar="LOCALE=PATH",
        help="optional authored translation source per locale",
    )
    parser.add_argument(
        "--no-suffix-share",
        action="store_true",
        help="disable immediate-predecessor compressed suffix sharing",
    )
    parser.add_argument(
        "--enabled-locales",
        default="ja,zh-Hans",
        help="comma-separated game-catalog payload locales",
    )
    parser.add_argument(
        "--latin-span-review",
        type=Path,
        default=DEFAULT_REVIEW_PATH,
    )
    parser.add_argument(
        "--unicode-script-review",
        type=Path,
        default=DEFAULT_SCRIPT_REVIEW_PATH,
    )
    parser.add_argument(
        "--raw-closure",
        type=Path,
        default=DEFAULT_RAW_CLOSURE_PATH,
    )
    parser.add_argument(
        "--expansion-catalog-root",
        type=Path,
        default=Path("texts/expansion"),
    )
    parser.add_argument("--expansion-catalog", action="append", metavar="LOCALE=PATH")


def _suffix_share(args: argparse.Namespace) -> bool:
    return not args.no_suffix_share


def _build_summary(build) -> str:
    mapping = build.report["mapping_source_counts"]
    locale_counts = []
    for locale in LOCALE_IDS:
        report = build.report["locales"].get(locale)
        locale_counts.append(
            "{}.present={}".format(
                "zh" if locale == "zh-Hans" else locale,
                report["present_count"] if report is not None else "disabled",
            )
        )
    return (
        "targets={targets} indexed={indexed} raw={raw} authored={authored} "
        "fallback={fallback} unresolved={unresolved} "
        "en.present={english_present} {locale_counts}"
    ).format(
        targets=build.target_count,
        indexed=mapping["indexed"],
        raw=mapping["raw"],
        authored=mapping["authored"],
        fallback=mapping["english_fallback"],
        unresolved=mapping["unresolved"],
        english_present=build.report["shared_english"]["present_count"],
        locale_counts=" ".join(locale_counts),
    )


def _build_from_args(args: argparse.Namespace):
    authored_paths = _locale_path_map(args.authored)
    inherited = tuple(
        locale for locale in CJK_LOCALE_IDS
        if authored_paths is None
        or authored_paths.get(locale, DEFAULT_AUTHORED_PATHS[locale]).resolve()
        == DEFAULT_AUTHORED_PATHS[locale].resolve()
    )
    if inherited:
        check_authored_catalogs(Path("."), locales=inherited)
    font_metrics = None
    if args.compile_context is not None:
        with TemporaryDirectory(prefix="selected-font-metrics-") as directory:
            font_metrics = measure_selected_fonts(args.compile_context, output_dir=Path(directory))
    return build_game_catalog(
        english_texts_path=args.english_texts,
        english_definitions_path=args.english_definitions,
        ja_indexed_path=args.ja_indexed,
        ja_raw_path=args.ja_raw,
        zh_indexed_path=args.zh_indexed,
        zh_raw_path=args.zh_raw,
        mapping_path=args.mapping,
        eu_mapping_path=args.eu_mapping,
        eu_indexed_paths=_locale_path_map(args.eu_indexed),
        eu_authored_paths=_locale_path_map(args.eu_authored),
        target_header_path=args.target_header,
        width_registry_path=args.width_registry,
        fixed_width_aliases_path=args.fixed_width_aliases,
        authored_paths=authored_paths,
        enabled_locales=args.enabled_locales,
        suffix_share=_suffix_share(args),
        font_metrics=font_metrics,
        compile_context_path=args.compile_context,
        observations_dir=args.observations_dir,
    )


def _enabled_locales(args: argparse.Namespace):
    return tuple(
        locale.strip()
        for locale in args.enabled_locales.split(",")
        if locale.strip()
    )


def _leakage_input_records(args: argparse.Namespace):
    enabled_locales = _enabled_locales(args)
    paths = {
        "english_definitions": args.english_definitions,
        "english_texts": args.english_texts,
        "fixed_width_display_aliases": args.fixed_width_aliases,
        "mapping": args.mapping,
        "raw_closure": args.raw_closure,
        "target_header": args.target_header,
        "unicode_script_review": args.unicode_script_review,
    }
    if "ja" in enabled_locales:
        paths["ja_indexed"] = args.ja_indexed
        paths["ja_raw"] = args.ja_raw
    if "zh-Hans" in enabled_locales:
        paths["zh_hans_indexed"] = args.zh_indexed
        paths["zh_hans_raw"] = args.zh_raw

    authored_paths = (
        _locale_path_map(args.authored)
        if args.authored is not None
        else DEFAULT_AUTHORED_PATHS
    )
    expansion_paths = _locale_path_map(args.expansion_catalog)
    for locale in enabled_locales:
        if locale not in CJK_LOCALE_IDS:
            continue
        paths[f"{locale}_authored"] = authored_paths[locale]
        paths[f"{locale}_expansion"] = (
            expansion_paths[locale] if expansion_paths is not None
            else args.expansion_catalog_root / f"catalog.{locale}.json")
    paths["en_expansion"] = (
        expansion_paths["en"] if expansion_paths is not None
        else args.expansion_catalog_root / "catalog.en.json")
    return {
        name: input_record(path)
        for name, path in sorted(paths.items())
    }


def _audit_from_args(args: argparse.Namespace, build):
    cjk_locales = tuple(
        locale for locale in build.enabled_locales
        if locale in CJK_LOCALE_IDS
    )
    if not cjk_locales:
        return {
            "summary": {
                "unapproved_span_count": 0,
                "game_payload_count": 0,
                "raw_surface_payload_count": 0,
                "approved_span_count": 0,
                "localized_span_decision_count": 0,
            }
        }
    review = load_review(args.latin_span_review)
    script_review = load_script_review(args.unicode_script_review)
    raw_closure = load_raw_closure(args.raw_closure)
    expansion_catalogs = load_expansion_catalogs(
        args.expansion_catalog_root,
        cjk_locales,
        catalog_paths=_locale_path_map(args.expansion_catalog),
    )
    audit_build = replace(
        build,
        locales=tuple(
            bundle
            for bundle in build.locales
            if bundle.locale in CJK_LOCALE_IDS
        ),
    )
    control_tokens = frozenset(load_english_definitions(args.english_definitions))
    return build_leakage_report(
        audit_build,
        review=review,
        script_review=script_review,
        raw_closure=raw_closure,
        expansion_catalogs=expansion_catalogs,
        inputs=_leakage_input_records(args),
        control_tokens=control_tokens,
    )


def _write_bytes_if_changed(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_bytes() != content:
        tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            tmp.write_bytes(content)
            os.replace(tmp, path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

def cmd_declare(args: argparse.Namespace) -> int:
    try:
        target_count = len(load_fe8u_target_ids(args.target_header))
    except MappingError as error:
        raise GameCatalogError(str(error)) from error
    locales = (
        _normalize_enabled_locales(args.enabled_locales) if args.enabled_locales.strip() else ()
    )
    _write_bytes_if_changed(
        args.output, render_declarations(target_count, locales).encode("utf-8"),
    )
    return 0


def _prune_measured_font_dependencies(data: bytes) -> bytes:
    lines = []
    changed = False

    def obsolete(token):
        decoded = re.sub(rb"\\(.)", rb"\1", token)
        return decoded.rsplit(b"/", 1)[-1] == b"localized_game_text_data.h"

    for line in data.replace(b"\\\r\n", b" ").replace(b"\\\n", b" ").splitlines():
        escaped = False
        separator = None
        for index, value in enumerate(line):
            if escaped:
                escaped = False
            elif value == ord("\\"):
                escaped = True
            elif value == ord(":"):
                separator = index
                break
        if separator is None or line.lstrip().startswith(b"#"):
            lines.append(line)
            continue
        targets = re.findall(rb"(?:\\.|[^\s\\])+", line[:separator])
        dependencies = re.findall(rb"(?:\\.|[^\s\\])+", line[separator + 1:])
        kept_targets = [token for token in targets if not obsolete(token)]
        kept_dependencies = [token for token in dependencies if not obsolete(token)]
        if kept_targets == targets and kept_dependencies == dependencies:
            lines.append(line)
        else:
            changed = True
            if kept_targets:
                lines.append(b" ".join(kept_targets) + b": " + b" ".join(kept_dependencies))
    return b"\n".join(lines) + b"\n" if changed else data


def cmd_prune_native_font_dependencies(args: argparse.Namespace) -> int:
    for object_path in args.objects:
        if object_path.suffix != ".o":
            raise GameCatalogError(f"{object_path}: expected a native font object path")
        for suffix in (".d", ".headers.d"):
            path = object_path.with_suffix(suffix)
            try:
                data = path.read_bytes()
            except FileNotFoundError:
                continue
            except OSError as error:
                raise GameCatalogError(f"{path}: native font dependencies are unreadable: {error}") from error
            updated = _prune_measured_font_dependencies(data)
            if updated != data:
                temporary = path.with_name(path.name + ".native.tmp")
                try:
                    temporary.write_bytes(updated)
                    temporary.replace(path)
                except OSError as error:
                    raise GameCatalogError(f"{path}: cannot migrate native font dependencies: {error}") from error
                finally:
                    temporary.unlink(missing_ok=True)
    return 0


def _invocation_arguments(pid: int) -> list[str]:
    if pid <= 0:
        raise GameCatalogError("native Make invocation requires a positive process ID")
    try:
        if sys.platform == "darwin":
            native = ctypes.CDLL(None, use_errno=True).sysctl
            native.argtypes = (
                ctypes.POINTER(ctypes.c_int), ctypes.c_uint, ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t,
            )
            native.restype = ctypes.c_int

            def read(selector, value, size):
                if native((ctypes.c_int * len(selector))(*selector), len(selector),
                          value, ctypes.byref(size), None, 0) != 0:
                    error = ctypes.get_errno()
                    raise OSError(error, os.strerror(error))

            maximum = ctypes.c_int()
            size = ctypes.c_size_t(ctypes.sizeof(maximum))
            read((1, 8), ctypes.byref(maximum), size)  # CTL_KERN, KERN_ARGMAX
            if size.value != ctypes.sizeof(maximum) or maximum.value <= 0:
                raise GameCatalogError("native Make argument capacity is malformed")
            data = ctypes.create_string_buffer(maximum.value)
            size = ctypes.c_size_t(len(data))
            read((1, 49, pid), data, size)  # CTL_KERN, KERN_PROCARGS2
            if size.value > len(data):
                raise GameCatalogError("native Make argument vector exceeds its buffer")
            raw = data.raw[:size.value]
            if len(raw) < 4:
                raise GameCatalogError("native Make invocation is truncated")
            count = struct.unpack_from("=i", raw)[0]
            executable_end = raw.find(b"\0", 4)
            if executable_end < 0:
                raise GameCatalogError("native Make executable is unterminated")
            values = raw[executable_end + 1:].lstrip(b"\0").split(b"\0")
            if count <= 0 or len(values) <= count:
                raise GameCatalogError("native Make argument vector is truncated")
            arguments = [os.fsdecode(value) for value in values[:count]]
        else:
            data = Path(f"/proc/{pid}/cmdline").read_bytes()
            if not data.endswith(b"\0"):
                raise GameCatalogError("native Make argument vector is truncated")
            arguments = [os.fsdecode(value) for value in data.split(b"\0")[:-1]]
    except OSError as error:
        raise GameCatalogError(f"native Make invocation is unreadable: {error}") from error
    if not arguments:
        raise GameCatalogError("native Make invocation is empty")
    return arguments


def _invocation_makefiles(pid: int) -> list[str]:
    arguments = _invocation_arguments(pid)
    files = []
    index = 1
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--":
            break
        option, separator, value = argument.partition("=")
        if option.startswith("--") and any(
                name.startswith(option) for name in ("--file", "--makefile")):
            if not separator:
                index += 1
                if index >= len(arguments):
                    raise GameCatalogError("native Make entrypoint has no filename")
                value = arguments[index]
            files.append(value)
        elif argument in (
            "--directory", "--eval", "--include-dir", "--old-file", "--assume-old",
            "--what-if", "--new-file", "--assume-new",
        ):
            index += 1
        elif argument.startswith("-") and not argument.startswith("--"):
            for position, flag in enumerate(argument[1:], 1):
                if flag == "f":
                    value = argument[position + 1:]
                    if not value:
                        index += 1
                        if index >= len(arguments):
                            raise GameCatalogError("native Make entrypoint has no filename")
                        value = arguments[index]
                    files.append(value)
                    break
                if flag in "CEIoW":
                    if position + 1 == len(argument):
                        index += 1
                    break
                if flag in "jlO":
                    break
        index += 1
    if any(path == "-" or not Path(path).is_file() for path in files):
        raise GameCatalogError("native Make capture cannot replay an unavailable entrypoint")
    return files


def _included_makefiles(path: Path) -> list[str]:
    try:
        raw = os.fsdecode(path.read_bytes())
    except OSError as error:
        raise GameCatalogError(f"native Make file list is unreadable: {error}") from error
    spans = list(re.finditer(r"[^ \t\r\n]+", raw))
    partitions: list[list[tuple[str, ...]]] = [[] for _ in range(len(spans) + 1)]
    partitions[-1] = [()]
    for start in range(len(spans) - 1, -1, -1):
        for end in range(start + 1, len(spans) + 1):
            candidate = raw[spans[start].start():spans[end - 1].end()]
            if not Path(candidate).parent.is_dir():
                break
            if Path(candidate).is_file():
                partitions[start].extend(
                    (candidate, *tail) for tail in partitions[end]
                )
                if len(partitions[start]) > 1:
                    break
    if len(partitions[0]) != 1:
        raise GameCatalogError("native Make file list is unavailable or ambiguous; cannot safely replay")
    return list(partitions[0][0])


def cmd_describe_make_context(args: argparse.Namespace) -> int:
    if args.invoker_level is not None and args.invoker_level < 0:
        raise GameCatalogError("native Make invocation level must be nonnegative")
    command = args.make_argv[1:] if args.make_argv[:1] == ["--"] else args.make_argv
    if not command:
        raise GameCatalogError("native text context requires the actual Make plan command")
    included = _included_makefiles(args.makefile_list_file) if args.makefile_list_file else []
    if args.invoker_pid is not None:
        makefiles = _invocation_makefiles(args.invoker_pid)
        included.extend(makefiles)
        if makefiles:
            flags = [argument for path in makefiles for argument in ("-f", path)]
            if "-f" in command:
                position = command.index("-f")
                command[position:position + 2] = flags
            else:
                command[1:1] = flags
    command[1:1] = [argument for path in dict.fromkeys(included) for argument in ("-o", path)]
    if args.invoker_goals is not None:
        command.append("MAKECMDGOALS=" + args.invoker_goals)
    environment = None
    if args.invoker_level is not None:
        environment = {**os.environ, "MAKELEVEL": str(args.invoker_level)}
    planned = subprocess.run(command, capture_output=True, text=True, check=False, env=environment)
    if planned.returncode:
        raise GameCatalogError("native Make compile plan failed:\n" + planned.stdout + planned.stderr)
    lines = planned.stdout.replace("\\\n", " ").splitlines()

    def words(line):
        try:
            return shlex.split(line)
        except ValueError as error:
            raise GameCatalogError("native Make emitted invalid command quoting") from error

    def inventory(marker):
        rows = [words(line) for line in lines if line.startswith(": " + marker + " ")]
        if len(rows) != 1:
            raise GameCatalogError(f"native Make must report exactly one {marker} inventory")
        return rows[0][2:]

    selected = inventory("fe8-selected-text-objects")
    data_objects = set(inventory("fe8-selected-text-data"))
    assembly_objects = set(inventory("fe8-selected-text-assembly"))
    scoped_linkers = {
        tuple(words(line)[2:]) for line in lines
        if line.startswith(": fe8-selected-text-linker ")
    }
    if len(scoped_linkers) > 1:
        raise GameCatalogError("native Make selected conflicting linker scopes")
    linkers = (next(iter(scoped_linkers)) if scoped_linkers else
               inventory("fe8-selected-text-linker-default"))
    if len(selected) < 2:
        raise GameCatalogError("native Make selected C inventory is empty")
    root, *objects = selected
    if assembly_objects & set(objects):
        raise GameCatalogError("native Make C and assembly inventories overlap")

    def quoted_forms(value):
        return (value, '"' + value + '"', "'" + value + "'")

    object_outputs = {value for path in objects for value in quoted_forms(path)}
    compiler = {}
    preprocessors = {}
    for line in lines:
        if line.rpartition(" -o ")[2].strip() not in object_outputs:
            continue
        argv = words(line)
        if "-c" not in argv:
            continue
        if len(argv) < 5 or argv[-2] != "-o" or argv.count("-c") != 1:
            raise GameCatalogError("native Make emitted an unsupported object compile")
        if argv[-1] in assembly_objects:
            continue
        if argv[-1] in compiler:
            raise GameCatalogError(f"native Make planned two compiles for {argv[-1]}")
        compiler[argv[-1]] = argv
    data_inputs = {
        compiler[path][compiler[path].index("-c") + 1]
        for path in data_objects if path in compiler
    }
    data_outputs = {value for path in data_inputs for value in quoted_forms(path)}
    for line in lines:
        invocation, separator, after = line.rpartition(" > ")
        if not separator:
            continue
        if not any(after.strip() == value or after.lstrip().startswith(value + " ")
                   for value in data_outputs):
            continue
        target = words(after)
        if not target:
            raise GameCatalogError("native Make data preprocessor has no output")
        if target[0] in preprocessors:
            raise GameCatalogError(f"native Make planned two preprocessors for {target[0]}")
        preprocessors[target[0]] = words(invocation)

    if (len(linkers) != 1 or not linkers[0] or len(objects) != len(set(objects))
            or set(compiler) != set(objects) or not data_objects <= set(objects)):
        raise GameCatalogError("native Make compile plan differs from the selected C inventory")
    units = []
    for object_path in objects:
        argv = compiler[object_path]
        compiler_input = argv[argv.index("-c") + 1]
        preprocessing = preprocessors.get(compiler_input, [])
        if (object_path in data_objects) != bool(preprocessing):
            raise GameCatalogError(f"native Make data preprocessing differs for {object_path}")
        try:
            logical = Path(object_path).relative_to(root).with_suffix(".c").as_posix()
        except ValueError as error:
            raise GameCatalogError(f"native Make object is outside selected output: {object_path}") from error
        units.append({
            "logical_source": logical,
            "selected_source": preprocessing[-1] if preprocessing else compiler_input,
            "compiler_input": compiler_input, "object": object_path,
            "compiler_argv": argv, "preprocessor_argv": preprocessing,
        })
    _write_bytes_if_changed(args.output, canonical_json_bytes({
        "schema_version": 1, "kind": "fe8-selected-text-inputs",
        "source_root": str(Path.cwd().resolve()), "linker": linkers[0], "units": units,
    }))
    return 0


def cmd_observe_unit(args: argparse.Namespace) -> int:
    context = load_compile_context(args.compile_context)
    matches = [
        unit for unit in context["units"]
        if unit["logical_source"] == args.logical_source
    ]
    if len(matches) != 1:
        raise GameCatalogError(
            f"{args.compile_context}: selected compilation unit "
            f"{args.logical_source!r} is missing or ambiguous"
        )
    write_unit_observation(
        matches[0],
        source_root=Path(context["source_root"]),
        output_path=args.output,
        linker=context["linker"],
        depfile_path=args.depfile,
        use_preprocessed=args.use_preprocessed,
    )
    return 0


def cmd_observe_all(args: argparse.Namespace) -> int:
    observe_all_units(
        args.compile_context,
        observations_dir=args.observations_dir,
        stamp_path=args.stamp,
        depfile_path=args.depfile,
        exclude_logical_sources=tuple(args.exclude_logical_source or ()),
        max_workers=args.max_workers,
    )
    return 0


def cmd_admit_english(args: argparse.Namespace) -> int:
    font_metrics = None
    if args.compile_context is not None and not args.no_measure_fonts:
        with TemporaryDirectory(prefix="selected-font-metrics-") as directory:
            font_metrics = measure_selected_fonts(
                args.compile_context, output_dir=Path(directory)
            )
    report = admit_english_catalog(
        english_texts_path=args.english_texts,
        english_definitions_path=args.english_definitions,
        target_header_path=args.target_header,
        fixed_width_aliases_path=args.fixed_width_aliases,
        width_registry_path=args.width_registry,
        compile_context_path=args.compile_context,
        observations_dir=args.observations_dir,
        event_root_path=args.event_root,
        font_metrics=font_metrics,
    )
    if args.output is not None:
        payload = canonical_json_bytes(report)
        if args.output.exists() and args.output.read_bytes() == payload:
            os.utime(args.output, None)
        else:
            _write_bytes_if_changed(args.output, payload)
    ref = report.get("reference_admission") or {}
    print(
        "admitted selected English text set: "
        f"targets={report['target_count']} "
        f"max_bytes={report['storage']['max_payload_bytes']} "
        f"units={ref.get('observed_unit_count', 0)} "
        f"calls={ref.get('direct_call_count', 0)} "
        f"shop={ref.get('shop_call_count', 0)} "
        f"fields={ref.get('retained_field_count', 0)} "
        f"events={ref.get('event_message_count', 0)}"
    )
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    build = _build_from_args(args)
    leakage = _audit_from_args(args, build)
    print(
        "validated full-game locale catalog inputs: "
        + _build_summary(build)
        + " leakage.unapproved_spans={}".format(
            leakage["summary"]["unapproved_span_count"]
        )
    )
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    build = _build_from_args(args)
    leakage = _audit_from_args(args, build)
    write_build(build, output_dir=args.out_dir)
    _write_bytes_if_changed(
        args.out_dir / OUTPUT_REPORT_NAME,
        canonical_json_bytes(leakage),
    )
    print(
        "generated full-game locale catalog into {out_dir}: {summary}".format(
            out_dir=args.out_dir,
            summary=_build_summary(build),
        )
    )
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    return cmd_generate(args)


def cmd_budget(args: argparse.Namespace) -> int:
    build = _build_from_args(args)
    leakage = _audit_from_args(args, build)
    write_build(build, output_dir=args.out_dir)
    _write_bytes_if_changed(
        args.out_dir / OUTPUT_REPORT_NAME,
        canonical_json_bytes(leakage),
    )
    print(json.dumps(build.budget, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def cmd_audit_leakage(args: argparse.Namespace) -> int:
    build = _build_from_args(args)
    leakage = _audit_from_args(args, build)
    _write_bytes_if_changed(args.report, canonical_json_bytes(leakage))
    print(
        "generated runtime locale leakage audit: "
        f"game={leakage['summary']['game_payload_count']} "
        f"raw={leakage['summary']['raw_surface_payload_count']} "
        f"approved_spans={leakage['summary']['approved_span_count']} "
        f"localized_spans={leakage['summary']['localized_span_decision_count']} "
        f"unapproved_spans={leakage['summary']['unapproved_span_count']}"
    )
    return 0


def cmd_check_leakage(args: argparse.Namespace) -> int:
    build = _build_from_args(args)
    leakage = _audit_from_args(args, build)
    expected = canonical_json_bytes(leakage)
    if not args.report.is_file() or args.report.read_bytes() != expected:
        raise GameCatalogError(
            f"{args.report}: committed leakage report differs from deterministic audit"
        )
    print(
        "runtime locale leakage audit matches committed bytes: "
        f"game={leakage['summary']['game_payload_count']} "
        f"raw={leakage['summary']['raw_surface_payload_count']} "
        "unapproved_spans=0"
    )
    return 0


def cmd_check_width(args: argparse.Namespace) -> int:
    build = _build_from_args(args)
    validation = build.report.get("width_validation")
    if not isinstance(validation, dict):
        raise GameCatalogError(
            "full-game rendered-width validation is unavailable for this target set"
        )
    summary = []
    for locale in sorted(validation):
        report = validation[locale]
        summary.append(
            "{}:targets={} lines={} inserted={} unclassified={}".format(
                locale,
                report["target_count"],
                report["line_count"],
                report["generated_line_break_count"],
                report["unclassified_target_count"],
            )
        )
    print("rendered-width contract passed: " + " ".join(summary))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    dependencies_p = sub.add_parser(
        "prune-native-font-dependencies",
        help="remove obsolete measured-header edges from owned native font dependency products",
    )
    dependencies_p.add_argument("--objects", type=Path, nargs="+", required=True)
    dependencies_p.set_defaults(handler=cmd_prune_native_font_dependencies)
    context_p = sub.add_parser(
        "describe-make-context", help="capture selected C inputs from one nonexecuting native Make plan",
    )
    context_p.add_argument("--output", type=Path, required=True)
    context_p.add_argument("--compiler", help="compatibility hint; selected Make recipes own each tool")
    context_p.add_argument("--preprocessor", help="compatibility hint; selected Make recipes own each tool")
    context_p.add_argument("--invoker-pid", type=int)
    context_p.add_argument("--invoker-goals")
    context_p.add_argument("--invoker-level", type=int, help="original nonnegative GNU Make level")
    context_p.add_argument("--makefile-list-file", type=Path)
    context_p.add_argument("make_argv", nargs=argparse.REMAINDER)
    context_p.set_defaults(handler=cmd_describe_make_context)

    declare_p = sub.add_parser(
        "declare", help="emit source-known catalog types and counts without fonts or payloads",
    )
    declare_p.add_argument("--output", type=Path, required=True)
    declare_p.add_argument("--target-header", type=Path, required=True)
    declare_p.add_argument("--enabled-locales", default="ja,zh-Hans")
    declare_p.set_defaults(handler=cmd_declare)

    observe_p = sub.add_parser(
        "observe-unit",
        help="emit per-unit compiler-selected message/event/field observations",
    )
    observe_p.add_argument("--compile-context", type=Path, required=True)
    observe_p.add_argument("--logical-source", required=True)
    observe_p.add_argument("--output", type=Path, required=True)
    observe_p.add_argument("--depfile", type=Path)
    observe_p.add_argument(
        "--use-preprocessed",
        action="store_true",
        help="compile the unit's preprocessed compiler_input instead of INCBIN observation stubs",
    )
    observe_p.set_defaults(handler=cmd_observe_unit)

    observe_all_p = sub.add_parser(
        "observe-all",
        help="observe all selected compilation units in parallel and write a merged stamp/depfile",
    )
    observe_all_p.add_argument("--compile-context", type=Path, required=True)
    observe_all_p.add_argument("--observations-dir", type=Path)
    observe_all_p.add_argument("--stamp", type=Path)
    observe_all_p.add_argument("--depfile", type=Path)
    observe_all_p.add_argument(
        "--exclude-logical-source",
        action="append",
        default=None,
        help="exclude resource-only logical source(s) such as src/data/localized_font_data.c for source-only observation",
    )
    observe_all_p.add_argument("--max-workers", type=int)
    observe_all_p.set_defaults(handler=cmd_observe_all)

    admit_p = sub.add_parser(
        "admit-english",
        help="validate EN/qps-only source, allocation, control, storage, and native references",
    )
    admit_p.add_argument("--english-texts", type=Path, default=DEFAULT_ENGLISH_TEXTS_PATH)
    admit_p.add_argument("--english-definitions", type=Path, default=DEFAULT_ENGLISH_DEFINITIONS_PATH)
    admit_p.add_argument("--target-header", type=Path, default=DEFAULT_TARGET_HEADER_PATH)
    admit_p.add_argument("--compile-context", type=Path)
    admit_p.add_argument("--observations-dir", type=Path)
    admit_p.add_argument("--event-root", type=Path, default=Path("src/events"))
    admit_p.add_argument("--fixed-width-aliases", type=Path, default=ALIASES_PATH)
    admit_p.add_argument(
        "--width-registry", type=Path, default=DEFAULT_WIDTH_REGISTRY_PATH
    )
    admit_p.add_argument(
        "--no-measure-fonts",
        action="store_true",
        help="skip compiling selected font objects (host-only unit tests)",
    )
    admit_p.add_argument("--output", type=Path)
    admit_p.set_defaults(handler=cmd_admit_english)

    validate_p = sub.add_parser("validate", help="validate inputs and in-memory catalogs")
    _add_common_args(validate_p)
    validate_p.set_defaults(handler=cmd_validate)

    for command, handler, help_text in (
        ("generate", cmd_generate, "generate header/source/report/budget under --out-dir"),
        ("check", cmd_check, "CI-suitable alias for generate"),
        ("budget", cmd_budget, "generate outputs and print the budget JSON"),
    ):
        sub_parser = sub.add_parser(command, help=help_text)
        _add_common_args(sub_parser)
        sub_parser.add_argument("--out-dir", type=Path, required=True)
        sub_parser.set_defaults(handler=handler)

    for command, handler, help_text in (
        (
            "audit-leakage",
            cmd_audit_leakage,
            "write the final JA/ZH runtime Latin-span leakage audit",
        ),
        (
            "check-leakage",
            cmd_check_leakage,
            "verify the committed final runtime Latin-span leakage audit",
        ),
    ):
        sub_parser = sub.add_parser(command, help=help_text)
        _add_common_args(sub_parser)
        sub_parser.add_argument(
            "--report",
            type=Path,
            default=DEFAULT_REPORT_PATH,
        )
        sub_parser.set_defaults(handler=handler)

    width_p = sub.add_parser(
        "check-width",
        help="validate generated CJK payload lines against every classified UI context",
    )
    _add_common_args(width_p)
    width_p.set_defaults(handler=cmd_check_width)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except (AuthoredCatalogError, GameCatalogError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
