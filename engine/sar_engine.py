"""
Sentinel-1 SAR Engine Module

Handles querying, loading, and dual-polarization backscatter processing
for Sentinel-1 Ground Range Detected (GRD) Synthetic Aperture Radar (SAR) imagery.

Key Methods:
- VV Backscatter Thresholding: Built structures act as corner reflectors (high VV backscatter).
- Cross-Polarization Ratio: VV / VH ratio isolates urban double-bounce from volume/surface scattering.
- Cloud Independence: Works all-weather, day/night.
"""

import logging
import time
from datetime import date, timedelta

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds
from pystac_client import Client

logger = logging.getLogger(__name__)

STAC_API_URL = "https://earth-search.aws.element84.com/v1"
SAR_COLLECTION = "sentinel-1-grd"
MAX_RETRIES = 3
BACKOFF_BASE = 2


def query_sentinel1(
    bbox: list[float],
    target_date: date,
    date_window_days: int = 60,
) -> object:
    """
    Query the Sentinel-1 GRD STAC catalog for the best scene closest to target_date.

    Args:
        bbox:             [min_lon, min_lat, max_lon, max_lat].
        target_date:      Center date for temporal search.
        date_window_days: Days before/after target_date to search.

    Returns:
        Selected STAC Item or None.
    """
    start = target_date - timedelta(days=date_window_days)
    end = target_date + timedelta(days=date_window_days)
    datetime_range = f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z"

    logger.info(f"Querying Sentinel-1 STAC: bbox={bbox}, date_range={datetime_range}")

    for attempt in range(MAX_RETRIES):
        try:
            client = Client.open(STAC_API_URL)
            search = client.search(
                collections=[SAR_COLLECTION],
                bbox=bbox,
                datetime=datetime_range,
                max_items=20,
            )
            items = list(search.items())
            if not items:
                logger.warning("No Sentinel-1 GRD scenes found for query.")
                return None

            # Sort items by proximity to target_date
            def date_diff(item):
                dt_str = item.properties.get("datetime")
                if not dt_str:
                    return timedelta.max
                from datetime import datetime
                item_dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00")).date()
                return abs(item_dt - target_date)

            best_item = min(items, key=date_diff)
            logger.info(f"Selected Sentinel-1 scene: {best_item.id} (datetime: {best_item.properties.get('datetime')})")
            return best_item

        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                wait = BACKOFF_BASE ** (attempt + 1)
                logger.warning(f"STAC S1 query attempt {attempt + 1} failed: {e}. Retrying in {wait}s...")
                time.sleep(wait)
            else:
                raise ConnectionError(f"Failed to query Sentinel-1 STAC API after {MAX_RETRIES} attempts: {e}") from e


def load_sar_bands(
    stac_item: object,
    bbox: list[float],
) -> dict[str, np.ndarray]:
    """
    Stream VV and VH polarization bands from a Sentinel-1 STAC item.

    Args:
        stac_item: STAC item for Sentinel-1 GRD.
        bbox:      [min_lon, min_lat, max_lon, max_lat].

    Returns:
        Dict containing 'vv', 'vh' arrays, 'transform', and 'crs'.
    """
    result = {}

    # Asset keys for Sentinel-1 GRD in Element 84 Earth Search v1
    polarizations = {"vv": "vv", "vh": "vh"}

    # Find available asset keys in item
    available_assets = stac_item.assets.keys()
    asset_map = {}
    for pol in ["vv", "vh"]:
        if pol in available_assets:
            asset_map[pol] = pol
        elif pol.upper() in available_assets:
            asset_map[pol] = pol.upper()
        else:
            # Fallback search for asset key ending with polarization
            match = [k for k in available_assets if k.lower().endswith(pol)]
            if match:
                asset_map[pol] = match[0]
            else:
                raise KeyError(f"Polarization '{pol}' asset not found in STAC item assets: {list(available_assets)}")

    ref_shape = None
    ref_transform = None
    ref_crs = None

    stac_epsg = stac_item.properties.get("proj:epsg", 4326)
    stac_bbox = stac_item.bbox or stac_item.properties.get("proj:bbox")

    for pol, asset_key in asset_map.items():
        href = stac_item.assets[asset_key].href
        logger.info(f"Loading SAR polarization {pol} from: {href}")

        for attempt in range(MAX_RETRIES):
            try:
                with rasterio.Env(AWS_NO_SIGN_REQUEST="YES"):
                    with rasterio.open(href) as src:
                        from rasterio.windows import Window

                        if src.crs is not None:
                            native_bounds = transform_bounds(f"EPSG:{stac_epsg}", src.crs, *bbox)
                            window = from_bounds(*native_bounds, transform=src.transform).round_offsets().round_lengths()
                        elif stac_bbox:
                            x_min, y_min, x_max, y_max = stac_bbox
                            col_off = max(0, min(src.width - 1, int(((bbox[0] - x_min) / (x_max - x_min)) * src.width)))
                            col_end = max(1, min(src.width, int(((bbox[2] - x_min) / (x_max - x_min)) * src.width)))
                            width = max(1, col_end - col_off)

                            row_off = max(0, min(src.height - 1, int(((y_max - bbox[3]) / (y_max - y_min)) * src.height)))
                            row_end = max(1, min(src.height, int(((y_max - bbox[1]) / (y_max - y_min)) * src.height)))
                            height = max(1, row_end - row_off)

                            window = Window(col_off, row_off, width, height)
                        else:
                            raise ValueError(f"No CRS or STAC bbox found for {pol} asset.")

                        data = src.read(1, window=window, boundless=True, fill_value=0)

                        if ref_shape is None:
                            ref_shape = data.shape
                            ref_transform = src.window_transform(window) if src.crs else None
                            ref_crs = src.crs or f"EPSG:{stac_epsg}"

                        result[pol] = data.astype(np.float32)
                break
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    wait = BACKOFF_BASE ** (attempt + 1)
                    logger.warning(f"Failed to load SAR band {pol} (attempt {attempt + 1}): {e}. Retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    raise RuntimeError(f"Failed to load SAR band {pol} after {MAX_RETRIES} attempts: {e}") from e

    # Ensure shape alignment between VV and VH
    if "vv" in result and "vh" in result and result["vv"].shape != result["vh"].shape:
        from scipy.ndimage import zoom
        scale_y = result["vv"].shape[0] / result["vh"].shape[0]
        scale_x = result["vv"].shape[1] / result["vh"].shape[1]
        result["vh"] = zoom(result["vh"], (scale_y, scale_x), order=1).astype(np.float32)

    result["transform"] = ref_transform
    result["crs"] = ref_crs
    return result


def convert_to_db(intensity: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    """
    Convert linear backscatter intensity to decibels (dB).

    Handles both calibrated float intensity and uncalibrated integer DN.
    """
    # If intensity contains uncalibrated integer DN (mean > 1.0), normalize to float range
    if np.mean(intensity) > 1.0:
        scaled_intensity = intensity / 1000.0
    else:
        scaled_intensity = intensity

    safe_intensity = np.maximum(scaled_intensity, eps)
    db = 10.0 * np.log10(safe_intensity)
    return db.astype(np.float32)


def compute_sar_urban_indices(
    vv_intensity: np.ndarray,
    vh_intensity: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Compute SAR backscatter dB values and cross-polarization urban indicators.

    Returns:
        Tuple of (vv_db, vh_db, cross_pol_diff_db)
        where cross_pol_diff_db = VV_db - VH_db.
    """
    vv_db = convert_to_db(vv_intensity)
    vh_db = convert_to_db(vh_intensity)
    cross_pol_diff_db = vv_db - vh_db
    return vv_db, vh_db, cross_pol_diff_db


def generate_sar_builtup_mask(
    vv_intensity: np.ndarray,
    vh_intensity: np.ndarray,
    vv_threshold_db: float = -10.0,
    ratio_threshold_db: float = 3.0,
) -> np.ndarray:
    """
    Generate a binary built-up mask using SAR dual-polarization thresholding.

    Rule:
        A pixel is classified as built-up IF:
            1. VV_dB >= vv_threshold_db (High double-bounce corner reflector response)
            2. (VV_dB - VH_dB) >= ratio_threshold_db (Strong dominant VV over volume VH scattering)

    Args:
        vv_intensity:       2D array of linear VV backscatter intensity.
        vh_intensity:       2D array of linear VH backscatter intensity.
        vv_threshold_db:    Minimum VV backscatter in dB (default: -10 dB).
        ratio_threshold_db: Minimum (VV_dB - VH_dB) difference in dB (default: +3 dB).

    Returns:
        Boolean 2D mask (True = built-up).
    """
    vv_db, vh_db, diff_db = compute_sar_urban_indices(vv_intensity, vh_intensity)

    mask = (vv_db >= vv_threshold_db) & (diff_db >= ratio_threshold_db)
    return mask
