"""AIPE ecosystem adapters.

* :mod:`aipe_magnetics_design.integrations.aipe_core` - Core Engineering State: validation through the installed
  ``aipe-core`` package and the executable summary <-> state round trip.

The capability manifest ``aipe.yaml`` is validated by AIPE-Registry's own validator in CI; this package holds no
copy of a Core or Registry schema.
"""

__all__ = ["aipe_core"]
