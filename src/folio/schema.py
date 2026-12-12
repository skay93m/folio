"""JSON Schema export for every Folio page and element contract.

Agents and non-Python tools fill contracts as data. The schema each contract
exports describes that data exactly: the same fields, the same required set,
the same literal choices. Validators in ``__post_init__`` (sentence case,
faux-style tags, cross-field rules) are not expressible in JSON Schema, so a
filled document is still confirmed by constructing the contract.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import types
import typing
from pathlib import Path
from typing import Any, Literal

from folio import contracts, scaffold

JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"

_SCALARS: dict[Any, dict[str, Any]] = {
    str: {"type": "string"},
    bool: {"type": "boolean"},
    int: {"type": "integer"},
    float: {"type": "number"},
    type(None): {"type": "null"},
}


def _contract_modules() -> tuple[types.ModuleType, ...]:
    return (contracts, scaffold)


def contract_classes() -> dict[str, type]:
    """Return every contract dataclass by name, sorted: all dataclasses in contracts.py and scaffold.py."""
    found: dict[str, type] = {}
    for module in _contract_modules():
        for name, value in vars(module).items():
            if isinstance(value, type) and dataclasses.is_dataclass(value) and value.__module__ == module.__name__:
                found[name] = value
    return dict(sorted(found.items()))


def _first_paragraph(doc: str | None) -> str:
    if not doc:
        return ""
    return " ".join(doc.strip().split("\n\n", 1)[0].split())


def _type_schema(annotation: Any, defs: dict[str, Any]) -> dict[str, Any]:
    if annotation is Any:
        return {}
    if annotation in _SCALARS:
        return dict(_SCALARS[annotation])
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is Literal:
        return {"enum": list(args)}
    if origin is tuple:
        if len(args) == 2 and args[1] is Ellipsis:
            return {"type": "array", "items": _type_schema(args[0], defs)}
        return {
            "type": "array",
            "prefixItems": [_type_schema(arg, defs) for arg in args],
            "minItems": len(args),
            "maxItems": len(args),
        }
    if origin in (typing.Union, types.UnionType):
        return {"anyOf": [_type_schema(arg, defs) for arg in args]}
    if isinstance(annotation, type) and dataclasses.is_dataclass(annotation):
        _register(annotation, defs)
        return {"$ref": f"#/$defs/{annotation.__name__}"}
    raise TypeError(f"No JSON Schema mapping for annotation {annotation!r}")


def _default_value(field: dataclasses.Field[Any]) -> Any:
    if field.default is dataclasses.MISSING:
        return dataclasses.MISSING
    default = field.default
    if isinstance(default, tuple):
        default = list(default)
    try:
        json.dumps(default)
    except TypeError:
        return dataclasses.MISSING
    return default


def _register(cls: type, defs: dict[str, Any]) -> None:
    if cls.__name__ in defs:
        return
    defs[cls.__name__] = {}  # claim the name first so self-references terminate
    hints = typing.get_type_hints(cls)
    properties: dict[str, Any] = {}
    required: list[str] = []
    for field in dataclasses.fields(cls):  # type: ignore[arg-type]
        prop = _type_schema(hints[field.name], defs)
        default = _default_value(field)
        if default is dataclasses.MISSING:
            if field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING:
                required.append(field.name)
        else:
            prop = {**prop, "default": default}
        properties[field.name] = prop
    schema: dict[str, Any] = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        schema["required"] = required
    description = _first_paragraph(cls.__doc__)
    if description:
        schema["description"] = description
    defs[cls.__name__] = schema


def contract_json_schema(contract: type | str) -> dict[str, Any]:
    """Return the JSON Schema (draft 2020-12) of one contract dataclass, given the class or its name."""
    classes = contract_classes()
    if isinstance(contract, str):
        if contract not in classes:
            raise KeyError(f"Unknown Folio contract: {contract!r}")
        cls = classes[contract]
    else:
        cls = contract
        if not (isinstance(cls, type) and dataclasses.is_dataclass(cls)):
            raise TypeError(f"{contract!r} is not a dataclass contract")
    defs: dict[str, Any] = {}
    _register(cls, defs)
    root = defs.pop(cls.__name__)
    schema: dict[str, Any] = {"$schema": JSON_SCHEMA_DIALECT, "title": cls.__name__, **root}
    if defs:
        schema["$defs"] = dict(sorted(defs.items()))
    return schema


def export_json_schemas() -> dict[str, dict[str, Any]]:
    """Return the JSON Schema of every contract, keyed by contract name."""
    return {name: contract_json_schema(cls) for name, cls in contract_classes().items()}


def write_json_schemas(output_dir: Path | str, names: list[str] | None = None) -> tuple[Path, ...]:
    """Write one ``<Name>.schema.json`` per contract into ``output_dir`` and return the paths written."""
    schemas = export_json_schemas()
    selected = names or list(schemas)
    unknown = [name for name in selected if name not in schemas]
    if unknown:
        raise KeyError(f"Unknown Folio contract: {unknown[0]!r}")
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in selected:
        path = destination / f"{name}.schema.json"
        path.write_text(json.dumps(schemas[name], indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(path)
    return tuple(written)


def main(argv: list[str] | None = None) -> int:
    """CLI: print one contract's schema, list contract names, or write every schema to a directory."""
    parser = argparse.ArgumentParser(prog="folio-schema", description="Export Folio contract JSON Schemas.")
    parser.add_argument("contract", nargs="*", help="Contract names; with --out limits which schemas are written")
    parser.add_argument("--list", action="store_true", help="List contract names and exit")
    parser.add_argument("--out", metavar="DIR", help="Write <Name>.schema.json files into DIR")
    args = parser.parse_args(argv)

    if args.list:
        print("\n".join(contract_classes()))
        return 0
    try:
        if args.out:
            for path in write_json_schemas(args.out, args.contract or None):
                print(path)
            return 0
        if len(args.contract) != 1:
            parser.error("give exactly one contract name, or use --list or --out")
        print(json.dumps(contract_json_schema(args.contract[0]), indent=2, sort_keys=True))
    except KeyError as exc:
        print(f"folio-schema: {exc.args[0]}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
