"""
STAC Data Ingestion Client

Handles querying the Sentinel-2 Level-2A STAC catalog and streaming
spectral band arrays into memory using cloud-optimized GeoTIFF access.

Uses the Element 84 Earth Search v1 endpoint (free, public, no API key).
"""

import logging
import time
from datetime import date

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds
from pystac_client import Client

logger = logging.getLogger(__name__)

# Element 84 Earth Search — free public STAC API
STAC_API_URL = "https://earth-search.aws.element84.com/v1"

# Sentinel-2 L2A collection identifier
COLLECTION = "sentinel-2-l2a"

# Band mapping: logical name → Sentinel-2 asset key
BAND_MAP = {
    "blue": "blue",      # B02 — 10m
    "red": "red",        # B04 — 10m
    "nir": "nir",        # B08 — 10m
    "swir16": "swir16",  # B11 — 20m (SWIR 1.6μm)
    "scl": "scl",        # Scene Classification Layer — 20m
}

# Retry configuration for 429 / network errors
MAX_RETRIES = 3
BACKOFF_BASE = 2  # seconds


def _open_stac_client() -> Client:
    """Open a connection to the STAC API with retry logic."""
    for attempt in range(MAX_RETRIES):
        try:
            client = Client.open(STAC_API_URL)
            return client
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                wait = BACKOFF_BASE ** (attempt + 1)
                logger.warning(f"STAC connection attempt {attempt + 1} failed: {e}. Retrying in {wait}s...")
                time.sleep(wait)
            else:
                raise ConnectionError(
                    f"Failed to connect to STAC API after {MAX_RETRIES} attempts: {e}"
                ) from e


def query_sentinel2(
    bbox: list[float],
    target_date: date,
    max_cloud_cover: int = 20,
    date_window_days: int = 60,
) -> object:
    """
    Query the Sentinel-2 L2A catalog for the best available scene.

    Searches within a date window around the target date and returns
    the scene with the lowest cloud cover.

    Args:
        bbox:             [min_lon, min_lat, max_lon, max_lat].
        target_date:      Center date for the search window.
        max_cloud_cover:  Maximum acceptable cloud cover percentage.
        date_window_days: Number of days before/after target_date to search.

    Returns:
        The best matching STAC Item, or None if no results found.
    """
    from datetime import timedelta

    client = _open_stac_client()

    # Build the temporal search window
    start = target_date - timedelta(days=date_window_days)
    end = target_date + timedelta(days=date_window_days)
    datetime_range = f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z"

    logger.info(f"Querying STAC: bbox={bbox}, date_range={datetime_range}, max_cloud={max_cloud_cover}%")

    search = client.search(
        collections=[COLLECTION],
        bbox=bbox,
        datetime=datetime_range,
        query={"eo:cloud_cover": {"lt": max_cloud_cover}},
        max_items=10,
        sortby=[{"field": "properties.eo:cloud_cover", "direction": "asc"}],
    )

    items = list(search.items())

    if not items:
        logger.warning("No Sentinel-2 scenes found matching the query parameters.")
        return None

    # Return the item with the lowest cloud cover
    best = min(items, key=lambda item: item.properties.get("eo:cloud_cover", 100))
    cloud = best.properties.get("eo:cloud_cover", "?")
    logger.info(f"Selected scene: {best.id} (cloud cover: {cloud}%)")

    return best


def load_bands(
    stac_item: object,
    bbox: list[float],
    target_resolution: float = 20.0,
) -> dict[str, np.ndarray]:
    """
    Stream spectral band arrays from a STAC item into memory.

    Uses rasterio windowed reads to download only the pixels within
    the bounding box, avoiding full-tile downloads.

    All bands are resampled to the target resolution (default 20m)
    to ensure array alignment, since B02/B04/B08 are 10m and B11/SCL are 20m.

    Args:
        stac_item:         A pystac Item with asset hrefs.
        bbox:              [min_lon, min_lat, max_lon, max_lat].
        target_resolution: Output pixel size in meters.

    Returns:
        Dictionary with keys: 'blue', 'red', 'nir', 'swir1', 'scl', 'transform', 'crs'.
    """
    result = {}

    # First, load the 20m SWIR band to get the reference shape
    swir_href = stac_item.assets[BAND_MAP["swir16"]].href
    ref_shape = None
    ref_transform = None
    ref_crs = None

    for band_key, asset_key in BAND_MAP.items():
        href = stac_item.assets[asset_key].href
        logger.info(f"Loading band {band_key} from: {href}")

        for attempt in range(MAX_RETRIES):
            try:
                with rasterio.open(href) as src:
                    # Reproject bbox from EPSG:4326 (lat/lon) to the raster's
                    # native CRS (UTM for Sentinel-2) before computing window
                    native_bounds = transform_bounds(
                        "EPSG:4326", src.crs, *bbox
                    )

                    # Calculate the window in the raster's coordinate system
                    window = from_bounds(*native_bounds, transform=src.transform)

                    # Ensure window has integer offsets for clean reads
                    window = window.round_offsets().round_lengths()

                    # Read the data within the window
                    data = src.read(
                        1,
                        window=window,
                        boundless=True,
                        fill_value=0,
                    )

                    logger.info(
                        f"  → {band_key}: shape={data.shape}, "
                        f"min={data.min():.1f}, max={data.max():.1f}, "
                        f"CRS={src.crs}"
                    )

                    if ref_shape is None and band_key == "swir16":
                        ref_shape = data.shape
                        ref_transform = src.window_transform(window)
                        ref_crs = src.crs

                    # Store with normalized key names
                    output_key = "swir1" if band_key == "swir16" else band_key
                    result[output_key] = data.astype(np.float32)

                break  # Success, exit retry loop

            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    wait = BACKOFF_BASE ** (attempt + 1)
                    logger.warning(f"Failed to load {band_key} (attempt {attempt + 1}): {e}. Retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    raise RuntimeError(f"Failed to load band {band_key} after {MAX_RETRIES} attempts: {e}") from e

    # Resample 10m bands (blue, red, nir) to match 20m reference shape if needed
    if ref_shape is not None:
        for key in ["blue", "red", "nir"]:
            if key in result and result[key].shape != ref_shape:
                from scipy.ndimage import zoom

                scale_y = ref_shape[0] / result[key].shape[0]
                scale_x = ref_shape[1] / result[key].shape[1]
                result[key] = zoom(result[key], (scale_y, scale_x), order=1).astype(np.float32)
                logger.info(f"Resampled {key} from native to {ref_shape} (20m alignment)")

    result["transform"] = ref_transform
    result["crs"] = ref_crs

    return result
