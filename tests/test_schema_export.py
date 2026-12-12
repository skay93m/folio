"""JSON Schema export: every contract has a schema and every fixture validates against its own."""

import dataclasses
import json

import pytest

import folio
from folio.fixtures import get_pattern_page
from folio.navigation import PATTERN_KEYS
from folio.schema import contract_classes, contract_json_schema, export_json_schemas, main, write_json_schemas


def _validate(value, schema, root, path="$"):
    """Validate the JSON Schema subset the exporter emits; return a list of problems."""
    if "$ref" in schema:
        return _validate(value, root["$defs"][schema["$ref"].rsplit("/", 1)[1]], root, path)
    if "anyOf" in schema:
        attempts = [_validate(value, option, root, path) for option in schema["anyOf"]]
        return [] if any(not attempt for attempt in attempts) else [f"{path}: matches no anyOf option"]
    if "enum" in schema:
        return [] if value in schema["enum"] else [f"{path}: {value!r} not in {schema['enum']}"]
    kind = schema.get("type")
    if kind is None:
        return []
    checks = {
        "string": lambda v: isinstance(v, str),
        "boolean": lambda v: isinstance(v, bool),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "null": lambda v: v is None,
        "array": lambda v: isinstance(v, (list, tuple)),
        "object": lambda v: isinstance(v, dict),
    }
    if not checks[kind](value):
        return [f"{path}: expected {kind}, got {type(value).__name__}"]
    problems: list[str] = []
    if kind == "array":
        if "prefixItems" in schema:
            if len(value) != schema["minItems"]:
                problems.append(f"{path}: expected {schema['minItems']} items")
            for index, (item, sub) in enumerate(zip(value, schema["prefixItems"], strict=False)):
                problems += _validate(item, sub, root, f"{path}[{index}]")
        else:
            for index, item in enumerate(value):
                problems += _validate(item, schema["items"], root, f"{path}[{index}]")
    if kind == "object":
        properties = schema["properties"]
        for name in schema.get("required", ()):
            if name not in value:
                problems.append(f"{path}: missing required {name}")
        for name, item in value.items():
            if name not in properties:
                problems.append(f"{path}: unexpected property {name}")
            else:
                problems += _validate(item, properties[name], root, f"{path}.{name}")
    return problems


def test_every_exported_contract_has_a_schema_with_required_and_enum_choices():
    schemas = export_json_schemas()
    assert set(schemas) == set(contract_classes())
    for name in ("Launchpad", "Homepage", "Reading", "Dashboard", "SearchIndex", "WorkJournal", "WorkQueue"):
        assert name in schemas
    for name in ("AppScreen", "LoginScreen", "IndexRow", "LinkCard", "KpiStrip", "StatusList", "CatalogueRequest"):
        assert name in schemas
    login = schemas["LoginScreen"]
    assert login["$schema"].endswith("2020-12/schema")
    assert set(login["required"]) == {"title", "intro", "consent"}
    assert login["properties"]["method"]["enum"] == ["post", "get"]
    assert login["properties"]["consent"] == {"$ref": "#/$defs/ConsentGate"}
    assert schemas["LinkCard"]["properties"]["kind"]["enum"] == ["Note", "Essay"]
    assert schemas["Launchpad"]["properties"]["extensions"]["default"] == []
    json.dumps(schemas)


def test_every_public_contract_class_is_exported():
    exported = set(contract_classes())
    for name in folio.__all__:
        obj = getattr(folio, name)
        if (
            isinstance(obj, type)
            and dataclasses.is_dataclass(obj)
            and obj.__module__ in {"folio.contracts", "folio.scaffold"}
        ):
            assert name in exported, name


@pytest.mark.parametrize("key", PATTERN_KEYS)
def test_fixture_pages_validate_against_their_own_schema(key):
    page = get_pattern_page(key)
    schema = contract_json_schema(type(page))
    assert _validate(dataclasses.asdict(page), schema, schema) == []


def test_schema_rejects_data_that_breaks_the_contract():
    schema = contract_json_schema("LinkCard")
    good = {"kind": "Note", "title": "T", "caption": "c", "href": "/"}
    assert _validate(good, schema, schema) == []
    assert _validate({**good, "kind": "Post"}, schema, schema)
    assert _validate({"kind": "Note"}, schema, schema)
    assert _validate({**good, "colour": "red"}, schema, schema)


def test_unknown_contract_raises_and_cli_writes_files(tmp_path, capsys):
    with pytest.raises(KeyError):
        contract_json_schema("Nope")
    assert main(["--list"]) == 0
    assert "LoginScreen" in capsys.readouterr().out
    assert main(["LinkCard"]) == 0
    assert json.loads(capsys.readouterr().out)["title"] == "LinkCard"
    assert main(["Nope"]) == 2
    written = write_json_schemas(tmp_path, ["LinkCard", "KpiItem"])
    assert sorted(path.name for path in written) == ["KpiItem.schema.json", "LinkCard.schema.json"]
    assert main(["--out", str(tmp_path / "all")]) == 0
    assert len(list((tmp_path / "all").glob("*.schema.json"))) == len(contract_classes())
