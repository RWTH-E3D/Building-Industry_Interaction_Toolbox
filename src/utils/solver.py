"""This script contains a basic functions for solving reduced order model simulation."""

import logging
from typing import TYPE_CHECKING, Tuple, Dict
import numpy as np
import numpy.linalg as linalg

if TYPE_CHECKING:
    from src.utils.zone import Zone

logger = logging.getLogger(__name__)

def _solve_no_heat(
        zone: 'Zone',
        timestep: int,
        T_m_previous: float,
        T_e_current: float,
        T_sup_current: float,
        phi_int_current: float,
        phi_sol_current: float
) -> Tuple[float, float, float, float]:
    """Calculates node temperatures assuming no heating or cooling is active.

    Solves the 5R1C model's thermal network equations for a single timestep under the assumption that the zone is
    operating within the deadband (between heating and cooling setpoints), meaning no auxiliary heating or cooling
    (Q_HC) is supplied.

    Args:
        zone (Zone): The Zone object containing thermal parameters (H_*, C_m, A_*) and the sampling rate.
        timestep (int): The index of the current timestep (used for accessing time-varying parameters like H_ve).
        T_m_previous (float): The temperature of the thermal mass node from the previous timestep (°C).
        T_e_current (float): The external air temperature for the current timestep (°C).
        T_sup_current (float): The supply air temperature for the current timestep (°C).
        phi_int_current (float): The total internal heat gains (people, lighting, equipment) for the current
            timestep (W).
        phi_sol_current (float): The total solar heat gains absorbed by the zone for the current timestep (W).

    Returns:
        A tuple containing the calculated temperatures for the current timestep:
            (T_op, T_m, T_air, T_s).
            T_op (float): Operative temperature (°C).
            T_m (float): Thermal mass temperature (°C).
            T_air (float): Indoor air temperature (°C).
            T_s (float): Average internal surface temperature (°C).

    Raises:
        linalg.LinAlgError: If the matrix system is singular and cannot be solved (though a fallback calculation is
            attempted).
    """
    # Extract parameters from Zone object for the current timestep
    A_m = zone.A_m
    A_t = zone.A_t
    H_tr_is = zone.H_tr_is
    H_tr_ms = zone.H_tr_ms
    H_tr_w = zone.H_tr_w
    H_ve = zone.H_ve[timestep] if zone.H_ve is not None else 0.0 # W/K
    C_m = zone.C_m
    H_tr_em = zone.H_tr_em # Assuming H_tr_em is constant, adjust if it becomes time-dependent

    dt = zone.sampling_rate # s

    # Calculate heat flows to nodes (Equations C1-C3, DIN EN ISO 13790:2008)
    # Ensure A_t is not zero to avoid division errors
    if A_t < 1e-6:
        logger.warning(f"Zone '{zone.zone_id}', Timestep {timestep}: A_t is near zero. Heat flow distribution might be inaccurate.")
        A_t = 1e-6 # Use small value to prevent division by zero

    phi_ia = 0.5 * phi_int_current
    phi_m = (A_m / A_t) * (0.5 * phi_int_current + phi_sol_current)
    # Ensure H_tr_w calculation doesn't lead to negative factor if H_tr_w is large relative to A_t
    h_tr_w_term = H_tr_w / (9.1 * A_t) if A_t > 1e-6 else 0.0
    phi_st_factor = (1.0 - (A_m / A_t) - h_tr_w_term)
    phi_st = max(0.0, phi_st_factor) * (0.5 * phi_int_current + phi_sol_current) # Ensure factor is non-negative

    # System: A * x = b
    # x = [T_m, T_s, T_air]
    A = np.zeros((3, 3))
    b = np.zeros(3)

    # Matrix A (coefficients of temperatures)
    A[0, 0] = H_tr_em + H_tr_ms + C_m / dt
    A[0, 1] = -H_tr_ms
    A[1, 0] = -H_tr_ms
    A[1, 1] = H_tr_ms + H_tr_is + H_tr_w
    A[1, 2] = -H_tr_is
    A[2, 1] = -H_tr_is
    A[2, 2] = H_ve + H_tr_is

    # Vector b (constants and heat flows)
    b[0] = phi_m + H_tr_em * T_e_current + (C_m * T_m_previous) / dt
    b[1] = phi_st + H_tr_w * T_e_current
    b[2] = phi_ia + H_ve * T_sup_current

    # Solve the system
    try:
        x = linalg.solve(A, b)
        T_m = x[0]
        T_s = x[1]
        T_air = x[2] # T_i in original code
    except linalg.LinAlgError:
        logger.error(f"Zone '{zone.zone_id}', Timestep {timestep}: Singular matrix encountered in _solve_no_heat. Using previous temperatures.")
        # Fallback: Use previous mass temp, estimate others based on T_e? Or just return previous?
        # Simplest fallback: return previous mass temp and estimates based on T_e/T_sup
        T_m = T_m_previous
        T_s = (H_tr_ms * T_m + H_tr_is * T_e_current + H_tr_w * T_e_current + phi_st) / (H_tr_ms + H_tr_is + H_tr_w) if (H_tr_ms + H_tr_is + H_tr_w) > 1e-6 else T_e_current
        T_air = (H_tr_is * T_s + H_ve * T_sup_current + phi_ia) / (H_ve + H_tr_is) if (H_ve + H_tr_is) > 1e-6 else T_sup_current

    # Calculate operative temperature (approximation)
    T_op = 0.3 * T_air + 0.7 * T_s

    return T_op, T_m, T_air, T_s

def _solve_with_setpoint(
        zone: 'Zone',
        timestep: int,
        T_m_previous: float,
        T_e_current: float,
        T_sup_current: float,
        phi_int_current: float,
        phi_sol_current: float,
        T_set_current: float
) -> Tuple[float, float, float, float, float]:
    """Calculates node temperatures and required heating/cooling power.

    Solves the 5R1C model's thermal network equations for a single timestep when the zone requires heating or cooling
    to meet a specified setpoint temperature (T_set_current). This involves adding the heating/cooling power (Q_HC) as
    an unknown to the system of equations and setting the operative temperature (T_op) equal to the setpoint.

    Args:
        zone (Zone): The Zone object containing thermal parameters (H_*, C_m, A_*) and the sampling rate.
        timestep (int): The index of the current timestep (used for accessing time-varying parameters like H_ve).
        T_m_previous (float): The temperature of the thermal mass node from the previous timestep (°C).
        T_e_current (float): The external air temperature for the current timestep (°C).
        T_sup_current (float): The supply air temperature for the current timestep (°C).
        phi_int_current (float): The total internal heat gains (people, lighting, equipment) for the current
            timestep (W).
        phi_sol_current (float): The total solar heat gains absorbed by the zone for the current timestep (W).
        T_set_current (float): The target operative temperature setpoint for the current timestep (°C). This is either
            the heating or cooling setpoint depending on which is active.

    Returns:
        A tuple containing the calculated results for the current timestep:
            (Q_HC, T_op, T_m, T_air, T_s).
            Q_HC (float): Required heating (>0) or cooling (<0) power (W).
            T_op (float): Operative temperature (°C) (should be equal to T_set_current if solved successfully).
            T_m (float): Thermal mass temperature (°C).
            T_air (float): Indoor air temperature (°C).
            T_s (float): Average internal surface temperature (°C).

    Raises:
        linalg.LinAlgError: If the matrix system is singular and cannot be solved (though a fallback calculation is
            attempted).
    """
    # Extract parameters (same as _solve_no_heat)
    A_m = zone.A_m
    A_t = zone.A_t
    H_tr_is = zone.H_tr_is
    H_tr_ms = zone.H_tr_ms
    H_tr_w = zone.H_tr_w
    H_tr_op = zone.H_tr_op
    H_ve = zone.H_ve[timestep] if zone.H_ve is not None else 0.0
    C_m = zone.C_m
    H_tr_em = zone.H_tr_em

    dt = zone.sampling_rate

    # Calculate heat flows (same as _solve_no_heat)
    if A_t < 1e-6: A_t = 1e-6 # Avoid division by zero
    phi_ia = 0.5 * phi_int_current
    phi_m = (A_m / A_t) * (0.5 * phi_int_current + phi_sol_current)
    h_tr_w_term = H_tr_w / (9.1 * A_t) if A_t > 1e-6 else 0.0
    phi_st_factor = (1.0 - (A_m / A_t) - h_tr_w_term)
    phi_st = max(0.0, phi_st_factor) * (0.5 * phi_int_current + phi_sol_current)

    # System: A * x = b
    # x = [T_m, T_s, T_air, Q_HC]
    A = np.zeros((4, 4))
    b = np.zeros(4)

    # Matrix A
    A[0, 0] = H_tr_em + H_tr_ms + C_m / dt
    A[0, 1] = -H_tr_ms
    A[1, 0] = -H_tr_ms
    A[1, 1] = H_tr_ms + H_tr_is + H_tr_w
    A[1, 2] = -H_tr_is
    A[2, 1] = -H_tr_is
    A[2, 2] = H_ve + H_tr_is
    A[2, 3] = -1.0 # Coefficient for Q_HC in air node balance
    # Equation for T_op = T_set
    A[3, 1] = 0.7 # Coefficient for T_s
    A[3, 2] = 0.3 # Coefficient for T_air

    # Vector b
    b[0] = phi_m + H_tr_em * T_e_current + (C_m * T_m_previous) / dt
    b[1] = phi_st + H_tr_w * T_e_current
    b[2] = phi_ia + H_ve * T_sup_current
    b[3] = T_set_current # T_op = T_set

    # Solve the system
    try:
        x = linalg.solve(A, b)
        T_m = x[0]
        T_s = x[1]
        T_air = x[2]
        Q_HC = x[3] # Heating (>0) or Cooling (<0) Power in W
    except linalg.LinAlgError:
        logger.error(f"Zone '{zone.zone_id}', Timestep {timestep}: Singular matrix encountered in _solve_with_setpoint."
                     f" Estimating Q_HC.")
        # Fallback: Estimate Q_HC based on deviation from setpoint in no-heat case?
        # Calculate no-heat state to estimate deviation
        T_op_no_heat, T_m_no_heat, T_air_no_heat, T_s_no_heat = _solve_no_heat(
            zone, timestep, T_m_previous, T_e_current, T_sup_current, phi_int_current, phi_sol_current
        )
        # Simple proportional control estimate (very rough)
        # Need an overall heat loss coefficient H_total approx H_tr_op + H_tr_w + H_ve
        H_total_approx = H_tr_op + H_tr_w + H_ve if zone.H_ve is not None else H_tr_op + H_tr_w
        Q_HC = (T_set_current - T_op_no_heat) * H_total_approx # W
        # Use no-heat temperatures as estimate for this step
        T_m, T_air, T_s = T_m_no_heat, T_air_no_heat, T_s_no_heat


    # Calculate operative temperature (should be close to T_set_current)
    T_op = 0.3 * T_air + 0.7 * T_s

    return Q_HC, T_op, T_m, T_air, T_s


# --- Main Simulation Function ---
def run_simulation(
        zone: 'Zone',
        T_e: np.ndarray,
        T_sup: np.ndarray,
        T_m_init: float
) -> Dict[str, np.ndarray]:
    """Performs the 5R1C simulation for a single zone over the entire period.

    Args:
        zone (Zone): The Zone object containing parameters and input profiles.
        T_e (np.ndarray): Time series of external air temperature (°C).
        T_sup (np.ndarray): Time series of supply air temperature (°C).
        T_m_init (float): Initial temperature of the thermal mass (°C).

    Returns:
        Dict[str, np.ndarray]: A dictionary containing the time series results:
            'Q_H': Heating demand (W, always >= 0)
            'Q_C': Cooling demand (W, always >= 0, represents heat *removed*)
            'T_op': Operative temperature (°C)
            'T_m': Mass temperature (°C)
            'T_i': Internal air temperature (°C)
            'T_s': Internal surface temperature (°C)
    """
    logger.info(f"Starting 5R1C simulation for zone '{zone.zone_id}'.")

    # --- Input Validation ---
    if zone.total_internal_gains is None or \
       zone.solar_gains is None or \
       zone.H_ve is None or \
       zone.T_set_heating is None or \
       zone.T_set_cooling is None:
        raise ValueError(f"Zone '{zone.zone_id}' is missing required time-series inputs for simulation.")

    num_timesteps = len(T_e)
    if not all(len(arr) == num_timesteps for arr in [
        T_sup, zone.total_internal_gains, zone.solar_gains, zone.H_ve,
        zone.T_set_heating, zone.T_set_cooling
    ]):
        raise ValueError(f"Input arrays for zone '{zone.zone_id}' have inconsistent lengths "
                         f"(expected {num_timesteps}).")

    # --- Initialize Result Arrays ---
    Q_H = np.zeros(num_timesteps)
    Q_C = np.zeros(num_timesteps)
    T_op = np.zeros(num_timesteps)
    T_m = np.zeros(num_timesteps)
    T_i = np.zeros(num_timesteps) # Internal air temp
    T_s = np.zeros(num_timesteps) # Internal surface temp

    # --- Simulation Loop ---
    T_m_current = T_m_init # Initialize mass temperature for the first step
    for t in range(num_timesteps):
        # Get inputs for the current timestep
        T_e_t = T_e[t]
        T_sup_t = T_sup[t]
        phi_int_t = zone.total_internal_gains[t]
        phi_sol_t = zone.solar_gains[t]
        T_set_heat_t = zone.T_set_heating[t]
        T_set_cool_t = zone.T_set_cooling[t]

        # 1. Calculate state without heating/cooling (deadband)
        (t_op_no_heat, t_m_no_heat, t_i_no_heat, t_s_no_heat) = _solve_no_heat(
            zone=zone,
            timestep=t,
            T_m_previous=T_m_current, # Use T_m from end of previous step
            T_e_current=T_e_t,
            T_sup_current=T_sup_t,
            phi_int_current=phi_int_t,
            phi_sol_current=phi_sol_t
        )

        # 2. Check if heating or cooling is needed
        q_hc = 0.0 # Assume no heating/cooling initially
        final_t_op, final_t_m, final_t_i, final_t_s = t_op_no_heat, t_m_no_heat, t_i_no_heat, t_s_no_heat

        if t_op_no_heat < T_set_heat_t:
            # Heating required
            (q_hc, final_t_op, final_t_m, final_t_i, final_t_s) = _solve_with_setpoint(
                zone=zone,
                timestep=t,
                T_m_previous=T_m_current,
                T_e_current=T_e_t,
                T_sup_current=T_sup_t,
                phi_int_current=phi_int_t,
                phi_sol_current=phi_sol_t,
                T_set_current=T_set_heat_t
            )
            # Ensure heating power is non-negative if calculated slightly negative due to numerics
            if q_hc < 0: q_hc = 0.0

        elif t_op_no_heat > T_set_cool_t:
            # Cooling required
            (q_hc, final_t_op, final_t_m, final_t_i, final_t_s) = _solve_with_setpoint(
                zone=zone,
                timestep=t,
                T_m_previous=T_m_current,
                T_e_current=T_e_t,
                T_sup_current=T_sup_t,
                phi_int_current=phi_int_t,
                phi_sol_current=phi_sol_t,
                T_set_current=T_set_cool_t
            )
            # Ensure cooling power is non-positive if calculated slightly positive
            if q_hc > 0: q_hc = 0.0
        # Else: No heating or cooling needed, use the 'no_heat' results calculated earlier

        # 3. Store results for timestep t
        if q_hc >= 0: # Heating
            Q_H[t] = q_hc
            Q_C[t] = 0.0
        else: # Cooling (q_hc < 0)
            Q_H[t] = 0.0
            Q_C[t] = -q_hc # Store cooling demand as a positive value

        T_op[t] = final_t_op
        T_m[t] = final_t_m
        T_i[t] = final_t_i
        T_s[t] = final_t_s

        # Update mass temperature for the next iteration
        T_m_current = final_t_m

    logger.info(f"Finished 5R1C simulation for zone '{zone.zone_id}'.")
    # Log summary results
    total_Q_H_kWh = np.sum(Q_H) / 1000.0
    total_Q_C_kWh = np.sum(Q_C) / 1000.0
    logger.info(f"  Total Heating Demand: {total_Q_H_kWh:.1f} kWh")
    logger.info(f"  Total Cooling Demand: {total_Q_C_kWh:.1f} kWh")
    logger.debug(f"  Avg T_op: {np.mean(T_op):.1f}")
    logger.debug(f"  Avg T_m: {np.mean(T_m):.1f}")

    return {
        'Q_H': Q_H,
        'Q_C': Q_C,
        'T_op': T_op,
        'T_m': T_m,
        'T_i': T_i,
        'T_s': T_s
    }