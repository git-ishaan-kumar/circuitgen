"""Batch render/validate orchestration for the ``circuit batch`` command.

This module is deliberately separate from argparse wiring in ``cli.py`` so the
batch behavior can be tested (and reused) without a terminal. It reuses the
existing single-file machinery: :func:`circuitgen.api.validate` for
``--validate-only`` (structural validation plus electrical rule checks, exactly
like ``circuit validate``) and :func:`circuitgen._exports.export_netlist` for
rendering/export, which encodes in memory and publishes outputs atomically, so
a failed input never leaves a partial or corrupt output behind.

Policies (also documented in ``website/docs/command-line.md``):

- Inputs are processed in the order given; files found in a directory are
  sorted by path. Directory scans match ``*.json`` files (case-insensitive
  suffix), skip hidden files/directories, and only descend into
  subdirectories with ``recursive=True``. An explicitly named file is always
  processed, whatever its suffix.
- Output names preserve the input stem: ``led.json`` becomes ``led.svg``
  (or ``.png``/``.pdf``/``.json``/``.kicad_sch``/``.cir``). Names are
  assigned in processing order before any file is rendered. When a name is
  already taken by an earlier input in the same batch (compared
  case-insensitively), later inputs get ``-2``, ``-3``, ... appended to the
  stem until the name is free, so ``a/led.json`` and ``b/led.json`` produce
  ``led.svg`` and ``led-2.svg``.
- Existing outputs are never replaced unless ``overwrite=True`` (the CLI's
  ``--force``, matching the other commands); without it the file counts as
  failed. An output that would replace its own input always fails.
- The same resolved input file given more than once (directly or through a
  directory) is processed once; later occurrences are reported as skipped.
- Per-file failures do not stop the batch unless ``fail_fast=True``, in
  which case remaining inputs are reported as skipped.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Sequence

from ._exports import ExportError, ImageOptions, SpiceOptions, export_netlist, resolve_format
from ._netlist_json import parse_json
from .api import validate
from .colors import normalize_color
from .engine import CircuitError

# Matches the single-file CLI limit (FileIOService.MAX_JSON_BYTES) without
# importing the TUI package, so batch works in minimal/offline installs.
MAX_JSON_BYTES = 1_000_000

DEFAULT_OUT_DIR = "batch-output"
DEFAULT_FORMAT = "svg"
BATCH_FORMATS = ("svg", "png", "pdf", "json", "kicad", "spice")

Status = Literal["ok", "failed", "skipped"]


@dataclass(frozen=True)
class BatchItemResult:
    """Outcome for one input path (or one file found in a directory)."""

    input: str
    output: str | None
    status: Status
    error: str | None = None
    code: str | None = None
    diagnostics: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "input": self.input,
            "output": self.output,
            "status": self.status,
            "error": self.error,
            "code": self.code,
            "diagnostics": list(self.diagnostics),
        }


@dataclass(frozen=True)
class BatchResult:
    """All per-file outcomes of a batch run, in processing order."""

    items: tuple[BatchItemResult, ...]
    validate_only: bool = False
    output_format: str = DEFAULT_FORMAT
    output_dir: str | None = DEFAULT_OUT_DIR

    @property
    def succeeded(self) -> int:
        return sum(1 for item in self.items if item.status == "ok")

    @property
    def failed(self) -> int:
        return sum(1 for item in self.items if item.status == "failed")

    @property
    def skipped(self) -> int:
        return sum(1 for item in self.items if item.status == "skipped")

    @property
    def ok(self) -> bool:
        """True only when at least one input succeeded and none failed.

        Skipped duplicates do not fail a batch; inputs skipped because of
        ``--fail-fast`` always accompany the failure that stopped the run.
        """
        return self.failed == 0 and self.succeeded > 0

    @property
    def exit_code(self) -> int:
        """0 when :attr:`ok`, else 1, matching the single-file commands."""
        return 0 if self.ok else 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "validate_only": self.validate_only,
            "format": self.output_format,
            "output_dir": self.output_dir,
            "summary": {
                "succeeded": self.succeeded,
                "failed": self.failed,
                "skipped": self.skipped,
                "total": len(self.items),
            },
            "results": [item.as_dict() for item in self.items],
        }


@dataclass
class _Entry:
    """A discovered input plus any outcome decided before processing."""

    input_path: Path
    resolved: Path | None = None
    output_path: Path | None = None
    preset: BatchItemResult | None = None


def _read_netlist(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_JSON_BYTES + 1)
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError("Netlist is too large.")
    try:
        return parse_json(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}.") from None


def _discover(
    paths: Sequence[str | Path],
    *,
    recursive: bool,
    out_dir: Path,
    extension: str,
    validate_only: bool,
) -> list[_Entry]:
    entries: list[_Entry] = []
    seen: dict[Path, Path] = {}
    used_names: set[str] = set()

    def add_file(path: Path) -> None:
        resolved = path.resolve()
        if resolved in seen:
            entries.append(_Entry(path, resolved, preset=BatchItemResult(
                input=str(path), output=None, status="skipped",
                error=f"Duplicate input; already included as {seen[resolved]}.",
                code="duplicate_input",
            )))
            return
        seen[resolved] = path
        output_path = None
        if not validate_only:
            stem = path.stem or path.name
            candidate = f"{stem}{extension}"
            suffix = 2
            while candidate.lower() in used_names:
                candidate = f"{stem}-{suffix}{extension}"
                suffix += 1
            used_names.add(candidate.lower())
            output_path = out_dir / candidate
        entries.append(_Entry(path, resolved, output_path))

    def add_failure(path: Path, message: str, code: str) -> None:
        entries.append(_Entry(path, preset=BatchItemResult(
            input=str(path), output=None, status="failed", error=message, code=code,
        )))

    for raw in paths:
        path = Path(raw).expanduser()
        if not path.exists():
            add_failure(path, f"Path does not exist: {path}", "not_found")
        elif path.is_dir():
            try:
                found = [
                    candidate
                    for candidate in (path.rglob("*") if recursive else path.iterdir())
                    if candidate.is_file()
                    and candidate.suffix.lower() == ".json"
                    and not any(part.startswith(".")
                                for part in candidate.relative_to(path).parts)
                ]
            except OSError as exc:
                add_failure(path, f"Cannot read directory {path}: {exc}", "input_error")
                continue
            found.sort(key=lambda candidate: candidate.relative_to(path).as_posix())
            if not found:
                hint = "" if recursive else " (use --recursive to include subdirectories)"
                add_failure(
                    path,
                    f"No JSON netlist files found in directory: {path}{hint}",
                    "no_matches",
                )
            for candidate in found:
                add_file(candidate)
        elif path.is_file():
            add_file(path)
        else:
            add_failure(path, f"Not a regular file or directory: {path}", "input_error")
    return entries


def _validate_entry(entry: _Entry, data: dict[str, Any]) -> BatchItemResult:
    result = validate(data)
    report = result.electrical_report
    diagnostics = tuple(
        f"Electrical {issue.severity}: {issue.message}"
        for issue in (report.issues if report is not None else ())
    )
    if not result.valid:
        return BatchItemResult(
            input=str(entry.input_path), output=None, status="failed",
            error="; ".join(result.errors) or "Netlist is not valid.",
            code="invalid_netlist", diagnostics=diagnostics,
        )
    if report is not None and report.errors:
        return BatchItemResult(
            input=str(entry.input_path), output=None, status="failed",
            error="; ".join(issue.message for issue in report.errors),
            code="electrical_error", diagnostics=diagnostics,
        )
    return BatchItemResult(
        input=str(entry.input_path), output=None, status="ok", diagnostics=diagnostics,
    )


def _render_entry(
    entry: _Entry,
    data: dict[str, Any],
    *,
    output_format: str,
    overwrite: bool,
    image: ImageOptions | None,
    spice: SpiceOptions | None,
) -> BatchItemResult:
    assert entry.output_path is not None
    output = entry.output_path

    def failure(message: str, code: str) -> BatchItemResult:
        return BatchItemResult(
            input=str(entry.input_path), output=str(output), status="failed",
            error=message, code=code,
        )

    if entry.resolved is not None and output.resolve() == entry.resolved:
        return failure("Output would overwrite the input netlist; choose a different --out-dir.",
                       "invalid_path")
    if output.is_dir():
        return failure(f"Output path is a directory: {output}", "invalid_path")
    if output.exists() and not overwrite:
        return failure(f"File already exists: {output}. Use --force to replace it.",
                       "already_exists")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return failure(f"Cannot create output directory {output.parent}: {exc}", "write_failed")
    try:
        # export_netlist encodes fully in memory, then publishes atomically
        # (write-then-rename, no-clobber unless overwrite), so a failure here
        # leaves neither a partial new file nor a damaged existing one.
        result = export_netlist(
            data, output=output, output_format=output_format,
            overwrite=overwrite, image=image, spice=spice,
        )
    except ExportError as exc:
        return failure(str(exc), exc.diagnostic.code)
    except (CircuitError, OSError, ValueError, RuntimeError) as exc:
        return failure(str(exc), "render_failed")

    diagnostics = [diagnostic.message for diagnostic in result.diagnostics]
    # Like `circuit render`, surface electrical findings without failing a
    # schematic that was written successfully.
    report = validate(data).electrical_report
    if report is not None:
        diagnostics.extend(
            f"Electrical {issue.severity}: {issue.message}" for issue in report.issues
        )
    return BatchItemResult(
        input=str(entry.input_path), output=str(output), status="ok",
        diagnostics=tuple(dict.fromkeys(diagnostics)),
    )


def run_batch(
    paths: Sequence[str | Path],
    *,
    out_dir: str | Path = DEFAULT_OUT_DIR,
    output_format: str = DEFAULT_FORMAT,
    recursive: bool = False,
    validate_only: bool = False,
    fail_fast: bool = False,
    overwrite: bool = False,
    color: str | None = None,
    optimize: bool = False,
    reference_net: str | None = None,
) -> BatchResult:
    """Render or validate every netlist in ``paths`` and collect outcomes.

    ``paths`` may mix netlist files and directories. Raises ``ValueError``
    for batch-level option errors (no inputs, unknown format, options that
    do not apply to the chosen format, an output directory that is a file);
    per-file problems are reported in the returned :class:`BatchResult`
    instead of raising. In ``validate_only`` mode the output options are
    ignored and nothing is written.
    """
    if isinstance(paths, (str, Path)):
        paths = [paths]
    if not paths:
        raise ValueError("Provide at least one netlist file or directory.")
    try:
        target = resolve_format(output_format)
    except ExportError as exc:
        raise ValueError(
            f"Unknown format {output_format!r}; choose one of: {', '.join(BATCH_FORMATS)}."
        ) from exc

    out_path = Path(out_dir).expanduser()
    image: ImageOptions | None = None
    spice: SpiceOptions | None = None
    if not validate_only:
        if not str(out_dir).strip():
            raise ValueError("Provide an output directory with --out-dir.")
        if out_path.exists() and not out_path.is_dir():
            raise ValueError(f"Output directory is not a directory: {out_path}")
        if (color is not None or optimize) and not target.image:
            raise ValueError("--color and --optimize only apply to svg, png, and pdf formats.")
        if reference_net is not None and target.name != "spice":
            raise ValueError("--reference-net only applies to the spice format.")
        if target.image:
            image = ImageOptions(
                optimize=optimize,
                color=normalize_color(color) if color is not None else "#000000",
            )
        if target.name == "spice" and reference_net is not None:
            spice = SpiceOptions(reference_net=reference_net)

    entries = _discover(
        paths, recursive=recursive, out_dir=out_path,
        extension=target.extension, validate_only=validate_only,
    )

    items: list[BatchItemResult] = []
    stopped = False
    for entry in entries:
        if stopped:
            items.append(BatchItemResult(
                input=str(entry.input_path),
                output=str(entry.output_path) if entry.output_path is not None else None,
                status="skipped",
                error="Not attempted because --fail-fast stopped at an earlier failure.",
                code="fail_fast",
            ))
            continue
        if entry.preset is not None:
            item = entry.preset
        else:
            try:
                data = _read_netlist(entry.input_path)
            except (OSError, ValueError) as exc:
                item = BatchItemResult(
                    input=str(entry.input_path),
                    output=str(entry.output_path) if entry.output_path is not None else None,
                    status="failed", error=str(exc), code="input_error",
                )
            else:
                if validate_only:
                    item = _validate_entry(entry, data)
                else:
                    item = _render_entry(
                        entry, data, output_format=target.name,
                        overwrite=overwrite, image=image, spice=spice,
                    )
        items.append(item)
        if fail_fast and item.status == "failed":
            stopped = True

    return BatchResult(
        items=tuple(items),
        validate_only=validate_only,
        output_format=target.name,
        output_dir=None if validate_only else str(out_path),
    )
