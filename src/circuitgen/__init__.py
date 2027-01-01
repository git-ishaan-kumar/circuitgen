# PACKAGE METADATA

from ._version import __version__


# PUBLIC API

from .api import (
    CircuitResult,
    NetlistRenderError,
    ValidationResult,
    bom,
    diff_netlists,
    edit,
    from_netlist,
    generate,
    list_providers,
    list_symbols,
    render,
    validate,
)
from .engine import CircuitError, CircuitModel
from .ai import (ClarificationRequired, NetlistGenerationError, ProviderRequestError,
                 RequestDecision, RequestDecisionError, decide_request, generate_netlist)
from .export import SchematicStyle
from ._exports import (
    ExportDiagnostic, ExportError, ExportResult, ImageOptions, SpiceModel, SpiceOptions,
    encode_netlist, export_netlist,
)
from ._netlist_json import load_netlist
from ._edit import EditChange, EditProposalError, EditResult, EditValidationError
from ._bom import BomComponent, BomResult, BomRow, BomSuggestion, PartMetadata, bom_csv, bom_json, bom_table
from ._diff import ComponentChange, ComponentSnapshot, ConnectionChange, NetChange, NetlistDiff

__all__ = [
    "CircuitResult",
    "NetlistRenderError",
    "ValidationResult",
    "from_netlist",
    "generate",
    "edit",
    "EditChange",
    "EditProposalError",
    "EditResult",
    "EditValidationError",
    "ProviderRequestError",
    "generate_netlist",
    "load_netlist",
    "encode_netlist",
    "export_netlist",
    "ExportDiagnostic",
    "ExportError",
    "ExportResult",
    "ImageOptions",
    "SpiceOptions",
    "SpiceModel",
    "list_providers",
    "list_symbols",
    "render",
    "validate",
    "bom",
    "BomResult",
    "BomRow",
    "BomComponent",
    "BomSuggestion",
    "PartMetadata",
    "bom_csv",
    "bom_json",
    "bom_table",
    "diff_netlists",
    "NetlistDiff",
    "ComponentChange",
    "ComponentSnapshot",
    "ConnectionChange",
    "NetChange",
    "CircuitError",
    "CircuitModel",
    "SchematicStyle",
    "ClarificationRequired",
    "RequestDecision",
    "RequestDecisionError",
    "decide_request",
    "NetlistGenerationError",
]
