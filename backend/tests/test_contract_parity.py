"""The frontend's TypeScript types must match the Pydantic API contract.

Parses `frontend/src/types/api.ts` with simple patterns (it is written in a
regular style on purpose) and compares string-literal unions and interface
field names with `app/schemas.py`.
"""

from __future__ import annotations

import re
import typing
from pathlib import Path

import pytest
from pydantic import BaseModel

from app import errors, schemas

TS_FILE = Path(__file__).resolve().parents[2] / "frontend" / "src" / "types" / "api.ts"


def _ts_source() -> str:
    if not TS_FILE.is_file():
        pytest.skip("frontend sources not present")
    return TS_FILE.read_text(encoding="utf-8")


def _ts_unions(source: str) -> dict[str, set[str]]:
    unions: dict[str, set[str]] = {}
    for name, body in re.findall(r"export type (\w+) =([^;]+);", source):
        literals = re.findall(r'"([^"]+)"', body)
        if literals and "{" not in body:
            unions[name] = set(literals)
    return unions


def _ts_interfaces(source: str) -> dict[str, set[str]]:
    interfaces: dict[str, set[str]] = {}
    for name, body in re.findall(r"export interface (\w+) \{(.*?)\n\}", source, re.S):
        interfaces[name] = set(re.findall(r"^\s{2}(\w+):", body, re.M))
    return interfaces


def _python_literals() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for module in (schemas, errors):
        for name, value in vars(module).items():
            if typing.get_origin(value) is typing.Literal:
                found[name] = {str(arg) for arg in typing.get_args(value)}
    return found


def _python_models() -> dict[str, set[str]]:
    return {
        name: set(value.model_fields)
        for name, value in vars(schemas).items()
        if isinstance(value, type)
        and issubclass(value, BaseModel)
        and value.__module__ == schemas.__name__
        and name != "StrictModel"
    }


def test_every_python_enum_matches_typescript() -> None:
    ts = _ts_unions(_ts_source())
    py = _python_literals()
    for name, values in py.items():
        assert name in ts, f"TypeScript is missing union type {name}"
        assert ts[name] == values, f"{name}: TS {sorted(ts[name])} != Python {sorted(values)}"


def test_every_model_matches_a_typescript_interface() -> None:
    ts = _ts_interfaces(_ts_source())
    for name, fields in _python_models().items():
        assert name in ts, f"TypeScript is missing interface {name}"
        assert ts[name] == fields, (
            f"{name}: only in TS {sorted(ts[name] - fields)}, "
            f"only in Python {sorted(fields - ts[name])}"
        )
