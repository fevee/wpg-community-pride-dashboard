import streamlit as st
import folium
from streamlit_folium import st_folium
import pandas as pd
import numpy as np
import requests
import json
import random
import geopandas as gpd
from shapely.geometry import Point, shape
import os

# config set up for streamlit
st.set_page_config(
    page_title="Winnipeg Community Pride Index",
    page_icon="🍁",
    layout="wide",
    initial_sidebar_state="expanded"
)

def load_css():
    css_path = os.path.join(os.path.dirname(__file__), 'styles.css')
    with open(css_path) as f:
        st.markdown(f'<style>{f.read()}</style>', unsafe_allow_html=True)

load_css()


# ── Fetch GeoJSON from City of Winnipeg Open Data ─────────────────────────────
# Primary: query.json endpoint
QUERY_URL   = "https://data.winnipeg.ca/api/v3/views/8k6x-xxsy/query.json"
# Fallback: standard Socrata GeoJSON
GEOJSON_URL = "https://data.winnipeg.ca/resource/8k6x-xxsy.geojson"

@st.cache_data(show_spinner=False)
def fetch_neighbourhoods():
    """
    Try query.json first (Socrata v3 format: {columns:[...], rows:[[...],...]}).
    Falls back to standard .geojson endpoint.
    Returns a GeoJSON FeatureCollection dict plus debug metadata.
    """
    # Attempt 1: query.json
    try:
        resp = requests.get(QUERY_URL, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        if "columns" in data and "rows" in data:
            cols = [c.get("fieldName") or c.get("name") or str(i)
                    for i, c in enumerate(data["columns"])]
            features = []
            for row in data["rows"]:
                props = {cols[i]: row[i] for i in range(min(len(cols), len(row)))}
                geom = None
                for v in props.values():
                    if isinstance(v, dict) and v.get("type") in (
                            "Polygon", "MultiPolygon", "Point", "GeometryCollection"):
                        geom = v
                        break
                features.append({"type": "Feature", "geometry": geom, "properties": props})
            if features:
                return {"type": "FeatureCollection", "features": features,
                        "_source": "query.json", "_cols": cols,
                        "_sample_props": features[0]["properties"] if features else {}}
    except Exception:
        pass

    # Attempt 2: .geojson endpoint
    try:
        resp = requests.get(GEOJSON_URL, params={"$limit": 500}, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        if "features" in data:
            data["_source"] = "geojson"
            if data["features"]:
                data["_sample_props"] = data["features"][0].get("properties", {})
            return data
    except Exception:
        pass

    return None

# ── District mapping ─────────────────────────────────────────────────────────
DISTRICT_MAP = {
    "DOWNTOWN": "Downtown",
    "CENTRAL PARK": "Downtown", "CHINATOWN": "Downtown", "COLONY": "Downtown",
    "DANIEL MCINTYRE": "West End", "WILLIAM WHYTE": "North End",
    "NORTH END": "North End", "DUFFERIN": "North End", "INKSTER-FARADAY": "North End",
    "ST. JOHN'S": "North End", "ALFRED": "North End", "BURROWS-KEEWATIN": "North End",
    "WESTON": "North End", "BROOKLANDS": "North End", "NORTH KILDONAN": "Northeast",
    "TRANSCONA": "Northeast", "BIRD'S HILL": "Northeast",
    "ELMWOOD": "East", "ST. BONIFACE": "East", "RIVER EAST": "East",
    "ISLAND LAKES": "Southeast", "RICHMOND WEST": "Southeast",
    "ST. VITAL": "Southeast", "WINDSOR PARK": "Southeast",
    "RIVER HEIGHTS": "South", "CRESCENTWOOD": "South", "OSBORNE VILLAGE": "South",
    "FORT ROUGE": "South", "WILDWOOD": "South",
    "FORT GARRY": "Southwest", "LINDEN WOODS": "Southwest",
    "CHARLESWOOD": "Southwest", "TUXEDO": "Southwest", "WHYTE RIDGE": "Southwest",
    "ST. JAMES": "West", "WESTWOOD": "West", "CRESTVIEW": "West",
    "MAPLES": "Northwest", "GARDEN CITY": "Northwest", "THE MAPLES": "Northwest",
    "WEST KILDONAN": "Northwest", "OLD KILDONAN": "Northwest",
}

def get_district(name):
    n = name.upper()
    for key, val in DISTRICT_MAP.items():
        if key in n:
            return val
    return "Other"

# ── CPI helper functions ──────────────────────────────────────────────────────
def fetch_json(url: str) -> list:
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.json()

def normalize_min_max(series: pd.Series) -> pd.Series:
    """Min-max normalise to [0, 1]. Returns 0 if all values are equal."""
    mn, mx = series.min(), series.max()
    if mx == mn:
        return pd.Series(0.0, index=series.index)
    return (series - mn) / (mx - mn)

def geometry_from_record(record: dict):
    """Extract Point geometry from a Socrata recreation record."""
    if "location" in record and isinstance(record["location"], dict):
        try:
            return shape(record["location"])
        except Exception:
            pass
    loc = record.get("location_1")
    if isinstance(loc, dict) and "longitude" in loc and "latitude" in loc:
        try:
            return Point(float(loc["longitude"]), float(loc["latitude"]))
        except Exception:
            pass
    return None

def geometry_from_park_record(record: dict):
    """
    Extract geometry from a parks/open-space record.
    The tx3d-pfxq dataset stores polygons in 'the_geom' or 'multipolygon'.
    Falls back to a centroid point from lat/lon fields if no polygon found.
    """
    for key in ("the_geom", "multipolygon", "geometry", "location"):
        val = record.get(key)
        if isinstance(val, dict) and val.get("type") in (
                "Polygon", "MultiPolygon", "Point", "GeometryCollection"):
            try:
                return shape(val)
            except Exception:
                pass
    # Fallback: centroid point from explicit lat/lon columns
    for lat_key, lon_key in (("latitude", "longitude"), ("lat", "lon"),
                              ("y", "x"), ("point_y", "point_x")):
        lat, lon = record.get(lat_key), record.get(lon_key)
        if lat is not None and lon is not None:
            try:
                return Point(float(lon), float(lat))
            except Exception:
                pass
    return None

def build_density_table(
    points_gdf: gpd.GeoDataFrame,
    neighbourhoods_gdf: gpd.GeoDataFrame,
    count_label: str,
    density_label: str,
    normalized_label: str,
) -> pd.DataFrame:
    """Spatially join points/polygons → neighbourhoods, compute density per 1,000 km²."""
    join_source = neighbourhoods_gdf[["name", "area_km2", "geometry"]].rename(
        columns={"name": "neighbourhood"}
    )
    # Use intersects so both point and polygon park geometries are counted correctly
    joined = gpd.sjoin(points_gdf, join_source, how="left", predicate="intersects")
    counts = (
        joined.groupby("neighbourhood", dropna=True)
        .agg(**{count_label: ("neighbourhood", "size"),
                "area_km2": ("area_km2", "first")})
        .reset_index()
    )
    counts[density_label]    = (counts[count_label] / counts["area_km2"]) * 1000
    counts[normalized_label] = normalize_min_max(counts[density_label])
    return counts

@st.cache_data(show_spinner=False)
def load_cpi_data(_neighbourhoods_gdf):
    """
    Fetch live City of Winnipeg data for transit stops, recreation complexes,
    and green spaces. Compute normalized density scores (0–10) for:
      - Accessibility  → transit stop density
      - Recreation     → rec complex density
      - Greenspace     → green space density
    Engagement and Events remain as placeholders until those datasets are wired up.
    """
    BASE = "https://data.winnipeg.ca/resource"

    # ── Fetch raw records ──────────────────────────────────────────────────────
    stops_raw      = fetch_json(f"{BASE}/gp3k-am4u.json?$limit=50000")
    recreation_raw = fetch_json(f"{BASE}/bmi4-vvs2.json")
    # tx3d-pfxq = "Park and Open Space" — polygon boundaries for every park in Winnipeg
    greenspace_raw = fetch_json(f"{BASE}/tx3d-pfxq.json?$limit=50000")

    # ── Build GeoDataFrames ────────────────────────────────────────────────────
    stops_gdf = gpd.GeoDataFrame(
        pd.DataFrame(stops_raw),
        geometry=[shape(r["location"]) for r in stops_raw],
        crs="EPSG:4326",
    )

    rec_df = pd.DataFrame(recreation_raw)
    rec_df["geometry"] = [geometry_from_record(r) for r in recreation_raw]
    rec_df = rec_df.dropna(subset=["geometry"])
    recreation_gdf = gpd.GeoDataFrame(rec_df, geometry="geometry", crs="EPSG:4326")

    # Parks dataset has polygon geometries — convert to centroids so each park
    # counts as one point, avoiding double-counting across neighbourhood boundaries.
    gs_df = pd.DataFrame(greenspace_raw)
    gs_df["geometry"] = [geometry_from_park_record(r) for r in greenspace_raw]
    gs_df = gs_df.dropna(subset=["geometry"])
    gs_df["geometry"] = gs_df["geometry"].apply(
        lambda g: g.centroid if g.geom_type in ("Polygon", "MultiPolygon") else g
    )
    greenspace_gdf = gpd.GeoDataFrame(gs_df, geometry="geometry", crs="EPSG:4326")

    # ── Compute neighbourhood areas ────────────────────────────────────────────
    nbhd = _neighbourhoods_gdf.copy()
    nbhd["area_km2"] = nbhd.to_crs("EPSG:32614").geometry.area / 1_000_000

    # ── Density tables ─────────────────────────────────────────────────────────
    stops_density = build_density_table(
        stops_gdf, nbhd,
        count_label="stop_count",
        density_label="stops_per_1000_km2",
        normalized_label="normalized_stops_density",
    )
    recreation_density = build_density_table(
        recreation_gdf, nbhd,
        count_label="complex_count",
        density_label="complexes_per_1000_km2",
        normalized_label="normalized_complex_density",
    )
    greenspace_density = build_density_table(
        greenspace_gdf, nbhd,
        count_label="park_count",
        density_label="parks_per_1000_km2",
        normalized_label="normalized_greenspace_density",
    )

    # ── Merge all three onto a full neighbourhood list ─────────────────────────
    all_names = pd.DataFrame({"name": nbhd["name"].dropna().unique()})

    df = (
        all_names
        .merge(stops_density.rename(columns={"neighbourhood": "name"})[
            ["name", "stop_count", "stops_per_1000_km2", "normalized_stops_density"]
        ], on="name", how="left")
        .merge(recreation_density.rename(columns={"neighbourhood": "name"})[
            ["name", "complex_count", "complexes_per_1000_km2", "normalized_complex_density"]
        ], on="name", how="left")
        .merge(greenspace_density.rename(columns={"neighbourhood": "name"})[
            ["name", "park_count", "parks_per_1000_km2", "normalized_greenspace_density"]
        ], on="name", how="left")
        .merge(nbhd[["name", "area_km2"]].drop_duplicates("name"), on="name", how="left")
    )

    # Fill missing counts with 0
    for col in ["stop_count", "complex_count", "park_count",
                "stops_per_1000_km2", "complexes_per_1000_km2", "parks_per_1000_km2",
                "normalized_stops_density", "normalized_complex_density",
                "normalized_greenspace_density"]:
        df[col] = df[col].fillna(0.0)

    # ── Scores: all on 0–1 scale (normalized density) ────────────────────────
    df["score_accessibility"] = df["normalized_stops_density"].round(4)
    df["score_recreation"]    = df["normalized_complex_density"].round(4)
    df["score_greenspace"]    = df["normalized_greenspace_density"].round(4)

    # ── Placeholder scores on 0–1 scale — replace when data is available ──────
    rng = np.random.default_rng(seed=42)
    n   = len(df)
    df["score_engagement"] = np.round(rng.uniform(0.3, 0.9, n), 4)
    df["score_events"]     = np.round(rng.uniform(0.3, 0.9, n), 4)

    # ── CPI = mean of all 5 scores (0–1 scale) ──────────────────────────────
    df["cpi"] = df[[
        "score_recreation", "score_engagement", "score_events",
        "score_accessibility", "score_greenspace",
    ]].mean(axis=1).round(4)

    # ── Metadata columns ──────────────────────────────────────────────────────
    df["district"]         = df["name"].apply(get_district)
    df["area_km2"]         = df["area_km2"].fillna(0).round(1)
    df["population"]       = 0    # not in open data — wire up if available
    df["rec_complexes"]    = df["complex_count"].astype(int)
    df["visitor_count"]    = 0
    df["events_per_month"] = 0
    df["transit_stops"]    = df["stop_count"].astype(int)
    df["parks"]            = df["park_count"].astype(int)

    return df.drop_duplicates(subset="name").reset_index(drop=True)


# ── CPI colour helpers ────────────────────────────────────────────────────────
def cpi_to_color(cpi):
    if cpi >= 7.5:  return "#16a34a"   # deep green
    elif cpi >= 6:  return "#65a30d"   # lime green
    elif cpi >= 5:  return "#eab308"   # yellow
    elif cpi >= 3.5: return "#f97316"  # orange
    else:           return "#dc2626"   # red

def cpi_fill_opacity(cpi):
    return 0.45 + (cpi / 10) * 0.35

def cpi_badge_class(cpi):
    if cpi >= 6.5: return "cpi-high"
    elif cpi >= 4: return "cpi-mid"
    else: return "cpi-low"


# ══════════════════════════════════════════════════════════════════════════════
# LOAD DATA
# ══════════════════════════════════════════════════════════════════════════════
with st.spinner("Loading Winnipeg neighbourhood data from City Open Data…"):
    geojson = fetch_neighbourhoods()

if geojson is None:
    st.error("⚠️ Could not load neighbourhood GeoJSON from the City of Winnipeg API.")
    st.markdown("""
    **Try these fixes:**
    1. Check your internet connection
    2. Open this URL in your browser to confirm it works:  
       `https://data.winnipeg.ca/resource/8k6x-xxsy.geojson?$limit=5`
    3. Restart: `python -m streamlit run winnipeg_cpi_dashboard.py`
    """)
    st.stop()

# ── Debug expander: shows raw API structure so field names are always visible ──
sample_props = geojson.get("_sample_props", {})
with st.expander("🔍 Debug: Raw API fields (collapse once working)", expanded=False):
    st.caption(f"Source: `{geojson.get('_source', 'unknown')}` · "
               f"{len(geojson.get('features', []))} features loaded")
    if sample_props:
        st.write("**All property keys from first feature:**")
        for k, v in sample_props.items():
            st.code(f"{k!r:35s} → {str(v)[:80]}", language=None)
    else:
        st.warning("No properties found in first feature")

# ── Auto-detect the neighbourhood name field ─────────────────────────────────
NAME_CANDIDATES = [
    "name", "Name", "NAME",
    "neighbourhood", "Neighbourhood", "NEIGHBOURHOOD",
    "nca_name", "NCA_NAME", "nbhd_name", "NBHD_NAME",
    "neighbourhood_name", "NeighbourhoodName",
    "area_name", "community_name",
]

feature_names = []
name_key = None

if sample_props:
    # 1. Try known candidate keys
    for candidate in NAME_CANDIDATES:
        if candidate in sample_props:
            name_key = candidate
            break
    # 2. Fallback: first string-valued property that looks like a proper name
    if name_key is None:
        for k, v in sample_props.items():
            if isinstance(v, str) and len(v) > 2 and not v.startswith("{"):
                name_key = k
                break

if name_key is None:
    name_key = "__none__"

for feat in geojson.get("features", []):
    props = feat.get("properties", {})
    name = props.get(name_key) or "Unknown"
    feature_names.append(str(name).strip())

# ── Build a GeoDataFrame from the already-fetched GeoJSON for spatial joins ──
valid_features = [f for f in geojson.get("features", []) if f.get("geometry")]
nbhd_gdf = gpd.GeoDataFrame(
    [f["properties"] for f in valid_features],
    geometry=[shape(f["geometry"]) for f in valid_features],
    crs="EPSG:4326",
)
nbhd_gdf["name"] = nbhd_gdf.get(name_key, pd.Series(dtype=str))
nbhd_gdf = nbhd_gdf[nbhd_gdf["name"].notna() & (nbhd_gdf["name"] != "")].copy()

with st.spinner("⚙️ Fetching live City data and calculating CPI scores…"):
    try:
        df = load_cpi_data(nbhd_gdf)
        st.success(f"✅ CPI calculated for {len(df)} neighbourhoods using live City of Winnipeg data.")
    except Exception as e:
        st.warning(f"⚠️ Could not load live CPI data ({e}). Falling back to placeholder scores.")
        # Fallback — placeholder data so the map still renders
        rng_fb = np.random.default_rng(42)
        df = pd.DataFrame({
            "name":                feature_names,
            "district":            [get_district(n) for n in feature_names],
            "score_recreation":    np.round(rng_fb.uniform(0.2, 0.9, len(feature_names)), 4),
            "score_engagement":    np.round(rng_fb.uniform(0.2, 0.9, len(feature_names)), 4),
            "score_events":        np.round(rng_fb.uniform(0.2, 0.9, len(feature_names)), 4),
            "score_accessibility": np.round(rng_fb.uniform(0.2, 0.9, len(feature_names)), 4),
            "score_greenspace":    np.round(rng_fb.uniform(0.2, 0.9, len(feature_names)), 4),
            "population": 0, "area_km2": 0.0, "rec_complexes": 0,
            "visitor_count": 0, "events_per_month": 0, "transit_stops": 0, "parks": 0,
        })
        df["cpi"] = df[["score_recreation","score_engagement","score_events",
                         "score_accessibility","score_greenspace"]].mean(axis=1).round(2)

df = df.drop_duplicates(subset="name").reset_index(drop=True)
name_to_row = df.set_index("name").to_dict("index")


# ══════════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ══════════════════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("""
    <p style='font-family:Syne,sans-serif;font-size:1.15rem;font-weight:800;color:#1a1f36;margin-bottom:0.1rem'>
        🍁 Explore Winnipeg
    </p>
    <p style='color:#2563eb;font-size:0.74rem;letter-spacing:0.08em;font-weight:600;margin-bottom:1.2rem'>
        COMMUNITY PRIDE INDEX
    </p>
    """, unsafe_allow_html=True)

    st.markdown("**Filter Neighbourhoods**")

    districts = ["All"] + sorted([d for d in df["district"].unique() if d != "Other"])
    if "Other" in df["district"].unique():
        districts.append("Other")
    selected_district = st.selectbox("District / Area", districts)

    cpi_min = float(df["cpi"].min())
    cpi_max = float(df["cpi"].max())
    if cpi_min >= cpi_max:
        cpi_min = max(0.0, cpi_max - 0.5)
    cpi_range = st.slider("CPI Score Range", cpi_min, cpi_max, (cpi_min, cpi_max), step=0.1)

    search_term = st.text_input("🔍 Search neighbourhood", placeholder="e.g. St. Vital")

    st.markdown("---")
    st.markdown("**Adjust CPI Weights**")
    st.caption("Slide to prioritise what matters to you")

    w_rec = st.slider("🏊 Recreation",    0.0, 2.0, 1.0, 0.1)
    w_eng = st.slider("👥 Engagement",    0.0, 2.0, 1.0, 0.1)
    w_evt = st.slider("🎉 Events",        0.0, 2.0, 1.0, 0.1)
    w_acc = st.slider("🚌 Accessibility", 0.0, 2.0, 1.0, 0.1)
    w_grn = st.slider("🌿 Greenspace",    0.0, 2.0, 1.0, 0.1)

    st.markdown("---")
    st.markdown("**Map Legend**")
    for label, color in [
        ("Excellent  (7.5–10)", "#16a34a"),
        ("Good       (6.0–7.5)", "#65a30d"),
        ("Average    (5.0–6.0)", "#eab308"),
        ("Below avg  (3.5–5.0)", "#f97316"),
        ("Low        (0–3.5)",   "#dc2626"),
    ]:
        st.markdown(f"""
        <div class='legend-item'>
            <div class='legend-dot' style='background:{color};border-radius:3px'></div>
            {label}
        </div>""", unsafe_allow_html=True)

    st.markdown("---")
    st.caption("Polygon data: City of Winnipeg Open Data  \nCPI scores are illustrative estimates.")


# ══════════════════════════════════════════════════════════════════════════════
# WEIGHTED CPI
# ══════════════════════════════════════════════════════════════════════════════
total_w = w_rec + w_eng + w_evt + w_acc + w_grn or 1
# Scores are 0–1; weighted average × 10 gives the 0–10 CPI display value
df["cpi_weighted"] = (
    (df["score_recreation"]    * w_rec +
     df["score_engagement"]    * w_eng +
     df["score_events"]        * w_evt +
     df["score_accessibility"] * w_acc +
     df["score_greenspace"]    * w_grn)
    / total_w * 10
).round(2)


# ══════════════════════════════════════════════════════════════════════════════
# FILTER
# ══════════════════════════════════════════════════════════════════════════════
mask = (df["cpi"] >= cpi_range[0]) & (df["cpi"] <= cpi_range[1])
if selected_district != "All":
    mask &= df["district"] == selected_district
if search_term.strip():
    mask &= df["name"].str.contains(search_term.strip(), case=False)
filtered_names = set(df[mask]["name"].tolist())


# ══════════════════════════════════════════════════════════════════════════════
# HEADER
# ══════════════════════════════════════════════════════════════════════════════
top = df.loc[df["cpi_weighted"].idxmax()]
avg_cpi = df["cpi_weighted"].mean()

st.markdown(f"""
<div class='hero-header'>
    <div>
        <p class='hero-title'>Winnipeg Community Pride Index 🍁</p>
        <p class='hero-subtitle'>Discover the character and strengths of every neighbourhood · Find your place in the city</p>
    </div>
    <div style='display:flex;gap:0.8rem'>
        <div class='hero-badge'><strong>{len(df)}</strong>Neighbourhoods</div>
        <div class='hero-badge'><strong>{avg_cpi:.1f}</strong>Avg CPI</div>
        <div class='hero-badge'><strong>{len(filtered_names)}</strong>Showing</div>
    </div>
</div>
""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# TOP KPIs
# ══════════════════════════════════════════════════════════════════════════════
k1, k2, k3, k4, k5 = st.columns(5)
for col, label, val, unit in [
    (k1, "Neighbourhoods Mapped", len(df), "from City Open Data"),
    (k2, "Average CPI Score",     f"{avg_cpi:.1f}", "weighted index / 10"),
    (k3, "Top Neighbourhood",     top["name"][:18], f"CPI {top['cpi_weighted']}"),
    (k4, "Currently Visible",     len(filtered_names), "after your filters"),
    (k5, "Districts Covered",     df["district"].nunique(), "across Winnipeg"),
]:
    col.markdown(f"""
    <div class='metric-card'>
        <div class='metric-label'>{label}</div>
        <div class='metric-value'>{val}</div>
        <div class='metric-unit'>{unit}</div>
    </div>""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# MAP + DETAIL PANEL
# ══════════════════════════════════════════════════════════════════════════════
map_col, panel_col = st.columns([3, 1.1])

with map_col:
    st.markdown("<div class='map-container'>", unsafe_allow_html=True)

    m = folium.Map(
        location=[49.8951, -97.1384],
        zoom_start=11,
        tiles="CartoDB Positron",   # clean light basemap
        prefer_canvas=True
    )

    # Build a filtered GeoJSON with CPI injected into properties
    filtered_features = []
    for feat in geojson.get("features", []):
        props = feat.get("properties", {})
        name = str(props.get(name_key) or "Unknown").strip()

        row = name_to_row.get(name)
        if row is None:
            continue

        cpi_w = df.loc[df["name"] == name, "cpi_weighted"].values
        cpi_w = float(cpi_w[0]) if len(cpi_w) > 0 else row["cpi"]

        in_filter = name in filtered_names
        color = cpi_to_color(cpi_w) if in_filter else "#cbd5e1"
        opacity = cpi_fill_opacity(cpi_w) if in_filter else 0.15
        weight = 1.5 if in_filter else 0.5
        line_color = "#64748b" if in_filter else "#94a3b8"

        popup_html = f"""
        <div style='font-family:sans-serif;min-width:210px;background:#fff;color:#1a1f36;
                    padding:12px 14px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1)'>
            <div style='font-weight:800;font-size:1rem;margin-bottom:3px;color:#1a1f36'>{name}</div>
            <div style='font-size:0.7rem;color:#2563eb;font-weight:600;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:10px'>{row['district']} District</div>
            <div style='display:grid;grid-template-columns:1fr 1fr;gap:7px;font-size:0.78rem'>
                <div><span style='color:#9ca3af'>CPI Score</span><br>
                     <b style='color:{color};font-size:1.15rem'>{cpi_w:.1f}</b><span style='color:#9ca3af'>/10</span></div>
                <div><span style='color:#9ca3af'>Population</span><br><b>{row['population']:,}</b></div>
                <div><span style='color:#9ca3af'>🏊 Recreation</span><br><b>{row['score_recreation']*10:.1f}</b></div>
                <div><span style='color:#9ca3af'>👥 Engagement</span><br><b>{row['score_engagement']*10:.1f}</b></div>
                <div><span style='color:#9ca3af'>🚌 Accessibility</span><br><b>{row['score_accessibility']*10:.1f}</b></div>
                <div><span style='color:#9ca3af'>🌿 Greenspace</span><br><b>{row['score_greenspace']*10:.1f}</b></div>
            </div>
        </div>
        """

        new_feat = {
            "type": "Feature",
            "geometry": feat["geometry"],
            "properties": {
                **props,
                "name": name,
                "_color": color,
                "_opacity": opacity,
                "_weight": weight,
                "_line_color": line_color,
                "_cpi": cpi_w,
                "_in_filter": in_filter,
            }
        }
        filtered_features.append((new_feat, popup_html, name, cpi_w, in_filter))

    # Add polygons to map
    for feat, popup_html, name, cpi_w, in_filter in filtered_features:
        folium.GeoJson(
            feat,
            style_function=lambda f: {
                "fillColor":   f["properties"]["_color"],
                "fillOpacity": f["properties"]["_opacity"],
                "color":       f["properties"]["_line_color"],
                "weight":      f["properties"]["_weight"],
            },
            highlight_function=lambda f: {
                "fillOpacity": 0.85,
                "weight": 2.5,
                "color": "#1e40af",
            },
            tooltip=folium.Tooltip(
                f"<b>{name}</b> &nbsp;·&nbsp; CPI {cpi_w:.1f}",
                style="font-family:sans-serif;font-size:0.82rem;background:#fff;"
                      "border:1px solid #e2e6f0;border-radius:6px;padding:4px 8px"
            ),
            popup=folium.Popup(popup_html, max_width=250),
        ).add_to(m)

    map_result = st_folium(m, width="100%", height=530, returned_objects=["last_active_drawing", "last_object_clicked_tooltip"])
    st.markdown("</div>", unsafe_allow_html=True)


# ── Detail Panel ──────────────────────────────────────────────────────────────
with panel_col:
    clicked_name = None

    if map_result:
        tooltip_text = map_result.get("last_object_clicked_tooltip", "")
        if tooltip_text:
            # Extract name from "Name · CPI X.X"
            candidate = tooltip_text.split("·")[0].strip()
            if candidate in name_to_row:
                clicked_name = candidate

    if clicked_name:
        row_data = df[df["name"] == clicked_name].iloc[0]
        cpi_val = row_data["cpi_weighted"]
        color = cpi_to_color(cpi_val)
        badge = cpi_badge_class(cpi_val)

        bars = [
            ("Recreation",    row_data["score_recreation"],    "#3b82f6"),
            ("Engagement",    row_data["score_engagement"],    "#8b5cf6"),
            ("Events",        row_data["score_events"],        "#ec4899"),
            ("Accessibility", row_data["score_accessibility"], "#10b981"),
            ("Greenspace",    row_data["score_greenspace"],    "#84cc16"),
        ]
        bars_html = "".join([f"""
        <div class='bar-row'>
            <div class='bar-label'>{lbl}</div>
            <div class='bar-track'>
                <div class='bar-fill' style='width:{v*100:.0f}%;background:{c}'></div>
            </div>
            <div class='bar-score'>{v*10:.1f}</div>
        </div>""" for lbl, v, c in bars])

        st.markdown(f"""
        <div class='detail-panel'>
            <div class='detail-name'>{clicked_name}</div>
            <div class='detail-district'>{row_data['district']} District</div>
            <div style='margin-bottom:1rem'>
                <span class='cpi-badge {badge}'>CPI {cpi_val:.1f} / 10</span>
            </div>
            {bars_html}
            <hr style='border-color:#e2e6f0;margin:0.9rem 0'>
            <div style='display:grid;grid-template-columns:1fr 1fr;gap:0.5rem;font-size:0.78rem'>
                <div><div style='color:#9ca3af;font-size:0.68rem;font-weight:600;text-transform:uppercase'>Population</div>
                     <div style='font-weight:700;color:#1a1f36'>{row_data['population']:,}</div></div>
                <div><div style='color:#9ca3af;font-size:0.68rem;font-weight:600;text-transform:uppercase'>Area</div>
                     <div style='font-weight:700;color:#1a1f36'>{row_data['area_km2']} km²</div></div>
                <div><div style='color:#9ca3af;font-size:0.68rem;font-weight:600;text-transform:uppercase'>Rec Complexes</div>
                     <div style='font-weight:700;color:#1a1f36'>{row_data['rec_complexes']}</div></div>
                <div><div style='color:#9ca3af;font-size:0.68rem;font-weight:600;text-transform:uppercase'>Transit Stops</div>
                     <div style='font-weight:700;color:#1a1f36'>{row_data['transit_stops']}</div></div>
                <div><div style='color:#9ca3af;font-size:0.68rem;font-weight:600;text-transform:uppercase'>Parks</div>
                     <div style='font-weight:700;color:#1a1f36'>{row_data['parks']}</div></div>
                <div><div style='color:#9ca3af;font-size:0.68rem;font-weight:600;text-transform:uppercase'>Events/mo</div>
                     <div style='font-weight:700;color:#1a1f36'>{row_data['events_per_month']}</div></div>
            </div>
        </div>""", unsafe_allow_html=True)

    else:
        st.markdown("""
        <div class='detail-panel' style='text-align:center;padding:2.5rem 1.2rem'>
            <div style='font-size:2.2rem;margin-bottom:0.8rem'>🗺️</div>
            <div style='font-family:Syne,sans-serif;font-weight:700;color:#1a1f36;
                        font-size:1rem;margin-bottom:0.5rem'>Click a neighbourhood</div>
            <div style='color:#9ca3af;font-size:0.8rem;line-height:1.6'>
                Hover to preview · Click any polygon on the map to see its full 
                Community Pride Index breakdown
            </div>
        </div>""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# BOTTOM TABS
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("<div style='height:1.2rem'></div>", unsafe_allow_html=True)
tab1, tab2, tab3 = st.tabs(["📊  Neighbourhood Rankings", "📐  CPI Methodology", "ℹ️  About"])

with tab1:
    display_df = df[mask].sort_values("cpi_weighted", ascending=False).reset_index(drop=True)
    display_df.index += 1
    # Scores are stored as 0–1; multiply by 10 for display
    show = display_df[[
        "name", "district", "cpi_weighted",
        "score_recreation", "score_engagement", "score_events",
        "score_accessibility", "score_greenspace", "population"
    ]].rename(columns={
        "name": "Neighbourhood", "district": "District",
        "cpi_weighted": "CPI", "score_recreation": "Recreation",
        "score_engagement": "Engagement", "score_events": "Events",
        "score_accessibility": "Accessibility", "score_greenspace": "Greenspace",
        "population": "Population"
    }).copy()
    for col in ["Recreation", "Engagement", "Events", "Accessibility", "Greenspace"]:
        show[col] = (show[col] * 10).round(1)

    def style_cpi(val):
        if val >= 7.5:  return "color:#15803d;font-weight:bold"
        elif val >= 6:  return "color:#65a30d;font-weight:bold"
        elif val >= 5:  return "color:#d97706;font-weight:bold"
        elif val >= 3.5: return "color:#ea580c;font-weight:bold"
        else:           return "color:#dc2626;font-weight:bold"

    st.dataframe(
        show.style
            .applymap(style_cpi, subset=["CPI"])
            .format({"CPI": "{:.2f}", "Recreation": "{:.1f}", "Engagement": "{:.1f}",
                     "Events": "{:.1f}", "Accessibility": "{:.1f}",
                     "Greenspace": "{:.1f}", "Population": "{:,}"}),
        use_container_width=True,
        height=400
    )

with tab2:
    c1, c2 = st.columns(2)
    criteria = [
        ("🏊", "Recreation",       "# of rec complexes / 1,000 km²",
         "Higher density means more accessible sports and fitness facilities per square kilometre."),
        ("👥", "Community Engagement", "Annual visitors (library + pool) / population",
         "Measures how actively residents use shared community spaces — a proxy for social cohesion."),
        ("🎉", "Events",           "# of events per month",
         "Reflects how vibrant and programmed a community is throughout the year."),
        ("🚌", "Accessibility",    "# of transit stops / 1,000 km²",
         "Higher stop density means better connectivity and mobility for all residents."),
        ("🌿", "Greenspace",       "# of parks / 1,000 km²",
         "Density of green spaces supports recreation, mental health, and environmental quality."),
    ]
    for i, (icon, name, formula, desc) in enumerate(criteria):
        col = c1 if i % 2 == 0 else c2
        col.markdown(f"""
        <div style='background:#f8faff;border:1px solid #dbeafe;border-left:4px solid #2563eb;
                    border-radius:10px;padding:1rem;margin-bottom:0.75rem'>
            <div style='font-family:Syne,sans-serif;font-weight:700;color:#1e40af;margin-bottom:0.3rem'>
                {icon} {name}
            </div>
            <div style='font-size:0.78rem;color:#3b82f6;font-family:monospace;
                        background:#eff6ff;border-radius:4px;padding:0.2rem 0.5rem;
                        display:inline-block;margin-bottom:0.4rem'>{formula}</div>
            <div style='font-size:0.8rem;color:#6b7280;line-height:1.5'>{desc}</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("""
    <div style='background:#f0fdf4;border:1px solid #bbf7d0;border-radius:10px;
                padding:1rem 1.2rem;margin-top:0.5rem'>
        <div style='font-family:Syne,sans-serif;font-weight:700;color:#15803d;margin-bottom:0.3rem'>
            🧮 Final CPI Formula
        </div>
        <div style='font-size:0.85rem;color:#166534;font-family:monospace;
                    background:#dcfce7;border-radius:6px;padding:0.5rem 0.8rem;display:inline-block'>
            CPI = (w₁·Recreation + w₂·Engagement + w₃·Events + w₄·Accessibility + w₅·Greenspace) / Σw
        </div>
        <div style='font-size:0.8rem;color:#4b7c59;margin-top:0.4rem'>
            Each dimension scored 0–10. Weights adjustable in the sidebar. Final score normalised to 0–10.
        </div>
    </div>
    """, unsafe_allow_html=True)

with tab3:
    st.markdown("""
    <div style='max-width:700px'>
        <h3 style='color:#1e40af'>About This Dashboard</h3>
        <p style='color:#4b5563;line-height:1.75;font-size:0.9rem'>
            This <strong>proof-of-concept</strong> uses the official 
            <a href='https://data.winnipeg.ca/dataset/Map-of-Neighbourhoods/iw67-pm65'
               target='_blank' style='color:#2563eb'>City of Winnipeg Open Data — Map of Neighbourhoods</a> 
            dataset to render real neighbourhood polygon boundaries. Rather than generic dots on a map, 
            every polygon represents the actual NCA (Neighbourhood Characterization Area) boundary 
            as defined by the city for planning purposes.
        </p>
        <p style='color:#4b5563;line-height:1.75;font-size:0.9rem'>
            <strong>Who is this for?</strong> Newcomers, prospective residents, tourists wanting to 
            explore beyond the usual spots, and community advocates who want data-driven narratives 
            about neighbourhood strengths.
        </p>
        <div style='background:#fff7ed;border:1px solid #fed7aa;border-radius:10px;
                    padding:1rem 1.2rem;margin:1rem 0'>
            <div style='font-weight:700;color:#c2410c;margin-bottom:0.3rem'>⚠️ Data Note</div>
            <div style='font-size:0.82rem;color:#7c2d12;line-height:1.6'>
                CPI scores are <strong>illustrative estimates</strong> to demonstrate the dashboard framework. 
                In production, connect to live City of Winnipeg datasets: recreation centre locations, 
                library & pool visitor counts, Winnipeg Transit stop data, park inventory, and event calendars.
            </div>
        </div>
        <div style='background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;padding:1rem 1.2rem'>
            <div style='font-weight:700;color:#1e40af;margin-bottom:0.4rem'>🛠️ Built With</div>
            <div style='font-size:0.82rem;color:#3b4a6b;line-height:1.8'>
                Streamlit · Folium · streamlit-folium · Pandas · NumPy<br>
                GeoJSON: City of Winnipeg Open Data (CC BY 4.0)<br>
                Basemap: CartoDB Positron via OpenStreetMap
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)