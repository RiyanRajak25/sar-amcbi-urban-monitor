# 🛰️ SAR Engine — Explanation

**File:** `engine/sar_engine.py`
**Sensor:** Sentinel-1 Ground Range Detected (GRD) — C-band Synthetic Aperture Radar

---

## What is SAR?

Unlike Sentinel-2, which measures **reflected sunlight** (passive optical), Sentinel-1 is an **active radar sensor** — it transmits its own microwave pulses (~5.6 cm wavelength) and measures the energy reflected back to the antenna.

This gives it two major advantages:

| Feature | Optical (Sentinel-2) | SAR (Sentinel-1) |
|---|---|---|
| Works at night? | ❌ No | ✅ Yes |
| Penetrates clouds? | ❌ No | ✅ Yes |
| Needs sunlight? | ✅ Yes | ❌ No |
| All-weather? | ❌ No | ✅ Yes |

---

## Pipeline Overview

```
query_sentinel1()           ← Step 1: Find the right satellite scene
       │
       ▼
load_sar_bands()            ← Step 2: Download only the required region (VV + VH)
       │
       ▼
convert_to_db()             ← Step 3: Convert raw digital numbers → decibels (dB)
       │
       ▼
compute_sar_urban_indices() ← Step 4: Compute VV_dB, VH_dB, and cross-pol difference
       │
       ▼
generate_sar_builtup_mask() ← Step 5: Apply dual-threshold to classify built-up pixels
       │
       ▼
detect_expansion(T1, T2)    ← Step 6 (shared): Subtract masks to find expansion
```

---

## Stage 1 — Catalog Query: `query_sentinel1()`

```python
def query_sentinel1(bbox, target_date, date_window_days=60)
```

This function connects to the **Element84 Earth Search STAC API** — a free, public satellite imagery catalog — and searches for Sentinel-1 GRD scenes.

- **STAC** = SpatioTemporal Asset Catalog — a standard JSON metadata format for satellite imagery.
- Searches `±60 days` around your target date.
- Returns the scene **temporally closest** to the target date (sorted by `|scene_date − target_date|`).
- No API key or AWS account needed — data is publicly accessible.
- Has **retry logic** with exponential backoff (2s → 4s → 8s) for network failures.

```
Earth Search STAC API (https://earth-search.aws.element84.com/v1)
                │
                ▼
    sentinel-1-grd collection
                │
                ▼
    Items filtered by → bbox + datetime_range
                │
                ▼
    Sort by |scene_date − target_date|
                │
                ▼
    Best STAC Item returned (scene ID, asset URLs, metadata)
```

---

## Stage 2 — Band Loading: `load_sar_bands()`

```python
def load_sar_bands(stac_item, bbox)
```

This streams only the **region of interest** from a Cloud-Optimized GeoTIFF (COG) on AWS S3 — no full-scene downloads (~1 GB).

### Two Polarization Channels Loaded

| Polarization | Transmitted | Received | Physical Meaning |
|---|---|---|---|
| **VV** | Vertical | Vertical | Strong return from buildings, roads, flat surfaces |
| **VH** | Vertical | Horizontal | Strong return from vegetation (volume scattering) |

### Key Challenge — Window Calculation

Sentinel-1 GRD files stored in the Element84 catalog have **`src.crs = None`** (no embedded coordinate reference system in the GeoTIFF). To correctly extract the sub-region, the engine falls back to a **fractional bounding box mapping**:

```python
# Map geographic longitude → raster column offsets
col_off = ((bbox[0] - x_min) / (x_max - x_min)) * src.width

# Map geographic latitude → raster row offsets (rows increase downward)
row_off = ((y_max - bbox[3]) / (y_max - y_min)) * src.height
```

This maps geographic coordinates into pixel row/column indices using the scene's known geographic footprint, extracting only the relevant crop without downloading the whole scene.

### Shape Alignment

Since VV and VH may come from slightly different sub-swath geometries, a `scipy.ndimage.zoom` resampling step aligns both arrays to the same pixel grid before processing.

---

## Stage 3 — dB Conversion: `convert_to_db()`

```python
dB = 10 × log₁₀(intensity)
```

Raw Sentinel-1 GRD pixel values are stored as **integer Digital Numbers (DN)** — not directly in physical units. The engine:

1. Detects uncalibrated DN: if `mean(intensity) > 1.0` → divides by `1000.0` to normalize.
2. Converts to logarithmic decibel scale: `10 × log₁₀(intensity)`.

### Why dB?

| Surface Type | Typical σ° (dB) |
|---|---|
| 🏢 Buildings / Urban | **+15 to +30 dB** |
| 🌾 Agricultural Fields | -5 to +5 dB |
| 🌿 Dense Vegetation | -10 to +5 dB |
| 🛣️ Roads / Bare Soil | -15 to 0 dB |
| 🌊 Calm Water | **-25 to -15 dB** |

The logarithmic scale compresses the enormous dynamic range of radar backscatter into human-readable values.

---

## Stage 4 — Urban Indices: `compute_sar_urban_indices()`

```python
VV_dB    = 10 × log₁₀(VV_intensity)
VH_dB    = 10 × log₁₀(VH_intensity)
diff_dB  = VV_dB − VH_dB
```

The **cross-polarization difference** `(VV_dB − VH_dB)` is the key discriminator between buildings and other land cover types:

| Surface | VV | VH | VV−VH | Result |
|---|---|---|---|---|
| 🏢 **Buildings** | Very High | Low | **Large positive** | ✅ Urban |
| 🌿 **Vegetation** | Medium | Medium-High | Small / Negative | ❌ Non-urban |
| 🌾 **Bare Soil** | Medium | Medium-Low | Moderate | ⚠️ Ambiguous |
| 🌊 **Water** | Very Low | Very Low | Near zero | ❌ Non-urban |

### Why Buildings Give High VV but Low VH

Buildings cause **double-bounce corner reflection** — the radar signal hits the flat ground, bounces 90° onto a vertical wall, then reflects directly back to the sensor with very high energy. This preferentially strengthens the co-polarized $VV$ return.

```
     Radar Pulse (↕ Vertical)
            │
            ▼
     Ground Plane ──► bounces up ──► Building Wall ──► reflects back ──► Sensor
                                                         (strong VV ↕ return)
```

Vegetation, by contrast, scatters the signal in all directions (volume scattering), generating comparable $VV$ and $VH$ energy.

---

## Stage 5 — Urban Mask: `generate_sar_builtup_mask()`

```python
mask = (VV_dB >= vv_threshold_db) AND (diff_dB >= ratio_threshold_db)
```

A pixel is classified as **built-up (True)** only when **both** conditions pass:

| Rule | Default | Purpose |
|---|---|---|
| $VV_{\text{dB}} \ge -10\text{ dB}$ | `vv_threshold_db = -10.0` | Ensures strong corner-reflector response |
| $(VV_{\text{dB}} - VH_{\text{dB}}) \ge +3\text{ dB}$ | `ratio_threshold_db = 3.0` | Eliminates vegetation & volume scatterers |

### Why Two Conditions?

Using **both** rules together eliminates common false positives:

- **Bare rock / dry sand** → High $VV$, but small $VV-VH$ difference → rejected by ratio rule ✅
- **Dense vegetation canopy** → Moderate $VV$, similar $VH$ → rejected by ratio rule ✅
- **Calm water** → Very low $VV$ → rejected by $VV$ threshold ✅
- **Buildings** → High $VV$ **AND** large $VV-VH$ → classified as built-up ✅

The output is a **boolean 2D NumPy array** where:
- `True` = built-up pixel (urban structure)
- `False` = non-built-up pixel

---

## Stage 6 — Change Detection (shared with AMCBI pipeline)

```python
expansion = T2_mask.astype(int8) - T1_mask.astype(int8)
```

| Value | Meaning |
|---|---|
| `+1` | 🏗️ New built-up area (urban expansion) |
| `0` | No change |
| `-1` | 🏚️ Demolished area (urban contraction) |

The total area is computed from the pixel count multiplied by pixel area (GSD²) converted to km².

---

## Key Advantages of SAR for Urban Detection

1. **Cloud-free:** No cloud cover filtering needed — radar penetrates clouds.
2. **Time-insensitive:** Works equally well for day and night acquisitions.
3. **Physically interpretable:** Double-bounce backscatter is directly linked to building geometry.
4. **High revisit:** Sentinel-1 provides 6–12 day repeat coverage globally.
5. **Free and open:** All Sentinel-1 data is free via ESA's Copernicus programme.

---

## Tunable Parameters (Sidebar Sliders)

| Parameter | Default | Effect |
|---|---|---|
| **VV Backscatter Threshold (dB)** | `-10.0 dB` | Lower = more pixels classified as built-up (less strict) |
| **VV/VH Difference (dB)** | `+3.0 dB` | Lower = includes more mixed land cover; Higher = only strong urban |

---

*Engine implemented in [`engine/sar_engine.py`](engine/sar_engine.py) — August 2026.*
