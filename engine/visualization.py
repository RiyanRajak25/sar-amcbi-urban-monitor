"""
Visualization Module

Converts processed AMCBI arrays into Folium-compatible image overlays
and generates styled HTML components for the Streamlit dashboard.
"""

import io
import base64

import numpy as np
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import folium


def mask_to_image_overlay(
    mask: np.ndarray,
    bounds: list[list[float]],
    color: str = "#00FF88",
    opacity: float = 0.6,
    label: str = "Built-up Area",
) -> folium.raster_layers.ImageOverlay:
    """
    Convert a binary mask to a Folium ImageOverlay.

    Creates a transparent PNG from the mask array where True pixels
    are rendered in the specified color and False pixels are transparent.

    Args:
        mask:    2D boolean/binary array.
        bounds:  [[south, west], [north, east]] geographic bounds.
        color:   Hex color for built-up pixels.
        opacity: Layer opacity (0.0 to 1.0).
        label:   Layer name shown in the layer control.

    Returns:
        A Folium ImageOverlay ready to add to a map.
    """
    # Parse hex color to RGBA
    r, g, b = mcolors.hex2color(color)

    # Create RGBA image: shape (H, W, 4)
    h, w = mask.shape
    rgba = np.zeros((h, w, 4), dtype=np.float32)

    # Set color where mask is True
    buildup_pixels = mask.astype(bool)
    rgba[buildup_pixels, 0] = r
    rgba[buildup_pixels, 1] = g
    rgba[buildup_pixels, 2] = b
    rgba[buildup_pixels, 3] = opacity

    # Convert to PNG bytes
    fig, ax = plt.subplots(figsize=(w / 100, h / 100), dpi=100)
    ax.imshow(rgba, interpolation="nearest")
    ax.axis("off")
    plt.subplots_adjust(left=0, right=1, top=1, bottom=0)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True, bbox_inches="tight", pad_inches=0, dpi=150)
    plt.close(fig)
    buf.seek(0)

    # Encode to base64 for inline embedding
    img_data = base64.b64encode(buf.read()).decode("utf-8")
    img_url = f"data:image/png;base64,{img_data}"

    overlay = folium.raster_layers.ImageOverlay(
        image=img_url,
        bounds=bounds,
        opacity=1.0,  # Opacity is baked into the RGBA
        name=label,
        interactive=False,
        cross_origin=False,
    )

    return overlay


def create_expansion_overlay(
    expansion_mask: np.ndarray,
    bounds: list[list[float]],
) -> folium.raster_layers.ImageOverlay:
    """
    Create a color-coded overlay for expansion detection results.

    Colors:
        - Green (#00FF88): New built-up area (expansion)
        - Red (#FF4444):   Demolished area (contraction)

    Args:
        expansion_mask: Integer array from detect_expansion() with values {-1, 0, 1}.
        bounds:         [[south, west], [north, east]].

    Returns:
        Folium ImageOverlay with color-coded expansion visualization.
    """
    h, w = expansion_mask.shape
    rgba = np.zeros((h, w, 4), dtype=np.float32)

    # Expansion (new built-up) — vivid green
    expansion = expansion_mask == 1
    rgba[expansion, 0] = 0.0
    rgba[expansion, 1] = 1.0
    rgba[expansion, 2] = 0.53
    rgba[expansion, 3] = 0.75

    # Contraction (demolished) — vivid red
    contraction = expansion_mask == -1
    rgba[contraction, 0] = 1.0
    rgba[contraction, 1] = 0.27
    rgba[contraction, 2] = 0.27
    rgba[contraction, 3] = 0.75

    fig, ax = plt.subplots(figsize=(w / 100, h / 100), dpi=100)
    ax.imshow(rgba, interpolation="nearest")
    ax.axis("off")
    plt.subplots_adjust(left=0, right=1, top=1, bottom=0)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True, bbox_inches="tight", pad_inches=0, dpi=150)
    plt.close(fig)
    buf.seek(0)

    img_data = base64.b64encode(buf.read()).decode("utf-8")
    img_url = f"data:image/png;base64,{img_data}"

    overlay = folium.raster_layers.ImageOverlay(
        image=img_url,
        bounds=bounds,
        opacity=1.0,
        name="🏗️ Urban Expansion",
        interactive=False,
        cross_origin=False,
    )

    return overlay


def create_stats_html(
    t1_area: float,
    t2_area: float,
    expansion_area: float,
    t1_date: str = "",
    t2_date: str = "",
) -> str:
    """
    Generate styled HTML cards for the analysis statistics panel.

    Args:
        t1_area:        Built-up area at T₁ in km².
        t2_area:        Built-up area at T₂ in km².
        expansion_area: Net expansion area in km².
        t1_date:        Human-readable T₁ date string.
        t2_date:        Human-readable T₂ date string.

    Returns:
        HTML string for Streamlit st.markdown(unsafe_allow_html=True).
    """
    pct_change = ((expansion_area / t1_area) * 100) if t1_area > 0 else 0

    # Color coding
    if expansion_area > 0:
        expansion_color = "#00FF88"
        arrow = "↑"
        change_label = "Expansion"
    elif expansion_area < 0:
        expansion_color = "#FF4444"
        arrow = "↓"
        change_label = "Contraction"
    else:
        expansion_color = "#888888"
        arrow = "→"
        change_label = "No Change"

    html = f"""
    <div style="
        display: flex;
        gap: 16px;
        flex-wrap: wrap;
        margin: 16px 0;
    ">
        <div style="
            flex: 1;
            min-width: 180px;
            background: linear-gradient(135deg, #1a1f2e 0%, #252b3d 100%);
            border: 1px solid #333a4f;
            border-radius: 16px;
            padding: 20px;
            text-align: center;
        ">
            <div style="color: #888; font-size: 12px; text-transform: uppercase; letter-spacing: 1px;">
                Baseline ({t1_date})
            </div>
            <div style="color: #64B5F6; font-size: 32px; font-weight: 700; margin: 8px 0;">
                {t1_area:.2f}
            </div>
            <div style="color: #aaa; font-size: 14px;">km² built-up</div>
        </div>

        <div style="
            flex: 1;
            min-width: 180px;
            background: linear-gradient(135deg, #1a1f2e 0%, #252b3d 100%);
            border: 1px solid #333a4f;
            border-radius: 16px;
            padding: 20px;
            text-align: center;
        ">
            <div style="color: #888; font-size: 12px; text-transform: uppercase; letter-spacing: 1px;">
                Current ({t2_date})
            </div>
            <div style="color: #FFA726; font-size: 32px; font-weight: 700; margin: 8px 0;">
                {t2_area:.2f}
            </div>
            <div style="color: #aaa; font-size: 14px;">km² built-up</div>
        </div>

        <div style="
            flex: 1;
            min-width: 180px;
            background: linear-gradient(135deg, #1a1f2e 0%, #2d1f3d 100%);
            border: 1px solid {expansion_color}44;
            border-radius: 16px;
            padding: 20px;
            text-align: center;
        ">
            <div style="color: #888; font-size: 12px; text-transform: uppercase; letter-spacing: 1px;">
                {change_label}
            </div>
            <div style="color: {expansion_color}; font-size: 32px; font-weight: 700; margin: 8px 0;">
                {arrow} {abs(expansion_area):.2f}
            </div>
            <div style="color: #aaa; font-size: 14px;">
                km² ({abs(pct_change):.1f}% change)
            </div>
        </div>
    </div>
    """

    return html


def create_legend_html() -> str:
    """Generate an HTML legend for the map overlay colors."""
    return """
    <div style="
        background: #1a1f2eee;
        border: 1px solid #333a4f;
        border-radius: 12px;
        padding: 16px;
        margin: 12px 0;
        display: inline-flex;
        gap: 24px;
        align-items: center;
    ">
        <div style="font-size: 13px; color: #aaa; font-weight: 600; text-transform: uppercase; letter-spacing: 1px;">
            Legend
        </div>
        <div style="display: flex; align-items: center; gap: 6px;">
            <div style="width: 14px; height: 14px; border-radius: 3px; background: #64B5F6;"></div>
            <span style="color: #ccc; font-size: 13px;">T₁ Built-up</span>
        </div>
        <div style="display: flex; align-items: center; gap: 6px;">
            <div style="width: 14px; height: 14px; border-radius: 3px; background: #FFA726;"></div>
            <span style="color: #ccc; font-size: 13px;">T₂ Built-up</span>
        </div>
        <div style="display: flex; align-items: center; gap: 6px;">
            <div style="width: 14px; height: 14px; border-radius: 3px; background: #00FF88;"></div>
            <span style="color: #ccc; font-size: 13px;">Expansion</span>
        </div>
        <div style="display: flex; align-items: center; gap: 6px;">
            <div style="width: 14px; height: 14px; border-radius: 3px; background: #FF4444;"></div>
            <span style="color: #ccc; font-size: 13px;">Contraction</span>
        </div>
    </div>
    """
