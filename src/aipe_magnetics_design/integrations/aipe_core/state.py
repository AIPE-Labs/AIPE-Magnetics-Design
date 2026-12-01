"""AIPE-Core Engineering State validation, delegated to the installed ``aipe-core`` package.

Until 0.3.0 this module carried a private copy of the Core schemas and a port of Core's validator.
Core 0.2.0 is an installable package, so the copy is gone: the functions below are thin names over
``aipe_core`` kept so that call sites do not change. The installed package version
(:data:`CORE_PACKAGE_VERSION`) is the pin; there is no vendored file to drift.

A passing state establishes interchange structure and reference consistency only. It does not prove
that a cited measurement exists, that an artifact is trustworthy or that a design is physically adequate.

Command line: ``aipe-core validate <state.json>`` (from the ``aipe-core`` package).
"""

from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path
from typing import Any

import aipe_core

CORE_REPOSITORY = "https://github.com/AIPE-Labs/AIPE-Core"
#: Version of the installed ``aipe-core`` package that performs the validation.
CORE_PACKAGE_VERSION = aipe_core.__version__
#: Engineering State release this package *writes*. Core 0.2.0 validates 0.1.0 and 0.2.0 states.
CORE_SCHEMA_VERSION = "0.1.0"
CORE_SCHEMA_BASE = aipe_core.schema_base(CORE_SCHEMA_VERSION)
STATE_SCHEMA_ID = CORE_SCHEMA_BASE + "engineering-state.schema.json"
#: Core's synthetic 10 kW DAB example state (release 0.1.0), kept as a fixture for the verification checks.
EXAMPLE_PATH = Path(__file__).resolve().parent / "example-dab-10kw-engineering-state.json"


def validate_engineering_state(state: Any) -> list[str]:
    """Diagnostics of ``aipe_core.validate_state``; an empty list means the state conforms."""
    return aipe_core.validate_state(state)


def state_validator():
    """JSON Schema validator of the Engineering State release this package writes."""
    return aipe_core.validator("engineering-state", CORE_SCHEMA_VERSION)


def load_state(path: str | Path) -> Any:
    """Load a Core document the way Core does: duplicate keys and NaN/Infinity are rejected."""
    return aipe_core.load(path)


@lru_cache(maxsize=1)
def _example() -> dict[str, Any]:
    return aipe_core.load(EXAMPLE_PATH)


def load_core_example() -> dict[str, Any]:
    """A fresh deep copy of Core's synthetic 10 kW DAB example state (``aipe.example.dab-10kw``)."""
    return copy.deepcopy(_example())


__all__ = ["CORE_PACKAGE_VERSION", "CORE_REPOSITORY", "CORE_SCHEMA_BASE", "CORE_SCHEMA_VERSION", "EXAMPLE_PATH", "STATE_SCHEMA_ID",
           "load_core_example", "load_state", "state_validator", "validate_engineering_state"]
