"""This script contains a basic building class that holds parameters for heat demand calculation."""

from typing import Any, Dict, List, Optional
import logging

import math
import numpy as np

from src.utils.zone import Zone

ARCHETYPE_AGNOSTIC_COMPONENTS = {"InnerWall", "Ceiling", "Floor"}

class Building:
    """Represents a building with its physical and geographical characteristics.

    This class stores parameters necessary for building energy simulations.
    It includes location data, construction details, geometric approximations, and methods to process
    building envelope components based on archetype data.

    Args:
        building_id (str): The unique identifier of the building.
        country (str): The country the building is located in.
        longitude (float): The longitude of the building location.
        latitude (float): The latitude of the building location.
        altitude (float): The altitude of the building location (meters above sea level).
        time_zone (int): The time zone offset from UTC for the building location.
        category (str): The category the building belongs to (e.g., 'residential').
        archetype (str): The TABULA archetype the building belongs to (e.g., 'single_family_house').
        refurbishment (str): The refurbishment status (e.g., 'standard', 'retrofit').
        year_of_construction (int): The year of construction of the building.
        number_of_floors (int): The number of floors within the building.
        floor_height (float): The average height of the building floors (m).
        building_foot_print (float): The building foot print or energy reference area of the building (m²).

    Attributes:
        building_id (str): Unique identifier.
        country (str): Location country.
        longitude (float): Location longitude.
        latitude (float): Location latitude.
        altitude (float): Location altitude (m).
        time_zone (int): Location time zone offset from UTC.
        category (str): Building category.
        archetype (str): Building archetype.
        refurbishment (str): Building refurbishment status.
        year_of_construction (int): Year built.
        number_of_floors (int): Number of floors.
        floor_height (float): Average floor height (m).
        building_foot_print (float): Building foot print (m²), used as energy reference area (A).
        beta (list[float]): Assumed slope angles for building surfaces [South, West, North, East, Roof] (degrees).
        gamma (list[float]): Assumed surface azimuth angles [South, West, North, East, Roof] (degrees).
        envelope_components (Dict[str, Dict[str, float]]): Dictionary storing calculated properties
            (like U-value, heat capacity) for each building envelope component (e.g., 'OuterWall', 'Window').
        A (float): Energy reference area (m²).
        volume (float): Approximated internal volume of the building (m³).
        zones (Dict[str, Zone]): Dictionary holding the thermal Zone objects defined for this building.
        usage_zone_fractions_data (Dict[str, Any] | None): Raw data loaded for zone fractions.
        usage_zone_conditions_data (Dict[str, Any] | None): Raw data loaded for zone conditions.
        logger (logging.Logger): Logger instance for the class.
    """

    def __init__(
        self,
        building_id: str,
        country: str,
        longitude: float,
        latitude: float,
        altitude: float,
        time_zone: int,
        category: str,
        archetype: str,
        refurbishment: str,
        year_of_construction: int,
        number_of_floors: int,
        floor_height: float,
        building_foot_print: float,

    ) -> None:
        self.building_id = building_id
        self.country = country
        self.longitude = longitude
        self.latitude = latitude
        self.altitude = altitude
        self.time_zone = time_zone
        self.category = category # e.g., 'residential'
        self.archetype = archetype # e.g., 'single_family_house'
        self.refurbishment = refurbishment # e.g., 'standard' or 'retrofit'
        self.year_of_construction = year_of_construction
        self.number_of_floors = number_of_floors
        self.floor_height = floor_height
        self.building_foot_print = building_foot_print

        # Assumed slope angle of building components in South, West, North, East, Roof
        self.beta = [90, 90, 90, 90, 0]

        # Surface azimuth angles
        # South=0, West=90, North=180, East=270, Roof=0 (convention may vary)
        self.gamma = [0.0, 90.0, 180.0, 270.0, 0.0]

        # Initialize building components (populated by create_envelope_components)
        self.envelope_components: Dict[str, Dict[str, float]] = {}

        # Geometry results (populated by create_geometry)
        self.component_variant_areas: Dict[str, float] = {}
        self.total_component_areas: Dict[str, float] = {}
        self.wall_areas_oriented: np.ndarray = np.zeros(6) # S, W, N, E, Roof, Floor (Opaque)
        self.window_areas_oriented: np.ndarray = np.zeros(6) # S, W, N, E, Roof, Floor (Transparent)
        self.averaged_component_properties: Dict[str, Dict[str, float]] = {}

        self.A = building_foot_print * number_of_floors # Energy reference area
        self.volume = building_foot_print * floor_height * number_of_floors # Approximation

        # Initialize zone objects and related input data
        self.zones: Dict[str, Zone] = {}
        self.usage_zone_fractions_data: Optional[Dict[str, Any]] = None
        self.usage_zone_conditions_data: Optional[Dict[str, Any]] = None

        # Initialize logger
        self.logger = logging.getLogger(__name__)
        self.logger.info(f"Initializing Building: {building_id} (Arch: {archetype}, Year: {year_of_construction}, "
                         f"Refurbishment: {refurbishment}, Area: {self.A} m²)")


    def _get_tabula_archetype_code(self) -> str | None:
        """Maps internal archetype key to TABULA code (e.g., SFH, MFH)."""
        archetype_map = {
            "single_family_house": "SFH",
            "terraced_house": "TH",
            "multi_family_house": "MFH",
            "apartment_block": "AB",
            # Add other mappings as needed
        }
        code = archetype_map.get(self.archetype.lower())
        if not code:
             self.logger.error(f"Cannot map archetype key '{self.archetype}' to TABULA code (e.g., SFH, MFH).")
        return code

    @staticmethod
    def _calculate_specific_heat_capacity(
            layer_thicknesses: np.ndarray,
            layer_densities: np.ndarray,
            layer_heat_capacities: np.ndarray,
            iso_standard_depth: float = 0.1,  # d_iso from original code, typically 0.1 m
    ) -> float:
        """Computes the effective specific heat capacity per unit area of a component.

        This calculation follows the methodology described in ISO 13786:2017, Annex A.2.4,
        considering the thermal mass up to a defined effective thickness.

        Args:
            layer_thicknesses (np.ndarray): Array of layer thicknesses (m).
            layer_densities (np.ndarray): Array of layer densities (kg/m³).
            layer_heat_capacities (np.ndarray): Array of layer specific heat capacities (J/kgK).
            iso_standard_depth (float): Maximum depth from the internal surface considered
                for thermal mass calculation, as per ISO 13786 (m). Defaults to 0.1m.

        Returns:
            float: Effective heat capacity per unit area (kappa, J/m²K). Returns 0.0 if no
                   layers are provided or if effective thickness is zero.
        """
        total_thickness = np.sum(layer_thicknesses)
        # Effective thickness for capacity calculation (d_t in original code)
        effective_thickness = min(0.5 * total_thickness, iso_standard_depth)

        cumulative_thickness = 0.0
        kappa = 0.0  # Effective heat capacity per area

        for i in range(len(layer_thicknesses)):
            thickness = layer_thicknesses[i]
            density = layer_densities[i]
            cp = layer_heat_capacities[i]

            # If the layer is fully within the effective depth
            if cumulative_thickness + thickness <= effective_thickness:
                kappa += thickness * density * cp
                cumulative_thickness += thickness

            # If the layer is partially within the effective depth
            elif cumulative_thickness < effective_thickness:
                partial_thickness = effective_thickness - cumulative_thickness
                kappa += partial_thickness * density * cp
                cumulative_thickness = effective_thickness  # Stop accumulating
                break  # No need to check further layers

            # If the layer is completely outside the effective depth
            else:
                break  # Stop accumulating

        return kappa

    @staticmethod
    def _calculate_u_value(
            layer_thicknesses: np.ndarray,
            layer_conductivities: np.ndarray,
            inner_convection: float,
            inner_radiation: float,
            outer_convection: float,
            outer_radiation: float,
    ) -> float:
        """Calculates the U-value (thermal transmittance) of a multi-layer component.

        The U-value represents the rate of heat transfer through a component per unit area per degree temperature
        difference. It considers conductive resistance of layers and convective/radiative resistance at the surfaces.

        Args:
            layer_thicknesses (np.ndarray): Array of layer thicknesses (m).
            layer_conductivities (np.ndarray): Array of layer thermal conductivities (W/mK).
            inner_convection (float): Inner surface convection heat transfer coefficient (W/m²K). Used if
                inner_surface_resistance is None.
            inner_radiation (float): Inner surface radiation heat transfer coefficient (W/m²K). Used if
                inner_surface_resistance is None.
            inner_surface_resistance (float | None): Direct input for inner surface thermal resistance (Rsi, m²K/W).
                If provided, inner_convection/radiation are ignored.
            outer_convection (float): Outer surface convection heat transfer coefficient (W/m²K). Used if
                outer_surface_resistance is None.
            outer_radiation (float): Outer surface radiation heat transfer coefficient (W/m²K). Used if
                outer_surface_resistance is None.
            outer_surface_resistance (float | None): Direct input for outer surface thermal resistance (Rse, m²K/W).
                If provided, outer_convection/radiation are ignored.

        Returns:
            float: U-value (W/m²K). Returns float('inf') if total resistance is zero or negative.
        """
        # Inner surface resistance (Rsi)
        r_si = 1.0 / (inner_convection + inner_radiation) if (inner_convection + inner_radiation) > 0 else 0

        # Outer surface resistance (Rse)
        r_se = 1.0 / (outer_convection + outer_radiation) if (outer_convection + outer_radiation) > 0 else 0

        # Sum of layer resistances
        r_layers = np.sum(layer_thicknesses / layer_conductivities)

        # Total thermal resistance (R_tot)
        r_total = r_si + r_layers + r_se

        # U-value
        u_value = 1.0 / r_total if r_total > 0 else float('inf')  # Avoid division by zero

        return u_value

    def _find_matching_elements(
            self,
            component_type: str,
            elements_data: Dict[str, Any]
    ) -> Dict[str, Dict[str, Any]]:
        """Finds the element data matching the building's properties from archetype data.

        This method searches the provided `elements_data` dictionary for an entry that corresponds to the specified
        `component_type` (e.g., "OuterWall") and matches the building's `year_of_construction`, `archetype`, and
        `refurbishment` status. It handles both archetype-specific and archetype-agnostic components based on naming
        conventions and the `ARCHETYPE_AGNOSTIC_COMPONENTS` set.

        Args:
            component_type (str): The type of component to find (e.g., "OuterWall", "Window").
            elements_data (Dict[str, Any]): A dictionary where keys are element identifiers (potentially including
                type, year range, archetype, refurbishment status) and values are dictionaries containing element
                properties (layers, materials, etc.).

        Returns:
            Dict[str, Dict[str, Any]]: A dictionary where keys are the specific variant identifiers found
                (e.g., "standard_1", "retrofit_2", "standard") and values are the corresponding element data
                dictionaries. Returns an empty dictionary if no matches are found.
        """
        self.logger.debug(f"Searching for {component_type} variants for year {self.year_of_construction}, archetype "
                          f"{self.archetype}, refurbishment base '{self.refurbishment}'")

        target_archetype_code = self._get_tabula_archetype_code()

        target_refurb_base = self.refurbishment.lower()
        if target_refurb_base not in ["standard", "retrofit"]:
             self.logger.error(f"Building {self.building_id}: Invalid refurbishment status '{self.refurbishment}'.")
             return {} # Return empty dict on error

        found_elements: Dict[str, Dict[str, Any]] = {}

        for key, element_data in elements_data.items():
            # Basic component type check (case-insensitive)
            if not key.lower().startswith(component_type.lower() + '_'):
                continue
            if "_adv_" in key.lower(): # Ignore 'adv'
                continue

            # Check Year
            if "building_age_group" not in element_data:
                self.logger.warning(f"Skipping element '{key}': Missing 'building_age_group'.")
                continue
            min_year, max_year = element_data["building_age_group"]
            if not (min_year <= self.year_of_construction <= max_year):
                continue

            # --- Key Parsing and Matching Logic ---
            parts = key.split('_')
            num_parts = len(parts)
            variant_key = None # e.g., "standard_1", "retrofit_2", "standard"
            matched = False

            try:
                # Case 1: Archetype-specific key (e.g., ..._standard_1_SFH)
                # Expects format like: Type_[years]_source_RefurbStatus_Number_Archetype
                if num_parts >= 7 and parts[-1].isupper():
                    element_archetype_code = parts[-1]
                    # Check if archetype matches (or if target_archetype_code is None but we found one anyway)
                    if element_archetype_code == target_archetype_code:
                        potential_variant_key = f"{parts[-3]}_{parts[-2]}" # e.g., "standard_1"
                        # Check if it starts with the required base refurbishment status
                        if potential_variant_key.startswith(target_refurb_base + "_") and parts[-2].isdigit():
                            variant_key = potential_variant_key
                            matched = True
                            self.logger.debug(f"Potential archetype-specific match: {key} with variant {variant_key}")

                # Case 2: Archetype-agnostic key (e.g., ..._standard)
                # Expects format like: Type_[years]_source_RefurbStatus
                elif num_parts >= 5 and component_type in ARCHETYPE_AGNOSTIC_COMPONENTS:
                    potential_variant_key = parts[-1] # e.g., "standard"
                    if potential_variant_key == target_refurb_base:
                         variant_key = potential_variant_key
                         matched = True
                         self.logger.debug(f"Potential archetype-agnostic match: {key} with variant {variant_key}")

                # Add matched element if found and not already added
                if matched and variant_key and variant_key not in found_elements:
                     found_elements[variant_key] = element_data
                     self.logger.debug(f"Confirmed match for variant '{variant_key}': {key}")
                # else: No match for this key structure/content

            except IndexError:
                 self.logger.warning(f"Skipping element '{key}': Error parsing key structure (IndexError).")
                 continue
            except Exception as e:
                 self.logger.warning(f"Skipping element '{key}': Unexpected error during parsing - {e}")
                 continue

        if not found_elements:
            self.logger.warning(f"Building {self.building_id}: No matching variants found for {component_type} "
                            f"(Year={self.year_of_construction}, Arch={self.archetype}, Refurb={self.refurbishment}).")

        return found_elements


    def _process_component(
            self,
            component_type: str,
            element_data: Dict[str, Any],
            material_data: Dict[str, Any]
    ) -> Dict[str, float] | None:
        """Processes a single building component element to calculate its thermal properties.

        This method takes the matched element data for a specific component type (e.g., "OuterWall") and the global
        material data. It extracts layer information, retrieves material properties, and calculates the U-value and
        effective heat capacity per unit area for the component. It also handles specific properties like g-value for
        windows or solar absorptance for opaque surfaces.

        Args:
            component_type (str): The type of the component being processed (e.g., "OuterWall", "Window").
            element_data (Dict[str, Any]): The dictionary containing the specific data for this component element,
                typically retrieved by `_find_matching_element`. Expected to contain 'layer' information and surface
                resistance coefficients.
            material_data (Dict[str, Any]): A dictionary containing properties for all available materials, keyed by
                material ID.

        Returns:
            Dict[str, float] | None: A dictionary containing the calculated properties (e.g., 'U_value',
                'heat_capacity', 'g_value', 'solar_absorptance') for the component, or None if processing fails due to
                missing data or errors.
        """
        if not element_data or 'layer' not in element_data:
            self.logger.error("Invalid or incomplete element data provided for processing.")
            return None

        layer_thicknesses = []
        layer_densities = []
        layer_conductivities = []
        layer_heat_capacities = []
        layer_solar_absorp = []

        try:
            # Sort layers by key ('0', '1', ...) to ensure correct order
            sorted_layer_keys = sorted(element_data['layer'].keys(), key=int)

            for layer_key in sorted_layer_keys:
                layer_info = element_data['layer'][layer_key]
                thickness = layer_info['thickness']
                material_id = layer_info['material']['material_id']

                if material_id not in material_data:
                    self.logger.error(f"Building {self.building_id}: Material ID '{material_id}' for {component_type} "
                                      f"not found in material templates.")
                    return None # Cannot proceed without material info

                mat_props = material_data[material_id]

                layer_thicknesses.append(thickness)
                layer_densities.append(mat_props['density'])
                layer_conductivities.append(mat_props['thermal_conduc'])
                # Assuming heat_capac in JSON is kJ/kgK -> convert to J/kgK
                layer_heat_capacities.append(mat_props['heat_capac'] * 1000.0)
                layer_solar_absorp.append(mat_props.get('solar_absorp', 0.6))

            if not layer_thicknesses: # Check if any layers were processed
                 self.logger.warning(f"Building {self.building_id}: No layers found or processed for {component_type}.")
                 return None

            # Convert lists to numpy arrays
            np_thicknesses = np.array(layer_thicknesses)
            np_densities = np.array(layer_densities)
            np_conductivities = np.array(layer_conductivities)
            np_heat_capacities = np.array(layer_heat_capacities)

            # Calculate U-value using surface resistances from the element data
            u_value = self._calculate_u_value(
                layer_thicknesses=np_thicknesses,
                layer_conductivities=np_conductivities,
                inner_convection=element_data.get('inner_convection', 2.5), # Default if missing
                inner_radiation=element_data.get('inner_radiation', 5.0),   # Default if missing
                outer_convection=element_data.get('outer_convection', 20.0), # Default if missing
                outer_radiation=element_data.get('outer_radiation', 5.0)    # Default if missing
            )

            # Calculate area-specific heat capacity
            heat_capacity = self._calculate_specific_heat_capacity(
                layer_thicknesses=np_thicknesses,
                layer_densities=np_densities,
                layer_heat_capacities=np_heat_capacities
            )

            # Store results
            component_results = {'U_value': u_value, 'heat_capacity': heat_capacity}

            # Add component-specific properties
            # Use startswith to match suffixed names like "Window1"
            if component_type.startswith("Window"):
                 # Get g-value (Solar Heat Gain Coefficient)
                 g_value = element_data.get('g_value', 0.75) # Typical default if missing
                 component_results['g_value'] = g_value
                 # Often simplify window capacity to 0 in 5R1C models
                 component_results['heat_capacity'] = 0.0
                 self.logger.debug(f"Window processed: U={u_value:.2f}, g={g_value:.2f}")
            # Use startswith to match suffixed names like "OuterWall1"
            elif component_type.startswith("OuterWall") or component_type.startswith("Rooftop"):
                 # Use solar absorptance of the outermost layer for opaque surfaces
                 outer_layer_absorp = layer_solar_absorp[-1] if layer_solar_absorp else 0.6
                 component_results['solar_absorptance'] = outer_layer_absorp
                 self.logger.debug(f"{component_type} processed: U={u_value:.2f}, C={heat_capacity:.0f}, "
                                   f"Absorp={outer_layer_absorp:.2f}")
            else: # GroundFloor, Door etc.
                 self.logger.debug(f"{component_type} processed: U={u_value:.2f}, C={heat_capacity:.0f}")

            return component_results

        except KeyError as e:
            self.logger.error(f"Missing key in element or material data: {e}")
            return None
        except Exception as e:
            self.logger.error(f"Error processing component: {e}")
            return None


    def create_envelope_components(
            self,
            component_data: Dict[str, Any],
            material_data: Dict[str, Any],
    ) -> None:
        """Generates and stores properties for all building envelope components.

        Iterates through base component types, finds all matching variants (_1, _2, etc.) using
        `_find_matching_elements`, processes each variant using `_process_component`, and stores the results in
        `self.envelope_components` with keys like 'OuterWall1', 'OuterWall2', 'InnerWall'.

        Args:
            component_data (Dict[str, Any]): A dictionary containing data for various building element archetypes,
                keyed by element identifiers.
            material_data (Dict[str, Any]): A dictionary containing properties for materials, keyed by material ID.

        Returns:
            None. The results are stored in the `self.envelope_components` attribute. Logs errors if required
                components cannot be processed.
        """
        self.envelope_components = {} # Clear previous results
        self.logger.info(f"Creating envelope components for building {self.building_id}")

        # Define the base component types we are interested in
        base_component_types = [
            "OuterWall", "Rooftop", "GroundFloor", "Window", "Door",
            "InnerWall", "Ceiling", "Floor"
        ]

        processed_variants_count = 0

        for base_comp_type in base_component_types:
            self.logger.debug(f"--- Searching for variants of: {base_comp_type} ---")
            # Find all matching variants for this base type
            matching_elements_dict = self._find_matching_elements(base_comp_type, component_data)

            if not matching_elements_dict:
                self.logger.debug(f"No variants found for {base_comp_type}.")
                continue # Skip to next base type if no variants found

            # Process each found variant
            for variant_key, element_data in matching_elements_dict.items():
                # variant_key is like "standard_1", "retrofit_2", "standard"

                # Determine the suffix for the storage key ("1", "2", or "")
                suffix = ""
                parts = variant_key.split('_')
                if len(parts) == 2 and parts[1].isdigit():
                    suffix = parts[1] # "1" or "2"

                # Construct the final key for storage (e.g., "OuterWall1", "InnerWall")
                storage_key = f"{base_comp_type}{suffix}"

                self.logger.debug(f"Processing variant: {variant_key} -> storing as '{storage_key}'")

                # Calculate properties for this specific variant
                component_properties = self._process_component(storage_key, element_data, material_data) # Pass storage_key for logging inside

                if component_properties:
                    self.envelope_components[storage_key] = component_properties
                    self.logger.info(f"Successfully processed variant '{storage_key}' for building {self.building_id}.")
                    processed_variants_count += 1
                else:
                    self.logger.error(f"Failed to calculate properties for variant '{storage_key}' for building "
                                      f"{self.building_id}.")

        # --- Post-processing check ---
        # Check if at least one variant exists for essential BASE types
        required_base_types = ["OuterWall", "Rooftop", "GroundFloor", "Window"]
        missing_essential = False
        for req_base in required_base_types:
            # Check if any key in envelope_components starts with the required base type
            if not any(key.startswith(req_base) for key in self.envelope_components):
                self.logger.error(
                    f"Building {self.building_id}: NO variant found for essential component type '{req_base}'. "
                    f"Check JSON data and matching criteria.")
                missing_essential = True

        self.logger.info(f"Finished creating envelope components for building {self.building_id}. "
                         f"Total variants processed: {processed_variants_count}.")
        self.logger.debug(f"Final components for {self.building_id}: {self.envelope_components}")


    def _find_matching_fractions(
        self,
        fraction_data: Dict[str, Any]
    ) -> Dict[str, float] | None:
        """Finds the surface area fraction dictionary matching the building's archetype and year of construction.

        Args:
            fraction_data (Dict[str, Any]): A dictionary containing area fraction data. Keys are expected to represent
                specific archetype datasets.

        Returns:
             Dict[str, float] | None: A dictionary mapping archetype component names to their respective surface area
                fractions related to the net surface area.
        """

        self.logger.debug(f"Searching for area fractions for archetype {self.archetype}, "
                          f"year {self.year_of_construction}")

        archetype_code = self._get_tabula_archetype_code()
        if not archetype_code:
            self.logger.error(f"Building {self.building_id}: Could not map archetype '{self.archetype}' to code.")
            return None # Error already logged

        expected_suffix = f"_{archetype_code}"

        # Find the key in fraction_data that matches with expected_suffix
        found_key = None
        archetype_year_list = None
        for key in fraction_data.keys():
            if key.endswith(expected_suffix):
                found_key = key
                archetype_year_list = fraction_data[key]
                self.logger.debug(f"Found matching key '{found_key}' based on suffix '{expected_suffix}'.")
                break # Assume only one key will match the suffix

        if not found_key:
            self.logger.error(f"No key found in fraction data ending with suffix '{expected_suffix}' "
                              f"for archetype code '{archetype_code}'.")
            return None
        if not isinstance(archetype_year_list, list):
            self.logger.error(f"Data found for key '{found_key}' is not a list as expected.")
            return None

        for year_range_entry in archetype_year_list:
            try:
                year_start = int(year_range_entry.get("year_start", -1))
                year_end = int(year_range_entry.get("year_end", -1))
                fractions = year_range_entry.get("fractions")

                if year_start == -1 or year_end == -1 or fractions is None or not isinstance(fractions, dict):
                     self.logger.warning(f"Skipping invalid entry in {found_key}: Missing year/fractions or wrong "
                                         f"format.")
                     continue

                if year_start <= self.year_of_construction <= year_end:
                    self.logger.info(f"Found matching fraction set for year range: {year_start}-{year_end}")
                    return fractions

            except (ValueError, TypeError) as e:
                self.logger.warning(f"Error processing fraction entry in {found_key}: {year_range_entry} - {e}")
                continue

        self.logger.error(f"No matching year range found in fraction data for year {self.year_of_construction} "
                          f"within archetype {found_key}.")

        return None

    def _calculate_average_props(
            self,
            base_types_to_combine: List[str],
            storage_key: str
    ) -> None:
        """Calculates and stores area-weighted average properties for combined archetype components.

        Calculates the total area for these combined components and computes an area-weighted average for each
        numerical property found (e.g., 'U_value', 'heat_capacity').

        The results (total area and the dictionary of averaged properties) are stored in the instance attributes
        `self.total_component_areas` and `self.averaged_component_properties` respectively, using the provided
        `storage_key`.

        Args:
            base_types_to_combine (List[str]): A list of string prefixes. Component variant keys in
                `self.component_variant_areas`.
            storage_key (str): The string key under which the calculated total area and averaged properties dictionary
                will be stored in `self.total_component_areas` and `self.averaged_component_properties`.

        Returns:
            None. The results are stored directly in the building class attributes.
        """
        combined_variants = []
        for base_type in base_types_to_combine:
            combined_variants.extend([
                key for key in self.component_variant_areas if key.startswith(base_type)
            ])

        total_area = 0.0
        weighted_props = {}
        processed_props = set()  # Track properties like 'U_value', 'heat_capacity'

        if not combined_variants:
            self.logger.debug(f"No variants found for base types: {base_types_to_combine}")
            self.total_component_areas[storage_key] = 0.0
            self.averaged_component_properties[storage_key] = {}
            return  # Nothing to average

        for variant_key in combined_variants:
            area = self.component_variant_areas.get(variant_key, 0.0)
            props = self.envelope_components.get(variant_key)  # Properties calculated earlier

            if area > 1e-6 and props:  # Use small threshold for area
                total_area += area
                for prop_name, prop_value in props.items():
                    # Only average numerical properties
                    if isinstance(prop_value, (int, float)):
                        processed_props.add(prop_name)
                        current_sum = weighted_props.get(prop_name, 0.0)
                        weighted_props[prop_name] = current_sum + (prop_value * area)
            elif area > 1e-6 and not props:
                self.logger.warning(f"Area > 0 for {variant_key} but properties missing. Cannot include in "
                                    f"'{storage_key}' average.")

        self.total_component_areas[storage_key] = total_area

        if total_area > 1e-6:
            avg_props_dict = {}
            for prop_name in processed_props:
                avg_props_dict[prop_name] = weighted_props.get(prop_name, 0.0) / total_area
            self.averaged_component_properties[storage_key] = avg_props_dict
            self.logger.info(f"Aggregated '{storage_key}': Total Area={total_area:.2f} m², Avg Props: {avg_props_dict}")
        else:
            self.logger.info(f"Aggregated '{storage_key}': Total Area is effectively 0 m².")
            self.averaged_component_properties[storage_key] = {}  # Ensure key exists

    def create_geometry(
        self,
        component_fractions: Dict[str, Any]
    ) -> None:
        """Calculates component areas based on fractions, averages properties, and distributes them.

        Implementation includes doors in the calculation of average properties and total area for vertical opaque
        facades, storing combined properties under 'OuterWall'.

        Args:
            component_fractions (Dict[str, Any]): Dictionary containing the area fractions per archetype and year range.

        Returns:
            None. Results are stored in instance attributes. Logs errors if critical steps fail.
        """
        self.logger.info(f"Starting geometry creation for building {self.building_id}")
        # Reset results from previous runs if any
        self.component_variant_areas = {}
        self.total_component_areas = {}
        self.averaged_component_properties = {}
        self.wall_areas_oriented.fill(0.0)
        self.window_areas_oriented.fill(0.0)

        # 1. Find the correct set of fractions
        fractions = self._find_matching_fractions(component_fractions)
        if not fractions:
            self.logger.error(f"Building {self.building_id}: Cannot create geometry, missing area fractions.")
            return None

        # 2. Calculate total area for each component VARIANT found in fractions
        #    Only calculate if the component properties were successfully created before.
        expected_variants = list(fractions.keys())
        for comp_key in expected_variants:
            fraction = fractions.get(comp_key, 0.0)
            if fraction < 0:
                 self.logger.warning(f"Negative fraction found for {comp_key} ({fraction}). Using 0.")
                 fraction = 0.0

            if fraction > 0 and comp_key in self.envelope_components:
                area = fraction * self.A
                self.component_variant_areas[comp_key] = area
                self.logger.debug(f"Calculated area for {comp_key}: {area:.2f} m² (Fraction: {fraction})")
            elif fraction > 0 and comp_key not in self.envelope_components:
                 self.logger.warning(f"Fraction > 0 for '{comp_key}' but its properties are missing in "
                                     f"self.envelope_components. Area set to 0.")
                 self.component_variant_areas[comp_key] = 0.0
            # else: fraction is 0, no area needed, don't store.

        # Check if any areas were calculated
        if not self.component_variant_areas:
             self.logger.error(f"Building {self.building_id}: No component variant areas could be calculated. "
                               f"Check fractions and envelope components.")
             return None

        # 3. Aggregate areas and calculate weighted average properties by BASE type
        #    Group Walls + Doors for vertical opaque average

        # --- Calculate averages for each group ---
        self._calculate_average_props(["Window"], "Window")
        self._calculate_average_props(["Rooftop"], "Rooftop")
        self._calculate_average_props(["GroundFloor"], "GroundFloor")
        # Combine Walls and Doors under the 'OuterWall' key for the solver
        self._calculate_average_props(["OuterWall", "Door"], "OuterWall")

        # 4. Distribute total areas into oriented arrays [S, W, N, E, Roof, Floor]
        # Indices: 0=S, 1=W, 2=N, 3=E, 4=Roof, 5=Floor

        # --- Opaque Components ---
        # Use the combined vertical opaque area (stored under "OuterWall" key now)
        total_vert_opaque = self.total_component_areas.get("OuterWall", 0.0)
        vert_opaque_area_per_facade = total_vert_opaque / 4.0 if total_vert_opaque > 0 else 0.0

        total_roof = self.total_component_areas.get("Rooftop", 0.0)
        total_ground = self.total_component_areas.get("GroundFloor", 0.0)

        self.wall_areas_oriented = np.array([
            vert_opaque_area_per_facade, # South (Wall+Door)
            vert_opaque_area_per_facade, # West (Wall+Door)
            vert_opaque_area_per_facade, # North (Wall+Door)
            vert_opaque_area_per_facade, # East (Wall+Door)
            total_roof,                  # Roof
            total_ground                 # Floor
        ])

        # --- Window Components ---
        total_window = self.total_component_areas.get("Window", 0.0)
        win_area_per_facade = total_window / 4.0 if total_window > 0 else 0.0
        self.window_areas_oriented = np.array([
            win_area_per_facade, # South
            win_area_per_facade, # West
            win_area_per_facade, # North
            win_area_per_facade, # East
            0.0,                 # Roof (Assuming no skylights in fractions)
            0.0                  # Floor
        ])

        # Final check for non-negative areas
        self.wall_areas_oriented = np.maximum(0, self.wall_areas_oriented)
        self.window_areas_oriented = np.maximum(0, self.window_areas_oriented)

        self.logger.info(f"Distributed Areas: Opaque(Wall+Door)/Roof/Floor={self.wall_areas_oriented.round(2)}, "
                         f"Windows={self.window_areas_oriented.round(2)}")
        self.logger.info(f"Geometry creation successful for building {self.building_id}")

        return None

    def create_zones(
        self,
        usage_zone_fractions: Dict[str, Any],
        usage_zone_conditions: Dict[str, Any],
        use_simplified_capacity: bool = False, # Option for capacity calc
        building_class_for_simple_capacity: int = 2 # Default medium
        ) -> None:
        """Creates Zone objects for the building based on archetype usage fractions and calculates their thermal
        parameters.

        Args:
            usage_zone_fractions (Dict[str, Any]): Dictionary containing zone area fractions keyed by archetype
                (e.g., "single_family_house").
            usage_zone_conditions (Dict[str, Any]): Dictionary containing usage condition details keyed by zone type
                (e.g., "Living").
            use_simplified_capacity (bool): Passed to Zone.calculate_thermal_parameters.
            building_class_for_simple_capacity (int): Passed to Zone.calculate_thermal_parameters.

        Returns:
            None. Results are stored in instance attributes. Logs errors if critical steps fail.
        """
        self.logger.info(f"Creating zones for building {self.building_id} (Archetype: {self.archetype})")
        self.zones = {} # Clear previous zones if any
        self.usage_zone_fractions_data = usage_zone_fractions # Store for reference
        self.usage_zone_conditions_data = usage_zone_conditions # Store for reference

        # 1. Find the zone fractions for this building's archetype
        archetype_zone_defs = self.usage_zone_fractions_data.get(self.archetype)

        if not archetype_zone_defs or not isinstance(archetype_zone_defs, dict):
            self.logger.error(f"Building {self.building_id}: No valid zone fraction definition found for archetype "
                              f"'{self.archetype}' in usage_zone_fractions data.")
            return # Cannot proceed without zone definitions

        # 2. Iterate through defined zones, create Zone objects, and calculate parameters
        total_fraction = 0.0
        for zone_id, fraction in archetype_zone_defs.items():
            if not isinstance(fraction, (float, int)) or fraction < 0:
                self.logger.warning(f"Building {self.building_id}: Invalid fraction '{fraction}' for zone "
                                    f"'{zone_id}'. Skipping this zone.")
                continue

            if fraction == 0:
                self.logger.debug(f"Building {self.building_id}: Zone '{zone_id}' has fraction 0. Skipping.")
                continue

            total_fraction += fraction

            # Get usage conditions for this zone type
            conditions = self.usage_zone_conditions_data.get(zone_id)
            if not conditions or not isinstance(conditions, dict):
                 self.logger.warning(f"Building {self.building_id}: Usage conditions for zone type '{zone_id}' "
                                     f"not found or invalid in usage_zone_conditions data. Zone will be created "
                                     f"but may lack necessary simulation inputs.")
                 conditions = {} # Use empty dict to avoid errors, but simulation might fail later

            # Create the Zone object
            try:
                zone_obj = Zone(zone_id=zone_id,
                                building=self,
                                fraction=fraction,
                                usage_conditions=conditions)

                # Calculate its thermal parameters
                zone_obj.calculate_thermal_parameters(
                    simplified_capacity=use_simplified_capacity,
                    building_class=building_class_for_simple_capacity
                )

                # Store the zone object
                self.zones[zone_id] = zone_obj
                self.logger.info(f"Successfully created and parameterized zone '{zone_id}' "
                                 f"(Fraction: {fraction:.3f}) for building {self.building_id}.")

            except Exception as e:
                 self.logger.error(f"Building {self.building_id}: Failed to create or parameterize zone "
                                   f"'{zone_id}'. Error: {e}", exc_info=True) # Log traceback

        # 3. Check if total fractions sum reasonably close to 1.0
        if not math.isclose(total_fraction, 1.0, abs_tol=0.01):
            self.logger.warning(f"Building {self.building_id}: Sum of zone fractions ({total_fraction:.3f}) "
                                f"does not equal 1.0. Check usage_zone_fractions data for archetype "
                                f"'{self.archetype}'.")

        self.logger.info(f"Finished creating {len(self.zones)} zones for building {self.building_id}.")
