# THREAT_MODEL.md
**Project Name:** AMCBI Urban Expansion Detector Prototype
**Author:** hariom
**Date:** August 2026

---

## 1. Threat Modeling Scope
This document outlines the security posture of the AMCBI web application. As a web-facing Python/Streamlit prototype interacting with external STAC APIs, the primary concerns center around Denial of Service (DoS) via resource exhaustion, API abuse, and data integrity.

---

## 2. STRIDE Threat Analysis

### 2.1 Spoofing
*   **Threat:** A malicious actor attempts to impersonate a legitimate user or forge API requests to the STAC backend.
*   **Mitigation:** 
    *   Implement strict API request signing if interfacing with proprietary catalogs. 
    *   For the Streamlit UI, enforce Firebase Authentication tokens to validate user identity before initiating heavy compute tasks.

### 2.2 Tampering
*   **Threat:** Manipulation of the HTTP requests sent from the Folium/Streamlit frontend to the backend processing engine, such as altering bounding box coordinates to impossible or massively large values.
*   **Mitigation:**
    *   Strict input validation and sanitization using Pydantic or basic Python assertion logic.
    *   Hardcode maximum allowable `bounding_box` dimensions to prevent the engine from attempting to process entire continents.

### 2.3 Repudiation
*   **Threat:** Actions taken by users (e.g., triggering massive multi-gigabyte data queries) cannot be traced back to them.
*   **Mitigation:**
    *   Log all STAC API queries alongside the active user session ID (`uid`).
    *   Maintain a secure, append-only log format for backend errors and large processing requests.

### 2.4 Information Disclosure
*   **Threat:** Verbose error messages from NumPy, Rasterio, or the STAC API exposing underlying server architecture, internal file paths, or API keys.
*   **Mitigation:**
    *   Ensure Streamlit is running in a production configuration (`server.headless = true`).
    *   Catch and sanitize all stack traces; present generic, user-friendly error messages on the dashboard (e.g., "Error: Selected region too cloudy or data unavailable").

### 2.5 Denial of Service (DoS) / Resource Exhaustion
*   **Threat (Highest Risk):** Since the AMCBI index involves matrix math over high-resolution Sentinel-2 arrays (10m/20m per pixel), an attacker could submit a massively wide bounding box. This would force the backend to download gigabytes of raw array data into RAM, leading to memory exhaustion and app crashes.
*   **Mitigation:**
    *   **Geofencing:** Restrict the maximum area queryable per transaction (e.g., max 50x50 km).
    *   **Rate Limiting:** Throttle requests per user session.
    *   **Chunking:** Use Dask for out-of-core computation to prevent the system from loading the entire array into RAM simultaneously.

### 2.6 Elevation of Privilege
*   **Threat:** An attacker exploiting vulnerabilities in outdated Python dependencies (e.g., an old version of Streamlit or a vulnerable GeoJSON parser) to gain code execution on the host.
*   **Mitigation:**
    *   Maintain an active dependency scanning workflow (e.g., Dependabot via GitHub).
    *   Run the Streamlit application within a sandboxed Docker container with minimum required privileges (no root access).

---

## 3. External API Dependencies (STAC)
*   **Upstream Rate Limits:** Public Sentinel-2 STAC endpoints may rate-limit the application. Implement exponential backoff and retry logic in `pystac-client` to gracefully handle 429 Too Many Requests responses.