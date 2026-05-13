"""This script contains a basic building zone class that holds parameters for heat demand calculation."""

import logging

from typing import Any, Dict, Optional, TYPE_CHECKING
import numpy as np

if TYPE_CHECKING:
    from src.utils.building import Building

# Constants based on DIN EN ISO 13790:2008
H_IS = 3.45  # Heat transfer coefficient between indoor air and surface [W/m2K] (Section 7.2.2.2, page 35)
LAMBDA_AT = 4.5 # Factor relating floor area to total surface area of internal elements (Section 7.2.2.2, page 36)
H_MS = 9.1   # Heat transfer coefficient between surfaces and thermal mass [W/m2K] (Section 12.2.2, page 79)
# Default surface resistances (R_se) and emissivities (epsilon) from ZoneParameters.py defaults / heatload.py usage
# Note: These might ideally come from averaged component properties if available and reliable. Using fixed for now.
R_SE_OPAQUE_DEFAULT = 0.04 # m2K/W
R_SE_WINDOW_DEFAULT = 0.04 # m2K/W (ZoneParameters default, heatload used 0.0476) - Sticking to ZP default for now.
EPSILON_OPAQUE_DEFAULT = 0.9 # Based on ZoneParameters default (epsilon_op=0) and heatload usage
# (infraredEmittance = 0.9)
EPSILON_WINDOW_DEFAULT = 0.9 # Based on ZoneParameters default
# Other constants from ZoneParameters.py / ISO 13790
F_W_WINDOW_FRAME = 0.9 # Frame factor for windows (Section 11.4.2) - Assuming 0.9 as used in ZoneParameters
F_SH_GL_WINDOW_SHADING = 1.0 # Shading factor for windows (Section 11.3.2)
# - Assuming 1.0 (no shading) as in ZoneParameters
F_F_WINDOW_BORDER = 0.0 # Border factor for windows (Section 11.3.2) - Assuming 0.0 as in ZoneParameters
DELTA_THETA_ER_SKY = 11 # K, Average difference between ambient air and sky temp (Section 11.4.6)
H_R_EXT_COEFF = 5.0 # W/m2K, Simplified external radiative heat exchange coefficient base (Section 11.4.6)

# Conversion constants
KELVIN_TO_CELSIUS = 273.15

# Form factor to the sky (Fraction of thermal radiation from surface to sky)
# Indices: 0=S, 1=W, 2=N, 3=E, 4=Roof, 5=Floor
F_R_SKY = np.array([0.5, 0.5, 0.5, 0.5, 1.0, 0.0])

class Zone:
    """Represents a thermal zone within a building for energy simulation.

    This class holds geometric, thermal, and usage-related parameters necessary for calculating energy demands using a
    simplified model like the 5R1C method based on DIN EN ISO 13790. It links to a parent `Building` object and
    represents a specific fraction of that building's area and volume, characterized by particular usage conditions.

    Args:
        zone_id (str): A unique identifier for the zone (e.g., "Living", "Office_Floor1").
        building (Building): A reference to the parent `Building` object this zone belongs to.
        fraction (float): The fraction (0.0 to 1.0) of the building's total net leased area (`building.A`) that this
            zone represents.
        usage_conditions (Dict[str, Any]): A dictionary containing parameters that define how the zone is used, such as
            occupancy schedules, internal gain densities, ventilation requirements, and temperature setpoints. This
            dictionary is typically loaded from configuration files specific to the zone's usage type
            (e.g., residential, office).

    Attributes:
        zone_id (str): Identifier for the zone.
        building (Building): Reference to the parent Building object.
        fraction (float): Fraction of the building's net leased area.
        usage_conditions (Dict[str, Any]): Raw dictionary of usage parameters.
        logger (logging.Logger): Logger instance for this zone.
        A_f (float): Floor area of the zone (m²), calculated as `building.A * fraction`.
        volume (float): Volume of the zone (m³), calculated as `building.volume * fraction`.
        zone_wall_areas_oriented (np.ndarray): Array (size 6) containing the zone's share of the building's opaque
            envelope area for each orientation (S, W, N, E, Roof, Floor) (m²).
        zone_window_areas_oriented (np.ndarray): Array (size 6) containing the zone's share of the building's window
            area for each orientation (S, W, N, E, Roof, Floor) (m²).
        A_t (float): Total surface area of internal elements exchanging heat with the zone air (m²). Calculated in
            `calculate_thermal_parameters`.
        H_tr_is (float): Heat transfer coefficient between internal surfaces and the zone air node (W/K). Calculated in
            `calculate_thermal_parameters`.
        C_m (float): Effective thermal capacity of the zone's thermal mass (J/K). Calculated in
            `calculate_thermal_parameters`.
        A_m (float): Effective area associated with the thermal mass (m²). Calculated in `calculate_thermal_parameters`.
        H_tr_w (float): Heat transfer coefficient through windows from the zone air node to the external environment
            (W/K). Calculated in `calculate_thermal_parameters`.
        H_tr_op (float): Heat transfer coefficient through opaque envelope elements (walls, roof, floor) from the zone
            air node to the external environment (W/K). Calculated in `calculate_thermal_parameters`.
        H_tr_ms (float): Heat transfer coefficient between the internal surfaces node and the central thermal mass node
            (W/K). Calculated in `calculate_thermal_parameters`.
        H_tr_em (float): Heat transfer coefficient directly coupling the thermal mass node to the external environment
            (W/K). Calculated in `calculate_thermal_parameters`.
        H_ve (Optional[np.ndarray]): Time series array (length 8760) of the heat transfer coefficient due to ventilation
            (W/K). Calculated in `calculate_usage_profiles`. Can be None if ventilation is not calculated.
        sampling_rate (int): The time step duration for the simulation in seconds (e.g., 3600 for hourly).
            Defaults to 3600.
        g_gl (np.ndarray): Array (size 6) of the effective total solar energy transmittance (g-value) for windows in
            each orientation. Calculated in `calculate_thermal_parameters`.
        A_windows_sol (np.ndarray): Array (size 6) of the effective solar collection area for windows in each
            orientation (m²). Calculated in `calculate_thermal_parameters`.
        A_opaque_sol (np.ndarray): Array (size 6) of the effective solar collection area for opaque surfaces in each
            orientation (m²). Calculated in `calculate_thermal_parameters`.
        Psi_r_windows (np.ndarray): Array (size 6) representing the potential radiative heat flow from windows to the
            sky for each orientation, before scaling by form factor and temperature difference (W). Calculated in
            `calculate_thermal_parameters`.
        Psi_r_opaque (np.ndarray): Array (size 6) representing the potential radiative heat flow from opaque surfaces
            to the sky for each orientation, before scaling by form factor and temperature difference (W). Calculated in
            `calculate_thermal_parameters`.
        internal_gains_people (Optional[np.ndarray]): Time series array (length 8760) of sensible heat gains from people
            (W). Calculated in `calculate_usage_profiles`.
        internal_gains_machines (Optional[np.ndarray]): Time series array (length 8760) of sensible heat gains from
            equipment/machines (W). Calculated in `calculate_usage_profiles`.
        internal_gains_lighting (Optional[np.ndarray]): Time series array (length 8760) of sensible heat gains from
            lighting (W). Calculated in `calculate_usage_profiles`.
        total_internal_gains (Optional[np.ndarray]): Time series array (length 8760) of the total sensible internal
            heat gains (Phi_int) (W), sum of people, machines, and lighting gains. Calculated in
            `calculate_usage_profiles`.
        ventilation_rate_ach (Optional[np.ndarray]): Time series array (length 8760) of the ventilation rate in air
            changes per hour (ACH). Calculated in `calculate_usage_profiles`.
        T_set_heating (Optional[np.ndarray]): Time series array (length 8760) of the heating setpoint temperature (°C).
            Calculated in `calculate_usage_profiles`.
        T_set_cooling (Optional[np.ndarray]): Time series array (length 8760) of the cooling setpoint temperature (°C).
            Calculated in `calculate_usage_profiles`.
        solar_gains (Optional[np.ndarray]): Time series array (length 8760) of the total solar heat gains entering the
            zone (Phi_sol) (W). Calculated in `calculate_solar_gains`.
    """
    def __init__(self,
                 zone_id: str,
                 building: 'Building',
                 fraction: float,
                 usage_conditions: Dict[str, Any]):

        self.zone_id = zone_id
        self.building = building
        self.fraction = fraction
        self.usage_conditions = usage_conditions

        self.logger = logging.getLogger(__name__)

        # Basic Geometry
        self.A_f = self.building.A * self.fraction # Used floor area (m2)
        self.volume = self.building.volume * self.fraction # Zone volume (m3)
        # Check for zero area/volume
        if self.A_f <= 1e-6 or self.volume <= 1e-6:
             self.logger.warning(f"Zone '{self.zone_id}' in building '{self.building.building_id}' has zero or near-zero"
                                 f" area/volume (Area={self.A_f:.2f}, Volume={self.volume:.2f}). Thermal parameters "
                                 f"might be invalid.")
             self.A_f = max(self.A_f, 1e-6) # Avoid division by zero later
             self.volume = max(self.volume, 1e-6)

        # Zone's Share of Oriented Envelope Areas
        # Indices: 0=S, 1=W, 2=N, 3=E, 4=Roof, 5=Floor
        self.zone_wall_areas_oriented: np.ndarray = self.building.wall_areas_oriented * self.fraction
        self.zone_window_areas_oriented: np.ndarray = self.building.window_areas_oriented * self.fraction

        # Thermal Parameters (calculated by calculate_thermal_parameters)
        self.A_t: float = 0.0        # Total surface area of internal elements exchanging heat with air (m2)
        self.H_tr_is: float = 0.0    # Heat transfer coefficient: internal surfaces -> zone air (W/K)
        self.C_m: float = 0.0        # Effective thermal capacity of the zone (J/K)
        self.A_m: float = 0.0        # Effective mass area (m2)
        self.H_tr_w: float = 0.0     # Heat transfer coefficient: windows -> external (W/K)
        self.H_tr_op: float = 0.0    # Heat transfer coefficient: opaque -> external (W/K)
        self.H_tr_ms: float = 0.0    # Heat transfer coefficient: mass surface -> thermal mass node (W/K)
        self.H_tr_em: float = 0.0    # Heat transfer coefficient: opaque surface -> external (direct) (W/K)
        self.H_ve: np.ndarray | None = None # Heat transfer coefficient due to ventilation (W/K) - Time series
        self.sampling_rate: int = 3600 # Default sampling rate (seconds per timestep)

        # Solar Gain / Radiative Loss Related Parameters (Arrays, size 6: S,W,N,E,Roof,Floor)
        self.g_gl: np.ndarray = np.zeros(6)           # Effective solar energy transmittance of glazing
        self.A_windows_sol: np.ndarray = np.zeros(6)  # Effective solar collection area of windows (m2)
        self.A_opaque_sol: np.ndarray = np.zeros(6)   # Effective solar collection area of opaque parts (m2)
        self.Psi_r_windows: np.ndarray = np.zeros(6)  # Radiative heat flow from windows to sky (W) - Needs scaling by F_r later
        self.Psi_r_opaque: np.ndarray = np.zeros(6)   # Radiative heat flow from opaque parts to sky (W) - Needs scaling by F_r later

        # Usage Profiles
        self.internal_gains_people: Optional[np.ndarray] = None # W
        self.internal_gains_machines: Optional[np.ndarray] = None # W
        self.internal_gains_lighting: Optional[np.ndarray] = None # W
        self.total_internal_gains: Optional[np.ndarray] = None # W (Phi_int for solver)
        self.ventilation_rate_ach: Optional[np.ndarray] = None # air changes per hour (ACH)
        self.T_set_heating: Optional[np.ndarray] = None # deg C
        self.T_set_cooling: Optional[np.ndarray] = None # deg C

        # Solar Gains
        self.solar_gains: Optional[np.ndarray] = None # Phi_sol

    def calculate_thermal_parameters(
            self,
            simplified_capacity: bool = False,
            building_class: int = 2
    ):
        """Calculates the thermal parameters required for the 5R1C model based on the zone's geometry and the building's
        averaged component properties. Follows DIN EN ISO 13790.

        Args:
            simplified_capacity (bool): If True, use simplified method (Table 12) for C_m, A_m. If False, use detailed
                method based on component kappa.
            building_class (int): Building thermal mass class (0-4) if simplified_capacity is True.

        Returns:
            None. The results are stored directly in the zone class attributes.
        """
        self.logger.info(f"Calculating thermal parameters for zone '{self.zone_id}' in building "
                         f"'{self.building.building_id}' (Fraction: {self.fraction:.2f})")

        # --- 1. Internal Surfaces and Mass (Section 7.2.2.2 & 12) ---
        self.A_t = self.A_f * LAMBDA_AT      # Eq. 9 (m2)
        self.H_tr_is = self.A_t * H_IS       # Eq. 9 (W/K)

        # Effective Capacity (C_m) and Mass Area (A_m)
        if simplified_capacity:
            # Table 12, section 12.3.1.2, page 81
            # Note: Original code had a typo for class 1 (11000 vs 110000). Using 110000 based on common values.
            if building_class == 0: # very light
                self.A_m = 2.5 * self.A_f
                self.C_m = 80000 * self.A_f
            elif building_class == 1: # light
                self.A_m = 2.5 * self.A_f
                self.C_m = 110000 * self.A_f # Corrected from 11000
            elif building_class == 2: # medium (default)
                self.A_m = 2.5 * self.A_f
                self.C_m = 165000 * self.A_f
            elif building_class == 3: # heavy
                self.A_m = 3.0 * self.A_f
                self.C_m = 260000 * self.A_f
            else: # very heavy
                self.A_m = 3.5 * self.A_f
                self.C_m = 370000 * self.A_f
            self.logger.debug(f"Zone '{self.zone_id}': Using simplified capacity (Class {building_class}): "
                              f"C_m={self.C_m/1e6:.2f} MJ/K, A_m={self.A_m:.2f} m2")
        else:
            # Detailed method: Equations 65 & 66, sections 12.2.2 & 12.3.1.1.
            # Sum kappa_j * A_j over all internal surfaces in contact with zone air.
            # We approximate A_j using the zone's share of relevant component areas
            # and kappa_j using the averaged heat capacity from building properties.
            # Components considered: Walls (all orientations), Roof, Floor, (Internal Walls/Ceilings if available)
            # Note: This assumes internal surfaces have similar capacity characteristics to the averaged external ones.

            total_kappa_A = 0.0 # Sum(kappa_j * A_j)
            total_A_kappa_sq_over_C = 0.0 # Sum(A_j * kappa_j^2) / C_m^2 -> used for A_m calculation rearrangement

            components_for_capacity = {
                "OuterWall": self.zone_wall_areas_oriented[0:4].sum(), # Sum S,W,N,E walls
                "Rooftop": self.zone_wall_areas_oriented[4],
                "GroundFloor": self.zone_wall_areas_oriented[5],
                # Add InternalWall, Ceiling, Floor if available in building.averaged_component_properties
            }

            for comp_key, area in components_for_capacity.items():
                if area > 1e-6 and comp_key in self.building.averaged_component_properties:
                    props = self.building.averaged_component_properties[comp_key]
                    kappa = props.get('heat_capacity') # J/m2K
                    if kappa is not None and kappa > 0:
                        total_kappa_A += kappa * area
                        # For A_m calculation: A_m = (Sum(k*A))^2 / Sum(A*k^2)
                        # We calculate Sum(A*k^2) here.
                        total_A_kappa_sq_over_C += area * (kappa**2)
                    else:
                         self.logger.warning(f"Zone '{self.zone_id}': Missing or zero heat_capacity for component "
                                             f"'{comp_key}' used in detailed C_m calculation.")
                elif area > 1e-6:
                    self.logger.warning(f"Zone '{self.zone_id}': Properties for component '{comp_key}' "
                                        f"(Area={area:.2f}m2) not found for detailed C_m calculation.")

            self.C_m = total_kappa_A # Eq 65 approximation (J/K)

            if self.C_m > 1e-6 and total_A_kappa_sq_over_C > 1e-6:
                 # Rearranged Eq 66: A_m = C_m^2 / Sum(A_j * kappa_j^2)
                 # Let Sum_Ak2 = Sum(A_j * kappa_j^2)
                 Sum_Ak2 = total_A_kappa_sq_over_C
                 self.A_m = (self.C_m ** 2) / Sum_Ak2 if Sum_Ak2 > 0 else 0.0 #(m2)
            else:
                 self.A_m = 0.0 # Avoid division by zero if C_m or Sum_Ak2 is zero
                 self.logger.warning(f"Zone '{self.zone_id}': Detailed C_m or denominator for A_m is zero. "
                                     f"Setting A_m=0. C_m={self.C_m:.2f}")

            # Fallback if detailed calculation yields zero capacity
            if self.C_m <= 1e-6:
                 self.logger.warning(f"Zone '{self.zone_id}': Detailed capacity calculation resulted in zero C_m. "
                                     f"Falling back to simplified method (Class {building_class}).")
                 self.calculate_thermal_parameters(simplified_capacity=True, building_class=building_class)
                 return # Exit after recursive call with simplified=True

            self.logger.debug(f"Zone '{self.zone_id}': Using detailed capacity: "
                              f"C_m={self.C_m/1e6:.2f} MJ/K, A_m={self.A_m:.2f} m2")


        # --- 2. Transmission through Windows (Section 8.3.1 & 11) ---
        # H_tr_w = Sum(A_w * U_w) for the zone
        # Solar Gain properties (g_gl, A_windows_sol)
        # Radiative Loss properties (Psi_r_windows)

        win_props = self.building.averaged_component_properties.get("Window")
        if win_props and 'U_value' in win_props:
            U_w_avg = win_props['U_value']
            g_gln_avg = win_props.get('g_value', 0.75) # Get g-value, default 0.75 if missing
            # Emissivity - Use default for now, ideally average this too
            epsilon_w_avg = EPSILON_WINDOW_DEFAULT

            self.H_tr_w = np.sum(self.zone_window_areas_oriented * U_w_avg) # Sum over S,W,N,E,Roof,Floor (W/K)

            # Effective solar transmittance g_gl = F_w * g_gln (Eq 47)
            # Assuming F_w = 0.9 as in ZoneParameters
            self.g_gl = F_W_WINDOW_FRAME * g_gln_avg # Apply to all directions with windows

            # Effective solar area A_windows_sol = F_sh_gl * g_gl * (1 - F_F) * A_w (Eq 44)
            # Using simplifications F_sh_gl=1, F_F=0 from ZoneParameters
            self.A_windows_sol = F_SH_GL_WINDOW_SHADING * self.g_gl * (1 - F_F_WINDOW_BORDER) * self.zone_window_areas_oriented

            # Radiative loss Psi_r_windows = R_se_w * U_w * A_w * h_r_w * Delta_theta_er (Eq 46 related)
            # h_r_w = 5 * epsilon_w (simplification)
            h_r_windows = H_R_EXT_COEFF * epsilon_w_avg
            # Using default R_se_w for now
            self.Psi_r_windows = (R_SE_WINDOW_DEFAULT * U_w_avg * self.zone_window_areas_oriented
                                  * h_r_windows * DELTA_THETA_ER_SKY)

            self.logger.debug(f"Zone '{self.zone_id}': Window params: H_tr_w={self.H_tr_w:.2f} W/K, "
                              f"Avg U={U_w_avg:.2f}, Avg g_gln={g_gln_avg:.2f}")

        else:
            self.logger.warning(f"Zone '{self.zone_id}': Averaged 'Window' properties not found or missing U_value. "
                                f"Setting H_tr_w and related solar/radiative params to zero.")
            self.H_tr_w = 0.0
            # Ensure arrays are zeroed
            self.g_gl.fill(0.0)
            self.A_windows_sol.fill(0.0)
            self.Psi_r_windows.fill(0.0)


        # --- 3. Transmission through Opaque Components (Section 8.3.1 & 11) ---
        # H_tr_op = Sum(A_op * U_op) for the zone
        # Solar Gain properties (A_opaque_sol)
        # Radiative Loss properties (Psi_r_opaque)

        opaque_components = {
            "OuterWall": 0, # Index 0-3 in zone_wall_areas_oriented
            "Rooftop": 4,   # Index 4
            "GroundFloor": 5 # Index 5
        }
        self.H_tr_op = 0.0

        for comp_key, index in opaque_components.items():
            props = self.building.averaged_component_properties.get(comp_key)
            if props and 'U_value' in props:
                U_op_avg = props['U_value']
                # Solar absorptance alpha_Sc - Use default 0.6 if missing
                alpha_Sc_avg = props.get('solar_absorptance', 0.6)
                # Emissivity - Use default for now
                epsilon_op_avg = EPSILON_OPAQUE_DEFAULT

                if comp_key == "OuterWall":
                    # Sum U*A for S, W, N, E walls
                    area_sum = self.zone_wall_areas_oriented[0:4].sum()
                    self.H_tr_op += area_sum * U_op_avg
                    # Effective solar area A_opaque_sol = alpha_Sc * R_se_op * U_op * A_op (Eq 45)
                    # Using default R_se_op for now
                    self.A_opaque_sol[0:4] = (alpha_Sc_avg * R_SE_OPAQUE_DEFAULT * U_op_avg
                                             * self.zone_wall_areas_oriented[0:4])
                    # Radiative loss Psi_r_opaque = R_se_op * U_op * A_op * h_r_op * Delta_theta_er (Eq 46 related)
                    h_r_opaque = H_R_EXT_COEFF * epsilon_op_avg
                    self.Psi_r_opaque[0:4] = (R_SE_OPAQUE_DEFAULT * U_op_avg * self.zone_wall_areas_oriented[0:4]
                                             * h_r_opaque * DELTA_THETA_ER_SKY)
                    self.logger.debug(f"Zone '{self.zone_id}': Opaque '{comp_key}' (S,W,N,E): "
                                      f"Area={area_sum:.2f} m2, Avg U={U_op_avg:.2f}, Avg alpha={alpha_Sc_avg:.2f}")

                else: # Rooftop or GroundFloor
                    area = self.zone_wall_areas_oriented[index]
                    if area > 1e-6:
                        self.H_tr_op += area * U_op_avg
                        # Effective solar area (Eq 45) - Zero for GroundFloor assumed
                        R_se = R_SE_OPAQUE_DEFAULT if comp_key == "Rooftop" else 0.0
                        self.A_opaque_sol[index] = alpha_Sc_avg * R_se * U_op_avg * area
                        # Radiative loss (Eq 46 related) - Zero for GroundFloor assumed
                        h_r_opaque = H_R_EXT_COEFF * epsilon_op_avg
                        self.Psi_r_opaque[index] = R_se * U_op_avg * area * h_r_opaque * DELTA_THETA_ER_SKY
                        self.logger.debug(f"Zone '{self.zone_id}': Opaque '{comp_key}': "
                                          f"Area={area:.2f} m2, Avg U={U_op_avg:.2f}, Avg alpha={alpha_Sc_avg:.2f}")

            elif np.sum(self.zone_wall_areas_oriented[index if comp_key != "OuterWall" else slice(0,4)]) > 1e-6:
                 self.logger.warning(f"Zone '{self.zone_id}': Averaged '{comp_key}' properties not found or "
                                     f"missing U_value. Contribution to H_tr_op and related params set to zero.")
                 # Ensure relevant parts of arrays are zero
                 if comp_key == "OuterWall":
                     self.A_opaque_sol[0:4].fill(0.0)
                     self.Psi_r_opaque[0:4].fill(0.0)
                 else:
                     self.A_opaque_sol[index] = 0.0
                     self.Psi_r_opaque[index] = 0.0

        self.logger.debug(f"Zone '{self.zone_id}': Total H_tr_op={self.H_tr_op:.2f} W/K")


        # --- 4. Coupling Resistances (Section 12.2.2) ---
        # H_tr_ms = h_ms * A_m (Eq 64)
        self.H_tr_ms = H_MS * self.A_m  # W/K

        # H_tr_em = 1 / (1 / H_tr_op - 1 / H_tr_ms) (Eq 63)
        # Handle potential division by zero or negative resistance
        if self.H_tr_op > 1e-6 and self.H_tr_ms > 1e-6:
            inv_H_tr_op = 1.0 / self.H_tr_op
            inv_H_tr_ms = 1.0 / self.H_tr_ms
            if inv_H_tr_op > inv_H_tr_ms: # Ensure resistance is positive
                self.H_tr_em = 1.0 / (inv_H_tr_op - inv_H_tr_ms) # W/K
            else:
                self.logger.warning(f"Zone '{self.zone_id}': Calculation for H_tr_em resulted in non-positive "
                                    f"resistance (1/H_tr_op <= 1/H_tr_ms). Setting H_tr_em to infinity (large number). "
                                    f"H_tr_op={self.H_tr_op:.2f}, H_tr_ms={self.H_tr_ms:.2f}")
                self.H_tr_em = 1e12 # Effectively infinite conductance
        else:
             self.logger.warning(f"Zone '{self.zone_id}': H_tr_op or H_tr_ms is zero or near-zero. Cannot calculate "
                                 f"H_tr_em reliably. Setting H_tr_em to 0. "
                                 f"H_tr_op={self.H_tr_op:.2f}, H_tr_ms={self.H_tr_ms:.2f}")
             self.H_tr_em = 0.0 # W/K

        self.logger.debug(f"Zone '{self.zone_id}': Coupling params: H_tr_ms={self.H_tr_ms:.2f} W/K, "
                          f"H_tr_em={self.H_tr_em:.2f} W/K")
        self.logger.info(f"Finished thermal parameter calculation for zone '{self.zone_id}'.")


    def update_ventilation(
            self,
            ventilation_rate_ach: np.ndarray,
            sampling_rate: int = 3600
    ):
        """Computes the heat transfer coefficient due to ventilation (H_ve) based on the provided time series of air
        change rates (ACH).

        Args:
            ventilation_rate_ach (np.ndarray): Time series of total air changes per hour (ACH) for the zone (includes
                mechanical, natural, infiltration).
            sampling_rate (int): Sampling rate in seconds (time step duration).

        Returns:
            None. The results are stored directly in the zone class attributes.
        """
        self.sampling_rate = sampling_rate # Store for potential use elsewhere

        # Constants for air properties (approximate at standard conditions)
        rho_air = 1.2    # kg/m3
        cp_air = 1000    # J/kgK

        # H_ve = rho * cp * V_dot (where V_dot is volume flow rate in m3/s)
        # V_dot = ACH * ZoneVolume / 3600
        # Equation based on DIN EN ISO 13790:2008, Section 9.3, Eq 21ff
        # Note: The original ZoneParameters code divided by sampling_rate, which seems incorrect.
        # H_ve should be in W/K. ACH is 1/h, Volume is m3. ACH * Volume / 3600 gives m3/s.
        # rho * cp * (m3/s) gives (kg/m3) * (J/kgK) * (m3/s) = J/sK = W/K.

        volume_flow_rate_m3_per_s = ventilation_rate_ach * self.volume / 3600.0
        self.H_ve = rho_air * cp_air * volume_flow_rate_m3_per_s # Result is a numpy array (W/K)

        self.logger.debug(f"Zone '{self.zone_id}': Updated H_ve based on ventilation rate profile. "
                          f"Mean H_ve: {np.mean(self.H_ve):.2f} W/K")

    # Helper function to get profile, checking length
    def _get_profile(
            self,
            key: str,
            default_value: float = 0.0
        ) -> np.ndarray:
        """Safely retrieves a daily (24-hour) profile from usage conditions.

        This helper function looks for a specific `key` within the zone's `usage_conditions` dictionary. It expects the
        value associated with the key to be a list containing exactly 24 numerical values, representing a typical daily
        profile (one value per hour).

        If the key is not found, or if the value is not a list of length 24, it logs a warning and returns a NumPy array
         filled with the specified `default_value`.

        Args:
            key (str): The key in `self.usage_conditions` corresponding to the desired 24-hour profile
                (e.g., 'heating_profile', 'persons_profile').
            default_value (float, optional): The constant value to use for all 24 hours if the profile specified by
                `key` is missing or invalid. Defaults to 0.0.

        Returns:
            np.ndarray: A NumPy array of shape (24,) containing the profile values for each hour of the day. Returns the
                profile found under `key` if valid, otherwise returns an array filled with `default_value`.
        """
        profile = self.usage_conditions.get(key)
        if isinstance(profile, list) and len(profile) == 24:
            return np.array(profile)
        else:
            self.logger.warning(f"Zone '{self.zone_id}': Profile '{key}' missing or not a list of 24 values. "
                                f"Using constant default value: {default_value}.")
            return np.full(24, default_value)

    def calculate_usage_profiles(
            self,
            num_timesteps: int = 8760
    ):
        """Calculates the 8760-hour profiles for internal gains, ventilation, and setpoint temperatures based on the
        zone's usage_conditions.

        Assumes the simulation period starts on a Monday at 00:00.

        Args:
            num_timesteps (int): Usually 8760 for hourly simulation over a year.

        Returns:
            None. The results are stored directly in the zone class attributes.
        """
        self.logger.info(f"Calculating usage profiles for zone '{self.zone_id}' in building "
                         f"'{self.building.building_id}' (assuming start on Monday 00:00).")

        if not self.usage_conditions:
             self.logger.warning(f"Zone '{self.zone_id}': Missing usage_conditions. Cannot calculate profiles. "
                                 f"Using zero gains, minimal ventilation, and default setpoints.")
             # Set defaults
             self.total_internal_gains = np.zeros(num_timesteps)
             self.ventilation_rate_ach = np.full(num_timesteps, 0.1) # Minimal infiltration
             self.T_set_heating = np.full(num_timesteps, 18.0) # Default heating setpoint
             self.T_set_cooling = np.full(num_timesteps, 26.0) # Default cooling setpoint
             # Call update_ventilation with the default ACH
             self.update_ventilation(self.ventilation_rate_ach)

             return

        # --- 1. Calculate Daily Weekday Profiles (24 hours) ---
        daily_weekday_profiles = {}

        # People Gains
        person_density_info = self.usage_conditions.get('persons', [1, 50])
        person_density = 0.0
        # Handle both list format [num, area] and dict format {"/": [num, area]}
        if isinstance(person_density_info, dict) and '/' in person_density_info:
            person_density_info = person_density_info['/'] # Extract the list from the dict

        if isinstance(person_density_info, list) and len(person_density_info) == 2 and person_density_info[1] != 0:
            person_density = person_density_info[0] / person_density_info[1]
        else:
             person_density = 0.0 # Fallback if format is still wrong

        num_people = self.A_f * person_density
        heat_per_person = self.usage_conditions.get('fixed_heat_flow_rate_persons', 70.0)
        profile_people = self._get_profile('persons_profile', default_value=0.0)
        daily_weekday_profiles['gains_people'] = num_people * heat_per_person * profile_people

        # Machine Gains
        machine_power_density = self.usage_conditions.get('machines', 0.0)
        profile_machines = self._get_profile('machines_profile', default_value=0.0)
        daily_weekday_profiles['gains_machines'] = self.A_f * machine_power_density * profile_machines

        # Lighting Gains (Simplified)
        lighting_power_density = self.usage_conditions.get('fixed_lighting_power', 0.0) # W/m2
        profile_lighting = self._get_profile('lighting_profile', default_value=0.0)
        daily_weekday_profiles['gains_lighting'] = self.A_f * lighting_power_density * profile_lighting
        self.logger.debug(f"Zone '{self.zone_id}': Using fixed_lighting_power ({lighting_power_density} W/m2) "
                          f"for lighting gains.")

        # Total Internal Gains (Weekday)
        daily_weekday_profiles['total_gains'] = (daily_weekday_profiles['gains_people'] +
                                                 daily_weekday_profiles['gains_machines'] +
                                                 daily_weekday_profiles['gains_lighting'])

        # Ventilation ACH (Simplified: Base Infiltration + AHU during occupancy)
        base_infiltration_ach = self.usage_conditions.get('base_infiltration', 0.1) # Default 0.1 ACH
        self.logger.debug(f"Zone '{self.zone_id}': Using base_infiltration ({base_infiltration_ach} ACH).")

        ahu_ach_profile = np.zeros(24) # Start with zero AHU contribution
        if self.usage_conditions.get('with_ahu', False):
            min_ahu = self.usage_conditions.get('min_ahu', 0.0)
            # Apply AHU only when people profile > 0 (simple occupancy check)
            occupied_hours = profile_people > 1e-3
            ahu_ach_profile[occupied_hours] = min_ahu
            self.logger.debug(f"Zone '{self.zone_id}': AHU enabled, using min_ahu ({min_ahu} ACH) during occupied "
                              f"hours.")
        else:
             self.logger.debug(f"Zone '{self.zone_id}': AHU disabled.")

        # Combine base infiltration (constant) with AHU profile (variable)
        daily_weekday_profiles['ventilation_ach'] = base_infiltration_ach + ahu_ach_profile

        # Setpoints (°C) (Weekday)
        profile_heating_k = self._get_profile('heating_profile', default_value=293.15) # Default 20°C in K
        profile_cooling_k = self._get_profile('cooling_profile', default_value=299.15) # Default 26°C in K
        daily_weekday_profiles['t_set_heating_c'] = profile_heating_k - KELVIN_TO_CELSIUS
        daily_weekday_profiles['t_set_cooling_c'] = profile_cooling_k - KELVIN_TO_CELSIUS

        # --- 2. Determine Minimum Values for Rest Days (Weekends) ---
        # Use the minimum hourly value from the weekday profile, similar to ZoneIntGains
        min_rest_day_values = {}
        for key in ['gains_people', 'gains_machines', 'gains_lighting', 'total_gains']:
            min_rest_day_values[key] = np.min(daily_weekday_profiles[key])

        # For ventilation, the minimum is the base infiltration + minimum AHU contribution (which is 0)
        min_rest_day_values['ventilation_ach'] = base_infiltration_ach + np.min(ahu_ach_profile)

        # Assume setpoints don't change significantly on weekends based on JSON structure (constant profiles)
        # If night setback were implemented, it might apply differently on weekends.

        # --- 3. Generate 8760-hour Profiles ---
        # Initialize output arrays
        self.internal_gains_people = np.zeros(num_timesteps)
        self.internal_gains_machines = np.zeros(num_timesteps)
        self.internal_gains_lighting = np.zeros(num_timesteps)
        self.total_internal_gains = np.zeros(num_timesteps)
        self.ventilation_rate_ach = np.zeros(num_timesteps)
        self.T_set_heating = np.zeros(num_timesteps)
        self.T_set_cooling = np.zeros(num_timesteps)

        current_hour_index = 0
        # Loop through 365 days (assuming 8760 hours = 365 * 24)
        for day_of_year in range(365):
            if current_hour_index >= num_timesteps:
                break

            # Weekday check: Monday=0, Tuesday=1, ..., Saturday=5, Sunday=6
            current_weekday = day_of_year % 7
            is_rest_day = (current_weekday == 5 or current_weekday == 6)

            for hour_of_day in range(24):
                if current_hour_index >= num_timesteps:
                    break

                # Assign internal gains
                if is_rest_day:
                    self.internal_gains_people[current_hour_index] = min_rest_day_values['gains_people']
                    self.internal_gains_machines[current_hour_index] = min_rest_day_values['gains_machines']
                    self.internal_gains_lighting[current_hour_index] = min_rest_day_values['gains_lighting']
                    self.total_internal_gains[current_hour_index] = min_rest_day_values['total_gains']
                    self.ventilation_rate_ach[current_hour_index] = min_rest_day_values['ventilation_ach']
                else: # Weekday
                    self.internal_gains_people[current_hour_index] = daily_weekday_profiles['gains_people'][hour_of_day]
                    self.internal_gains_machines[current_hour_index] = daily_weekday_profiles['gains_machines'][hour_of_day]
                    self.internal_gains_lighting[current_hour_index] = daily_weekday_profiles['gains_lighting'][hour_of_day]
                    self.total_internal_gains[current_hour_index] = daily_weekday_profiles['total_gains'][hour_of_day]
                    self.ventilation_rate_ach[current_hour_index] = daily_weekday_profiles['ventilation_ach'][hour_of_day]

                # Assign Setpoints (°C)
                self.T_set_heating[current_hour_index] = daily_weekday_profiles['t_set_heating_c'][hour_of_day]
                self.T_set_cooling[current_hour_index] = daily_weekday_profiles['t_set_cooling_c'][hour_of_day]

                current_hour_index += 1

        # --- 4. Apply Heating/Cooling Enable Flags ---
        if not self.usage_conditions.get('with_heating', True):
            self.logger.info(f"Zone '{self.zone_id}': Heating disabled via usage_conditions.")
            self.T_set_heating.fill(-100.0)

        if not self.usage_conditions.get('with_cooling', False):
            self.logger.info(f"Zone '{self.zone_id}': Cooling disabled via usage_conditions.")
            self.T_set_cooling.fill(200.0)

        # --- 5. Update H_ve based on the calculated ACH profile ---
        if self.ventilation_rate_ach is not None:
            self.update_ventilation(
                ventilation_rate_ach=self.ventilation_rate_ach,
                sampling_rate=self.sampling_rate
            )
        else:
             self.logger.error(f"Zone '{self.zone_id}': ventilationRateACH was not calculated. H_ve cannot be updated.")

        self.logger.info(f"Finished calculating usage profiles for zone '{self.zone_id}'.")
        # ... (keep logging summary stats) ...
        if self.total_internal_gains is not None:
             self.logger.debug(f"  Avg Total Internal Gains: {np.mean(self.total_internal_gains):.2f} W")
        if self.ventilation_rate_ach is not None:
             self.logger.debug(f"  Avg Ventilation Rate: {np.mean(self.ventilation_rate_ach):.2f} ACH")
        if self.H_ve is not None:
             self.logger.debug(f"  Avg H_ve: {np.mean(self.H_ve):.2f} W/K")
        if self.T_set_heating is not None:
             self.logger.debug(f"  Avg T_set_heating: {np.mean(self.T_set_heating):.1f} °C")
        if self.T_set_cooling is not None:
             self.logger.debug(f"  Avg T_set_cooling: {np.mean(self.T_set_cooling):.1f} °C")


    def calculate_solar_gains(
            self,
            oriented_radiation: Dict[str, np.ndarray],
            num_timesteps: int = 8760
    ):
        """Calculates the solar gains (Phi_sol) entering the zone through opaque and transparent surfaces, considering
        radiative losses to the sky.

        Follows logic similar to DIN EN ISO 13790 Section 11.3.

        Args:
            oriented_radiation (Dict[str, np.ndarray]): Dictionary containing the time series (8760 hours) of incident
                solar radiation (W/m²) on each orientation. Expected keys: "south", "west", "north", "east", "roof".
            num_timesteps (int): Usually 8760 for hourly simulation over a year.

        Returns:
            None. The results are stored directly in the zone class attributes.
        """
        self.logger.info(f"Calculating solar gains (Phi_sol) for zone '{self.zone_id}'.")

        self.solar_gains = np.zeros(num_timesteps)

        # Map orientation index to radiation data key
        # Indices: 0=S, 1=W, 2=N, 3=E, 4=Roof, 5=Floor
        radiation_keys = ["south", "west", "north", "east", "roof", None] # Floor has no direct solar

        # Check if all required radiation data is present
        missing_keys = []
        for i in range(5): # Check S, W, N, E, Roof
             key = radiation_keys[i]
             if (key not in oriented_radiation or not isinstance(oriented_radiation[key], np.ndarray) or
                     len(oriented_radiation[key]) != num_timesteps):
                 missing_keys.append(key)

        if missing_keys:
             self.logger.error(f"Zone '{self.zone_id}': Missing or invalid radiation data for orientations: "
                               f"{missing_keys}. Cannot calculate solar gains accurately. Setting Phi_sol to zero.")
             self.solar_gains.fill(0.0)
             return

        # Iterate over all orientations (S, W, N, E, Roof, Floor)
        for i in range(6):
            # Get incident solar radiation for this orientation (I_sol)
            rad_key = radiation_keys[i]
            I_sol = oriented_radiation[rad_key] if rad_key else np.zeros(num_timesteps) # W/m2

            # Get zone-specific effective areas and radiative parameters for this orientation
            A_op_sol_i = self.A_opaque_sol[i]   # m2
            A_win_sol_i = self.A_windows_sol[i] # m2
            Psi_r_op_i = self.Psi_r_opaque[i]   # W (base value, needs F_r)
            Psi_r_win_i = self.Psi_r_windows[i] # W (base value, needs F_r)

            # Total effective solar area for orientation i
            A_total_sol_i = A_op_sol_i + A_win_sol_i

            # Total radiative loss parameter for orientation i
            Psi_r_total_i = Psi_r_op_i + Psi_r_win_i

            # Get form factor to sky for orientation i
            F_r_i = F_R_SKY[i]

            # Calculate gains for this orientation: Flux_sol = A_sol * I_sol - Psi_r * F_r
            gains_i = (A_total_sol_i * I_sol) - (Psi_r_total_i * F_r_i)

            # Add to total zone solar gains
            self.solar_gains += gains_i

        # Clip negative values to zero
        original_sum = np.sum(self.solar_gains)
        self.solar_gains = np.maximum(0, self.solar_gains)
        clipped_sum = np.sum(self.solar_gains)

        if original_sum < -1e-6: # Check if significant negative values were clipped
             self.logger.debug(f"Zone '{self.zone_id}': Clipped negative values in Phi_sol calculation. "
                              f"Original Sum: {original_sum/1000:.1f} kWh, Clipped Sum: {clipped_sum/1000:.1f} kWh")

        self.logger.info(f"Finished calculating solar gains (Phi_sol) for zone '{self.zone_id}'. "
                         f"Total annual gain: {clipped_sum / 1000:.1f} kWh.")
        self.logger.debug(f"  Avg Phi_sol: {np.mean(self.solar_gains):.2f} W")
