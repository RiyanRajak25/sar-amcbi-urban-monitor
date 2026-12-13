"""
AMCBI Urban Expansion Detector — Engine Package

Core processing engine for the Advanced Multispectral Constraint-based
Built-up Index (AMCBI) urban expansion detection pipeline.
"""

from engine.amcbi import (
    compute_amcbi_star,
    compute_constraint_k,
    generate_builtup_mask,
    detect_expansion,
    calculate_area_km2,
)
from engine.sar_engine import (
    query_sentinel1,
    load_sar_bands,
    convert_to_db,
    compute_sar_urban_indices,
    generate_sar_builtup_mask,
)
from engine.preprocessing import apply_scl_mask
from engine.stac_client import query_sentinel2, load_bands
from engine.validation import validate_bbox, validate_dates
from engine.visualization import mask_to_image_overlay

__all__ = [
    "compute_amcbi_star",
    "compute_constraint_k",
    "generate_builtup_mask",
    "detect_expansion",
    "calculate_area_km2",
    "query_sentinel1",
    "load_sar_bands",
    "convert_to_db",
    "compute_sar_urban_indices",
    "generate_sar_builtup_mask",
    "apply_scl_mask",
    "query_sentinel2",
    "load_bands",
    "validate_bbox",
    "validate_dates",
    "mask_to_image_overlay",
]
