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
    "read_on": "2026-12-06",                      # RM points: 2026-12-09, stated per point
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
    # RM: read on 2026-12-09 (sixteen sheets). ``kind``: no_hole (/I), low_profile (/ILP, no hole), centre_hole.
    {"core": "RM4/I", "file": "RM4_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 4/I", "le": 23.3, "Ae": 13.8, "Ve": 322.0, "Amin": 11.5},
    {"core": "RM5/I", "file": "RM5_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 5/I", "le": 23.2, "Ae": 24.8, "Ve": 574.0, "Amin": 18.1},
    {"core": "RM6S/I", "file": "RM6S_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 6/I", "le": 29.2, "Ae": 37.0, "Ve": 1090.0, "Amin": 31.2},
    {"core": "RM7/I", "file": "RM7_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 7/I", "le": 30.0, "Ae": 44.1, "Ve": 1325.0, "Amin": 39.6},
    {"core": "RM8/I", "file": "RM8_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 8/I", "le": 38.4, "Ae": 63.0, "Ve": 2440.0, "Amin": 55.4},
    {"core": "RM10/I", "file": "RM10_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 10/I", "le": 44.6, "Ae": 96.6, "Ve": 4310.0, "Amin": 89.1},
    {"core": "RM12/I", "file": "RM12_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 12", "le": 56.6, "Ae": 146.0, "Ve": 8340.0, "Amin": 125.0},
    {"core": "RM14/I", "file": "RM14_I.pdf", "edition": "2016", "family": "rm", "kind": "no_hole", "read_on": "2026-12-09", "database_shape": "RM 14/I", "le": 70.0, "Ae": 198.0, "Ve": 13900.0, "Amin": 168.0},
    {"core": "RM8/ILP", "file": "RM8_ILP.pdf", "edition": "2016", "family": "rm", "kind": "low_profile", "read_on": "2026-12-09", "database_shape": "RM 8/ILP", "le": 28.7, "Ae": 64.9, "Ve": 1860.0, "Amin": 55.4},
    {"core": "RM10/ILP", "file": "RM10_ILP.pdf", "edition": "2016", "family": "rm", "kind": "low_profile", "read_on": "2026-12-09", "database_shape": "RM 10/ILP", "le": 33.9, "Ae": 99.1, "Ve": 3360.0, "Amin": 89.1},
    {"core": "RM12/ILP", "file": "RM12_ILP.pdf", "edition": "2016", "family": "rm", "kind": "low_profile", "read_on": "2026-12-09", "database_shape": "RM 12/ILP", "le": 42.0, "Ae": 148.0, "Ve": 6200.0, "Amin": 125.0},
    {"core": "RM14/ILP", "file": "RM14_ILP.pdf", "edition": "2016", "family": "rm", "kind": "low_profile", "read_on": "2026-12-09", "database_shape": "RM 14/ILP", "le": 50.9, "Ae": 201.0, "Ve": 10230.0, "Amin": 168.0},
    {"core": "RM4", "file": "RM4.pdf", "edition": "2016", "family": "rm", "kind": "centre_hole", "read_on": "2026-12-09", "database_shape": "RM 4", "le": 21.3, "Ae": 11.0, "Ve": 230.0, "Amin": 8.1},
    {"core": "RM5", "file": "RM5.pdf", "edition": "2016", "family": "rm", "kind": "centre_hole", "read_on": "2026-12-09", "database_shape": "RM 5", "le": 21.4, "Ae": 21.2, "Ve": 450.0, "Amin": 14.8},
    {"core": "RM6S", "file": "RM6S.pdf", "edition": "2016", "family": "rm", "kind": "centre_hole", "read_on": "2026-12-09", "database_shape": "RM 6-S", "le": 27.3, "Ae": 31.0, "Ve": 840.0, "Amin": 23.8},
    {"core": "RM8", "file": "RM8.pdf", "edition": "2016", "family": "rm", "kind": "centre_hole", "read_on": "2026-12-09", "database_shape": "RM 8", "le": 35.5, "Ae": 52.0, "Ve": 1850.0, "Amin": 39.5},
)

#: How the letters of the Ferroxcube RM drawings map to the MAS letters of the Database (from the meaning of each dimension
#: in the drawings, as described by the reading session, and confirmed by the printed values lying inside the stored ranges).
RM_LETTER_MAPPING = {"A (across the 45 degree flats)": "J", "G (overall, along the notch axis)": "A", "C (across the slot-opening flats)": "C",
                     "D2 (inner diameter of the skirt)": "E", "D3 (centre post)": "F", "D4 (centre hole)": "H",
                     "E (length of the slot-opening flat, minimum only)": "G", "H1 / 2 (half height of the set)": "B",
                     "H2 / 2 (half winding height)": "D"}
#: Sheets compared with a Database shape of another name, and why.
RM_SHAPE_MAPPING = {"RM6S/I": ("RM 6/I", "same dimensions; the Database also has 'RM 6/I-R' with another C"),
                    "RM6S": ("RM 6-S", "the shape with centre hole"),
                    "RM12/I": ("RM 12", "no 'RM 12/I' record exists; the record 'RM 12' has no centre hole and the height of the sheet")}
#: The Database stores the slot width G of most RM shapes as a minimum only (as the sheets print it); that minimum is used.
RM_SLOT_WIDTH_BASIS = "G is stored and printed as a minimum only; the comparison uses that minimum"
#: Observation, not used to assign anything: the reading session described three slot shapes in the sixteen drawings without
#: knowing the MAS subtypes. They line up with the subtypes the Database serves on all sixteen.
RM_DRAWING_OBSERVATION = ("drawing with a straight flat at the slot opening: 13 sheets, all MAS subtype 3; tapered opening meeting in a "
                          "shallow V (RM6S/I, RM6S): 2 sheets, both subtype 1; tapered opening reaching the centre-post circle "
                          "(RM7/I): 1 sheet, subtype 2. 16 of 16 agree; no subtype-4 shape among them. The drawings were not used "
                          "to assign a subtype to any shape")
#: What the RM sheets do not say.
RM_NOT_STATED = ("no sheet states an IEC 62317-4 slot type or how the effective parameters were calculated",
                 "the sheets do not say in words whether the values are for a set; mass is printed per set and the drawings show the pair",
                 "no sheet with centre hole was found for RM 10 and larger: the centre-hole kind has four points, RM 4 to RM 8")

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
    "rm": {"points": 16, "effective_length": (-0.021, -0.034, -0.011, 0.061, -0.004, 0.006, -0.005, -0.017, -0.007, -0.015, -0.016, 0.001, -0.035, -0.021, 0.006, -0.002),
           "effective_area": (0.023, -0.044, -0.052, 0.016, 0.007, 0.019, 0.004, -0.043, 0.005, 0.010, 0.001, -0.001, -0.003, -0.034, -0.014, 0.000),
           "effective_volume": (0.000, -0.075, -0.070, 0.076, -0.006, 0.025, -0.011, -0.062, -0.001, -0.005, -0.012, 0.000, -0.020, -0.047, -0.001, -0.004),
           "minimum_area": (-0.014, 0.000, -0.017, 0.000, 0.000, 0.009, -0.010, 0.010, 0.000, 0.009, -0.010, 0.010, -0.007, 0.000, 0.003, 0.000)},
}
#: MAS family subtype (slot type) of the Database shape each RM point was computed with, as aipe-magnetics-database 0.5.0 serves it.
RM_SUBTYPE_USED = {"RM4/I": "3", "RM5/I": "3", "RM6S/I": "1", "RM7/I": "2", "RM8/I": "3", "RM10/I": "3", "RM12/I": "3", "RM14/I": "3", "RM8/ILP": "3", "RM10/ILP": "3", "RM12/ILP": "3", "RM14/ILP": "3", "RM4": "3", "RM5": "3", "RM6S": "1", "RM8": "3"}
#: RM points whose deviation exceeds 3 % in effective length or area. The cause was not found and nothing was tuned.
RM_OUTLIERS = ("RM7/I: effective length 6.1 % high (volume 7.6 % high)",
               "RM6S/I: effective area 5.2 % low (volume 7.0 % low)",
               "RM5/I: effective area 4.4 % low, length 3.4 % low (volume 7.5 % low)",
               "RM14/I: effective area 4.3 % low (volume 6.2 % low)",
               "RM5 (centre hole): effective area 3.4 % low (volume 4.7 % low)",
               "RM4 (centre hole): effective length 3.5 % low")
NOTES = {
    "rm": "sixteen sizes, RM 4 to RM 14: eight without centre hole, four low profile, four with centre hole (none at RM 10 and larger). "
          "Minimum area within 1.7 % on all. Length and area within 2.5 % on ten points; outliers, cause not found: RM7/I length "
          "+6.1 %; RM6S/I, RM5/I and RM14/I area -5.2 %, -4.4 % and -4.3 %; RM5 with hole area -3.4 %; RM4 with hole length -3.5 %. "
          "The slot type is the MAS family subtype of the shape (thirteen points type 3, RM6S and RM6S/I type 1, RM7/I type 2); "
          "the slot width G is stored as a minimum only and that minimum is used",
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


__all__ = ["DIMENSION_DIFFERENCES", "NOTES", "OBSERVED", "REFERENCE_POINTS", "RM_DRAWING_OBSERVATION", "RM_LETTER_MAPPING", "RM_NOT_STATED", "RM_OUTLIERS", "RM_SHAPE_MAPPING", "RM_SLOT_WIDTH_BASIS", "RM_SUBTYPE_USED", "SOURCE", "largest"]
