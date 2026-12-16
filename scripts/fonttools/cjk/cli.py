"""Command-line entry point for deterministic CJK font assets."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .bootstrap import bootstrap_fonts
from .inventory import (
    CjkFontError,
    LOCALES,
    check_generated_files,
    scalar_text,
    write_generated_files,
)
from .package import (
    GATE_REPORT,
    GENERATION_REPORT,
    PACKAGE_ARCHIVE,
    archive_package,
    check_compact_assets,
    refresh_compact_asset_inventory_provenance,
    record_gate_evidence,
    write_resource_index,
    write_runtime_split_assets,
    write_fehrr_priority_assets,
    write_compact_assets,
)


def _root(value: str) -> Path:
    return Path(value).resolve()


def _inventory_selected_kwargs(
    args: argparse.Namespace, *, require_compile_context: bool = False
) -> dict:
    compile_context = getattr(args, "compile_context", None)
    if require_compile_context and compile_context is None:
        raise CjkFontError(
            "--compile-context is required for compiler-selected CJK inventory "
            "operations (run 'make -f cjk_fonts.mk cjk-fonts-prepare-observations' "
            "or pass --compile-context <selected-text-inputs.json>)"
        )
    overrides: dict[str, object] = {}
    if getattr(args, "english_texts", None) is not None:
        overrides["english_texts_path"] = args.english_texts
    if getattr(args, "english_definitions", None) is not None:
        overrides["english_definitions_path"] = args.english_definitions
    if getattr(args, "target_header", None) is not None:
        overrides["target_header_path"] = args.target_header
    if getattr(args, "mapping", None) is not None:
        overrides["mapping_path"] = args.mapping
    authored_pairs = getattr(args, "authored", None) or ()
    if authored_pairs:
        authored_map: dict[str, Path] = {}
        for item in authored_pairs:
            if "=" not in item:
                raise CjkFontError(f"--authored expects LOCALE=PATH, got {item!r}")
            loc, path_s = item.split("=", 1)
            authored_map[loc] = Path(path_s)
        overrides["authored_paths"] = authored_map
    return {
        "compile_context_path": compile_context,
        "observations_dir": getattr(args, "observations_dir", None),
        "catalog_overrides": overrides or None,
    }


def _add_selected_input_args(
    subparser: argparse.ArgumentParser, *, require_compile_context: bool = False
) -> None:
    subparser.add_argument(
        "--compile-context",
        type=Path,
        default=None,
        required=require_compile_context,
        help="path to compiler-selected selected-text-inputs.json observation context",
    )
    subparser.add_argument("--observations-dir", type=Path, default=None)
    subparser.add_argument("--english-texts", type=Path, default=None)
    subparser.add_argument("--english-definitions", type=Path, default=None)
    subparser.add_argument("--target-header", type=Path, default=None)
    subparser.add_argument("--mapping", type=Path, default=None)
    subparser.add_argument("--authored", action="append", default=None)


def _generate_inventory(args: argparse.Namespace) -> int:
    generated = write_generated_files(
        args.root, **_inventory_selected_kwargs(args, require_compile_context=True)
    )
    inventory = generated["fonts/cjk/inventory.json"]
    print(
        f"generated deterministic CJK inventory: {len(generated)} files, "
        f"inventory_bytes={len(inventory)}"
    )
    return 0


def _bootstrap(args: argparse.Namespace) -> int:
    downloaded = bootstrap_fonts(args.root)
    print(
        "verified pinned Noto bootstrap inputs: "
        f"downloaded={downloaded} cached={3 - downloaded}"
    )
    return 0


def _archive(args: argparse.Namespace) -> int:
    data = archive_package(args.package_dir, args.output)
    print(f"archived FEBuilder package: {args.output} ({len(data)} bytes)")
    return 0


def _import(args: argparse.Namespace) -> int:
    outputs = write_compact_assets(args.root, args.package, args.report)
    manifest = outputs["graphics/fonts/cjk/manifest.json"]
    print(
        f"imported deterministic CJK font assets: {len(outputs) - 1} binaries, "
        f"manifest_bytes={len(manifest)}"
    )
    return 0


def _record_gates(args: argparse.Namespace) -> int:
    evidence = record_gate_evidence(
        args.root,
        args.dry_run_report,
        args.generation_report,
        args.output_report,
        args.gate_report,
        cli_command=args.cli_command,
        commit=args.commit,
        dotnet_sdk=args.dotnet_sdk,
        repository=args.repository,
    )
    print(
        "recorded FEBuilder gate evidence: "
        f"jobs={evidence['gates']['generate']['job_count']} "
        f"rows={evidence['gates']['generate']['row_count']} "
        f"output={args.gate_report}"
    )
    return 0


def _refresh_provenance(args: argparse.Namespace) -> int:
    outputs = refresh_compact_asset_inventory_provenance(args.root)
    print(
        "refreshed compact CJK inventory provenance after corpus verification: "
        f"aggregate_files={len(outputs)}"
    )
    return 0


def _import_fehrr(args: argparse.Namespace) -> int:
    return _split_runtime_corpora(args)


def _split_runtime_corpora(args: argparse.Namespace) -> int:
    source_root = args.fehrr_root
    if source_root is None:
        source_root = args.root.parent / "FEHRR"
    outputs = write_runtime_split_assets(args.root, source_root)
    manifest = json.loads(outputs["graphics/fonts/cjk/manifest.json"].decode("utf-8"))
    counts = ",".join(
        f"{name}:{asset['glyph_count']}"
        for name, asset in sorted(manifest["assets"].items())
    )
    print(f"regenerated runtime usage font split: {counts}")
    return 0


def _check(args: argparse.Namespace) -> int:
    inventory = check_generated_files(
        args.root, **_inventory_selected_kwargs(args, require_compile_context=True)
    )
    assets = check_compact_assets(args.root)
    if (
        (args.root / "texts/locales/mapping/fixed_width_label_metrics.json").is_file()
        and (args.root / "texts/locales/mapping/ending_layout_metrics.json").is_file()
    ):
        from scripts.localization.game_catalog.build import (
            GameCatalogError,
            validate_cjk_atlas_report_consistency,
        )

        try:
            validate_cjk_atlas_report_consistency(args.root)
        except GameCatalogError as error:
            raise CjkFontError(str(error)) from error
    inventory_document = json.loads(
        inventory["fonts/cjk/inventory.json"].decode("utf-8")
    )
    coverage = ",".join(
        f"{locale}:"
        f"system={inventory_document['locales'][locale]['styles']['system']['glyph_scalar_count']},"
        f"talk={inventory_document['locales'][locale]['styles']['talk']['glyph_scalar_count']}"
        for locale in LOCALES
    )
    review_scalars = []
    for scalar in (0x5019, 0x8A3A, 0x8BCA):
        locales = [
            locale
            for locale in LOCALES
            if chr(scalar)
            in inventory[f"fonts/cjk/corpora/{locale}.system.txt"].decode("utf-8")
        ]
        if not locales:
            raise CjkFontError(f"{scalar_text(scalar)} is not covered")
        review_scalars.append(f"{scalar_text(scalar)}:{'+'.join(locales)}")
    print(
        "CJK font assets verified: "
        f"inventory_files={len(inventory)} aggregate_files={len(assets)} "
        f"coverage={coverage} "
        f"union={inventory_document['union']['glyph_scalar_count']} "
        "all_catalog_and_game_scalars=covered "
        f"review_scalars={','.join(review_scalars)}"
    )
    return 0


def _repack_index(args: argparse.Namespace) -> int:
    selected = _inventory_selected_kwargs(
        args, require_compile_context=args.index == "runtime-usage"
    )
    outputs = write_resource_index(
        args.root,
        args.index,
        packed=args.format == "packed",
        compile_context_path=selected["compile_context_path"],
        observations_dir=selected["observations_dir"],
        catalog_overrides=selected["catalog_overrides"],
    )
    print(f"stored CJK resource index: index={args.index} format={args.format} files={len(outputs)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=_root, default=Path.cwd())
    subparsers = parser.add_subparsers(dest="command", required=True)

    inventory = subparsers.add_parser(
        "generate-inventory",
        help="write deterministic corpora, maps, provenance, and FEBuilder manifest",
    )
    _add_selected_input_args(inventory, require_compile_context=True)
    inventory.set_defaults(handler=_generate_inventory)

    bootstrap = subparsers.add_parser(
        "bootstrap-fonts",
        help="explicitly fetch missing Noto inputs from immutable hash-pinned URLs",
    )
    bootstrap.set_defaults(handler=_bootstrap)

    archive = subparsers.add_parser(
        "archive-package",
        help="pack a validated FEBuilder directory into a deterministic ZIP",
    )
    archive.add_argument("--package-dir", type=Path, required=True)
    archive.add_argument(
        "--output",
        type=Path,
        default=Path(PACKAGE_ARCHIVE),
    )
    archive.set_defaults(handler=_archive)

    importer = subparsers.add_parser(
        "import-package",
        help="import a validated FEBuilder package into compact aggregate assets",
    )
    importer.add_argument("--package", type=Path, required=True)
    importer.add_argument("--report", type=Path, required=True)
    importer.set_defaults(handler=_import)

    gates = subparsers.add_parser(
        "record-gates",
        help="record passing temporary FEBuilder gates and commit-safe reports",
    )
    gates.add_argument("--dry-run-report", type=Path, required=True)
    gates.add_argument("--generation-report", type=Path, required=True)
    gates.add_argument(
        "--output-report",
        type=Path,
        default=Path(GENERATION_REPORT),
    )
    gates.add_argument(
        "--gate-report",
        type=Path,
        default=Path(GATE_REPORT),
    )
    gates.add_argument("--cli-command", required=True)
    gates.add_argument("--commit", required=True)
    gates.add_argument("--dotnet-sdk", required=True)
    gates.add_argument("--repository", required=True)
    gates.set_defaults(handler=_record_gates)

    refresh = subparsers.add_parser(
        "refresh-provenance",
        help=(
            "refresh only compact-asset inventory provenance after proving "
            "the generated glyph corpora still match the FEBuilder oracle"
        ),
    )
    refresh.set_defaults(handler=_refresh_provenance)

    fehrr = subparsers.add_parser(
        "import-fehrr",
        help=(
            "compatibility alias for split-runtime-corpora"
        ),
    )
    fehrr.add_argument(
        "--fehrr-root",
        type=Path,
        default=None,
        help="clean FEHRR checkout (default: ../FEHRR relative to --root)",
    )
    fehrr.set_defaults(handler=_import_fehrr)

    split = subparsers.add_parser(
        "split-runtime-corpora",
        help=(
            "filter the verified full-union baseline into checked runtime "
            "system/talk corpora and apply FEHRR source priority"
        ),
    )
    split.add_argument("--fehrr-root", type=Path, default=None)
    split.set_defaults(handler=_split_runtime_corpora)

    repack = subparsers.add_parser(
        "repack-index",
        help="losslessly convert one existing resource index and its physical checksums",
    )
    repack.add_argument("--index", choices=("fehrr", "runtime-usage"), required=True)
    repack.add_argument("--format", choices=("plain", "packed"), required=True)
    _add_selected_input_args(repack, require_compile_context=False)
    repack.set_defaults(handler=_repack_index)

    check = subparsers.add_parser(
        "check",
        help="verify inventory, gate evidence, compact assets, hashes, and coverage",
    )
    _add_selected_input_args(check, require_compile_context=True)
    check.set_defaults(handler=_check)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except (CjkFontError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
