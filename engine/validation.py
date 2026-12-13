"""
Input Validation & Security Module

Enforces geofencing, date validation, and input sanitization
as specified in the project threat model (STRIDE analysis).
"""

from datetime import date, datetime
from shapely.geometry import box as shapely_box


# Maximum bounding box dimensions (per threat model: ~50x50 km)
MAX_BBOX_SIDE_DEG = 0.5  # ~55 km at equator, shrinks toward poles

# Valid coordinate ranges
LON_RANGE = (-180.0, 180.0)
LAT_RANGE = (-90.0, 90.0)

# Sentinel-2 data availability (launched June 2015, L2A from ~2017)
EARLIEST_DATE = date(2017, 1, 1)


def validate_bbox(bbox: list[float]) -> tuple[bool, str]:
    """
    Validate a bounding box and enforce geofencing constraints.

    Checks:
        - Exactly 4 coordinates [min_lon, min_lat, max_lon, max_lat]
        - All coordinates within valid ranges
        - min < max for both lon and lat
        - Bounding box does not exceed ~50x50 km (0.5° per side)

    Args:
        bbox: List of [min_lon, min_lat, max_lon, max_lat].

    Returns:
        Tuple of (is_valid: bool, message: str).
    """
    if len(bbox) != 4:
        return False, "Bounding box must have exactly 4 values: [min_lon, min_lat, max_lon, max_lat]."

    min_lon, min_lat, max_lon, max_lat = bbox

    # Check coordinate validity
    if not (LON_RANGE[0] <= min_lon <= LON_RANGE[1]):
        return False, f"min_lon ({min_lon}) is out of valid range {LON_RANGE}."
    if not (LON_RANGE[0] <= max_lon <= LON_RANGE[1]):
        return False, f"max_lon ({max_lon}) is out of valid range {LON_RANGE}."
    if not (LAT_RANGE[0] <= min_lat <= LAT_RANGE[1]):
        return False, f"min_lat ({min_lat}) is out of valid range {LAT_RANGE}."
    if not (LAT_RANGE[0] <= max_lat <= LAT_RANGE[1]):
        return False, f"max_lat ({max_lat}) is out of valid range {LAT_RANGE}."

    # Check min < max
    if min_lon >= max_lon:
        return False, f"min_lon ({min_lon}) must be less than max_lon ({max_lon})."
    if min_lat >= max_lat:
        return False, f"min_lat ({min_lat}) must be less than max_lat ({max_lat})."

    # Geofencing — enforce max area (~50x50 km)
    lon_span = max_lon - min_lon
    lat_span = max_lat - min_lat

    if lon_span > MAX_BBOX_SIDE_DEG:
        return False, (
            f"Longitude span ({lon_span:.3f}°) exceeds the maximum "
            f"allowed ({MAX_BBOX_SIDE_DEG}° ≈ 50 km). Please select a smaller region."
        )
    if lat_span > MAX_BBOX_SIDE_DEG:
        return False, (
            f"Latitude span ({lat_span:.3f}°) exceeds the maximum "
            f"allowed ({MAX_BBOX_SIDE_DEG}° ≈ 50 km). Please select a smaller region."
        )

    return True, "Bounding box is valid."


def validate_dates(t1: date, t2: date) -> tuple[bool, str]:
    """
    Validate the baseline (T1) and current (T2) dates.

    Checks:
        - T1 is before T2
        - Both dates are after Sentinel-2 L2A availability (2017-01-01)
        - T2 is not in the future

    Args:
        t1: Baseline date.
        t2: Current/comparison date.

    Returns:
        Tuple of (is_valid: bool, message: str).
    """
    today = date.today()

    if t1 >= t2:
        return False, f"Baseline date T₁ ({t1}) must be before current date T₂ ({t2})."

    if t1 < EARLIEST_DATE:
        return False, (
            f"T₁ ({t1}) is before Sentinel-2 Level-2A availability. "
            f"Earliest supported date is {EARLIEST_DATE}."
        )

    if t2 > today:
        return False, f"T₂ ({t2}) cannot be in the future. Today is {today}."

    return True, "Dates are valid."


def sanitize_cloud_cover(value: int | float) -> int:
    """
    Sanitize the cloud cover threshold to a valid percentage.

    Args:
        value: User-provided cloud cover percentage.

    Returns:
        Clamped integer in [0, 100].
    """
    return max(0, min(100, int(value)))


def bbox_from_center(
    center_lat: float,
    center_lon: float,
    radius_km: float = 10.0,
) -> list[float]:
    """
    Generate a bounding box from a center point and radius.

    This is a convenience function for the UI — users can specify
    a center and radius instead of raw coordinates.

    Args:
        center_lat: Latitude of the center point.
        center_lon: Longitude of the center point.
        radius_km:  Half-side length of the bounding box in km.

    Returns:
        Bounding box as [min_lon, min_lat, max_lon, max_lat].
    """
    # Approximate conversion: 1° latitude ≈ 111 km
    # 1° longitude ≈ 111 * cos(latitude) km
    import math

    lat_offset = radius_km / 111.0
    lon_offset = radius_km / (111.0 * math.cos(math.radians(center_lat)))

    return [
        center_lon - lon_offset,
        center_lat - lat_offset,
        center_lon + lon_offset,
        center_lat + lat_offset,
    ]
