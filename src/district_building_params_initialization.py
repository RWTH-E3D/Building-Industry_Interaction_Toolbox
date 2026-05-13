"""This script contains functions to retrieve geo-information and initialize district building parameters."""

import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

import geojson  # type: ignore
import json
import hydra  # type: ignore
import numpy as np
import pandas as pd
import requests
from omegaconf import DictConfig  # type: ignore
from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError
from shapely.geometry import Polygon, shape
from shapely.errors import GEOSException
from timezonefinder import TimezoneFinder  # type: ignore
import pytz  # type: ignore # Requires pytz installation

from src.utils.data_handling.data_handling import DataSetHandler

LOCAL_TO_ENGLISH_COUNTRY_MAP: Dict[str, str] = {
    "deutschland": "Germany",
    "germany": "Germany",
    "españa": "Spain",
    "spain": "Spain",
    "italia": "Italy",
    "italy": "Italy",
    "norge": "Norway",
    "norway": "Norway",
    # Add more if needed.
}

def _get_country(lat: float, lon: float, logger: logging.Logger) -> Optional[str]:
    """Retrieves the country name for given coordinates using the Nominatim API.

    Performs reverse geocoding via the OpenStreetMap Nominatim service to identify the country corresponding to the
    provided latitude and longitude.

    Args:
        lat (float): The latitude of the location in decimal degrees.
        lon (float): The longitude of the location in decimal degrees.
        logger (logging.Logger): Logger instance used for logging informational messages (e.g., debug output) and
            recording warnings or errors encountered during the API interaction or data processing.

    Returns:
        Optional[str]: The country name as a string, directly obtained from the Nominatim response if the API call is
            successful and the country is present within the 'address' part of the returned data. Returns None if the
            API request encounters an error (like network issues, timeouts, or non-2xx status codes), if the response is
             not valid JSON, or if the country key is absent in the response structure.
    """
    url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}"
    headers = {
        "User-Agent": "BuildingParameterInitializationTool/1.0",
        "Accept-Language": "en-US,en;q=0.9"
        }
    try:
        response = requests.get(url, headers=headers, timeout=30) # Added timeout
        response.raise_for_status()  # Raise HTTPError for bad responses (4xx or 5xx)
        data = response.json()
        country = data.get("address", {}).get("country")
        if country:
            logger.debug(f"Nominatim returned country: '{country}' for ({lat}, {lon})")
            return str(country) # Return the name as received from Nominatim
        else:
            logger.warning(f"Could not determine country via Nominatim for coordinates ({lat}, {lon}). Response: {data}")
            return None
    except requests.exceptions.RequestException as e:
        logger.error(f"Nominatim API request failed for country lookup: {e}")
        return None
    except json.JSONDecodeError as e: # Corrected exception type
        logger.error(f"Failed to decode JSON response from Nominatim: {e}")
        return None

def _get_crs_for_country(standardized_english_country: Optional[str], logger: logging.Logger) -> str:
    """Selects a suitable projected Coordinate Reference System (CRS) for a given country.

    Maps a standardized English country name to a predefined projected CRS (EPSG code) appropriate for minimizing
    distortion in area calculations within that country. If the country is unknown or not found in the internal mapping,
    it defaults to WGS 84 (EPSG:4326), which may result in less accurate area calculations.

    Args:
        standardized_english_country (Optional[str]): The standardized English name of the country (e.g., "Germany",
            "Spain"). Case-insensitive matching is performed internally. If None is provided
            (e.g., country lookup failed), the function defaults to the fallback CRS.
        logger (logging.Logger): Logger instance used for logging debug messages.

    Returns:
        str: The EPSG code as a string (e.g., "EPSG:25832", "EPSG:4326") representing the selected CRS. Returns
            "EPSG:4326" if the input country is None or if no specific projected CRS is mapped for the provided country
            name.
    """
    if standardized_english_country is None:
        logger.warning("Country is None, defaulting CRS to EPSG:4326 (WGS 84). Area calculations may be less accurate.")
        return "EPSG:4326"

    # Use lowercase for matching keys in the map
    country_lower = standardized_english_country.lower()

    # Map standardized English names (lowercase) to CRS codes. Redundant local names removed.
    crs_map = {
        "germany": "EPSG:25832",
        "spain": "EPSG:25830",
        "norway": "EPSG:25833",
        "italy": "EPSG:3003", # Consider alternatives if needed
        # Add more English country name -> CRS mappings if needed
    }
    crs = crs_map.get(country_lower)

    if crs:
        logger.debug(f"Selected CRS {crs} for country '{standardized_english_country}'.")
        return crs
    else:
        # Fallback to WGS 84 if no specific CRS is mapped for the standardized English name.
        logger.warning(
            f"No specific projected CRS mapped for country '{standardized_english_country}'. "
            f"Defaulting CRS to EPSG:4326 (WGS 84). Area calculations may be less accurate."
        )
        return "EPSG:4326"

def _get_osm_buildings(lat: float, lon: float, radius: int, logger: logging.Logger
                       ) -> Optional[Dict[str, Any]]:
    """Fetches building footprint data from the OpenStreetMap (OSM) Overpass API.

    Constructs and executes an Overpass QL query to retrieve OSM 'way' elements tagged with 'building' (and their
    constituent 'node' elements) located within a specified radius around a given latitude and longitude coordinate.

    Args:
        lat (float): The latitude of the center point for the query, in decimal degrees.
        lon (float): The longitude of the center point for the query, in decimal degrees.
        radius (int): The search radius around the center point, in meters.
        logger (logging.Logger): Logger instance used for logging the query process, results summary (number of elements
            received), warnings (e.g., no elements found), and errors encountered during the API request or response
            processing.

    Returns:
        Optional[Dict[str, Any]]: The parsed JSON response from the Overpass API
            as a Python dictionary if the query is successful and returns at least
            one building element. The dictionary typically contains an 'elements'
            key with a list of OSM ways and nodes. Returns None if:
            - The API request times out.
            - A network error or other request exception occurs.
            - The API returns a non-2xx HTTP status code.
            - The response body cannot be parsed as valid JSON.
            - The API returns a valid response, but it contains no 'elements'
              tagged as buildings within the specified area.
    """
    overpass_url = "https://overpass-api.de/api/interpreter"
    overpass_query = f"""
    [out:json][timeout:60];
    (
      way["building"](around:{radius},{lat},{lon});
    );
    out body;
    >;
    out skel qt;
    """
    logger.info(f"Querying Overpass API for buildings around ({lat}, {lon}) with radius {radius} m...")
    try:
        response = requests.get(overpass_url, params={'data': overpass_query}, timeout=90) # Increased timeout
        response.raise_for_status()
        data = response.json()
        elements = data.get("elements", [])
        if not elements:
             logger.warning("Overpass API returned no building elements for the specified location and radius.")
             return None
        logger.info(f"Received {len(elements)} elements from Overpass API.")
        return data
    except requests.exceptions.Timeout:
        logger.error("Overpass API request timed out.")
        return None
    except requests.exceptions.RequestException as e:
        logger.error(f"Overpass API request failed: {e}")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"Failed to decode JSON response from Overpass API: {e}")
        return None

def _calculate_centroid(polygon: geojson.Polygon, logger: logging.Logger) -> Optional[Tuple[float, float]]:
    """Calculates the geometric centroid of a GeoJSON Polygon.

    Converts the input GeoJSON Polygon object into a Shapely geometry and then computes its centroid. This is typically
    used to find a representative point (latitude, longitude) for a building footprint.

    Args:
        polygon (geojson.Polygon): The GeoJSON Polygon object representing the geometry (e.g., a building footprint) for
            which the centroid is needed. Coordinates are expected to be in (longitude, latitude) order as per GeoJSON
            standard.
        logger (logging.Logger): Logger instance used for logging warnings (e.g., empty centroid) or errors encountered
            during the calculation.

    Returns:
        Optional[Tuple[float, float]]: A tuple containing the centroid coordinates as (latitude, longitude) if the
            calculation is successful and the resulting centroid is a valid point. Returns None if:
            - An error occurs during the conversion from GeoJSON to Shapely geometry.
            - An error occurs during the Shapely centroid calculation (e.g., due to invalid input geometry).
            - The calculated centroid results in an empty geometry (which can happen for certain degenerate inputs).

    Raises:
        ImportError: If `shapely` is not installed.
        TypeError: If the input `polygon` object is not a valid GeoJSON Polygon structure that `shapely.geometry.shape`
            can interpret.
        GEOSException: Potentially raised by underlying GEOS library used by Shapely for invalid geometry operations,
            although often caught internally.
    """
    try:
        geom = shape(polygon)
        centroid = geom.centroid
        if centroid.is_empty:
            logger.warning("Calculated centroid is empty.")
            return None
        # Return latitude (y), longitude (x)
        return centroid.y, centroid.x
    except Exception as e:
        logger.error(f"Error calculating centroid: {e}")
        return None

def _get_altitude(lat: float, lon: float, logger: logging.Logger) -> Optional[float]:
    """Fetches the ground elevation (altitude) for given coordinates using the Open-Meteo API.

    Queries the Open-Meteo Elevation API to retrieve the altitude above sea level corresponding to the specified
    latitude and longitude.

    Args:
        lat (float): The latitude of the location in decimal degrees.
        lon (float): The longitude of the location in decimal degrees.
        logger (logging.Logger): Logger instance used for logging debug messages (fetched altitude) and recording
            warnings or errors encountered during the API interaction or data processing.

    Returns:
        Optional[float]: The altitude in meters above mean sea level as a float, if the API call is successful and valid
            elevation data is returned. Returns None if:
            - The API request fails (e.g., network issues, timeout, non-2xx status).
            - The response cannot be parsed as JSON.
            - The JSON response does not contain a valid 'elevation' list with at least one numerical value.
            - An error occurs during the conversion of the elevation value to float.
    """
    url = f"https://api.open-meteo.com/v1/elevation?latitude={lat}&longitude={lon}"
    try:
        response = requests.get(url, timeout=30) # Added timeout
        response.raise_for_status()
        data = response.json()
        if "elevation" in data and isinstance(data["elevation"], list) and data["elevation"]:
            altitude = float(data["elevation"][0])
            logger.debug(f"Fetched altitude {altitude}m for ({lat}, {lon}).")
            return altitude
        else:
            logger.warning(f"Could not retrieve valid altitude for ({lat}, {lon}). Response: {data}")
            return None
    except requests.exceptions.RequestException as e:
        logger.error(f"Open-Meteo Elevation API request failed: {e}")
        return None
    except (json.JSONDecodeError, ValueError, TypeError) as e:
        logger.error(f"Error processing altitude data for ({lat}, {lon}): {e}")
        return None

def _get_standard_timezone_offset(lat: float, lon: float, logger: logging.Logger) -> Optional[int]:
    """Gets the standard UTC offset (without DST) in hours for given coordinates.

    Uses `timezonefinder` to determine the IANA timezone name (e.g., 'Europe/Berlin') for the given latitude and
    longitude. Then, uses `pytz` to calculate the standard UTC offset for that timezone, deliberately ignoring Daylight
    Saving Time (DST). This is achieved by comparing the UTC offsets on January 1st and July 1st of the current year and
    selecting the minimum offset, which typically represents the standard time offset. This fixed, standard offset is
    often required for consistent solar geometry calculations which rely on a standard meridian.

    Args:
        lat (float): The latitude of the location in decimal degrees.
        lon (float): The longitude of the location in decimal degrees.
        logger (logging.Logger): Logger instance used for logging debug messages (e.g., determined timezone and offset)
            and recording warnings or errors encountered during the timezone lookup or offset calculation process.

    Returns:
        Optional[int]: The standard UTC offset in whole hours (e.g., 1 for CET,
            -5 for EST) if successful. Returns None if:
            - `timezonefinder` or `pytz` libraries are not installed.
            - `timezonefinder` cannot determine a timezone name for the coordinates.
            - `pytz` cannot find the timezone information for the determined name.
            - An error occurs during the calculation of UTC offsets for the sample dates.
    """
    try:
        tf = TimezoneFinder()
        timezone_str = tf.timezone_at(lng=lon, lat=lat)
        if timezone_str:
            try:
                tz = pytz.timezone(timezone_str)
                # Find a date that is definitely *not* in DST for this timezone.
                # January 1st is usually safe for Northern Hemisphere timezones.
                # For global safety, check both Jan 1st and Jul 1st and take the minimum offset.
                # Alternatively, many pytz timezone objects have DST info, but accessing
                # the base offset directly can be complex. A simpler robust way:
                now = datetime.now() # Use current year
                jan_dt = datetime(now.year, 1, 1)
                jul_dt = datetime(now.year, 7, 1)

                # Attach timezone info to the sample dates
                jan_dt_tz = tz.localize(jan_dt)
                jul_dt_tz = tz.localize(jul_dt)

                # Get the UTC offsets for these dates
                offset_jan_sec = jan_dt_tz.utcoffset().total_seconds() # type: ignore
                offset_jul_sec = jul_dt_tz.utcoffset().total_seconds() # type: ignore

                # The standard offset is usually the minimum of the two (non-DST offset)
                standard_offset_sec = min(offset_jan_sec, offset_jul_sec)
                standard_offset_hours = int(standard_offset_sec / 3600)

                logger.debug(
                    f"Determined timezone '{timezone_str}' with standard offset UTC{standard_offset_hours:+d} "
                    f"for ({lat}, {lon})."
                )
                return standard_offset_hours
            except Exception as tz_e:
                 logger.error(f"Could not determine standard timezone offset for {timezone_str}: {tz_e}")
                 return None
        else:
            logger.warning(f"Could not find timezone for coordinates ({lat}, {lon}).")
            return None
    except Exception as e:
        logger.error(f"TimezoneFinder failed for ({lat}, {lon}): {e}")
        return None

def _reproject_coordinates(coords: List[Tuple[float, float]], source_crs_str: str, target_crs_str: str,
                          logger: logging.Logger) -> Optional[List[Tuple[float, float]]]:
    """Reprojects a list of coordinates from a source CRS to a target CRS using pyproj.

    Takes a list of coordinate pairs (longitude, latitude) and transforms them from the specified source Coordinate
    Reference System (CRS) to the target CRS. It handles the creation of pyproj CRS and Transformer objects and performs
    the transformation, ensuring the input and output coordinate order is consistently (longitude, latitude). Includes
    validation for non-finite results after transformation.

    Args:
        coords (List[Tuple[float, float]]): A list of coordinate tuples, where each tuple represents (longitude,
            latitude) in the source CRS.
        source_crs_str (str): A string representation recognized by pyproj for the source CRS (e.g., "EPSG:4326").
        target_crs_str (str): A string representation recognized by pyproj for the target CRS (e.g., "EPSG:25832").
        logger (logging.Logger): Logger instance used for logging errors encountered during CRS handling or the
            transformation process.

    Returns:
        Optional[List[Tuple[float, float]]]: A list of reprojected coordinate tuples in (longitude, latitude) order
            according to the target CRS. Returns None if:
            - The `pyproj` library is not installed.
            - An invalid CRS string is provided (`pyproj.exceptions.CRSError`).
            - An error occurs during the transformation process.
            - The transformation results in non-finite coordinate values (e.g., infinity), indicating a potential issue
                with the input coordinates or the transformation itself.
    """
    try:
        source_crs = CRS.from_string(source_crs_str)
        target_crs = CRS.from_string(target_crs_str)
        # always_xy=True ensures input and output are (longitude, latitude) order
        transformer = Transformer.from_crs(source_crs, target_crs, always_xy=True)
        reprojected = [transformer.transform(lon, lat) for lon, lat in coords]
        # Check for invalid transformations (often result in inf or large numbers)
        if any(not np.isfinite(coord[0]) or not np.isfinite(coord[1]) for coord in reprojected):
             logger.error(f"Invalid coordinates after reprojection from {source_crs_str} to {target_crs_str}.")
             return None
        return reprojected
    except CRSError as e:
        logger.error(f"CRS error during reprojection from {source_crs_str} to {target_crs_str}: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error during coordinate reprojection: {e}")
        return None

def _calculate_polygon_area(coords: List[Tuple[float, float]], logger: logging.Logger) -> Optional[float]:
    """Calculates the area of a polygon defined by coordinates in a projected CRS.

    Assumes the input coordinates are in a projected Coordinate Reference System (CRS) where Euclidean area calculations
    are meaningful (e.g., UTM, national grids). It creates a Shapely Polygon, validates its geometry (attempting a fix
    if needed), and returns its calculated area.

    Args:
        coords (List[Tuple[float, float]]): A list of coordinate tuples defining the vertices of the polygon. The order
            should define the polygon boundary. Coordinates are expected as (x, y) or (longitude, latitude) depending on
            the projected CRS used.
        logger (logging.Logger): Logger instance used for logging warnings (e.g., insufficient vertices, invalid
            geometry, non-positive area) or errors encountered during the calculation.

    Returns:
        Optional[float]: The calculated area of the polygon in the square units of the input CRS (e.g., square meters
            for UTM). Returns None if:
            - `shapely` library is not installed.
            - The polygon has fewer than 3 vertices.
            - The polygon geometry is invalid and cannot be fixed by buffering.
            - The calculated area is zero or negative.
            - A Shapely/GEOS error occurs during area calculation.
            - Any other unexpected error occurs.
    """
    if len(coords) < 3:
        logger.warning("Cannot calculate area for polygon with less than 3 vertices.")
        return None
    try:
        # Ensure the polygon is closed (first and last points are the same)
        if coords[0] != coords[-1]:
            coords.append(coords[0])
        polygon = Polygon(coords)
        if not polygon.is_valid:
            logger.warning(f"Polygon geometry is invalid, attempting to buffer: {polygon.wkt}")
            # Attempt to fix invalid geometry using buffer(0)
            polygon = polygon.buffer(0)
            if not polygon.is_valid or polygon.is_empty:
                 logger.error("Polygon geometry is invalid and could not be fixed.")
                 return None
        area = polygon.area
        if area <= 0:
             logger.warning(f"Calculated polygon area is zero or negative ({area}).")
             return None # Or return 0.0 if that's acceptable
        return area
    except GEOSException as e:
        logger.error(f"Shapely error calculating polygon area: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error calculating polygon area: {e}")
        return None

def process_osm_data(
    osm_data: Dict[str, Any],
    input_lat: float,
    input_lon: float,
    default_params: Dict[str, Any],
    logger: logging.Logger
) -> Optional[Tuple[List[geojson.Feature], List[Dict[str, Any]], str]]:
    """Processes raw OSM building data into GeoJSON features and parameter dictionaries.

    Extracts building footprints ('ways' tagged with 'building') from OSM data, calculates relevant geometric and
    geographic properties (centroid, altitude, timezone offset, area in a projected CRS), and formats the results.

    Args:
        osm_data (Dict[str, Any]): The raw JSON data retrieved from the Overpass API, expected to contain an 'elements'
            list with nodes and ways.
        input_lat (float): The latitude of the original query center point. Used for determining the country and
            potentially CRS if not derived per-building.
        input_lon (float): The longitude of the original query center point.
        default_params (Dict[str, Any]): A dictionary containing default values for building parameters (e.g., category,
            archetype, year_of_construction) that are not typically available directly from OSM.
        logger (logging.Logger): Logger instance for logging progress and issues.

    Returns:
        Optional[Tuple[List[geojson.Feature], List[Dict[str, Any]], str]]: A tuple containing:
            - A list of GeoJSON Feature objects, each representing a building. The geometry uses coordinates reprojected
                to the determined target CRS.
            - A list of dictionaries, each containing calculated and default parameters for a building, suitable for
                creating a DataFrame or CSV.
            - A string indicating the target CRS used for reprojection and area calculation. Returns None if no valid
                building elements are found or processed, or if essential components like nodes are missing from the
                input data.
    """
    elements = osm_data.get("elements", [])
    if not elements:
        logger.error("No elements found in OSM data to process.")
        return None

    # Create a dictionary for quick node lookup {node_id: (lon, lat)}
    nodes = {el["id"]: (el["lon"], el["lat"]) for el in elements if el["type"] == "node"}
    if not nodes:
        logger.error("No nodes found in OSM data, cannot construct ways.")
        return None

    geojson_features: List[geojson.Feature] = []
    building_params_list: List[Dict[str, Any]] = []

    # Determine Country and Standardize Name
    raw_country_name = _get_country(
        lat=input_lat,
        lon=input_lon,
        logger=logger
    )
    standardized_country_name = "Unknown" # Default if lookup fails

    if raw_country_name:
        # Convert raw name to lowercase for lookup in our map
        raw_country_lower = raw_country_name.lower()
        # Look up in the map; default to the raw name (capitalized) if not found
        english_name = LOCAL_TO_ENGLISH_COUNTRY_MAP.get(raw_country_lower, raw_country_name.capitalize())
        standardized_country_name = english_name
        logger.info(f"Standardized country name to: '{standardized_country_name}' (from raw: '{raw_country_name}')")
    else:
        logger.warning("Could not determine country; using 'Unknown'.")

    # Determine CRS based on Standardized English Name
    target_crs_str = _get_crs_for_country(
        # Pass standardized name, or None if it remained "Unknown"
        standardized_english_country=standardized_country_name if standardized_country_name != "Unknown" else None,
        logger=logger
    )
    source_crs_str = "EPSG:4326" # OSM data is in WGS 84

    building_counter = 0
    for el in elements:
        if el["type"] == "way" and "tags" in el and el["tags"].get("building"):
            node_ids = el.get("nodes", [])
            if not node_ids or len(node_ids) < 3: # Need at least 3 nodes for a polygon
                logger.debug(f"Skipping way {el['id']} - insufficient nodes.")
                continue

            # Get coordinates for the way's nodes
            way_coords_wgs84 = []
            missing_node = False
            for node_id in node_ids:
                if node_id in nodes:
                    way_coords_wgs84.append(nodes[node_id])
                else:
                    logger.warning(f"Node {node_id} referenced by way {el['id']} not found in data. Skipping way.")
                    missing_node = True
                    break
            if missing_node or not way_coords_wgs84:
                continue

            # Ensure polygon is closed for GeoJSON and centroid calculation
            if way_coords_wgs84[0] != way_coords_wgs84[-1]:
                 way_coords_wgs84.append(way_coords_wgs84[0])

            # 1. Create WGS84 Polygon for centroid calculation
            try:
                wgs84_polygon = geojson.Polygon([way_coords_wgs84])
            except Exception as e:
                 logger.error(f"Failed to create WGS84 Polygon for way {el['id']}: {e}")
                 continue

            # 2. Calculate Centroid (lat, lon)
            centroid = _calculate_centroid(
                polygon=wgs84_polygon,
                logger=logger
            )
            if centroid is None:
                logger.warning(f"Could not calculate centroid for way {el['id']}. Skipping.")
                continue
            centroid_lat, centroid_lon = centroid

            # 3. Get Altitude for centroid
            altitude = _get_altitude(
                lat=centroid_lat,
                lon=centroid_lon,
                logger=logger
            )
            # Use np.nan for missing optional numeric values for better pandas handling
            altitude_val = float(altitude) if altitude is not None else np.nan

            # 4. Get Timezone offset for centroid
            standard_tz_offset = _get_standard_timezone_offset( # Call the new function
                lat=centroid_lat,
                lon=centroid_lon,
                logger=logger
            )
            standard_tz_offset_val = int(standard_tz_offset) if standard_tz_offset is not None else np.nan

            # 5. Reproject coordinates to target CRS for area calculation and GeoJSON
            # Use the original (potentially unclosed) list for reprojection if needed
            reproject_input_coords = [nodes[nid] for nid in el.get("nodes", []) if nid in nodes]
            if len(reproject_input_coords) < 3: continue # Check again

            reprojected_coords = _reproject_coordinates(
                coords=reproject_input_coords,
                source_crs_str=source_crs_str,
                target_crs_str=target_crs_str,
                logger=logger
            )
            if reprojected_coords is None:
                logger.warning(f"Could not reproject coordinates for way {el['id']}. Skipping.")
                continue

            # Ensure reprojected coords form a closed loop for area calculation and GeoJSON
            if reprojected_coords[0] != reprojected_coords[-1]:
                 reprojected_coords.append(reprojected_coords[0])

            # 6. Calculate Area using reprojected coordinates
            area = _calculate_polygon_area(
                coords=reprojected_coords,
                logger=logger
            )
            area_val = float(area) if area is not None else np.nan

            # --- Prepare Outputs ---
            building_counter += 1
            building_id = f"B{str(building_counter).zfill(3)}"

            # 7. Create GeoJSON Feature
            feature = geojson.Feature(
                geometry=geojson.Polygon([reprojected_coords]), # Use reprojected coords
                properties={
                    "building_id": building_id,
                    "osm_id": el["id"],
                    "centroid_latitude": centroid_lat,
                    "centroid_longitude": centroid_lon,
                    "altitude_m": altitude_val,
                    "area_m2": area_val,
                    "crs": target_crs_str,
                    "osm_tags": el.get("tags", {}) # Include original tags
                }
            )
            geojson_features.append(feature)

            # 8. Create Dictionary for CSV row (matching target structure)
            building_param_row = {
                "building_id": building_id,
                "country": standardized_country_name if standardized_country_name else "Unknown",
                "latitude": centroid_lat,
                "longitude": centroid_lon,
                "altitude": altitude_val,
                "time_zone": standard_tz_offset_val, # UTC offset hours
                # Use default values from config
                "category": default_params.get("category", "unknown"),
                "archetype": default_params.get("archetype", "unknown"),
                "refurbishment": default_params.get("refurbishment", "unknown"),
                "year_of_construction": default_params.get("year_of_construction", np.nan),
                "number_of_floors": default_params.get("number_of_floors", np.nan),
                "floor_height": default_params.get("floor_height", np.nan),
                # Use calculated area as building_foot_print
                "building_foot_print": area_val,
                # Add OSM ID for reference if needed
                "osm_way_id": el["id"],
            }
            building_params_list.append(building_param_row)

            logger.debug(f"Processed building {building_id} (OSM Way {el['id']}).")

    if not geojson_features:
        logger.warning("No valid building features could be processed from the OSM data.")
        return None

    logger.info(f"Successfully processed {len(geojson_features)} building features.")
    return geojson_features, building_params_list, target_crs_str

@hydra.main(config_path="../configs", config_name="main", version_base=None)
def main(cfg: DictConfig) -> None:
    """Main function to process geo-information and initialize district building parameters."""
    # Setup logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    # Initialize DataSetHandlers
    dataset_handler_geo = DataSetHandler(
        target_dir=cfg.district_building_params_initialization.paths.target_dir_geo,
        experiment_id=cfg.experiment_id,
    )
    dataset_handler_building_params = DataSetHandler(
        target_dir=cfg.district_building_params_initialization.paths.target_dir_building_params,
        experiment_id=cfg.experiment_id,
    )
    # --- Main Processing Steps ---
    try:
        # 1. Get OSM Data
        osm_data = _get_osm_buildings(
            lat=cfg.district_building_params_initialization.location.latitude,
            lon=cfg.district_building_params_initialization.location.longitude,
            radius=cfg.district_building_params_initialization.location.radius,
            logger=logger
        )
        if osm_data is None:
            logger.error("Failed to retrieve building data from OSM. Exiting.")
            return # Exit if we can't get the initial data

        # 2. Process OSM Data
        processed_data = process_osm_data(
            osm_data=osm_data,
            input_lat=cfg.district_building_params_initialization.location.latitude,
            input_lon=cfg.district_building_params_initialization.location.longitude,
            # Convert OmegaConf DictConfig to a standard dictionary for easier access
            default_params=dict(cfg.district_building_params_initialization.default_values),
            logger=logger
        )

        if processed_data is None:
            logger.error("Failed to process OSM data into features and parameters. Exiting.")
            return # Exit if processing fails

        geojson_features, building_params_list, target_crs = processed_data

        # 3. Prepare Outputs
        # GeoJSON
        feature_collection = geojson.FeatureCollection(
            features=geojson_features,
            crs={
                "type": "name",
                "properties": {"name": target_crs}
            }
        )
        # CSV - Convert list of dicts to DataFrame
        # Define column order explicitly for consistency
        csv_columns = [
            "building_id", "country", "latitude", "longitude", "altitude", "time_zone",
            "category", "archetype", "refurbishment", "year_of_construction",
            "number_of_floors", "floor_height", "building_foot_print", "osm_way_id"
        ]
        df_building_params = pd.DataFrame(building_params_list, columns=csv_columns)

        # 4. Save Outputs using DataSetHandler
        geojson_filename = "district_buildings.geojson"
        csv_filename = "building_params.csv"

        logger.info(f"Saving GeoJSON to {os.path.join(dataset_handler_geo.target_dir or '', geojson_filename)}")
        # DataSetHandler.save_json works for GeoJSON structure
        dataset_handler_geo.save_json(feature_collection, geojson_filename)

        logger.info(f"Saving building parameters CSV to {os.path.join(dataset_handler_building_params.target_dir or '', csv_filename)}")
        dataset_handler_building_params.save_csv(
            df=df_building_params,
            file_name=csv_filename,
            index=False,
        )

        logger.info("Successfully generated and saved GeoJSON and building parameters CSV.")

    except FileNotFoundError as e:
        logger.error(f"Output directory error: {e}. Check permissions or path validity.")
    except requests.exceptions.RequestException as e:
         logger.error(f"An external API request failed during processing: {e}", exc_info=True)
    except ImportError as e:
         logger.error(f"A required library is missing: {e}. Please install it (e.g., pip install timezonefinder pytz).")
    except Exception as e:
        logger.error(f"An unexpected error occurred during the main process: {e}", exc_info=True)

    finally:
        logger.info("District building parameter initialization script finished.")


if __name__ == "__main__":
    main()