# Product Requirements Document (PRD)
**Project Name:** AMCBI Urban Expansion Detector Prototype
**Document Version:** 1.0
**Author:** Hariom
**Date:** August 2026

---

## 1. Project Overview

**1.1 Purpose**
The purpose of this prototype is to develop an automated, web-based remote sensing application capable of detecting and quantifying evolving built-up areas (urban expansion) between two distinct time periods.

**1.2 Problem Statement**
Accurate estimation of built-up areas is critical for monitoring urbanization trends and facilitating sustainable urban planning[cite: 1]. Traditional remote sensing-based indices often struggle to differentiate built-up areas from bare soil due to close resemblances in spectral features, leading to misclassification and a heavy reliance on subjective manual thresholding[cite: 1]. 

**1.3 Solution**
The prototype implements the Advanced Multispectral Constraint-based Built-up Index (AMCBI), a novel methodology that enhances the distinction between target and background features[cite: 1]. This approach mathematically decorrelates built-up areas from bare soil, completely eliminating the need for thresholding or masking techniques, resulting in highly accurate change detection[cite: 1].

---

## 2. Functional Requirements

**2.1 Data Ingestion**
* The system must query and stream Sentinel-2 Level-2A satellite imagery using a cloud-native STAC API[cite: 1].
* The system must allow users to input specific geographic coordinates and select a baseline date ($T_1$) and a current date ($T_2$).
* The system must extract only the required spectral bands for the AMCBI algorithm: Blue, Red, Near-Infrared (NIR), and Short-Wave Infrared 1 (SWIR1)[cite: 1].

**2.2 Image Preprocessing**
* The system must apply Scene Classification Layer (SCL) masking to remove clouds, cloud shadows, and invalid data pixels from the analytical pipeline.

**2.3 AMCBI Calculation Engine**
* The system must calculate the spectral transformation index for both $T_1$ and $T_2$ datasets using the formula:
$$\text{AMCBI}^*=\frac{(\text{SWIR1}+\text{Red})-(\text{NIR}+\text{Blue})}{(\text{SWIR1}+\text{Red})+(\text{NIR}+\text{Blue})}$$[cite: 1]
* The system must compute the constraint parameter ($k$) to identify spectrally similar bare soil using the formula:
$$k=\frac{\text{Blue}}{\text{SWIR1}}$$[cite: 1]
* The system must apply a logical elimination constraint to classify pixels as built-up only if the spectral transformation is greater than 0 and $k \ge 0.6$[cite: 1].

**2.4 Change Detection Logic**
* The system must generate binary masks for $T_1$ and $T_2$, where a value of 1 represents built-up areas and 0 represents non-built-up areas.
* The system must subtract the $T_1$ array from the $T_2$ array to isolate newly evolved built-up pixels.
* The system must calculate the total area of expansion in square kilometers and display regional statistics.

---

## 3. Technical Architecture & Tech Stack

**3.1 Frontend / User Interface**
* The dashboard and user interface will be built using **Streamlit**.
* Interactive geographic rendering and GeoJSON mapping asset integration will be handled using **Folium**.

**3.2 Backend / Processing Engine**
* The core data processing logic will be written in **Python**.
* Array operations and geospatial calculations will be executed using libraries such as `numpy` and `rasterio` or `xarray`.
* Remote sensing API communication will be managed via `pystac-client`.

**3.3 Project & Source Management**
* Version control and repository hosting will be managed on **GitHub**.
* Development sprints, daily workflows, and project task management will be tracked using **Todoist**.

---

## 4. User Experience (UX) Flow

**Step 1:** The user loads the application and views an interactive Folium map.
**Step 2:** The user draws a bounding box or enters coordinates for the region of interest.
**Step 3:** The user selects the $T_1$ (past) and $T_2$ (present) dates from sidebar controls.
**Step 4:** The backend executes the STAC API query, retrieves the imagery, and runs the AMCBI calculations.
**Step 5:** The dashboard updates to display quantitative expansion statistics alongside the map.
**Step 6:** The user toggles map layers to visually compare the baseline imagery, current imagery, and isolated urban expansion zones.

---

## 5. Success Metrics

* The algorithm successfully eliminates bare soil false positives without manual threshold adjustments[cite: 1].
* The processing pipeline completes the $T_1$ to $T_2$ comparison for a standard city-sized bounding box in under 60 seconds.
* The user interface renders without visual stuttering or excessive memory consumption during Folium layer toggling.