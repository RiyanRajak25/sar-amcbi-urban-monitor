"""
AMCBI Calculation Engine

Implements the Advanced Multispectral Constraint-based Built-up Index (AMCBI)
for urban expansion detection from Sentinel-2 multispectral imagery.

Reference:
    AMCBI* = ((SWIR1 + Red) - (NIR + Blue)) / ((SWIR1 + Red) + (NIR + Blue))
    k = Blue / SWIR1
    Built-up pixel: AMCBI* > 0 AND k >= 0.6
"""

import numpy as np


def compute_amcbi_star(
    swir1: np.ndarray,
    red: np.ndarray,
    nir: np.ndarray,
    blue: np.ndarray,
) -> np.ndarray:
    """
    Compute the AMCBI* spectral transformation index.

    This index maximizes the spectral difference between built-up areas
    and background features (vegetation, water, bare soil).

    Args:
        swir1: Short-Wave Infrared 1 band array (B11, ~1610 nm).
        red:   Red band array (B04, ~665 nm).
        nir:   Near-Infrared band array (B08, ~842 nm).
        blue:  Blue band array (B02, ~490 nm).

    Returns:
        AMCBI* index array with values in [-1, 1]. Higher positive values
        indicate stronger built-up signal.
    """
    numerator = (swir1 + red) - (nir + blue)
    denominator = (swir1 + red) + (nir + blue)

    # Avoid division by zero — set result to 0 where denominator is 0
    with np.errstate(divide="ignore", invalid="ignore"):
        amcbi = np.where(denominator != 0, numerator / denominator, 0.0)

    return amcbi.astype(np.float32)


def compute_constraint_k(
    blue: np.ndarray,
    swir1: np.ndarray,
) -> np.ndarray:
    """
    Compute the constraint parameter k = Blue / SWIR1.

    This parameter decorrelates built-up areas from spectrally similar
    bare soil. Built-up surfaces have k >= 0.6 while bare soil does not.

    Args:
        blue:  Blue band array (B02).
        swir1: Short-Wave Infrared 1 band array (B11).

    Returns:
        Constraint parameter k array.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(swir1 != 0, blue / swir1, 0.0)

    return k.astype(np.float32)


def generate_builtup_mask(
    amcbi_star: np.ndarray,
    k: np.ndarray,
    k_threshold: float = 0.6,
) -> np.ndarray:
    """
    Generate a binary built-up mask by applying constraint-based elimination.

    A pixel is classified as built-up (True) if and only if:
        - AMCBI* > 0  (positive spectral transformation)
        - k >= k_threshold  (passes bare soil elimination)

    Args:
        amcbi_star:  AMCBI* spectral transformation array.
        k:           Constraint parameter k array.
        k_threshold: Minimum k value for built-up classification (default 0.6).

    Returns:
        Boolean mask where True = built-up, False = non-built-up.
    """
    mask = (amcbi_star > 0) & (k >= k_threshold)
    return mask


def detect_expansion(
    mask_t1: np.ndarray,
    mask_t2: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Detect newly evolved built-up areas by subtracting T1 from T2.

    If the two masks have slightly different shapes (common when scenes
    come from different Sentinel-2 tiles/UTM zones), both are cropped
    to their minimum common dimensions before comparison.

    Expansion pixels have a value of 1 (present in T2 but not in T1).
    Demolished pixels have a value of -1 (present in T1 but not in T2).

    Args:
        mask_t1: Binary built-up mask for the baseline period.
        mask_t2: Binary built-up mask for the current period.

    Returns:
        Tuple of (expansion_array, aligned_mask_t1, aligned_mask_t2) where:
            expansion_array:
                1  = New built-up area (expansion)
                0  = No change
               -1  = Demolished area (contraction)
            aligned_mask_t1: T1 mask cropped to common shape.
            aligned_mask_t2: T2 mask cropped to common shape.
    """
    # Align arrays to minimum common shape
    min_rows = min(mask_t1.shape[0], mask_t2.shape[0])
    min_cols = min(mask_t1.shape[1], mask_t2.shape[1])

    t1 = mask_t1[:min_rows, :min_cols]
    t2 = mask_t2[:min_rows, :min_cols]

    expansion = t2.astype(np.int8) - t1.astype(np.int8)
    return expansion, t1, t2


def calculate_area_km2(
    mask: np.ndarray,
    pixel_size_m: float = 20.0,
) -> float:
    """
    Calculate the total area represented by True pixels in a mask.

    Args:
        mask:          Boolean or binary mask (True/1 = count this pixel).
        pixel_size_m:  Ground sampling distance in meters per pixel.
                       SWIR1 is 20m, RGB/NIR are 10m. Default assumes 20m
                       since AMCBI uses SWIR1 which dictates the resolution.

    Returns:
        Total area in square kilometers.
    """
    pixel_count = np.sum(mask > 0)
    area_m2 = pixel_count * (pixel_size_m ** 2)
    area_km2 = area_m2 / 1_000_000.0
    return float(area_km2)
