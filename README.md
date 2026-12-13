<div align="center">

<!-- HERO BANNER BADGES -->
<img src="https://img.shields.io/badge/Sentinel--1_SAR-C--Band_GRD-00D4AA?style=for-the-badge&logo=radar&logoColor=0E1117" alt="Sentinel-1 SAR"/>
<img src="https://img.shields.io/badge/Sentinel--2_L2A-AMCBI_Index-64B5F6?style=for-the-badge&logo=satellite&logoColor=0E1117" alt="Sentinel-2 AMCBI"/>
<img src="https://img.shields.io/badge/STAC_API-Cloud--Native-FFA726?style=for-the-badge&logo=amazonaws&logoColor=0E1117" alt="Cloud-Native STAC"/>
<img src="https://img.shields.io/badge/Geofenced-%E2%89%A425km_Radius-A855F7?style=for-the-badge&logo=openstreetmap&logoColor=white" alt="Geofenced"/>

<br/><br/>

# 🛰️ SAR & AMCBI Urban Expansion Detector
### *Cloud-Native Multi-Temporal Urban Growth Monitoring with Sentinel-1 Radar & Sentinel-2 Multispectral Imagery*

**An interactive geospatial intelligence application built with Streamlit and Folium** — streaming Cloud-Optimized GeoTIFFs (COGs) on demand from the public **Element 84 Earth Search STAC API** to detect, map, and quantify built-up urban expansion ($\text{km}^2$) between two dates ($T_1$ and $T_2$) with zero local bulk downloads.

<br/>

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.28%2B-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Folium](https://img.shields.io/badge/Folium-0.15%2B-77B829?style=flat-square&logo=leaflet&logoColor=white)](https://python-visualization.github.io/folium/)
[![Rasterio](https://img.shields.io/badge/Rasterio-COG_Streaming-2E86AB?style=flat-square)](https://rasterio.readthedocs.io/)
[![NumPy](https://img.shields.io/badge/NumPy-Array_Engine-013243?style=flat-square&logo=numpy&logoColor=white)](https://numpy.org/)
[![pystac-client](https://img.shields.io/badge/pystac--client-STAC_v1-00A88A?style=flat-square)](https://pystac-client.readthedocs.io/)

[Architecture](#-system-architecture) • [Dual-Sensor Pipelines](#-dual-sensor-pipelines) • [Decision Logic](#-decision-logic--change-detection) • [Formulas](#-mathematical-models--thresholds) • [Project Structure](#-project-structure) • [Quickstart](#-quickstart)

</div>

---

## 🎯 Overview & Problem Statement

Monitoring rapid urbanization requires distinguishing **true built-up structures** from spectrally similar **bare soil**, while avoiding **cloud cover** artifacts and massive local raster downloads.

**SAR & AMCBI Urban Expansion Detector** solves this with a dual-sensor, in-memory pipeline:
- **All-Weather Radar Option (Sentinel-1 GRD):** Uses `VV` and `VH` dual-polarization backscatter to isolate building **double-bounce corner reflections** — operating day or night through dense cloud cover.
- **Multispectral Optical Option (Sentinel-2 L2A):** Implements the **Advanced Multispectral Constraint-based Built-up Index ($\text{AMCBI}^*$)** paired with a bare-soil decorrelation constraint ($k = \text{Blue}/\text{SWIR1} \ge 0.6$) and **Scene Classification Layer (SCL)** cloud masking.
- **Windowed COG Streaming:** Reads only the user-defined bounding box directly from AWS S3 Cloud-Optimized GeoTIFFs via `rasterio` — no API keys or full-tile downloads required.

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    subgraph UI["🖥️ Streamlit UI & Controls (app.py)"]
        ROI["📍 ROI Inputs<br/>Lat, Lon, Radius (1–25 km)"]
        DATES["📅 Time Periods<br/>T₁ Baseline · T₂ Current"]
        MODE["📡 Sensor Mode<br/>Sentinel-1 SAR | Sentinel-2 Optical"]
    end

    subgraph VAL["🛡️ Validation & Geofencing (validation.py)"]
        VBOX["bbox_from_center()<br/>validate_bbox() ≤ 0.5°/side"]
        VDATE["validate_dates()<br/>≥ 2017-01-01 · T₁ < T₂"]
    end

    subgraph STAC["☁️ Element 84 Earth Search v1 (STAC + COG)"]
        S1["⚡ sar_engine.py<br/>sentinel-1-grd · VV + VH<br/>Fractional BBox + zoom()"]
        S2["🧮 stac_client.py<br/>sentinel-2-l2a · B02,B04,B08,B11,SCL<br/>20m Grid Resampling"]
    end

    subgraph PROC["⚙️ Mask Generation"]
        M1["dB Conversion (10·log₁₀)<br/>VV ≥ -10 dB & VV-VH ≥ +3 dB"]
        M2["preprocessing.py: SCL {4,5,6,7}<br/>amcbi.py: AMCBI* > 0 & k ≥ 0.6"]
    end

    subgraph OUT["🗺️ Change Detection & Folium (visualization.py)"]
        DIFF["detect_expansion(T₁, T₂)<br/>+1 Expansion · 0 Same · -1 Demolished"]
        AREA["calculate_area_km2()<br/>20m GSD Area Stats"]
        MAP["Folium Map + PNG Overlays<br/>T₁ Blue · T₂ Amber · Expansion Green/Red"]
    end

    ROI & DATES & MODE --> VAL
    VAL -->|"SAR Mode"| S1 --> M1 --> DIFF
    VAL -->|"Optical Mode"| S2 --> M2 --> DIFF
    DIFF --> AREA --> MAP
```

---

## ✨ Dual-Sensor Pipelines

<table>
<tr>
<td width="50%" valign="top">

### ⚡ Sentinel-1 SAR (Radar) — `engine/sar_engine.py`
- **Catalog:** `sentinel-1-grd` via Element 84 STAC (`±date_window` days, closest timestamp to target date).
- **Windowed Streaming:** Streams `VV` and `VH` COGs with `AWS_NO_SIGN_REQUEST="YES"`, falling back to fractional bounding-box indexing when `src.crs` is `None`.
- **Grid Alignment:** Aligns `VH` to `VV` dimensions via `scipy.ndimage.zoom`.
- **dB Normalization:** Automatically detects uncalibrated integer DN (`mean > 1.0` $\rightarrow$ `/ 1000.0`) before computing $10 \cdot \log_{10}(\text{intensity})$.
- **Tunable Thresholds:** Sidebar sliders for `VV Backscatter (dB)` and `VV/VH Cross-Pol Difference (dB)`.

</td>
<td width="50%" valign="top">

### 🧮 Sentinel-2 Optical (AMCBI) — `engine/stac_client.py` & `amcbi.py`
- **Catalog:** `sentinel-2-l2a` filtered by `eo:cloud_cover < max_cloud_cover`, selecting the lowest-cloud scene.
- **Band Streaming:** Streams `B02` (Blue, 10m), `B04` (Red, 10m), `B08` (NIR, 10m), `B11` (SWIR1, 20m), and `SCL` (20m), resampling 10m bands to match the 20m grid.
- **SCL Cloud Masking:** `engine/preprocessing.py` retains only valid surface classes `{4: Vegetation, 5: Not Vegetated, 6: Water, 7: Unclassified}` and zeroes out clouds, shadows, snow, and defective pixels.
- **Zero-Threshold Bare Soil Removal:** `k = Blue / SWIR1 >= 0.6` eliminates bare soil false positives.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🏗️ Temporal Change Detection — `engine/amcbi.py`
- **Cross-Tile Alignment:** `detect_expansion()` crops $T_1$ and $T_2$ masks to their minimum common dimensions (`min_rows`, `min_cols`) to handle differing UTM tile boundaries.
- **3-Class Change Matrix:** Computes `T2.astype(int8) - T1.astype(int8)` yielding `+1` (New Expansion), `0` (Unchanged), and `-1` (Contraction/Demolition).
- **Area Quantification:** `calculate_area_km2()` converts pixel counts to $\text{km}^2$ at 20m ground sampling distance.

</td>
<td width="50%" valign="top">

### 🗺️ Interactive Dashboard — `app.py` & `visualization.py`
- **Multi-Basemap Folium Map:** Switch between `CartoDB dark_matter`, `CartoDB positron`, and `Esri World Imagery` satellite tiles.
- **Transparent PNG Overlays:** Renders base64-encoded RGBA overlays for **🔵 $T_1$ Built-up** (`#64B5F6`), **🟠 $T_2$ Built-up** (`#FFA726`), and **🏗️ Urban Expansion** (`#00FF88` / `#FF4444`).
- **Executive Telemetry:** Dark-themed HTML stat cards, percentage growth indicator, scene IDs, and live progress bar.

</td>
</tr>
</table>

---

## 🔀 Decision Logic & Change Detection

```mermaid
flowchart TD
    PIXEL["📍 Pixel at (row, col)"] --> MODE{"Selected Sensor?"}

    MODE -->|"Sentinel-1 SAR"| SAR1{"VV_dB ≥ -10.0 dB?"}
    SAR1 -->|"No (Water / Smooth)"| NON["⬛ Non-Built-up (0)"]
    SAR1 -->|"Yes"| SAR2{"VV_dB − VH_dB ≥ +3.0 dB?"}
    SAR2 -->|"No (Vegetation / Volume)"| NON
    SAR2 -->|"Yes (Double-Bounce)"| BUILT["🟩 Built-up (1)"]

    MODE -->|"Sentinel-2 Optical"| SCL{"SCL ∈ {4, 5, 6, 7}?"}
    SCL -->|"No (Cloud / Shadow / Snow)"| NON
    SCL -->|"Yes"| AMC{"AMCBI* > 0?"}
    AMC -->|"No (Veg / Water)"| NON
    AMC -->|"Yes"| KVAL{"k = Blue / SWIR1 ≥ 0.6?"}
    KVAL -->|"No (Bare Soil)"| NON
    KVAL -->|"Yes"| BUILT

    BUILT --> COMP["Δ = Mask(T₂) − Mask(T₁)"]
    NON --> COMP
    COMP -->|"+1"| EXP["🟢 New Urban Expansion"]
    COMP -->|"0"| SAME["⬜ Unchanged"]
    COMP -->|"-1"| DEM["🔴 Demolished / Contracted"]
```

---

## 🧮 Mathematical Models & Thresholds

| Pipeline | Metric / Rule | Formula / Condition | Default | Purpose |
| :--- | :--- | :--- | :---: | :--- |
| **Sentinel-1 SAR** | **Backscatter (dB)** | $\sigma^\circ_{\text{dB}} = 10 \cdot \log_{10}(\text{intensity})$ | — | Compresses radar dynamic range to dB scale |
| **Sentinel-1 SAR** | **Corner Reflector Rule** | $VV_{\text{dB}} \ge \theta_{VV}$ | `-10.0 dB` | Isolates strong double-bounce returns from buildings |
| **Sentinel-1 SAR** | **Cross-Pol Difference** | $(VV_{\text{dB}} - VH_{\text{dB}}) \ge \theta_{\text{diff}}$ | `+3.0 dB` | Rejects vegetation volume scattering & bare rock |
| **Sentinel-2** | **Spectral Index** | $\text{AMCBI}^* = \frac{(\text{SWIR1} + \text{Red}) - (\text{NIR} + \text{Blue})}{(\text{SWIR1} + \text{Red}) + (\text{NIR} + \text{Blue})}$ | `> 0` | Maximizes contrast between built-up and background |
| **Sentinel-2** | **Bare-Soil Constraint** | $k = \frac{\text{Blue}}{\text{SWIR1}}$ | `≥ 0.6` | Eliminates bare soil false positives |
| **Shared** | **Expansion Matrix** | $\Delta = \text{Mask}_{T_2} - \text{Mask}_{T_1}$ | `∈ {-1, 0, +1}` | Isolates newly built (`+1`) vs. demolished (`-1`) pixels |
| **Shared** | **Area ($\text{km}^2$)** | $\text{Area} = \frac{\text{count}(\text{mask} > 0) \times \text{GSD}^2}{10^6}$ | `GSD = 20m` | Quantifies built-up & expansion footprint |

---

## 🛡️ Geofencing & Security

Implemented in [`engine/validation.py`](engine/validation.py) and documented in [`THREAT_MODEL.md`](THREAT_MODEL.md):

| Guardrail | Enforcement | Value / Rule |
| :--- | :--- | :--- |
| **Spatial Geofence** | `validate_bbox()` | Max `0.5°` per side (~50×50 km); UI radius slider `1–25 km` |
| **Coordinate Bounds** | `validate_bbox()` | Longitude `[-180, 180]`, Latitude `[-90, 90]`, `min < max` |
| **Temporal Bounds** | `validate_dates()` | $T_1 \ge \text{2017-01-01}$, $T_1 < T_2 \le \text{today}$ |
| **Cloud Clamping** | `sanitize_cloud_cover()` | Clamped integer `[0, 100]` |
| **Resilience** | `stac_client.py` / `sar_engine.py` | 3 retries with exponential backoff (`2s → 4s → 8s`) |
| **Server Hardening** | `.streamlit/config.toml` | `headless = true`, `enableXsrfProtection = true`, telemetry off |

---

## 📁 Project Structure

```text
sar-amcbi-urban-monitor/
├── app.py                      # Streamlit dashboard, sidebar controls, and pipeline runner
├── requirements.txt            # Python package dependencies
├── .gitignore                  # Excludes __pycache__, venvs, IDE files, and .env secrets
├── .streamlit/
│   └── config.toml             # Dark theme (#00D4AA accent) & XSRF-protected server config
├── engine/
│   ├── __init__.py             # Public package exports
│   ├── sar_engine.py           # Sentinel-1 GRD STAC query, VV/VH COG streaming, dB & dual-pol masks
│   ├── stac_client.py          # Sentinel-2 L2A STAC query & windowed COG band streaming
│   ├── preprocessing.py        # SCL cloud masking ({4,5,6,7}) & 2D array shape/zero validation
│   ├── amcbi.py                # AMCBI*, constraint k, built-up mask, expansion & km² area calc
│   ├── validation.py           # Geofencing (0.5° max), date validation, bbox_from_center()
│   └── visualization.py        # Folium RGBA ImageOverlays, HTML stat cards & legend
├── ARCHITECTURE.md             # System architecture & 5-stage data flow
├── PRD.md                      # Product Requirements Document
├── DATA_MODEL.md               # GeospatialQuery, STAC_Asset_Metadata & AnalysisResult schemas
├── THREAT_MODEL.md             # STRIDE security & DoS mitigation analysis
├── explain.md                  # Deep-dive technical walkthrough of the SAR engine
├── explain.html                # Styled HTML version of the SAR walkthrough
└── prototype_explanation.md    # Prototype notes & design rationale
```

---

## 🚀 Quickstart

### 1. Clone & Set Up Environment

```bash
git clone https://github.com/RiyanRajak25/sar-amcbi-urban-monitor.git
cd sar-amcbi-urban-monitor

python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
pip install scipy   # Required by scipy.ndimage.zoom for band/polarization alignment
```

### 2. Launch the Application

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser.

### 3. Run an Analysis

1. Set **Center Latitude / Longitude** (defaults to Jaipur, India: `26.9124°N, 75.7873°E`) and **Analysis Radius** (`1–25 km`).
2. Select **$T_1$ (Baseline Date)** and **$T_2$ (Current Date)**.
3. Choose **Sentinel-1 SAR (Radar)** or **Sentinel-2 Optical (AMCBI)** and tune thresholds or cloud filter.
4. Click **🚀 Run Analysis** and toggle the resulting map layers (`T₁ Built-up`, `T₂ Built-up`, `Urban Expansion`).

---

<div align="center">

**Built by Hariom (`RiyanRajak25`)** • Data powered by **Copernicus Sentinel-1 & Sentinel-2** via **Element 84 Earth Search STAC**

</div>
