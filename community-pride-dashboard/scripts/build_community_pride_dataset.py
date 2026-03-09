import json
import math
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import shape


NEIGHBOURHOODS_URL = "https://data.winnipeg.ca/resource/8k6x-xxsy.geojson"

# Replace these with the real dataset IDs you want to use.
RECREATION_URL = "https://data.winnipeg.ca/resource/bmi4-vvs2.geojson"
LIBRARIES_URL = "https://data.winnipeg.ca/resource/bt47-pkkm.geojson"
TRANSIT_URL = "https://data.winnipeg.ca/resource/gp3k-am4u.geojson"
PARKS_URL = "https://data.winnipeg.ca/resource/tx3d-pfxq.geojson"

OUTPUT_PATH = Path("public/data/community_pride_neighbourhoods.geojson")


def fetch_geojson(url: str) -> dict:
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    return response.json()


def normalise_neighbourhood_name(name: str) -> str:
    value = str(name or "").strip().lower()
    value = value.replace("&", " and ")
    value = value.replace(".", "")
    value = value.replace("'", "")

    cleaned = []
    last_was_dash = False

    for char in value:
        if char.isalnum():
            cleaned.append(char)
            last_was_dash = False
        else:
            if not last_was_dash:
                cleaned.append("-")
                last_was_dash = True

    result = "".join(cleaned).strip("-")
    return result


def get_neighbourhood_name_column(gdf: gpd.GeoDataFrame) -> str:
    possible_columns = [
        "name",
        "Name",
        "area_name",
        "AREA_NAME",
        "neighbourhood",
        "NEIGHBOURHOOD",
        "neighborhood",
        "NEIGHBORHOOD",
    ]

    for column in possible_columns:
        if column in gdf.columns:
            return column

    raise ValueError("Could not find a neighbourhood name column in neighbourhood GeoJSON.")


def clamp_score(value: float) -> int:
    return max(0, min(100, round(value)))


def calculate_metrics(row: pd.Series) -> pd.Series:
    recreation_facilities = row.get("recreationFacilities", 0) or 0
    libraries = row.get("libraries", 0) or 0
    transit_stops = row.get("transitStops", 0) or 0
    park_count = row.get("parkCount", 0) or 0
    community_events = row.get("communityEvents", 0) or 0
    sidewalk_coverage = row.get("sidewalkCoverage", 0) or 0
    tree_canopy_percent = row.get("treeCanopyPercent", 0) or 0

    recreation = clamp_score(recreation_facilities * 8 + libraries * 15)
    engagement = clamp_score(community_events * 10)
    accessibility = clamp_score(transit_stops * 2 + sidewalk_coverage * 100)
    greenspace = clamp_score(park_count * 10 + tree_canopy_percent * 1.5)

    overall = clamp_score(
        recreation * 0.30
        + engagement * 0.20
        + accessibility * 0.25
        + greenspace * 0.25
    )

    return pd.Series(
        {
            "recreation": recreation,
            "engagement": engagement,
            "accessibility": accessibility,
            "greenspace": greenspace,
            "overall": overall,
        }
    )


def load_geojson_as_gdf(url: str) -> gpd.GeoDataFrame:
    print(f"Loading spatial data from: {url}")
    data = fetch_geojson(url)

    rows = []

    # Case 1: proper GeoJSON FeatureCollection
    if isinstance(data, dict) and "features" in data:
        for feature in data["features"]:
            geometry_data = feature.get("geometry")
            if not geometry_data:
                continue

            properties = feature.get("properties", {}).copy()
            properties["geometry"] = shape(geometry_data)
            rows.append(properties)

    # Case 2: plain JSON array of records with a geometry field
    elif isinstance(data, list):
        for record in data:
            geometry_data = record.get("geometry")
            if not geometry_data:
                continue

            row = {key: value for key, value in record.items() if key != "geometry"}
            row["geometry"] = shape(geometry_data)
            rows.append(row)

    else:
        raise ValueError(f"Unsupported spatial response format from {url}")

    if len(rows) == 0:
        raise ValueError(f"Response from {url} contains no rows with usable geometry.")

    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def count_features_by_neighbourhood(
    neighbourhoods_gdf: gpd.GeoDataFrame,
    source_gdf: gpd.GeoDataFrame,
    count_column_name: str,
) -> pd.Series:
    if source_gdf.empty:
        return pd.Series(0, index=neighbourhoods_gdf["id"], name=count_column_name)

    source_for_join = source_gdf.copy()

    non_point_mask = ~source_for_join.geometry.geom_type.isin(["Point", "MultiPoint"])
    if non_point_mask.any():
        source_for_join.loc[non_point_mask, "geometry"] = source_for_join.loc[
            non_point_mask, "geometry"
        ].centroid

    joined = gpd.sjoin(
        source_for_join,
        neighbourhoods_gdf[["id", "geometry"]],
        how="inner",
        predicate="within",
    )

    counts = joined.groupby("id").size()
    counts.name = count_column_name

    return neighbourhoods_gdf["id"].map(counts).fillna(0).astype(int)


def main():
    print("Fetching neighbourhood boundaries...")
    neighbourhoods = load_geojson_as_gdf(NEIGHBOURHOODS_URL)

    neighbourhood_name_column = get_neighbourhood_name_column(neighbourhoods)
    neighbourhoods["name"] = neighbourhoods[neighbourhood_name_column].astype(str)
    neighbourhoods["id"] = neighbourhoods["name"].apply(normalise_neighbourhood_name)

    print("Fetching recreation facilities...")
    recreation = load_geojson_as_gdf(RECREATION_URL)

    print("Fetching libraries...")
    libraries = load_geojson_as_gdf(LIBRARIES_URL)

    print("Fetching transit stop events...")
    transit = load_geojson_as_gdf(TRANSIT_URL)

    if "stop_number" not in transit.columns:
        raise ValueError("Transit dataset is missing the 'stop_number' column.")

    print("Deduplicating transit stops by stop_number...")
    transit_unique = transit.drop_duplicates(subset=["stop_number"]).copy()

    print("Counting recreation facilities by neighbourhood...")
    neighbourhoods["recreationFacilities"] = count_features_by_neighbourhood(
        neighbourhoods, recreation, "recreationFacilities"
    )

    print("Counting libraries by neighbourhood...")
    neighbourhoods["libraries"] = count_features_by_neighbourhood(
        neighbourhoods, libraries, "libraries"
    )

    print("Counting distinct transit stops by neighbourhood...")
    neighbourhoods["transitStops"] = count_features_by_neighbourhood(
        neighbourhoods, transit_unique, "transitStops"
    )

    # Placeholder columns for now
    neighbourhoods["parkCount"] = 0
    neighbourhoods["communityEvents"] = 0
    neighbourhoods["sidewalkCoverage"] = 0
    neighbourhoods["treeCanopyPercent"] = 0

    print("Calculating metrics...")
    metric_columns = neighbourhoods.apply(calculate_metrics, axis=1)
    neighbourhoods = pd.concat([neighbourhoods, metric_columns], axis=1)

    output_columns = [
        "id",
        "name",
        "recreationFacilities",
        "libraries",
        "transitStops",
        "parkCount",
        "communityEvents",
        "sidewalkCoverage",
        "treeCanopyPercent",
        "recreation",
        "engagement",
        "accessibility",
        "greenspace",
        "overall",
        "geometry",
    ]

    output_gdf = neighbourhoods[output_columns].copy()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print(f"Writing output to {OUTPUT_PATH} ...")
    output_gdf.to_file(OUTPUT_PATH, driver="GeoJSON")

    print("Done.")


if __name__ == "__main__":
    main()