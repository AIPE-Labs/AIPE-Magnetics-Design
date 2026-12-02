"""AIPE-Core Engineering State compatibility: validation through the ``aipe-core`` package and a round-trip adapter.

* :mod:`~aipe_magnetics_design.integrations.aipe_core.state` - validation delegated to ``aipe_core`` and Core's
  synthetic DAB example :func:`load_core_example`.
* :mod:`~aipe_magnetics_design.integrations.aipe_core.export` - :class:`MagneticComponentSummary` and the
  executable round trip :func:`to_engineering_state` / :func:`from_engineering_state` /
  :func:`extract_requirements`.
"""

from aipe_magnetics_design.integrations.aipe_core.export import (
    DEFAULT_LIMITATION,
    DETAIL_SCHEMA,
    EXTENSION_KEY,
    CoreArtifact,
    CoreAttribution,
    CoreEvidence,
    CoreProvenance,
    CoreSource,
    CoreValidationCheck,
    DesignRequirements,
    MagneticComponentSummary,
    extract_requirements,
    from_engineering_state,
    to_engineering_state,
    tool_attribution,
)
from aipe_magnetics_design.integrations.aipe_core.state import (
    CORE_PACKAGE_VERSION,
    CORE_REPOSITORY,
    CORE_SCHEMA_BASE,
    CORE_SCHEMA_VERSION,
    EXAMPLE_PATH,
    STATE_SCHEMA_ID,
    load_core_example,
    load_state,
    state_validator,
    validate_engineering_state,
)

__all__ = [
    "CORE_PACKAGE_VERSION", "CORE_REPOSITORY", "CORE_SCHEMA_BASE", "CORE_SCHEMA_VERSION", "DEFAULT_LIMITATION", "DETAIL_SCHEMA",
    "EXAMPLE_PATH", "EXTENSION_KEY", "STATE_SCHEMA_ID",
    "CoreArtifact", "CoreAttribution", "CoreEvidence", "CoreProvenance", "CoreSource", "CoreValidationCheck",
    "DesignRequirements", "MagneticComponentSummary",
    "extract_requirements", "from_engineering_state", "load_core_example", "load_state", "state_validator",
    "to_engineering_state", "tool_attribution", "validate_engineering_state",
]
