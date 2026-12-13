# ARCHITECTURE.md

**Project Name:** AMCBI Urban Expansion Detector Prototype
**Author:** hariom
**Date:** August 2026

---

## 1. System Architecture Overview

The AMCBI Urban Expansion Detector is designed as a cloud-native, modular web application. The architecture prioritizes lightweight frontend visualization coupled with a robust, on-the-fly geospatial processing backend. By leveraging STAC (SpatioTemporal Asset Catalog) APIs, the system completely bypasses the need for local bulk storage of raw Sentinel-2 imagery, executing the advanced multispectral constraint-based logic entirely in memory.

---

## 2. Component Stack

### 2.1 User Interface & Frontend Visualization

* **Streamlit:** Acts as the primary application framework, handling the graphical user interface, state management, and parameter inputs (date selection, bounding box inputs, and cloud cover thresholds).
* **Folium:** Integrates directly with Streamlit to render interactive map layers. It handles the visualization of the base map, the ingested Sentinel-2 GeoJSON assets, and the resulting processed binary masks.

### 2.2 Backend Processing Engine

* **Python 3.10+:** The core runtime environment.
* **NumPy & Xarray:** Handles the N-dimensional array processing required to execute the spectral transformation calculations across millions of pixels simultaneously.
* **Rasterio:** Manages coordinate reference systems (CRS) and the spatial alignment of the resulting output arrays.

### 2.3 Data Ingestion Layer

* **pystac-client:** The API client responsible for querying the Sentinel-2 Level-2A STAC catalog. It constructs the spatial (bounding box) and temporal ($T_1$ and $T_2$) queries to stream only the required bands (B02, B04, B08, B11).



### 2.4 Version Control & Task Management

* **GitHub:** Central repository for version control, managing the continuous integration pipeline, and codebase tracking.
* **Todoist:** External project management integration for tracking development sprints, feature implementations, and bug fixes.

---

## 3. Data Flow & Pipeline

### Stage 1: Request Initialization

1. The user defines a spatial bounding box on the Folium map interface.
2. The user selects the baseline date ($T_1$) and current date ($T_2$).
3. Streamlit captures these inputs and passes them to the Data Ingestion Layer.

### Stage 2: Cloud-Native Retrieval

1. `pystac-client` queries the Sentinel-2 catalog for the specified bounding box and dates.
2. The application streams the underlying arrays for the Blue, Red, NIR, and SWIR1 bands directly into memory.


3. A Scene Classification Layer (SCL) mask is applied to zero out clouds, cloud shadows, and invalid pixels.

### Stage 3: AMCBI Execution Core

The processing engine calculates the built-up index on both the $T_1$ and $T_2$ arrays in parallel.

First, the spectral transformation is computed to maximize the difference between target and background features:


$$\text{AMCBI}^* = \frac{(\text{SWIR1} + \text{Red}) - (\text{NIR} + \text{Blue})}{(\text{SWIR1} + \text{Red}) + (\text{NIR} + \text{Blue})}$$

Next, the constraint parameter is calculated to isolate spectrally similar bare soil:


$$k = \frac{\text{Blue}}{\text{SWIR1}}$$

Finally, a boolean mask is generated based on the constraint-based logical elimination:

* A pixel is classified as `True` (Built-up) IF $\text{AMCBI}^* > 0$ AND $k \ge 0.6$.


* Otherwise, the pixel is classified as `False` (Non-built-up).



### Stage 4: Change Detection & Analytics

1. The engine performs a matrix subtraction: $T_2\text{ Mask} - T_1\text{ Mask}$.
2. Pixels resulting in a value of `1` are classified as "Evolving Built-up Area" (Expansion).
3. The spatial resolution (10m/20m) is used to calculate the total square kilometers of expansion.

### Stage 5: Output Rendering

1. The resulting analytical arrays are converted into rendered color maps.
2. Folium layers are updated, allowing the user to toggle between the raw $T_1$ imagery, the raw $T_2$ imagery, and the highlighted expansion zones directly within the Streamlit UI.