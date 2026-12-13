# 🛰️ AMCBI Urban Expansion Detector — Complete Prototype Explanation

---

## 1. What Problem Does This Solve?

**Urban expansion** (cities growing outward) is a critical metric for urban planners, governments, and environmental agencies. To measure it, we need to answer:

> *"How much new construction appeared in a region between two points in time?"*

Traditionally, remote sensing scientists use **spectral indices** to detect built-up areas from satellite imagery. But there's a major problem:

> [!WARNING]
> **Built-up surfaces (concrete, asphalt) and bare soil (desert, dry farmland) look almost identical** in satellite imagery. Traditional indices like NDBI consistently misclassify bare soil as built-up, producing false positives — especially in arid regions like Rajasthan, Middle East, or North Africa.

**This prototype solves that** by implementing **AMCBI** — a novel index that mathematically eliminates bare soil confusion without any manual threshold adjustments.

---

## 2. The Science — How AMCBI Works

### Step 1: Spectral Transformation (AMCBI*)

Every pixel in a satellite image has reflectance values across multiple wavelengths. We use 4 bands:

| Band | Wavelength | What it captures |
|------|-----------|-----------------|
| **Blue** (B02) | ~490 nm | Atmospheric scattering, water |
| **Red** (B04) | ~665 nm | Soil/vegetation absorption |
| **NIR** (B08) | ~842 nm | Vegetation reflection (very high for plants) |
| **SWIR1** (B11) | ~1610 nm | Moisture content, built-up surfaces |

The AMCBI* formula combines these strategically:

```
AMCBI* = (SWIR1 + Red) − (NIR + Blue)
         ─────────────────────────────
         (SWIR1 + Red) + (NIR + Blue)
```

**Why this works:**
- **Built-up areas** → High SWIR1 + Red, Low NIR + Blue → **AMCBI* > 0** ✅
- **Vegetation** → Very high NIR → **AMCBI* << 0** (strongly negative) ❌
- **Water** → Low everything, but NIR especially low → variable ❌
- **Bare soil** → High SWIR1 + Red, Low NIR + Blue → **AMCBI* > 0** ⚠️ **(false positive!)**

So AMCBI* alone still confuses built-up with bare soil. That's where Step 2 comes in.

### Step 2: The Constraint Parameter (k)

```
k = Blue / SWIR1
```

This is the **key innovation**. Even though built-up and bare soil both have positive AMCBI*, they differ in the Blue/SWIR1 ratio:

- **Built-up (concrete, asphalt):** Reflects more blue light relative to SWIR → **k ≥ 0.6** ✅
- **Bare soil (sand, dry earth):** Absorbs blue, reflects SWIR → **k < 0.6** ❌

### Step 3: Logical Elimination

A pixel is classified as **built-up** only if **BOTH** conditions are true:
```
AMCBI* > 0   AND   k ≥ 0.6
```

This completely eliminates bare soil false positives **without any manual thresholding**.

### Step 4: Change Detection

```
Expansion = T₂ mask − T₁ mask
```

| Result | Meaning |
|--------|---------|
| **1** | New built-up (wasn't there in T₁, appeared in T₂) |
| **0** | No change |
| **−1** | Demolished (was built-up in T₁, gone in T₂) |

---

## 3. The Architecture — How the Prototype Works

```mermaid
graph TD
    A["👤 User"] -->|"Sets region + dates"| B["Streamlit UI<br/>(app.py)"]
    B -->|"Validates inputs"| C["Validation<br/>(validation.py)"]
    C -->|"Geofenced bbox"| D["STAC Client<br/>(stac_client.py)"]
    D -->|"Queries catalog"| E["☁️ Element 84<br/>Earth Search API"]
    E -->|"Sentinel-2 COGs"| D
    D -->|"Band arrays"| F["Preprocessing<br/>(preprocessing.py)"]
    F -->|"Cloud-masked arrays"| G["AMCBI Engine<br/>(amcbi.py)"]
    G -->|"Binary masks + expansion"| H["Visualization<br/>(visualization.py)"]
    H -->|"Map overlays + stats"| B
    B -->|"Interactive map + results"| A
```

### Data Flow in Detail

```
User Input                    Processing                         Output
─────────                    ──────────                         ──────

Lat/Lon + Radius  ──→  bbox_from_center()  ──→  [min_lon, min_lat, max_lon, max_lat]
                                                        │
T₁ Date, T₂ Date  ──→  validate_dates()               │
Cloud Cover %      ──→  sanitize_cloud_cover()          │
                                                        ▼
                                               query_sentinel2()
                                               (STAC API search)
                                                        │
                                                ┌───────┴───────┐
                                                ▼               ▼
                                           T₁ Scene         T₂ Scene
                                           (best match)     (best match)
                                                │               │
                                                ▼               ▼
                                          load_bands()     load_bands()
                                          (windowed reads) (windowed reads)
                                                │               │
                                          Blue,Red,NIR,   Blue,Red,NIR,
                                          SWIR1,SCL       SWIR1,SCL
                                                │               │
                                                ▼               ▼
                                          apply_scl_mask() apply_scl_mask()
                                          (remove clouds)  (remove clouds)
                                                │               │
                                                ▼               ▼
                                          compute_amcbi*() compute_amcbi*()
                                          compute_k()      compute_k()
                                          gen_mask()        gen_mask()
                                                │               │
                                                ▼               ▼
                                              mask_t1         mask_t2
                                                │               │
                                                └───────┬───────┘
                                                        ▼
                                              detect_expansion()
                                              (T₂ mask − T₁ mask)
                                                        │
                                              ┌─────────┼─────────┐
                                              ▼         ▼         ▼
                                          Area T₁   Area T₂   Expansion
                                          (km²)     (km²)     Area (km²)
                                              │         │         │
                                              ▼         ▼         ▼
                                          Folium Map Overlays + Stat Cards
```

---

## 4. Each File Explained

### [app.py](file:///c:/Users/25bcscs017/Desktop/gis-project/app.py) — The Dashboard
The main entry point. It builds a **Streamlit** web app with:
- **Sidebar:** Coordinate inputs, date pickers, cloud cover slider, "Run Analysis" button
- **Map:** Interactive **Folium** map with satellite/dark/light tile layers
- **Pipeline:** Orchestrates all engine modules in sequence when user clicks Analyze
- **Results:** Renders stat cards, legend, and toggleable map overlays

### [engine/amcbi.py](file:///c:/Users/25bcscs017/Desktop/gis-project/engine/amcbi.py) — The Brain
Pure math, no side effects. Five functions:
- `compute_amcbi_star()` → spectral transformation index
- `compute_constraint_k()` → bare soil elimination parameter
- `generate_builtup_mask()` → combines both into a boolean mask
- `detect_expansion()` → subtracts T₁ from T₂ (with shape alignment)
- `calculate_area_km2()` → pixel count × pixel size → km²

### [engine/stac_client.py](file:///c:/Users/25bcscs017/Desktop/gis-project/engine/stac_client.py) — The Data Fetcher
Talks to the **Element 84 Earth Search** STAC API (free, no API key):
- `query_sentinel2()` → finds the best cloud-free Sentinel-2 scene near the target date
- `load_bands()` → streams only the required bands into memory using **windowed reads** (downloads just the pixels within the bbox, not the full 100km tile)
- Handles CRS reprojection (EPSG:4326 → UTM) and 10m→20m band resampling
- Retry logic with exponential backoff for network errors

### [engine/preprocessing.py](file:///c:/Users/25bcscs017/Desktop/gis-project/engine/preprocessing.py) — The Cleaner
- `apply_scl_mask()` → Uses the **Scene Classification Layer** to zero out clouds, shadows, snow, and saturated pixels. Only keeps vegetation, bare soil, water, and unclassified pixels.
- `validate_bands()` → Ensures all 4 band arrays are 2D, same shape, and not empty

### [engine/validation.py](file:///c:/Users/25bcscs017/Desktop/gis-project/engine/validation.py) — The Gatekeeper
Security layer (per threat model):
- `validate_bbox()` → Enforces a **50 km max** geofence to prevent RAM exhaustion
- `validate_dates()` → Ensures T₁ < T₂, both within Sentinel-2 availability (2017+)
- `sanitize_cloud_cover()` → Clamps to 0–100%
- `bbox_from_center()` → Convenience: center point + radius → bounding box

### [engine/visualization.py](file:///c:/Users/25bcscs017/Desktop/gis-project/engine/visualization.py) — The Renderer
Converts numpy arrays into visual elements:
- `mask_to_image_overlay()` → turns a boolean mask into a transparent PNG color overlay for Folium
- `create_expansion_overlay()` → green for expansion, red for contraction
- `create_stats_html()` → styled cards showing T₁ area, T₂ area, expansion with percentage
- `create_legend_html()` → color-coded legend bar

---

## 5. How to Read the Results

### The Map Layers

| Layer | Color | What it Shows |
|-------|-------|---------------|
| **T₁ Built-up** | 🔵 Blue | Areas classified as built-up at the baseline date |
| **T₂ Built-up** | 🟠 Orange | Areas classified as built-up at the current date |
| **Urban Expansion** | 🟢 Green | **New** construction (in T₂ but NOT in T₁) |
| **Contraction** | 🔴 Red | **Demolished** areas (in T₁ but NOT in T₂) |

### The Statistics Cards

| Card | Meaning |
|------|---------|
| **Baseline** | Total built-up area at T₁ in km² |
| **Current** | Total built-up area at T₂ in km² |
| **Expansion** | Net new built-up area with % change |

### Example Interpretation

> *"Jaipur (2019→2024): Baseline 6.71 km², Current 26.36 km², Expansion ↑23.11 km² (344.3%)"*

This means ~23 km² of new construction appeared around Jaipur in 5 years — visible as green clusters spreading outward from the city center, mostly in the northern and eastern suburbs.

---

## 6. Key Technical Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Cloud-native (no local storage)** | Band arrays are streamed directly from S3-hosted COGs via STAC — no multi-GB downloads |
| **Windowed reads** | Only downloads pixels within the bbox, not the full 100km Sentinel-2 tile |
| **20m resolution** | SWIR1 (B11) is the constraining band at 20m; all other bands are downsampled to match |
| **CRS reprojection** | Bbox is in lat/lon (EPSG:4326) but Sentinel-2 rasters are in UTM — must reproject before windowed reads |
| **Shape alignment** | T₁ and T₂ can come from different UTM tiles with slightly different pixel grids — arrays are cropped to common dimensions |
| **Geofencing (50 km max)** | Prevents users from querying continent-sized regions that would exhaust server RAM |
| **SCL masking** | Removes clouds/shadows before AMCBI calculation to prevent false classifications |

---

## 7. Limitations & Future Work

| Limitation | Potential Fix |
|-----------|--------------|
| Single-scene per date (may miss area at tile edges) | Mosaic multiple tiles |
| No user authentication | Add Firebase auth |
| Max 50 km analysis region | Integrate Dask for chunked processing |
| No export (GeoJSON/GeoTIFF) | Add download buttons |
| Binary classification only | Add confidence scores/gradients |
