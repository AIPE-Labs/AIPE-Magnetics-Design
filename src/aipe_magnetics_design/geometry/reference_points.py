"""Manufacturer effective parameters used ONLY to validate the formulas of :mod:`.effective`.

These values are not design data: no design reads them, and they are not written into the Database from here.
Each point was transcribed from a manufacturer product sheet by an AIPE agent session (a reading session with
network access to the manufacturer site) and **awaits review by the project owner**; until then it has the status
of an unreviewed transcription. Values are as printed (mm, mm^2, mm^3), for the closed magnetic path of a core
set. The sheets print no calculation method.

``database_shape`` is the MAS shape of AIPE-Magnetics-Database the point is compared with. The dimensions the
Database stores for a shape are not always those of this manufacturer's sheet (see ``DIMENSION_DIFFERENCES``), so
a deviation mixes the error of the formula with a difference in the dimensions used.
"""

from __future__ import annotations

SOURCE = {
    "manufacturer": "Ferroxcube",
    "document": "Product specifications - Core <name> (single-product sheet, data on page 1)",
    "url_pattern": "https://www.ferroxcube.com/upload/media/product/file/Pr_ds/<file>.pdf",
    "read_on": "2026-12-06",
    "transcribed_by": "AIPE agent session (datasheet reading session; PDF text extraction, four drawings also read as images)",
    "review_status": "awaiting owner review",
    "not_reached": "TDK Electronics / EPCOS sheets (the site refuses automated clients)",
}

#: ``core`` as printed, file, printed edition, MAS shape name in the Database, then le (mm), Ae (mm^2), Ve (mm^3), Amin (mm^2).
REFERENCE_POINTS: tuple[dict, ...] = (
    {"core": "PM50/39", "file": "PM50_39.pdf", "edition": "2020-02-07", "family": "pm", "database_shape": "PM 50/39", "le": 84.0, "Ae": 370.0, "Ve": 31000.0, "Amin": 280.0},
    {"core": "PM62/49", "file": "PM62_49.pdf", "edition": "2016", "family": "pm", "database_shape": "PM 62/49", "le": 109.0, "Ae": 570.0, "Ve": 62000.0, "Amin": 470.0},
    {"core": "PM74/59", "file": "PM74_59.pdf", "edition": "2016", "family": "pm", "database_shape": "PM 74/59", "le": 128.0, "Ae": 790.0, "Ve": 101000.0, "Amin": 630.0},
    {"core": "PM87/70", "file": "PM87_70.pdf", "edition": "2016", "family": "pm", "database_shape": "PM 87/70", "le": 146.0, "Ae": 910.0, "Ve": 133000.0, "Amin": 700.0},
    {"core": "PM114/93", "file": "PM114_93.pdf", "edition": "2016", "family": "pm", "database_shape": "PM 114/93", "le": 200.0, "Ae": 1720.0, "Ve": 344000.0, "Amin": 1380.0},
    {"core": "PQ26/25", "file": "PQ26_25.pdf", "edition": "2016", "family": "pq", "database_shape": "PQ 26/25", "le": 54.3, "Ae": 120.0, "Ve": 6530.0, "Amin": 108.0},
    {"core": "PQ35/35", "file": "PQ35_35.pdf", "edition": "2016", "family": "pq", "database_shape": "PQ 35/35", "le": 86.1, "Ae": 190.0, "Ve": 16300.0, "Amin": 162.0},
    {"core": "PQ50/50", "file": "PQ50_50.pdf", "edition": "2016", "family": "pq", "database_shape": "PQ 50/50", "le": 113.0, "Ae": 328.0, "Ve": 37100.0, "Amin": 314.0},
    {"core": "ER28/17/11", "file": "ER28_17_11.pdf", "edition": "2016", "family": "er", "database_shape": "ER 28/17/11", "le": 75.5, "Ae": 81.4, "Ve": 6140.0, "Amin": 77.0},
    {"core": "ER42/22/15", "file": "ER42_22_15.pdf", "edition": "2016", "family": "er", "database_shape": "ER 42/22/15", "le": 99.0, "Ae": 170.0, "Ve": 16800.0, "Amin": 170.0},
    {"core": "EQ30", "file": "EQ30.pdf", "edition": "2021", "family": "eq", "database_shape": "EQ 30/8", "le": 46.0, "Ae": 108.0, "Ve": 4970.0, "Amin": 95.0},
    {"core": "EQ25", "file": "EQ25.pdf", "edition": "2021", "family": "eq", "database_shape": "EQ 25", "le": 41.4, "Ae": 100.0, "Ve": 4145.0, "Amin": 95.0},
)

#: Printed dimensions that differ from what the Database stores for the shape compared (for the Database session; nothing is changed here).
DIMENSION_DIFFERENCES = (
    "PM 87/70: slot width (MAS G) is stored with a minimum only, 40.0 mm; the sheet prints 41.0 +/- 1.5 mm (39.5 to 42.5 mm)",
    "PM 114/93: slot width stored with a minimum only, 52.0 mm; the sheet prints 53.5 +/- 1.5 mm",
    "PQ 26/25, 35/35, 50/50: overall length A stored 26.5 / 35.1 / 50.0 mm (midpoints); the sheets print 27.30 / 36.10 / 51.00 mm nominal",
    "PQ 26/25, 35/35: opening width (MAS G) stored 16.0 / 24.0 mm; the sheets print a minimum only, 15.5 / 23.5 mm",
    "PM cores: the sheets print no opening angle; the Database stores alpha = 120 or 90 degrees",
)

#: Deviation computed / printed - 1 of each quantity at the Database dimensions (range midpoints), per point; see the test that recomputes them.
OBSERVED = {
    "pm": {"points": 5, "effective_length": (0.106, 0.079, 0.100, 0.099, 0.083), "effective_area": (-0.059, -0.012, -0.011, -0.002, -0.005),
           "effective_volume": (0.044, 0.068, 0.089, 0.095, 0.078), "minimum_area": (0.002, 0.001, 0.010, 0.008, 0.000)},
    "pq": {"points": 3, "effective_length": (-0.006, -0.074, 0.005), "effective_area": (0.035, -0.090, 0.018),
           "effective_volume": (0.026, -0.154, 0.021), "minimum_area": (0.047, -0.002, 0.001)},
    "er": {"points": 2, "effective_length": (-0.007, 0.005), "effective_area": (0.055, 0.016), "effective_volume": (0.048, 0.023),
           "minimum_area": (0.000, -0.023)},
    "eq": {"points": 2, "effective_length": (0.015, 0.029), "effective_area": (0.004, 0.004), "effective_volume": (0.019, 0.032),
           "minimum_area": (0.000, 0.000)},
}
NOTES = {
    "pm": "effective length 8 to 11 % high on all five sizes (systematic; cause not found), volume 4 to 10 % high; area within 1.2 % on four "
          "sizes and 5.9 % low on PM 50/39",
    "pq": "two of three sizes within 5 %; PQ 35/35 is 9 % low in area and 15 % low in volume. The stored dimensions differ from the sheet "
          "(overall length by about 1 mm) and two dimensions the formula needs are replaced by proportions",
    "er": "length within 1 %, area up to 5.5 % high",
    "eq": "within 3.2 % on two sizes",
}


def largest(family: str, quantity: str) -> float:
    """The observed deviation of largest magnitude, with its sign."""
    return max(OBSERVED[family][quantity], key=abs)


__all__ = ["DIMENSION_DIFFERENCES", "NOTES", "OBSERVED", "REFERENCE_POINTS", "SOURCE", "largest"]
