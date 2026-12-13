"""
Preprocessing Module

Handles cloud masking and data quality filtering using the
Sentinel-2 Scene Classification Layer (SCL).

SCL Classes:
    0  = No Data
    1  = Saturated or Defective
    2  = Dark Area Pixels / Topographic Shadows
    3  = Cloud Shadows
    4  = Vegetation
    5  = Not Vegetated (bare soil, desert, etc.)
    6  = Water
    7  = Unclassified
    8  = Cloud Medium Probability
    9  = Cloud High Probability
    10 = Thin Cirrus
    11 = Snow / Ice
"""

import numpy as np


# Valid SCL classes for analysis — vegetation, not-vegetated, water, unclassified
# We exclude clouds, shadows, snow, saturated, and no-data pixels
VALID_SCL_CLASSES = {4, 5, 6, 7}


def apply_scl_mask(
    band_data: np.ndarray,
    scl_data: np.ndarray,
    valid_classes: set = None,
) -> np.ndarray:
    """
    Apply Scene Classification Layer (SCL) masking to a spectral band.

    Pixels not belonging to valid SCL classes are set to 0 (masked out).
    This removes clouds, cloud shadows, snow/ice, and other artifacts
    from the analytical pipeline.

    Args:
        band_data:     2D array of a single spectral band.
        scl_data:      2D array of SCL classification values (same spatial extent).
        valid_classes: Set of SCL class integers to retain. Defaults to
                       {4, 5, 6, 7} (vegetation, bare soil, water, unclassified).

    Returns:
        Masked band array with invalid pixels set to 0.
    """
    if valid_classes is None:
        valid_classes = VALID_SCL_CLASSES

    # Build a boolean mask: True where pixel is valid
    valid_mask = np.isin(scl_data, list(valid_classes))

    # Apply mask — invalid pixels become 0
    masked = np.where(valid_mask, band_data, 0).astype(band_data.dtype)

    return masked


def validate_bands(
    blue: np.ndarray,
    red: np.ndarray,
    nir: np.ndarray,
    swir1: np.ndarray,
) -> bool:
    """
    Validate that all spectral band arrays are compatible for processing.

    Checks:
        - All arrays are 2D
        - All arrays have the same shape (after any necessary resampling)
        - No arrays are entirely zero/empty

    Args:
        blue:  Blue band array (B02).
        red:   Red band array (B04).
        nir:   Near-Infrared band array (B08).
        swir1: Short-Wave Infrared 1 band array (B11).

    Returns:
        True if all bands are valid and aligned.

    Raises:
        ValueError: If validation fails with a descriptive message.
    """
    bands = {"Blue (B02)": blue, "Red (B04)": red, "NIR (B08)": nir, "SWIR1 (B11)": swir1}

    for name, band in bands.items():
        if band.ndim != 2:
            raise ValueError(f"{name} must be 2D, got {band.ndim}D array.")
        if band.size == 0:
            raise ValueError(f"{name} is empty (zero elements).")

    # Check shape consistency
    shapes = {name: band.shape for name, band in bands.items()}
    unique_shapes = set(shapes.values())

    if len(unique_shapes) > 1:
        shape_report = ", ".join(f"{n}: {s}" for n, s in shapes.items())
        raise ValueError(
            f"Band shape mismatch. All bands must have the same dimensions. "
            f"Got: {shape_report}"
        )

    # Check that bands contain actual data (not all zeros)
    all_zero_bands = [name for name, band in bands.items() if np.all(band == 0)]
    if len(all_zero_bands) == len(bands):
        raise ValueError("All bands are entirely zero — likely a masking or data retrieval issue.")

    return True
