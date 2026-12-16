"""Data forms of the capability (ADA.R50): their schemas and the vocabularies the checks read.

The schemas are in `archdef/schemas/`, one per form, each with a `$id` of the form `urn:archdef:<name>`:
`graph` (a level file), `input` (the input form of the system level), `product-tree` (the approved file, read only),
`tree-additions` (`<thread>-tree.yaml`), `doubts`, `design-statements`, `placed-outcomes`, `applied`, `pieces`.
The configuration schema and the reply schema of each call kind are part 2 of I3a (REUSE.md).

Provenance: the loading and error listing of `.claude/skills/requirements-engineer/scripts/syr/syr/forms.py` (`schema`, `schema_errors`), written for this
package with a registry, so that one schema may refer to another by its `$id`.
"""
import json
import re

import jsonschema
from referencing import Registry, Resource

from archdef.common import PKG

ID_PATTERN = re.compile(r"[A-Z2-9]{6}")
ID_RE = re.compile(r"^[A-Z2-9]{6}$")
NAMES = ("graph", "input", "product-tree", "tree-additions", "doubts", "design-statements", "placed-outcomes", "applied",
         "pieces")
_SCHEMAS = {}
_REGISTRY = None


def schema(name):
    """The JSON schema `archdef/schemas/<name>.schema.json`."""
    if name not in _SCHEMAS:
        _SCHEMAS[name] = json.loads((PKG / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
    return _SCHEMAS[name]


def registry():
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = Registry().with_resources(
            (schema(n)["$id"], Resource.from_contents(schema(n))) for n in NAMES)
    return _REGISTRY


def validator(name_or_schema):
    s = schema(name_or_schema) if isinstance(name_or_schema, str) else name_or_schema
    return jsonschema.Draft202012Validator(s, registry=registry())


def schema_errors(data, name_or_schema):
    """The errors of a schema on `data`, in a stable order: [(path list, validator keyword, message)]."""
    errs = sorted(validator(name_or_schema).iter_errors(data), key=lambda e: [str(p) for p in e.absolute_path])
    return [(list(e.absolute_path), e.validator, e.message) for e in errs]


def vocab(name):
    """The values of a vocabulary of the graph schema (`vocab-kind`, `vocab-type`, ...)."""
    return list(schema("graph")["$defs"][name]["enum"])
