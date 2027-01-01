"""CircuitGen command-line interface entrypoint."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Sequence


def get_version() -> str:
    """Return the version of the code being run."""
    try:
        from circuitgen import __version__

        return __version__
    except Exception:
        pass
    try:
        from importlib.metadata import version

        return version("circuitgen")
    except Exception:
        return "unknown"


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser with subcommands."""
    version_str = get_version()
    parser = argparse.ArgumentParser(
        prog="circuit",
        description="CircuitGen: A Python library and CLI for generating circuit schematics from text descriptions or netlists.",
    )
    parser.add_argument(
        "--version",
        "-v",
        action="version",
        version=f"CircuitGen {version_str}",
        help="Show program's version number and exit.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Enable verbose debugging output and full exception tracebacks.",
    )
    parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    subparsers = parser.add_subparsers(
        dest="command",
        title="Subcommands",
        description="Omit all arguments to launch the interactive TUI.",
    )

    # setup-path subcommand
    setup_parser = subparsers.add_parser(
        "setup-path",
        help="Diagnose and configure Windows persistent User PATH for circuit.",
        description="Inspect and optionally add the CircuitGen launcher directory to your persistent Windows User PATH.",
    )
    setup_parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        default=False,
        help="Do not prompt for confirmation; apply PATH update automatically.",
    )
    setup_parser.add_argument(
        "--check",
        action="store_true",
        default=False,
        help="Check whether PATH configuration is needed without making any modifications.",
    )

    # doctor subcommand
    doctor_parser = subparsers.add_parser(
        "doctor",
        help="Run read-only system and environment diagnostics.",
        description="Perform comprehensive diagnostics on Python, PATH, package resources, dependencies, and terminal.",
    )
    doctor_parser.add_argument(
        "--debug",
        action="store_true",
        default=False,
        help="Show full exception tracebacks if diagnostics encounter errors.",
    )

    generate_parser = subparsers.add_parser("generate", help="Make a schematic from a description.")
    generate_parser.add_argument("description", nargs="?", help="Circuit description.")
    generate_parser.add_argument("--stdin", action="store_true", help="Read the description from standard input.")
    generate_parser.add_argument("-o", "--output", help="Output file (default: circuit.<format> in this folder).")
    generate_parser.add_argument("--provider", help="AI provider ID; required unless saved in Settings.")
    generate_parser.add_argument("--model", help="Exact model ID; required unless saved in Settings.")
    generate_parser.add_argument("--force", action="store_true", help="Replace an existing output file.")
    generate_parser.add_argument("--color", default="#000000", help="Six-digit hexadecimal ink color, e.g. #CC0000.")

    generate_parser.add_argument("--quiet", "-q", action="store_true", help="Suppress routine success information.")
    generate_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    render_parser = subparsers.add_parser("render", help="Make a schematic from a JSON netlist.")
    render_parser.add_argument("input", nargs="?", help="JSON netlist file.")
    render_parser.add_argument("--stdin", action="store_true", help="Read JSON from standard input.")
    render_parser.add_argument("-o", "--output", help="Output file (default: circuit.<format> in this folder).")
    render_parser.add_argument("--force", action="store_true", help="Replace an existing output file.")
    render_parser.add_argument("--color", default="#000000", help="Six-digit hexadecimal ink color, e.g. #3366AA.")
    render_parser.add_argument("--quiet", "-q", action="store_true", help="Suppress routine success information.")
    render_parser.add_argument("--optimize", action="store_true", help="Try verified compact placements; may take longer.")
    render_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    export_parser = subparsers.add_parser(
        "export", help="Export a netlist or AI description to an image, JSON, KiCad, or SPICE.",
        description="Select the format by filename or --format. File and stdin inputs work offline.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=("Examples:\n  circuit export led.json -o led.kicad_sch\n"
                "  circuit export --stdin -o copy.json\n"
                "  circuit export filter.json -o filter.cir --reference-net RETURN --ac-phase V1=0"),
    )
    inputs = export_parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("input", nargs="?", help="UTF-8 JSON netlist file.")
    inputs.add_argument("--stdin", action="store_true", help="Read a JSON netlist from stdin.")
    inputs.add_argument("--description", help="Generate a netlist using an AI provider.")
    export_parser.add_argument("--provider", help="AI provider for --description.")
    export_parser.add_argument("--model", help="Exact model ID for --description.")
    export_parser.add_argument("-o", "--output", required=True, help="Destination filename.")
    export_parser.add_argument("--format", help="svg, png, pdf, json, kicad (.kicad_sch), or spice (.cir).")
    export_parser.add_argument("--force", action="store_true", help="Replace an existing file.")
    export_parser.add_argument("--reference-net", help="SPICE node 0 (required without a ground marker).")
    export_parser.add_argument("--ac-phase", action="append", metavar="ID=DEGREES",
                               help="SPICE small-signal phase. Repeat for each AC voltage source.")
    export_parser.add_argument("--spice-models", metavar="JSON_FILE",
                               help="Explicit SPICE model bindings and trusted library references.")
    export_parser.add_argument("--color", help="Image ink color in six-digit hex.")
    export_parser.add_argument("--optimize", action="store_true", help="Optimize image layout.")
    export_parser.add_argument("--json", action="store_true", help="Print structured export status to stdout.")
    export_parser.add_argument("--quiet", "-q", action="store_true", help="Suppress routine success output.")
    export_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    batch_parser = subparsers.add_parser(
        "batch", help="Render or validate many JSON netlists at once.",
        description="Render each netlist file (or every .json file in each directory) "
                    "into an output directory, or check them all with --validate-only. "
                    "Per-file failures are collected and summarized; the exit code is "
                    "0 only when every input succeeded.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=("Examples:\n"
                "  circuit batch examples --out-dir schematics\n"
                "  circuit batch led.json filter.json --format png --out-dir figures\n"
                "  circuit batch netlists --recursive --validate-only --json"),
    )
    batch_parser.add_argument(
        "paths", nargs="+", metavar="PATH",
        help="JSON netlist files and/or directories containing them.")
    batch_parser.add_argument(
        "--out-dir", default="batch-output",
        help="Directory for rendered outputs (default: batch-output). Created if needed.")
    batch_parser.add_argument(
        "--format", choices=("svg", "png", "pdf", "json", "kicad", "spice"), default="svg",
        help="Output format for every input (default: svg).")
    batch_parser.add_argument(
        "--recursive", "-r", action="store_true",
        help="Also include .json files in subdirectories of directory inputs.")
    batch_parser.add_argument(
        "--validate-only", action="store_true",
        help="Check structure and electrical rules (like circuit validate) without rendering.")
    batch_parser.add_argument(
        "--fail-fast", action="store_true",
        help="Stop at the first failure instead of processing every input.")
    batch_parser.add_argument(
        "--force", action="store_true",
        help="Replace existing output files. Without it, an existing output counts as a failure.")
    batch_parser.add_argument(
        "--color", help="Image ink color in six-digit hex (svg, png, and pdf only).")
    batch_parser.add_argument(
        "--optimize", action="store_true",
        help="Try verified compact placements for image formats; may take longer.")
    batch_parser.add_argument(
        "--reference-net", help="SPICE node 0 for --format spice (required without a ground marker).")
    batch_parser.add_argument(
        "--json", action="store_true", help="Print the batch summary as JSON.")
    batch_parser.add_argument(
        "--quiet", "-q", action="store_true",
        help="Suppress per-file success lines; failures and the summary remain.")
    batch_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    edit_parser = subparsers.add_parser(
        "edit", help="Propose changes to an existing netlist using an AI provider.")
    edit_inputs = edit_parser
    edit_inputs.add_argument("input", nargs="?", help="UTF-8 JSON netlist file.")
    edit_inputs.add_argument("--stdin", action="store_true", help="Read the netlist from stdin.")
    edit_parser.add_argument("instruction", nargs="?", help="Describe the changes. Omit to open the editor.")
    edit_parser.add_argument("--provider", help="AI provider ID; required unless saved in Settings.")
    edit_parser.add_argument("--model", help="Exact model ID; required unless saved in Settings.")
    edit_parser.add_argument("-o", "--output",
                             help="Destination filename, or - for JSON on stdout.")
    edit_parser.add_argument("--format", help="svg, png, pdf, json, kicad, or spice.")
    edit_parser.add_argument("--force", action="store_true", help="Replace an existing destination file.")
    edit_parser.add_argument("--reference-net", help="SPICE node 0.")
    edit_parser.add_argument("--ac-phase", action="append", metavar="ID=DEGREES",
                             help="SPICE small-signal phase. Repeat for each AC voltage source.")
    edit_parser.add_argument("--spice-models", metavar="JSON_FILE",
                             help="Explicit SPICE model bindings and trusted library references.")
    edit_parser.add_argument("--color", help="Image ink color in six-digit hex.")
    edit_parser.add_argument("--optimize", action="store_true", help="Optimize image layout.")
    edit_parser.add_argument("--json", action="store_true", help="Print structured edit status to stdout.")
    edit_parser.add_argument("--quiet", "-q", action="store_true", help="Suppress routine success output.")
    edit_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    bom_parser = subparsers.add_parser(
        "bom", help="Build a bill of materials from a JSON netlist.",
        description="Build an offline bill of materials. Without -o, print a terminal table; use .csv or .json for files.",
    )
    bom_inputs = bom_parser.add_mutually_exclusive_group(required=True)
    bom_inputs.add_argument("input", nargs="?", help="UTF-8 JSON netlist file.")
    bom_inputs.add_argument("--stdin", action="store_true", help="Read JSON from standard input.")
    bom_parser.add_argument("-o", "--output", help="Write CSV or JSON to this file (use --force to replace).")
    bom_parser.add_argument("--format", choices=("table", "csv", "json"),
                            help="Output format; defaults to the output filename or table.")
    bom_parser.add_argument("--series", choices=("E6", "E12", "E24", "E96"),
                            help="Include informational preferred-value suggestions.")
    bom_parser.add_argument("--force", action="store_true", help="Replace an existing output file.")
    bom_parser.add_argument("--quiet", "-q", action="store_true", help="Suppress routine file-save confirmation.")
    bom_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    validate_parser = subparsers.add_parser("validate", help="Check a JSON netlist.")
    validate_parser.add_argument("input", nargs="?", help="JSON netlist file.")
    validate_parser.add_argument("--stdin", action="store_true", help="Read JSON from standard input.")
    validate_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")
    validate_parser.add_argument("--json", action="store_true", help="Print validation result as JSON.")

    erc_parser = subparsers.add_parser("erc", help="Run electrical rule checks on a JSON netlist.")
    erc_parser.add_argument("input", nargs="?", help="JSON netlist file.")
    erc_parser.add_argument("--stdin", action="store_true", help="Read JSON from standard input.")
    erc_parser.add_argument("--json", action="store_true", help="Print report as JSON.")
    erc_parser.add_argument("--fail-on-warning", action="store_true", help="Exit non-zero on warnings.")
    erc_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    config_parser = subparsers.add_parser("config", help="Open Settings or show saved preferences.")
    config_parser.add_argument("--show", action="store_true", help="Show preferences without API keys.")
    config_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")
    help_parser = subparsers.add_parser("help", help="Show command help.")
    help_parser.add_argument(
        "topic",
        nargs="?",
        choices=("generate", "render", "export", "batch", "edit", "bom", "validate", "erc", "symbols", "config"),
    )
    help_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    symbols_parser = subparsers.add_parser("symbols", help="List built-in symbols.")
    symbols_parser.add_argument("--json", action="store_true", help="Print symbols as JSON.")
    symbols_parser.add_argument("--no-color", action="store_true", help="Use plain text output.")

    return parser


def launch_tui(debug_mode: bool = False, start_screen: str = "home",
               no_color: bool = False, edit_path: Path | None = None) -> int:
    """Validate terminal capabilities and launch the Textual interactive TUI."""
    # Terminal capability check for interactive use
    is_interactive = sys.stdin.isatty() and sys.stdout.isatty()
    # Allow bypass during automated testing or explicit force flag
    testing = "PYTEST_CURRENT_TEST" in os.environ or "CIRCUITGEN_FORCE_TUI" in os.environ
    if not is_interactive and not testing:
        sys.stderr.write(
            "Error: CircuitGen interactive TUI requires an interactive terminal.\n"
            "Run 'circuit --help' for available CLI options or 'circuit doctor' for diagnostics.\n"
        )
        return 1

    term_size = shutil.get_terminal_size(fallback=(80, 24))
    if (term_size.columns < 80 or term_size.lines < 24) and not testing:
        sys.stderr.write(
            f"Notice: Terminal size ({term_size.columns}x{term_size.lines}) is smaller than the recommended 80x24.\n"
            "The interface may wrap or clip. Resizing your terminal window is recommended.\n"
        )

    try:
        from circuitgen.tui import CircuitGenApp

        options = {}
        if start_screen != "home":
            options["start_screen"] = start_screen
        if no_color:
            options["force_no_color"] = True
        if edit_path is not None:
            options["edit_path"] = edit_path
        app = CircuitGenApp(**options)
        app.run()
        return 0
    except KeyboardInterrupt:
        return 130
    except (ImportError, ModuleNotFoundError) as exc:
        sys.stderr.write(
            f"Error: Missing required dependency ({exc}).\n"
            "Please run 'python -m pip install circuitgen' or 'circuit doctor' for diagnostics.\n"
        )
        return 1
    except Exception as exc:
        if debug_mode or os.environ.get("CIRCUITGEN_DEBUG") == "1":
            raise
        sys.stderr.write(
            f"Error launching CircuitGen: {exc}\n"
            "Run with --debug or run 'circuit doctor' for diagnostics.\n"
        )
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    if argv is None:
        argv = sys.argv[1:]

    # Minimum Python version enforcement (>= 3.10)
    if sys.version_info < (3, 10):
        v = sys.version_info
        sys.stderr.write(
            f"Error: CircuitGen requires Python 3.10 or newer (detected Python {v[0]}.{v[1]}.{v[2]}).\n"
        )
        return 1

    parser = build_parser()
    args = parser.parse_args(argv)

    debug_mode = getattr(args, "debug", False) or os.environ.get("CIRCUITGEN_DEBUG") == "1"

    if args.command == "help":
        if args.topic:
            build_parser()._subparsers._group_actions[0].choices[args.topic].print_help()
        else:
            parser.print_help()
        return 0

    if args.command == "batch":
        return _run_batch(args)

    if args.command in ("generate", "render", "export", "bom", "validate", "erc"):
        return _run_direct(args, parser)

    if args.command == "edit":
        if args.stdin:
            if args.input is None or args.instruction is not None:
                parser.error("Use circuit edit --stdin INSTRUCTION -o OUTPUT.")
            args.instruction, args.input = args.input, None
        elif args.input is None:
            parser.error("Provide an input netlist file or --stdin.")
        if args.instruction is None:
            if any((args.output, args.provider, args.model, args.json, args.quiet,
                    args.format, args.force, args.reference_net, args.ac_phase,
                    args.spice_models, args.color, args.optimize)):
                parser.error("Edit options require an instruction and an output; use circuit edit FILE to open the editor.")
            return launch_tui(debug_mode=debug_mode, no_color=args.no_color, edit_path=Path(args.input))
        if args.output is None:
            parser.error("An edit instruction requires -o OUTPUT.")
        return _run_edit(args)

    if args.command == "symbols":
        from circuitgen import list_symbols
        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(list_symbols(), indent=2) + "\n")
        else:
            for name in list_symbols():
                sys.stdout.write(name + "\n")
        return 0

    if args.command == "config":
        if args.show or not (sys.stdin.isatty() and sys.stdout.isatty()):
            from circuitgen.tui.services.config import ConfigService
            config = ConfigService.load()
            data = {key: value for key, value in config.to_dict().items() if "key" not in key.lower()}
            sys.stdout.write(json.dumps(data, indent=2) + "\n")
            return 0
        return launch_tui(debug_mode=debug_mode, start_screen="settings", no_color=args.no_color)

    if args.command == "setup-path":
        try:
            from circuitgen.syspath import setup_windows_path

            return setup_windows_path(yes=args.yes, check_only=args.check)
        except Exception as exc:
            if debug_mode:
                raise
            sys.stderr.write(f"Error during PATH setup: {exc}\n")
            return 1

    if args.command == "doctor":
        try:
            from circuitgen.doctor import run_doctor

            return run_doctor(debug=debug_mode)
        except Exception as exc:
            if debug_mode:
                raise
            sys.stderr.write(f"Error running diagnostics: {exc}\n")
            return 1

    # No subcommand provided: launch the interactive TUI
    return launch_tui(debug_mode=debug_mode, no_color=args.no_color)


def _validation_json_payload(result: Any) -> dict[str, Any]:
    """Serialize structural and electrical validation without conflating them."""
    report = result.electrical_report
    model = result.model
    structural_valid = result.valid
    structural = {
        "valid": structural_valid,
        "errors": list(result.errors),
        "components": len(model.components) if model is not None else None,
        "nets": len(model.nets) if model is not None else None,
    }
    electrical = report.as_dict() if report is not None else None
    return {
        "valid": structural_valid and (report is None or report.ok),
        "structural": structural,
        "electrical": electrical,
    }


def _read_netlist(args: argparse.Namespace) -> dict[str, Any]:
    from circuitgen._netlist_json import parse_json
    from circuitgen.tui.services.file_io import FileIOService

    text = sys.stdin.read() if args.stdin else Path(args.input).read_text(encoding="utf-8")
    if len(text.encode("utf-8")) > FileIOService.MAX_JSON_BYTES:
        raise ValueError("Netlist is too large.")
    try:
        return parse_json(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}.") from None


def _generate_draft(args: argparse.Namespace, description: str, config: Any,
                    actual_model: list[str]) -> dict[str, Any]:
    from circuitgen.ai import generate_netlist

    if not description.strip():
        raise ValueError("Enter a circuit description.")
    provider, model, key = _configured_provider(args, config)
    return generate_netlist(description, provider=provider, model=model, api_key=key,
                            retry_transient=config.retry_transient,
                            clarify=config.essential_clarifications,
                            timeout=config.request_timeout, on_model=actual_model.append)


def _configured_provider(args: argparse.Namespace, config: Any) -> tuple[str, str, str | None]:
    from circuitgen.tui.services.credentials import CredentialService

    provider = args.provider or config.default_provider
    model = args.model or (config.explicit_model if provider == config.default_provider
                           and config.model_mode == "manual" else None)
    if not provider:
        raise ValueError("Choose a provider with --provider or in Settings.")
    if not model:
        raise ValueError("Choose a model with --model or in Settings.")
    key, _ = CredentialService.resolve_key(provider)
    return provider, model, key


def _ac_phases(entries: Sequence[str]) -> dict[str, float]:
    from circuitgen import ExportDiagnostic, ExportError
    from circuitgen.engine import ID_PATTERN

    phases = {}
    for entry in entries:
        cid, _, degrees = entry.partition("=")
        try:
            phase = int(degrees) if degrees.lstrip("+-").isdigit() else float(degrees)
            valid = math.isfinite(phase)
        except (ValueError, OverflowError):
            valid = False
        if not valid or not ID_PATTERN.fullmatch(cid) or cid in phases:
            raise ExportError(ExportDiagnostic(
                "invalid_option", "Specify --ac-phase ID=DEGREES once per source with a finite phase.",
                field="ac_phase_degrees"))
        phases[cid] = phase
    return phases


def _spice_model_options(filename: str) -> tuple[dict, tuple[str, ...]]:
    from circuitgen import ExportDiagnostic, ExportError, SpiceModel
    from circuitgen._netlist_json import parse_json

    try:
        with Path(filename).expanduser().open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536:
            raise ValueError("The binding file exceeds 64 KiB.")
        document = parse_json(data.decode("utf-8"))
        if (set(document) != {"libraries", "models"}
                or not isinstance(document["libraries"], list)
                or not isinstance(document["models"], dict)):
            raise ValueError("Expected a libraries array and a models object.")
        models = {}
        for cid, item in document["models"].items():
            if (not isinstance(item, dict) or not {"name", "pins"} <= item.keys()
                    or item.keys() - {"name", "pins", "primitive"}
                    or not isinstance(item["pins"], list)):
                raise ValueError("Each model requires a name and pins array, with an optional primitive.")
            models[cid] = SpiceModel(item["name"], tuple(item["pins"]), item.get("primitive", "X"))
        return models, tuple(document["libraries"])
    except (OSError, ValueError) as exc:
        raise ExportError(ExportDiagnostic(
            "invalid_option", f"Invalid SPICE binding file: {exc}", field="models")) from exc


def _export_options(args: argparse.Namespace) -> tuple[Any, Any]:
    from circuitgen import ImageOptions, SpiceOptions

    image = None
    if args.color is not None or args.optimize:
        image = ImageOptions(optimize=args.optimize, color=args.color if args.color is not None else "#000000")
    spice = None
    if args.reference_net is not None or args.ac_phase or args.spice_models:
        models, libraries = _spice_model_options(args.spice_models) if args.spice_models else ({}, ())
        spice = SpiceOptions(args.reference_net, _ac_phases(args.ac_phase or ()), models, libraries)
    return image, spice


def _run_edit(args: argparse.Namespace) -> int:
    from circuitgen import (CircuitError, EditProposalError, EditValidationError,
                            ExportError, ProviderRequestError, edit, export_netlist)
    from circuitgen._exports import check_options, resolve_format, resolve_output
    from circuitgen.tui.services.config import ConfigService

    stream = args.output == "-"
    try:
        image, spice = _export_options(args)
        if stream:
            if args.json or args.force:
                raise ValueError("--json and --force cannot be used with -o -.")
            target = resolve_format(args.format, Path("stdout.json"))
        else:
            destination, target = resolve_output(args.output, args.format, args.force)
            if args.input:
                source = Path(args.input).expanduser().resolve()
                if (source == destination
                        or (destination.exists() and source.is_file() and source.samefile(destination))):
                    raise ValueError("Choose an output file distinct from the input netlist.")
        check_options(target, image, spice)
        data = _read_netlist(args)
        config = ConfigService.load()
        provider, model, key = _configured_provider(args, config)
        result = edit(data, args.instruction, provider=provider, model=model, api_key=key,
                      timeout=config.request_timeout)
        saved = None if stream else export_netlist(
            result.netlist, output=destination, output_format=target.name, overwrite=args.force,
            image=image, spice=spice,
        )
    except (CircuitError, OSError, ValueError) as exc:
        if args.json and not stream:
            if isinstance(exc, ExportError):
                error = asdict(exc.diagnostic)
            else:
                code = "input_error"
                if isinstance(exc, ProviderRequestError):
                    code = "provider_error"
                elif isinstance(exc, EditProposalError):
                    code = "invalid_proposal"
                elif isinstance(exc, EditValidationError):
                    code = "invalid_candidate"
                error = {"code": code, "message": str(exc)}
            print(json.dumps({"ok": False, "error": error}))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if stream:
        print(json.dumps(result.netlist, indent=2))
    elif args.json:
        print(json.dumps({
            "ok": True, "output_format": saved.output_format, "output_path": str(saved.output_path),
            "changes": [asdict(change) for change in result.changes],
            "electrical": result.electrical_report.as_dict(),
            "diagnostics": [asdict(item) for item in saved.diagnostics],
        }))
        return 0
    if not args.quiet:
        if saved is not None:
            print(f"Saved {saved.output_path}", file=sys.stderr)
        print(f"{len(result.changes)} changed component or net record(s).", file=sys.stderr)
        for change in result.changes:
            action = "Added" if change.before is None else "Removed" if change.after is None else "Changed"
            print(f"{action} {change.entity} {change.reference}", file=sys.stderr)
    for issue in result.electrical_report.issues:
        if not args.quiet or issue.severity != "info":
            print(f"Electrical {issue.severity}: {issue.message}", file=sys.stderr)
    if saved is not None:
        for diagnostic in saved.diagnostics:
            print(f"Warning: {diagnostic.message}", file=sys.stderr)
    return 0


def _run_export(args: argparse.Namespace) -> int:
    from circuitgen import CircuitError, ExportDiagnostic, ExportError, export_netlist
    from circuitgen._exports import check_options, resolve_output
    from circuitgen.tui.services.config import ConfigService

    actual_model: list[str] = []
    try:
        if args.description is None and (args.provider is not None or args.model is not None):
            raise ExportError(ExportDiagnostic("invalid_option", "--provider and --model require --description."))
        image, spice = _export_options(args)
        if args.description is not None:
            _, target = resolve_output(args.output, args.format, args.force)
            check_options(target, image, spice)
            data = _generate_draft(args, args.description, ConfigService.load(), actual_model)
        else:
            data = _read_netlist(args)
        result = export_netlist(data, output=args.output, output_format=args.format, overwrite=args.force,
                                image=image, spice=spice)
    except (CircuitError, OSError, ValueError) as exc:
        if args.json:
            if isinstance(exc, ExportError):
                error = asdict(exc.diagnostic)
            else:
                code = "generation_failed" if args.description is not None else "input_error"
                error = {"code": code, "message": str(exc)}
            print(json.dumps({"ok": False, "error": error}))
        else:
            hint = ""
            if isinstance(exc, ExportError) and exc.diagnostic.code == "already_exists":
                hint = ". Use --force to replace it."
            print(f"Error: {exc}{hint}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({
            "ok": True, "output_format": result.output_format, "output_path": str(result.output_path),
            "device_map": result.device_map, "net_map": result.net_map,
            "diagnostics": [asdict(d) for d in result.diagnostics],
        }))
    else:
        if not args.quiet:
            print(f"Saved {result.output_path}")
            if actual_model:
                print(f"Model: {actual_model[0]}")
        for diagnostic in result.diagnostics:
            print(f"Warning: {diagnostic.message}", file=sys.stderr)
    return 0


def _run_batch(args: argparse.Namespace) -> int:
    from circuitgen._batch import run_batch

    try:
        result = run_batch(
            args.paths,
            out_dir=args.out_dir,
            output_format=args.format,
            recursive=args.recursive,
            validate_only=args.validate_only,
            fail_fast=args.fail_fast,
            overwrite=args.force,
            color=args.color,
            optimize=args.optimize,
            reference_net=args.reference_net,
        )
    except ValueError as exc:
        # Batch-level option errors (bad format/option combination, output
        # directory is a file) fail before any input is processed.
        if args.json:
            print(json.dumps({
                "ok": False,
                "validate_only": args.validate_only,
                "format": args.format,
                "output_dir": None if args.validate_only else args.out_dir,
                "error": str(exc),
                "summary": {"succeeded": 0, "failed": 0, "skipped": 0, "total": 0},
                "results": [],
            }, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result.as_dict(), indent=2))
        return result.exit_code

    for item in result.items:
        if item.status == "ok":
            if not args.quiet:
                destination = f" -> {item.output}" if item.output else ""
                print(f"OK {item.input}{destination}")
        elif item.status == "failed":
            print(f"FAILED {item.input}: {item.error}")
        else:
            print(f"SKIPPED {item.input}: {item.error}")
        if not args.quiet or item.status != "ok":
            for diagnostic in item.diagnostics:
                print(f"  {diagnostic}")
    print(f"Summary: {result.succeeded} succeeded, {result.failed} failed, "
          f"{result.skipped} skipped ({len(result.items)} total).")
    return result.exit_code


def _run_direct(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from circuitgen import CircuitError, from_netlist, validate
    from circuitgen.tui.services.config import ConfigService
    from circuitgen.tui.services.file_io import FileIOService

    if args.command == "export":
        return _run_export(args)
    if args.command == "bom":
        return _run_bom(args, parser)
    if args.command == "generate":
        if bool(args.description) == bool(args.stdin):
            parser.error("generate needs a description or --stdin")
    elif bool(args.input) == bool(args.stdin):
        parser.error(f"{args.command} needs a JSON file or --stdin")
    try:
        ink_color = None
        if args.command in ("generate", "render"):
            from circuitgen.colors import normalize_color

            ink_color = normalize_color(args.color)
        if args.command != "generate":
            data = _read_netlist(args)
            if args.command == "validate":
                result = validate(data)
                if getattr(args, "json", False):
                    payload = _validation_json_payload(result)
                    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
                    return 0 if payload["valid"] else 1
                if result.valid:
                    sys.stdout.write("Netlist structure is valid.\n")
                    report = result.electrical_report
                    if report and report.issues:
                        sys.stdout.write(f"Electrical checks: {len(report.errors)} error(s), "
                                         f"{len(report.warnings)} warning(s), "
                                         f"{len(report.infos)} note(s).\n")
                        for issue in (*report.errors, *report.warnings, *report.infos):
                            sys.stdout.write(f"{issue.severity.title()}: {issue.message}\n")
                        return 1 if report.errors else 0
                    sys.stdout.write("No electrical issues found by the available checks.\n")
                    return 0
                for error in result.errors:
                    sys.stderr.write(f"Error: {error}\n")
                return 1

        if args.command == "erc":
            from circuitgen.erc import check_electrical_rules
            report = check_electrical_rules(data)
            if getattr(args, "json", False):
                sys.stdout.write(json.dumps(report.as_dict(), indent=2) + "\n")
            else:
                sys.stdout.write(report.format_text() + "\n")
            return 1 if report.errors or (getattr(args, "fail_on_warning", False) and report.warnings) else 0

        config = ConfigService.load()
        destination = Path(args.output or f"circuit.{config.image_format}").expanduser().resolve()
        if destination.exists() and not args.force:
            raise ValueError(f"File already exists: {destination}. Use --force to replace it.")
        if destination.suffix.lower() not in (".svg", ".png", ".pdf"):
            raise ValueError("Output filename must end in .svg, .png, or .pdf. Use circuit export for netlist formats.")
        if args.command == "generate":
            actual_model = []
            description = sys.stdin.read() if args.stdin else args.description
            netlist = _generate_draft(args, description, config, actual_model)
            result = from_netlist(netlist, output=None, style=config.schematic_style(),
                                  color=ink_color,
                                  output_format=destination.suffix[1:])
        else:
            result = from_netlist(data, output=None, style=config.schematic_style(),
                                  color=ink_color,
                                  optimize=getattr(args, "optimize", False),
                                  output_format=destination.suffix[1:])
        ok, message = FileIOService.save_output(result.encode(), destination, args.force)
        if not ok:
            raise OSError(message)
        if not getattr(args, "quiet", False):
            sys.stdout.write(f"Saved {destination}\n")
        if args.command == "generate" and actual_model and not getattr(args, "quiet", False):
            sys.stdout.write(f"Model: {actual_model[0]}\n")
        report = result.electrical_report
        if report and report.issues:
            issues = (*report.errors, *report.warnings, *report.infos)
            if getattr(args, "quiet", False):
                issues = (*report.errors, *report.warnings)
                if not issues:
                    return 0
                sys.stdout.write(f"Electrical checks: {len(report.errors)} error(s), "
                                 f"{len(report.warnings)} warning(s).\n")
            else:
                sys.stdout.write(f"Electrical checks: {len(report.errors)} error(s), "
                                 f"{len(report.warnings)} warning(s), "
                                 f"{len(report.infos)} note(s).\n")
            for issue in issues:
                sys.stdout.write(f"{issue.severity.title()}: {issue.message}\n")
        return 0
    except (CircuitError, OSError, UnicodeError, ValueError) as exc:
        if args.command == "validate" and getattr(args, "json", False):
            payload = {
                "valid": False,
                "structural": {
                    "valid": False,
                    "errors": [str(exc)],
                    "components": None,
                    "nets": None,
                },
                "electrical": None,
            }
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
            return 1
        if args.command == "erc" and getattr(args, "json", False):
            sys.stdout.write(json.dumps({"ok": False, "validation_error": str(exc)}, indent=2) + "\n")
            return 2
        sys.stderr.write(f"Error: {exc}\n")
        return 2 if args.command == "erc" else 1


def _run_bom(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from circuitgen import CircuitError, bom, bom_csv, bom_json, bom_table
    from circuitgen.tui.services.file_io import FileIOService

    if bool(args.input) == bool(args.stdin):
        parser.error("bom needs a JSON file or --stdin")
    try:
        data = _read_netlist(args)
        destination = Path(args.output).expanduser().resolve() if args.output else None
        if destination is not None and args.input and destination == Path(args.input).expanduser().resolve():
            raise ValueError("Cannot replace the source netlist.")
        inferred = destination.suffix.lower().lstrip(".") if destination else ""
        if destination is not None and not inferred:
            raise ValueError("BOM output files must end in .csv or .json.")
        if inferred and inferred not in ("csv", "json"):
            raise ValueError("BOM output files must use .csv or .json.")
        selected = args.format or inferred or ("table" if destination is None else "")
        if not selected:
            raise ValueError("Choose --format table, csv, or json when the output filename has no .csv or .json extension.")
        if destination is not None and selected == "table":
            raise ValueError("Terminal table output cannot be saved to a file; choose CSV or JSON.")
        if inferred and selected != inferred:
            raise ValueError(f"BOM format {selected} conflicts with the .{inferred} output extension.")
        result = bom(data, series=args.series)
        content = {"table": bom_table, "csv": bom_csv, "json": bom_json}[selected](result)
        if destination is None:
            # Preserve Unicode in redirected output on Windows legacy code pages.
            try:
                sys.stdout.write(content)
            except UnicodeEncodeError:
                sys.stdout.buffer.write(content.encode("utf-8"))
            return 0
        if destination.exists() and not args.force:
            raise ValueError(f"File already exists: {destination}. Use --force to replace it.")
        ok, message = FileIOService.save_output(content, destination, args.force)
        if not ok:
            raise OSError(message)
        if not args.quiet:
            sys.stdout.write(f"Saved {destination}\n")
        return 0
    except (CircuitError, OSError, UnicodeError, ValueError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
