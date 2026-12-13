"""
AMCBI Urban Expansion Detector — Main Application

A Streamlit + Folium web application that detects and quantifies
urban expansion between two time periods using the Advanced
Multispectral Constraint-based Built-up Index (AMCBI) on
Sentinel-2 satellite imagery.

Usage:
    streamlit run app.py
"""

import logging
from datetime import date, timedelta

import streamlit as st
import folium
from streamlit_folium import st_folium

from engine.amcbi import (
    compute_amcbi_star,
    compute_constraint_k,
    generate_builtup_mask,
    detect_expansion,
    calculate_area_km2,
)
from engine.sar_engine import (
    query_sentinel1,
    load_sar_bands,
    generate_sar_builtup_mask,
)
from engine.preprocessing import apply_scl_mask, validate_bands
from engine.stac_client import query_sentinel2, load_bands
from engine.validation import validate_bbox, validate_dates, sanitize_cloud_cover, bbox_from_center
from engine.visualization import (
    mask_to_image_overlay,
    create_expansion_overlay,
    create_stats_html,
    create_legend_html,
)

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger(__name__)

# ─── Page Configuration ───────────────────────────────────────────────
st.set_page_config(
    page_title="AMCBI Urban Expansion Detector",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Custom CSS ───────────────────────────────────────────────────────
st.markdown("""
<style>
    /* Import Google Font */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

    /* Global font */
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    /* Hero header */
    .hero-header {
        background: linear-gradient(135deg, #0a0f1a 0%, #1a1040 40%, #0d2137 100%);
        border: 1px solid #2a2f4f;
        border-radius: 20px;
        padding: 32px 40px;
        margin-bottom: 24px;
        position: relative;
        overflow: hidden;
    }
    .hero-header::before {
        content: '';
        position: absolute;
        top: -50%;
        right: -10%;
        width: 300px;
        height: 300px;
        background: radial-gradient(circle, #00D4AA22 0%, transparent 70%);
        pointer-events: none;
    }
    .hero-title {
        font-size: 28px;
        font-weight: 800;
        background: linear-gradient(135deg, #00D4AA, #64B5F6);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0 0 4px 0;
        letter-spacing: -0.5px;
    }
    .hero-subtitle {
        color: #8892a4;
        font-size: 14px;
        font-weight: 400;
        margin: 0;
    }

    /* Sidebar styling */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0e1117 0%, #151b28 100%);
    }
    [data-testid="stSidebar"] .stMarkdown h3 {
        color: #00D4AA;
        font-size: 13px;
        text-transform: uppercase;
        letter-spacing: 1.5px;
        margin-top: 24px;
    }

    /* Metric cards override */
    [data-testid="stMetric"] {
        background: linear-gradient(135deg, #1a1f2e 0%, #252b3d 100%);
        border: 1px solid #333a4f;
        border-radius: 12px;
        padding: 16px;
    }

    /* Button styling */
    .stButton > button {
        background: linear-gradient(135deg, #00D4AA 0%, #00A88A 100%);
        color: #0E1117;
        font-weight: 700;
        font-size: 15px;
        border: none;
        border-radius: 12px;
        padding: 12px 24px;
        width: 100%;
        transition: all 0.3s ease;
        letter-spacing: 0.5px;
    }
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 25px #00D4AA44;
    }

    /* Status containers */
    .status-box {
        background: #1a1f2e;
        border: 1px solid #333a4f;
        border-radius: 12px;
        padding: 16px;
        margin: 8px 0;
    }
    .status-box.success { border-color: #00FF88; }
    .status-box.error   { border-color: #FF4444; }
    .status-box.info    { border-color: #64B5F6; }

    /* Map container */
    .map-container {
        border-radius: 16px;
        overflow: hidden;
        border: 1px solid #333a4f;
    }

    /* Footer */
    .footer {
        text-align: center;
        color: #555;
        font-size: 12px;
        margin-top: 40px;
        padding: 16px;
        border-top: 1px solid #222;
    }

    /* Hide Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
</style>
""", unsafe_allow_html=True)


# ─── Hero Header ──────────────────────────────────────────────────────
st.html("""
<div class="hero-header">
    <p class="hero-title">🛰️ AMCBI Urban Expansion Detector</p>
    <p class="hero-subtitle">
        Advanced Multispectral Constraint-based Built-up Index &nbsp;•&nbsp;
        Sentinel-2 Level-2A &nbsp;•&nbsp; Cloud-native Processing
    </p>
</div>
""")


# ─── Session State Initialization ─────────────────────────────────────
if "analysis_complete" not in st.session_state:
    st.session_state.analysis_complete = False
if "results" not in st.session_state:
    st.session_state.results = None


# ─── Sidebar Controls ────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 📍 Region of Interest")

    # Default: Jaipur, India (good urban expansion demo area)
    center_lat = st.number_input(
        "Center Latitude",
        min_value=-90.0,
        max_value=90.0,
        value=26.9124,
        step=0.01,
        format="%.4f",
        help="Latitude of the center point for analysis",
    )
    center_lon = st.number_input(
        "Center Longitude",
        min_value=-180.0,
        max_value=180.0,
        value=75.7873,
        step=0.01,
        format="%.4f",
        help="Longitude of the center point for analysis",
    )
    radius_km = st.slider(
        "Analysis Radius (km)",
        min_value=1,
        max_value=25,
        value=8,
        step=1,
        help="Half-side length of the bounding box. Max 25 km (geofence limit).",
    )

    st.markdown("---")
    st.markdown("### 📅 Time Periods")

    t1_date = st.date_input(
        "T₁ — Baseline Date",
        value=date(2019, 1, 15),
        min_value=date(2017, 1, 1),
        max_value=date.today() - timedelta(days=365),
        help="The earlier date for comparison",
    )
    t2_date = st.date_input(
        "T₂ — Current Date",
        value=date(2024, 1, 15),
        min_value=date(2017, 6, 1),
        max_value=date.today(),
        help="The later date for comparison",
    )

    st.markdown("---")
    st.markdown("### 📡 Satellite Data Source")

    sensor_mode = st.radio(
        "Select Sensor & Method",
        ["Sentinel-1 SAR (Radar)", "Sentinel-2 Optical (AMCBI)"],
        index=0,
        help="Sentinel-1 SAR operates day/night and penetrates clouds using dual-pol radar backscatter. Sentinel-2 uses optical AMCBI multispectral index.",
    )

    st.markdown("---")
    if sensor_mode == "Sentinel-1 SAR (Radar)":
        st.markdown("### ⚡ SAR Radar Thresholds")
        vv_threshold = st.slider(
            "VV Backscatter Threshold (dB)",
            min_value=-25.0,
            max_value=-2.0,
            value=-10.0,
            step=0.5,
            help="Minimum VV backscatter in dB for urban corner reflectors (buildings).",
        )
        ratio_threshold = st.slider(
            "VV/VH Cross-Pol Difference (dB)",
            min_value=0.0,
            max_value=10.0,
            value=3.0,
            step=0.5,
            help="Minimum difference (VV_dB - VH_dB) isolating building double-bounce from volume scattering.",
        )
        max_cloud = 100  # SAR penetrates clouds
    else:
        st.markdown("### ☁️ Quality Filters")
        max_cloud = st.slider(
            "Max Cloud Cover (%)",
            min_value=0,
            max_value=50,
            value=15,
            step=5,
            help="Scenes with cloud cover above this will be excluded",
        )

    date_window = st.slider(
        "Search Window (± days)",
        min_value=15,
        max_value=120,
        value=45,
        step=15,
        help="How far before/after target date to search scenes",
    )

    st.markdown("---")

    analyze_button = st.button("🚀 Run Analysis", use_container_width=True)

    st.markdown("---")
    st.html(
        '<div style="text-align:center; color:#555; font-size:11px;">'
        "AMCBI Urban Expansion Detector v1.0<br>"
        "by Hariom • August 2026"
        "</div>"
    )


# ─── Main Content Area ───────────────────────────────────────────────
col_map, col_info = st.columns([3, 1])

with col_info:
    st.markdown("#### 📊 How it works")
    with st.expander("🧮 AMCBI Algorithm", expanded=False):
        st.markdown("""
        The **AMCBI*** index separates built-up areas from background:

        ```
        AMCBI* = (SWIR1 + Red) - (NIR + Blue)
                 ─────────────────────────────
                 (SWIR1 + Red) + (NIR + Blue)
        ```

        A constraint parameter **k = Blue / SWIR1** eliminates
        bare soil false positives. A pixel is classified as
        **built-up** only if:
        - AMCBI* > 0
        - k ≥ 0.6
        """)

    with st.expander("🛰️ Data Source", expanded=False):
        st.markdown("""
        Uses **Sentinel-2 Level-2A** imagery via the
        [Element 84 Earth Search](https://earth-search.aws.element84.com/v1) STAC API.

        **Bands used:**
        | Band | Name | Resolution |
        |------|------|------------|
        | B02  | Blue | 10m |
        | B04  | Red  | 10m |
        | B08  | NIR  | 10m |
        | B11  | SWIR1| 20m |
        | SCL  | Scene Class | 20m |
        """)

    with st.expander("⚙️ Processing Steps", expanded=False):
        st.markdown("""
        1. **Query** STAC catalog for best scenes
        2. **Stream** spectral bands into memory
        3. **Mask** clouds via SCL layer
        4. **Compute** AMCBI* index + constraint k
        5. **Generate** binary built-up masks
        6. **Subtract** T₁ from T₂ for expansion
        7. **Render** results on interactive map
        """)

    # Current parameters display
    bbox = bbox_from_center(center_lat, center_lon, radius_km)
    st.markdown("#### 🎯 Current Parameters")
    st.code(
        f"Center:  {center_lat:.4f}°N, {center_lon:.4f}°E\n"
        f"Radius:  {radius_km} km\n"
        f"BBox:    [{bbox[0]:.4f}, {bbox[1]:.4f},\n"
        f"          {bbox[2]:.4f}, {bbox[3]:.4f}]\n"
        f"T₁:     {t1_date}\n"
        f"T₂:     {t2_date}\n"
        f"Cloud:   ≤{max_cloud}%",
        language=None,
    )


# ─── Map Display ──────────────────────────────────────────────────────
with col_map:
    # Build base map
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=11,
        tiles="CartoDB dark_matter",
        control_scale=True,
    )

    # Add alternative tile layers
    folium.TileLayer("CartoDB positron", name="Light Mode").add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery",
        name="🛰️ Satellite",
    ).add_to(m)

    # Draw the bounding box on the map
    bbox_coords = [
        [bbox[1], bbox[0]],  # SW
        [bbox[3], bbox[0]],  # NW
        [bbox[3], bbox[2]],  # NE
        [bbox[1], bbox[2]],  # SE
        [bbox[1], bbox[0]],  # close polygon
    ]
    folium.PolyLine(
        bbox_coords,
        color="#00D4AA",
        weight=2,
        opacity=0.8,
        dash_array="8",
        tooltip="Analysis Region",
    ).add_to(m)

    # Add center marker
    folium.CircleMarker(
        location=[center_lat, center_lon],
        radius=5,
        color="#00D4AA",
        fill=True,
        fill_color="#00D4AA",
        fill_opacity=0.8,
        tooltip=f"Center: {center_lat:.4f}, {center_lon:.4f}",
    ).add_to(m)

    # ─── Analysis Execution ───────────────────────────────────────────
    if analyze_button:
        # Step 0: Validate inputs
        bbox = bbox_from_center(center_lat, center_lon, radius_km)
        bbox_valid, bbox_msg = validate_bbox(bbox)
        dates_valid, dates_msg = validate_dates(t1_date, t2_date)

        if not bbox_valid:
            st.error(f"❌ Invalid region: {bbox_msg}")
        elif not dates_valid:
            st.error(f"❌ Invalid dates: {dates_msg}")
        else:
            progress = st.progress(0, text="Initializing analysis pipeline...")

            try:
                if sensor_mode == "Sentinel-1 SAR (Radar)":
                    # ── Step 1: Query T₁ SAR scene ────────────────────
                    progress.progress(10, text="🔍 Searching for T₁ Sentinel-1 SAR scene...")
                    item_t1 = query_sentinel1(bbox, t1_date, date_window)
                    if item_t1 is None:
                        st.error(f"❌ No Sentinel-1 SAR scene found for T₁ ({t1_date}) within ±{date_window} days.")
                        st.stop()
                    st.info(f"✅ T₁ SAR scene: **{item_t1.id}**")

                    # ── Step 2: Query T₂ SAR scene ────────────────────
                    progress.progress(25, text="🔍 Searching for T₂ Sentinel-1 SAR scene...")
                    item_t2 = query_sentinel1(bbox, t2_date, date_window)
                    if item_t2 is None:
                        st.error(f"❌ No Sentinel-1 SAR scene found for T₂ ({t2_date}) within ±{date_window} days.")
                        st.stop()
                    st.info(f"✅ T₂ SAR scene: **{item_t2.id}**")

                    # ── Step 3: Load T₁ SAR bands ─────────────────────
                    progress.progress(40, text="📡 Streaming T₁ VV/VH SAR backscatter...")
                    bands_t1 = load_sar_bands(item_t1, bbox)

                    # ── Step 4: Load T₂ SAR bands ─────────────────────
                    progress.progress(55, text="📡 Streaming T₂ VV/VH SAR backscatter...")
                    bands_t2 = load_sar_bands(item_t2, bbox)

                    # ── Step 5: Compute SAR built-up masks ───────────
                    progress.progress(70, text="⚡ Applying dual-pol SAR backscatter thresholding...")
                    mask_t1 = generate_sar_builtup_mask(bands_t1["vv"], bands_t1["vh"], vv_threshold, ratio_threshold)
                    mask_t2 = generate_sar_builtup_mask(bands_t2["vv"], bands_t2["vh"], vv_threshold, ratio_threshold)

                else:
                    # ── Sentinel-2 Optical (AMCBI) Pipeline ───────────
                    cloud_cover = sanitize_cloud_cover(max_cloud)

                    progress.progress(5, text="🔍 Searching for T₁ Sentinel-2 scene...")
                    item_t1 = query_sentinel2(bbox, t1_date, cloud_cover, date_window)
                    if item_t1 is None:
                        st.error(
                            f"❌ No cloud-free Sentinel-2 scene found for T₁ ({t1_date}) "
                            f"within ±{date_window} days. Try increasing search window or cloud cover."
                        )
                        st.stop()
                    t1_cloud = item_t1.properties.get("eo:cloud_cover", "?")
                    st.info(f"✅ T₁ scene: **{item_t1.id}** (cloud cover: {t1_cloud}%)")

                    progress.progress(15, text="🔍 Searching for T₂ Sentinel-2 scene...")
                    item_t2 = query_sentinel2(bbox, t2_date, cloud_cover, date_window)
                    if item_t2 is None:
                        st.error(
                            f"❌ No cloud-free Sentinel-2 scene found for T₂ ({t2_date}) "
                            f"within ±{date_window} days. Try increasing search window or cloud cover."
                        )
                        st.stop()
                    t2_cloud = item_t2.properties.get("eo:cloud_cover", "?")
                    st.info(f"✅ T₂ scene: **{item_t2.id}** (cloud cover: {t2_cloud}%)")

                    progress.progress(25, text="📡 Streaming T₁ spectral bands...")
                    bands_t1 = load_bands(item_t1, bbox)

                    progress.progress(40, text="📡 Streaming T₂ spectral bands...")
                    bands_t2 = load_bands(item_t2, bbox)

                    progress.progress(55, text="☁️ Applying cloud masks (SCL)...")
                    for period_bands in [bands_t1, bands_t2]:
                        scl = period_bands["scl"]
                        for band_key in ["blue", "red", "nir", "swir1"]:
                            period_bands[band_key] = apply_scl_mask(period_bands[band_key], scl)

                    validate_bands(bands_t1["blue"], bands_t1["red"], bands_t1["nir"], bands_t1["swir1"])
                    validate_bands(bands_t2["blue"], bands_t2["red"], bands_t2["nir"], bands_t2["swir1"])

                    progress.progress(65, text="🧮 Computing AMCBI* index for T₁...")
                    amcbi_t1 = compute_amcbi_star(bands_t1["swir1"], bands_t1["red"], bands_t1["nir"], bands_t1["blue"])
                    k_t1 = compute_constraint_k(bands_t1["blue"], bands_t1["swir1"])
                    mask_t1 = generate_builtup_mask(amcbi_t1, k_t1)

                    progress.progress(75, text="🧮 Computing AMCBI* index for T₂...")
                    amcbi_t2 = compute_amcbi_star(bands_t2["swir1"], bands_t2["red"], bands_t2["nir"], bands_t2["blue"])
                    k_t2 = compute_constraint_k(bands_t2["blue"], bands_t2["swir1"])
                    mask_t2 = generate_builtup_mask(amcbi_t2, k_t2)

                # ── Step 6: Common Change Detection & Rendering ───────
                progress.progress(85, text="🏗️ Detecting urban expansion...")
                expansion, mask_t1, mask_t2 = detect_expansion(mask_t1, mask_t2)

                progress.progress(90, text="📐 Calculating area statistics...")
                area_t1 = calculate_area_km2(mask_t1)
                area_t2 = calculate_area_km2(mask_t2)
                area_expansion = calculate_area_km2(expansion == 1)

                progress.progress(95, text="🗺️ Rendering map overlays...")
                overlay_bounds = [[bbox[1], bbox[0]], [bbox[3], bbox[2]]]

                overlay_t1 = mask_to_image_overlay(
                    mask_t1, overlay_bounds,
                    color="#64B5F6", opacity=0.5, label="🔵 T₁ Built-up"
                )
                overlay_t2 = mask_to_image_overlay(
                    mask_t2, overlay_bounds,
                    color="#FFA726", opacity=0.5, label="🟠 T₂ Built-up"
                )
                overlay_exp = create_expansion_overlay(expansion, overlay_bounds)

                overlay_t1.add_to(m)
                overlay_t2.add_to(m)
                overlay_exp.add_to(m)

                st.session_state.analysis_complete = True
                st.session_state.results = {
                    "area_t1": area_t1,
                    "area_t2": area_t2,
                    "area_expansion": area_expansion,
                    "t1_date": str(t1_date),
                    "t2_date": str(t2_date),
                    "t1_scene": item_t1.id,
                    "t2_scene": item_t2.id,
                    "sensor_mode": sensor_mode,
                }

                progress.progress(100, text="✅ Analysis complete!")

            except Exception as e:
                logger.exception("Analysis pipeline failed")
                st.error(f"❌ Processing error: {str(e)}")
                st.info("💡 Try a different region, adjust dates, or increase the cloud cover threshold.")

    # Add layer control
    folium.LayerControl(collapsed=False).add_to(m)

    # Render map
    st.html('<div class="map-container">')
    st_folium(m, width=None, height=550, returned_objects=[])
    st.html("</div>")

    # ─── Results Display ──────────────────────────────────────────
    if st.session_state.analysis_complete and st.session_state.results:
        r = st.session_state.results

        # Statistics cards
        st.html(
            create_stats_html(
                r["area_t1"], r["area_t2"], r["area_expansion"],
                r["t1_date"], r["t2_date"],
            )
        )

        # Legend
        st.html(create_legend_html())

        # Detailed metrics in columns
        mc1, mc2, mc3 = st.columns(3)
        with mc1:
            st.metric("T₁ Scene ID", r["t1_scene"][:20] + "...")
        with mc2:
            st.metric("T₂ Scene ID", r["t2_scene"][:20] + "...")
        with mc3:
            st.metric("Net Expansion", f"{r['area_expansion']:.2f} km²")

        st.success(
            f"🎉 Analysis complete! Detected **{r['area_expansion']:.2f} km²** "
            f"of urban expansion between {r['t1_date']} and {r['t2_date']}."
        )
    else:
        # Show instructions when no analysis has been run
        st.html("""
        <div style="
            background: linear-gradient(135deg, #1a1f2e 0%, #1f2a3d 100%);
            border: 1px solid #333a4f;
            border-radius: 16px;
            padding: 32px;
            text-align: center;
            margin-top: 16px;
        ">
            <div style="font-size: 40px; margin-bottom: 12px;">🛰️</div>
            <div style="color: #aaa; font-size: 15px; line-height: 1.8;">
                Set your <strong style="color: #00D4AA;">region</strong> and
                <strong style="color: #64B5F6;">time periods</strong> in the sidebar,
                then click <strong style="color: #00D4AA;">Run Analysis</strong>
                to detect urban expansion.
            </div>
        </div>
        """)


# ─── Footer ──────────────────────────────────────────────────────────
st.html(
    '<div class="footer">'
    "AMCBI Urban Expansion Detector • Built with Streamlit + Folium • "
    "Data: Sentinel-2 L2A via Element 84 Earth Search"
    "</div>"
)
