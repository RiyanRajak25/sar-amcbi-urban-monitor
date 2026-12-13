# 🛰️ Urban Expansion Detector (Sentinel-1 SAR & Sentinel-2 AMCBI)

A cloud-native geospatial web application built with **Streamlit** and **Folium** that detects, maps, and quantifies urban built-up expansion between two time periods ($T_1$ and $T_2$). It streams satellite imagery on demand from public **STAC** catalogs—eliminating local bulk downloads—and supports both **all-weather Sentinel-1 SAR radar** and **Sentinel-2 multispectral AMCBI** analysis.

---

## ✨ Key Features

- **Dual-Sensor Detection Pipelines**
  - **Sentinel-1 SAR (Radar):** Uses dual-polarization (`VV` and `VH`) C-band Ground Range Detected (GRD) backscatter to detect building double-bounce corner reflections. Operates day/night and penetrates cloud cover.
  - **Sentinel-2 Optical (AMCBI):** Implements the **Advanced Multispectral Constraint-based Built-up Index** ($\text{AMCBI}^*$) with bare-soil decorrelation ($k = \text{Blue}/\text{SWIR1}$) and **Scene Classification Layer (SCL)** cloud masking.
- **Cloud-Native COG Streaming:** Queries the free, public [Element 84 Earth Search v1](https://earth-search.aws.element84.com/v1) STAC API and streams only the bounding-box window of required bands into memory via `rasterio` (no API key required).
- **Change Detection & Area Quantification:** Computes $T_2 - T_1$ built-up masks to isolate new urban expansion (`+1`), unchanged areas (`0`), and contraction/demolition (`-1`), reporting areas in $\text{km}^2$ and percentage change.
- **Interactive Geospatial Dashboard:** Renders Folium maps with Dark Mode, Light Mode, and Esri World Imagery basemaps, toggleable $T_1$ / $T_2$ / Expansion overlays, scene metadata, and dark-themed metric cards.
- **Built-in Geofencing & Input Validation:** Enforces bounding-box size limits ($\le 0.5^\circ$ per side, UI radius $1\text{–}25\text{ km}$), date range checks ($\ge \text{2017-01-01}$, $T_1 < T_2 \le \text{today}$), and retry logic with exponential backoff for STAC/COG requests.

---

## 🧮 Methodology

### 1. Sentinel-1 SAR (Dual-Polarization Backscatter)

1. Queries `sentinel-1-grd` scenes within `±date_window` days of $T_1$ and $T_2$, selecting the scene closest in time.
2. Streams `VV` and `VH` polarization bands for the ROI (with fractional bounding-box windowing fallback when `src.crs` is `None` and `scipy.ndimage.zoom` shape alignment).
3. Converts linear intensity to decibels:
   $$\sigma^\circ_{\text{dB}} = 10 \cdot \log_{10}(\text{intensity})$$
   *(Automatically normalizes uncalibrated integer Digital Numbers if $\text{mean}(\text{intensity}) > 1.0$.)*
4. Classifies a pixel as **built-up** when both conditions hold (tunable via sidebar sliders):
   - $VV_{\text{dB}} \ge -10.0\text{ dB}$ (strong double-bounce corner reflector return)
   - $(VV_{\text{dB}} - VH_{\text{dB}}) \ge +3.0\text{ dB}$ (separates buildings from vegetation volume scattering)

### 2. Sentinel-2 Optical (AMCBI)

1. Queries `sentinel-2-l2a` scenes filtered by `eo:cloud_cover < max_cloud_cover`, selecting the lowest-cloud scene.
2. Streams `B02` (Blue, 10m), `B04` (Red, 10m), `B08` (NIR, 10m), `B11` (SWIR1, 20m), and `SCL` (20m), resampling 10m bands to align with the 20m grid.
3. Masks out clouds, cloud shadows, snow/ice, and invalid pixels by retaining only valid SCL classes `{4, 5, 6, 7}` (vegetation, not-vegetated/bare soil, water, unclassified).
4. Computes the spectral index and bare-soil constraint:
   $$\text{AMCBI}^* = \frac{(\text{SWIR1} + \text{Red}) - (\text{NIR} + \text{Blue})}{(\text{SWIR1} + \text{Red}) + (\text{NIR} + \text{Blue})}, \qquad k = \frac{\text{Blue}}{\text{SWIR1}}$$
5. Classifies a pixel as **built-up** if and only if $\text{AMCBI}^* > 0$ **and** $k \ge 0.6$.

### 3. Temporal Change Detection

$$\Delta = \text{Mask}_{T_2} - \text{Mask}_{T_1} \in \{-1, 0, +1\}$$

- `+1` → New built-up area (urban expansion)
- `0` → Unchanged
- `-1` → Demolished / contracted built-up area

---

## 🏗️ Project Structure

```text
.
├── app.py                      # Streamlit dashboard, sidebar controls, and pipeline orchestration
├── requirements.txt            # Python dependencies
├── .streamlit/
│   └── config.toml             # Dark theme & server settings
├── engine/
│   ├── __init__.py             # Package exports
│   ├── sar_engine.py           # Sentinel-1 GRD STAC query, VV/VH streaming, dB & dual-pol masking
│   ├── stac_client.py          # Sentinel-2 L2A STAC query & windowed COG band streaming
│   ├── preprocessing.py        # SCL cloud masking & band array validation
│   ├── amcbi.py                # AMCBI*, constraint k, built-up mask, expansion & area calculation
│   ├── validation.py           # Geofencing (max 0.5°), date validation, bbox_from_center
│   └── visualization.py        # Folium PNG overlays, stat cards HTML, and map legend
├── PRD.md                      # Product Requirements Document
├── ARCHITECTURE.md             # System architecture & pipeline design
├── DATA_MODEL.md               # Data schemas & entity definitions
├── THREAT_MODEL.md             # STRIDE security & geofencing threat model
├── explain.md                  # Detailed technical walkthrough of the SAR engine
├── explain.html                # HTML version of the SAR engine walkthrough
└── prototype_explanation.md    # Prototype explanation notes
```

---

## 🚀 Getting Started

### Prerequisites

- Python **3.10+**
- Internet access (to query the Element 84 Earth Search STAC API and stream AWS S3 COGs)

### Installation

```bash
# Clone the repository
git clone https://github.com/<your-username>/<your-repo-name>.git
cd <your-repo-name>

# Create and activate a virtual environment (recommended)
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

> **Note:** Both `engine/sar_engine.py` and `engine/stac_client.py` use `scipy.ndimage.zoom` for band shape alignment. If `scipy` is not already installed as a transitive dependency in your environment, install it with `pip install scipy`.

### Running the App

```bash
streamlit run app.py
```

Then open the local URL shown in your terminal (typically `http://localhost:8501`).

---

## 🧭 Usage

1. **Region of Interest:** Enter a **Center Latitude**, **Center Longitude** (defaults to Jaipur, India: `26.9124°N, 75.7873°E`), and **Analysis Radius** (`1–25 km`).
2. **Time Periods:** Choose **$T_1$ (Baseline Date)** and **$T_2$ (Current Date)** (supported from `2017-01-01` to today).
3. **Satellite Data Source:** Select either **Sentinel-1 SAR (Radar)** or **Sentinel-2 Optical (AMCBI)**.
4. **Thresholds & Search Window:**
   - For **SAR**: adjust `VV Backscatter Threshold (dB)` (default `-10.0 dB`) and `VV/VH Cross-Pol Difference (dB)` (default `+3.0 dB`).
   - For **Optical**: adjust `Max Cloud Cover (%)` (default `15%`).
   - Adjust `Search Window (± days)` (default `45 days`).
5. Click **🚀 Run Analysis** to stream the scenes, compute built-up masks, and inspect the interactive map layers and expansion statistics.

---

## 🛠️ Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend / UI** | Streamlit, Folium, `streamlit-folium` |
| **STAC & Raster I/O** | `pystac-client`, `rasterio`, `rioxarray`, `xarray` |
| **Numerical & Geospatial** | `numpy`, `scipy`, `shapely`, `matplotlib` |
| **Data Source** | Element 84 Earth Search v1 (`sentinel-1-grd`, `sentinel-2-l2a`) |

---

## 📄 Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — Component stack and data flow
- [`PRD.md`](PRD.md) — Product requirements and AMCBI specification
- [`DATA_MODEL.md`](DATA_MODEL.md) — Core geospatial entities and schemas
- [`THREAT_MODEL.md`](THREAT_MODEL.md) — STRIDE security analysis and geofencing rationale
- [`explain.md`](explain.md) — Deep dive into the Sentinel-1 SAR backscatter pipeline
