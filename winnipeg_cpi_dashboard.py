import streamlit as st
import folium
from streamlit_folium import st_folium
import pandas as pd
import numpy as np
import requests
import json
import random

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

# ── Seed CPI data for all neighbourhoods ─────────────────────────────────────
# District mapping based on known Winnipeg geography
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
    # Rough fallback by first letter groupings
    return "Other"

@st.cache_data(show_spinner=False)
def build_cpi_data(feature_names):
    """Generate realistic CPI scores seeded per neighbourhood name."""
    rows = []
    rng = random.Random(42)
    for name in feature_names:
        district = get_district(name)
        # Seed values that loosely reflect known Winnipeg character
        base = rng.uniform(3.5, 9.2)
        s_rec   = min(10, max(1, base + rng.uniform(-2, 2)))
        s_eng   = min(10, max(1, base + rng.uniform(-2, 2)))
        s_evt   = min(10, max(1, base + rng.uniform(-2.5, 2.5)))
        s_acc   = min(10, max(1, base + rng.uniform(-2, 2)))
        s_grn   = min(10, max(1, base + rng.uniform(-2, 2)))
        cpi = round((s_rec + s_eng + s_evt + s_acc + s_grn) / 5, 2)

        # Realistic raw numbers
        area = rng.uniform(2.5, 35)
        pop  = int(rng.uniform(3000, 55000))
        rows.append({
            "name": name,
            "district": district,
            "cpi": cpi,
            "score_recreation":    round(s_rec, 2),
            "score_engagement":    round(s_eng, 2),
            "score_events":        round(s_evt, 2),
            "score_accessibility": round(s_acc, 2),
            "score_greenspace":    round(s_grn, 2),
            "population": pop,
            "area_km2": round(area, 1),
            "rec_complexes":       max(1, int(s_rec * area / 30)),
            "visitor_count":       int(s_eng * pop / 10),
            "events_per_month":    max(1, int(s_evt * 2.5)),
            "transit_stops":       max(2, int(s_acc * area / 12)),
            "parks":               max(1, int(s_grn * area / 18)),
        })
    return pd.DataFrame(rows)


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

df = build_cpi_data(feature_names)

# Deduplicate — keep first occurrence of each neighbourhood name
df = df.drop_duplicates(subset="name", keep="first").reset_index(drop=True)

# Attach CPI back onto features for choropleth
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
df["cpi_weighted"] = (
    df["score_recreation"]    * w_rec +
    df["score_engagement"]    * w_eng +
    df["score_events"]        * w_evt +
    df["score_accessibility"] * w_acc +
    df["score_greenspace"]    * w_grn
) / total_w
# Normalise to 0-10
df["cpi_weighted"] = (df["cpi_weighted"] / df["cpi_weighted"].max() * 10).round(2)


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
                <div><span style='color:#9ca3af'>🏊 Recreation</span><br><b>{row['score_recreation']:.1f}</b></div>
                <div><span style='color:#9ca3af'>👥 Engagement</span><br><b>{row['score_engagement']:.1f}</b></div>
                <div><span style='color:#9ca3af'>🚌 Accessibility</span><br><b>{row['score_accessibility']:.1f}</b></div>
                <div><span style='color:#9ca3af'>🌿 Greenspace</span><br><b>{row['score_greenspace']:.1f}</b></div>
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
                <div class='bar-fill' style='width:{v*10:.0f}%;background:{c}'></div>
            </div>
            <div class='bar-score'>{v:.1f}</div>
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
    })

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