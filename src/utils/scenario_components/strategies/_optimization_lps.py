try:
    import pyomo.environ as pyo
    from pyomo.opt import SolverFactory
    _HAS_PYOMO = True
except Exception:
    _HAS_PYOMO = False

from typing import Optional, Union, Sequence
from collections import OrderedDict
import numpy as np
import os
import pandas as pd

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"



def _count_charging_cycles(charge_series: np.ndarray, discharge_series: np.ndarray,
                          storage_state_series: np.ndarray, storage_capacity: Optional[float] = None,
                          threshold: float = 1e-6) -> float:
    """
    Count the number of equivalent full charging cycles in a thermal energy storage (TES) system.

    Uses the simplified formula:
        N_cycles = min(Σ charge, Σ discharge) / S_max

    This formula accounts for systems with standing losses (φ > 0), where the total
    charged energy exceeds the discharged energy due to losses. The minimum represents
    the actual number of complete cycles (charge AND discharge).

    This is the industry-standard metric for:
    - TES lifetime estimation (degradation per equivalent cycle)
    - Maintenance planning
    - Economic analysis of storage systems

    Parameters
    ----------
    charge_series : np.ndarray
        Array of charging values (c_t = max(ℓ_t, 0)) [kWh]
    discharge_series : np.ndarray
        Array of discharging values (d_t = max(-ℓ_t, 0)) [kWh]
    storage_state_series : np.ndarray
        Array of storage state values (s_t) [kWh]
    storage_capacity : float or None, optional
        Maximum storage capacity [kWh]. If None, uses the actual maximum reached.
    threshold : float, optional
        Minimum storage capacity to consider (below this, cycles = 0), by default 1e-6

    Returns
    -------
    float
        Number of equivalent full charging cycles

    Notes
    -----
    Formula:
        S_max = storage_capacity if given, else max(s_t)
        N_cycles = min(Σ charge_t, Σ discharge_t) / S_max

    This formula accounts for:
    - Total energy charged into storage over the period
    - Total energy discharged from storage over the period
    - Standing losses (which cause Σ charge > Σ discharge)
    - Uses minimum to count only COMPLETE cycles (both charge and discharge)

    Example with losses:
        If S_max = 100 kWh, φ = 1%/h, and over a year:
        - Total charged = 3800 kWh
        - Total discharged = 3650 kWh (lower due to standing losses)
        Then: N_cycles = min(3800, 3650) / 100 = 36.5 equivalent full cycles

    The difference (3800 - 3650 = 150 kWh) represents the standing losses.
    """
    if len(storage_state_series) == 0:
        return 0.0

    # Determine the maximum capacity
    if storage_capacity is not None and storage_capacity > threshold:
        S_max = storage_capacity
    else:
        S_max = np.max(storage_state_series)

    # If maximum capacity is negligible, no cycles possible
    if S_max < threshold:
        return 0.0

    # Calculate total energy charged and discharged
    total_charged = np.sum(charge_series)
    total_discharged = np.sum(discharge_series)

    # Equivalent full cycles = min(total charged, total discharged) / S_max
    # Use minimum because:
    # - In systems with standing losses: total_charged > total_discharged
    # - A complete cycle requires BOTH charging AND discharging
    # - The minimum represents the actual number of complete cycles
    equivalent_cycles = min(total_charged, total_discharged) / S_max

    return float(equivalent_cycles)



def _lp_heating_scenario(
    waste_heat_heating_df,
    idf_name,
    timeseries_base_building_load_df,
    storage_loss_frac_per_h: float = 0.02,  # e.g., 2 %/h
    storage_capacity_kWh: Optional[float] = None,
    charge_power_max: Optional[Union[float, Sequence[float]]] = None,
    discharge_power_max: Optional[Union[float, Sequence[float]]] = None,
    delta_T_K: float = 20.0,  # Temperature difference in K
) -> pd.DataFrame:
    """
    Run the heating LP and write dispatch and storage summary artifacts.

    Capacity behavior:
    - storage_capacity_kWh is None  => "auto": LP WITHOUT upper capacity bound (omit A.8).
    - storage_capacity_kWh is set   => "fixed": LP WITH that capacity bound.

    Power limits:
    - charge_power_max / discharge_power_max: max c_t / d_t per hour [kW or kWh/h].
      None => unbounded. Float => uniform. Sequence (len T) => time-varying.
    """
    # --- inputs
    waste_heat_series = pd.to_numeric(
        waste_heat_heating_df["Waste Heat [kWh]"], errors="coerce"
    ).fillna(0.0)
    heating_series = pd.to_numeric(
        timeseries_base_building_load_df["DistrictHeatingWater:Facility [kWh](Hourly)"],
        errors="coerce"
    ).fillna(0.0)

    if (waste_heat_series < 0).any():
        logger.warning(" Negative waste-heat values clipped to 0.")
        waste_heat_series = waste_heat_series.clip(lower=0.0)
    if (heating_series < 0).any():
        logger.warning(" Negative heating-demand values clipped to 0.")
        heating_series = heating_series.clip(lower=0.0)

    # --- capacity mode
    if storage_capacity_kWh is None:
        used_S_max = np.inf       # for reporting only
        capacity_mode = "auto"
        S_bound_for_lp = None     # omit upper bound inside LP
    else:
        used_S_max = max(0.0, float(storage_capacity_kWh))
        capacity_mode = "fixed"
        S_bound_for_lp = used_S_max

    print(
        f"[INFO] Capacity mode: {capacity_mode}; "
        f"S_max used in LP: {used_S_max} kWh; "
        f"loss_frac={storage_loss_frac_per_h:.2%} per h; "
        f"P_ch_max={charge_power_max}; P_dis_max={discharge_power_max}"
    )

    # --- solve LP
    lp_df = _optimize_waste_heat_heating_lp(
        heating_demand_series=heating_series.values,
        waste_heat_series=waste_heat_series.values,
        storage_capacity_kWh=S_bound_for_lp,               # None => omit S upper bound
        storage_loss_frac_per_h=float(storage_loss_frac_per_h),
        charge_power_max=charge_power_max,
        discharge_power_max=discharge_power_max,
    )

    # --- post-process: max state and REQUIRED powers from solution
    max_storage_state_kWh = float(pd.to_numeric(lp_df["storage_state"], errors="coerce").fillna(0.0).max())
    req_charge_power_kW = float(pd.to_numeric(lp_df["charge"], errors="coerce").fillna(0.0).max())
    req_discharge_power_kW = float(pd.to_numeric(lp_df["discharge"], errors="coerce").fillna(0.0).max())

    # Calculate charging cycles from charge, discharge, and storage state
    charge_array = pd.to_numeric(lp_df["charge"], errors="coerce").fillna(0.0).values
    discharge_array = pd.to_numeric(lp_df["discharge"], errors="coerce").fillna(0.0).values
    storage_array = pd.to_numeric(lp_df["storage_state"], errors="coerce").fillna(0.0).values
    num_charging_cycles = _count_charging_cycles(charge_array, discharge_array, storage_array,
                                                  storage_capacity=S_bound_for_lp)

    logger.info(f" Max storage level from LP: {max_storage_state_kWh:.2f} kWh")
    logger.info(f" Number of charging cycles: {num_charging_cycles}")
    if charge_power_max is None:
        logger.info(f" Required CHARGE power (from LP, Δt=1 h): {req_charge_power_kW:.1f} kW")
    if discharge_power_max is None:
        logger.info(f" Required DISCHARGE power (from LP, Δt=1 h): {req_discharge_power_kW:.1f} kW")

    # --- time axis
    if "Date/Time" in timeseries_base_building_load_df.columns and len(timeseries_base_building_load_df) >= len(lp_df):
        dt_series = (
            timeseries_base_building_load_df["Date/Time"]
            .iloc[:len(lp_df)].astype(str).str.strip().reset_index(drop=True)
        )
        lp_df.insert(0, "Date/Time", dt_series)
    else:
        date_range = pd.date_range(start="2002-01-01 00:00:00", periods=len(lp_df), freq="H")
        lp_df.insert(0, "Date/Time", date_range.strftime("%m/%d %H:%M:%S"))
    lp_df["Date/Time"] = lp_df["Date/Time"].str.replace("  ", " ", regex=False)

    # --- persist
    results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results", "single_building_results"))
    plots_dir = os.path.join(results_dir)
    os.makedirs(plots_dir, exist_ok=True)

    out_csv = os.path.join(plots_dir, f"{idf_name}_WH3_heat_dispatch.csv")
    lp_df.to_csv(out_csv, index=False)
    logger.info(f" LP dispatch saved to {out_csv}.")

    # --- size conversion: kWh -> liters
    water_cp_kJ_per_kgK = 4.186
    water_density_kg_per_l = 0.985
    mass_kg = max_storage_state_kWh * 3600.0 / (water_cp_kJ_per_kgK * delta_T_K) if delta_T_K > 0 else 0.0
    required_water_volume_l = mass_kg / water_density_kg_per_l if water_density_kg_per_l > 0 else 0.0

    # Create storage summary - EXACT same structure as old code, but with OrderedDict for guaranteed order
    storage_summary_csv = os.path.join(plots_dir, f"{idf_name}_WH3_heat_storage_summary.csv")
    
    # Use OrderedDict to guarantee column order (important for Python < 3.7)
    summary_data = OrderedDict([
        ("capacity_mode", capacity_mode),
        ("input_storage_capacity_kWh", storage_capacity_kWh if storage_capacity_kWh is not None else "auto"),
        ("input_charge_power_max_kW", charge_power_max if charge_power_max is not None else "unbounded"),
        ("input_discharge_power_max_kW", discharge_power_max if discharge_power_max is not None else "unbounded"),
        ("input_storage_loss_frac_per_h", float(storage_loss_frac_per_h)),
        ("input_delta_T_K", float(delta_T_K)),
        ("S_max_used_in_LP_kWh", used_S_max),  # 'inf' in auto mode
        ("max_storage_state_kWh", round(max_storage_state_kWh, 2)),
        ("num_charging_cycles", num_charging_cycles),
        ("water_cp_kJ_per_kgK", water_cp_kJ_per_kgK),
        ("water_density_kg_per_l", water_density_kg_per_l),
        ("required_water_volume_l", round(required_water_volume_l, 1)),
        ("required_charge_power_kW", round(req_charge_power_kW, 1)),
        ("required_discharge_power_kW", round(req_discharge_power_kW, 1))
    ])

    pd.DataFrame([summary_data]).to_csv(storage_summary_csv, index=False)

    print(f"[INFO] Storage summary saved to {storage_summary_csv}. "
          f"Required water volume: {required_water_volume_l:.1f} l; "
          f"standing loss: {storage_loss_frac_per_h:.2%} per h; "
          f"charging cycles: {num_charging_cycles}")


    return lp_df


from typing import Optional, Union, Sequence
import logging

logger = logging.getLogger(__name__)


def _optimize_waste_heat_heating_lp(
    heating_demand_series,
    waste_heat_series,
    storage_capacity_kWh: Optional[float] = None,      # None => omit upper bound on S_t
    storage_loss_frac_per_h: float = 0.02,              # phi [1/h]
    charge_power_max: Optional[Union[float, Sequence[float]]] = None,
    discharge_power_max: Optional[Union[float, Sequence[float]]] = None,
) -> pd.DataFrame:
    """
    Linear program minimizing auxiliary energy with storage (TES) having fractional standing loss.
    Follows the LP formulation in lp_model.tex:
    - Variables: u_t (used waste heat), a_t (auxiliary), ℓ_t (storage flow), s_t (storage state)
    - ℓ_t > 0: charging; ℓ_t < 0: discharging
    - Storage dynamics: s_t = (1-φ) * s_{t-1} + ℓ_t

    Parameters
    - storage_capacity_kWh: S^max; None => omit upper bound (auto-sizing). Float => enforce 0 <= s_t <= S^max.
    - charge_power_max: C̄ (upper limit on ℓ_t); None => unbounded. Float or length-T sequence.
    - discharge_power_max: D̄ (lower limit on ℓ_t as -D̄); None => unbounded. Float or length-T sequence.
    """
    # Ensure Pyomo is available
    if not _HAS_PYOMO:
        raise RuntimeError("Pyomo is not installed/available. Please run `pip install pyomo`.")

    # Input data: Q^dem_t and Q^waste_t
    Q_dem = np.asarray(heating_demand_series, dtype=float)
    Q_waste_raw = np.asarray(waste_heat_series, dtype=float)
    T = int(len(Q_dem))
    if T != int(len(Q_waste_raw)):
        raise RuntimeError("Lengths of heating demand (Q_dem) and waste heat (Q_waste) do not match.")
    Q_waste = np.where(Q_waste_raw < 0, 0.0, Q_waste_raw)
    if np.any(Q_dem < 0):
        Q_dem = np.where(Q_dem < 0, 0.0, Q_dem)

    phi = max(0.0, float(storage_loss_frac_per_h))
    S_max = None if storage_capacity_kWh is None else max(0.0, float(storage_capacity_kWh))

    # --- Prepare power-limit vectors for ℓ_t bounds
    def _to_vector(limit, name: str):
        if limit is None:
            return None  # Will be handled as unbounded
        if np.isscalar(limit):
            v = float(limit)
            if v < 0:
                raise ValueError(f"{name} must be >= 0.")
            return np.full(T, v, dtype=float)
        arr = np.asarray(limit, dtype=float).reshape(-1)
        if len(arr) != T:
            raise ValueError(f"{name} length {len(arr)} does not match horizon T={T}.")
        if np.any(arr < 0):
            raise ValueError(f"{name} contains negative values.")
        return arr

    C_bar_vec = _to_vector(charge_power_max, "charge_power_max")       # upper limit for ℓ_t (charging)
    D_bar_vec = _to_vector(discharge_power_max, "discharge_power_max") # lower limit -D̄ for ℓ_t (discharging)

    # Create Pyomo model
    model = pyo.ConcreteModel()

    # Sets
    model.T = pyo.RangeSet(0, T-1)  # Time steps 0 to T-1
    model.T_storage = pyo.RangeSet(0, T)  # Storage states from 0 to T

    # Variables
    # u_t: used waste heat (eq. \ref{eq:used_heat-nonneg})
    model.u = pyo.Var(model.T, domain=pyo.NonNegativeReals, bounds=(0, None))

    # a_t: auxiliary energy (eq. \ref{eq:aux-nonneg})
    model.a = pyo.Var(model.T, domain=pyo.NonNegativeReals, bounds=(0, None))

    # ℓ_t: storage flow (eq. \ref{eq:flow-real})
    def ell_bounds(m, t):
        lb = -D_bar_vec[t] if D_bar_vec is not None else None
        ub = C_bar_vec[t] if C_bar_vec is not None else None
        return (lb, ub)
    model.ell = pyo.Var(model.T, domain=pyo.Reals, bounds=ell_bounds)

    # s_t: storage state (eq. \ref{eq:soc-nonneg})
    def s_bounds(m, t):
        return (0, S_max) if S_max is not None else (0, None)
    model.s = pyo.Var(model.T_storage, domain=pyo.NonNegativeReals, bounds=s_bounds)

    # Objective: minimize sum of auxiliary energy (eq. \ref{eq:objective})
    model.obj = pyo.Objective(expr=sum(model.a[t] for t in model.T), sense=pyo.minimize)

    # Constraints
    # (1) Demand balance (eq. \ref{eq:demand-balance}): u_t + a_t = Q^dem_t + ℓ_t
    def demand_balance_rule(m, t):
        return m.u[t] + m.a[t] == Q_dem[t] + m.ell[t]
    model.demand_balance = pyo.Constraint(model.T, rule=demand_balance_rule)

    # (2) Waste-heat availability (eq. \ref{eq:used_heat}): u_t <= Q^waste_t
    def waste_heat_limit_rule(m, t):
        return m.u[t] <= Q_waste[t]
    model.waste_heat_limit = pyo.Constraint(model.T, rule=waste_heat_limit_rule)

    # (3) Storage dynamics (eq. \ref{eq:storage-dynamics}): s_t = (1-φ) * s_{t-1} + ℓ_t
    def storage_dynamics_rule(m, t):
        return m.s[t+1] == (1.0 - phi) * m.s[t] + m.ell[t]
    model.storage_dynamics = pyo.Constraint(model.T, rule=storage_dynamics_rule)

    # (4) Initial storage state (eq. \ref{eq:initial-soc}): s_0 = 0
    model.initial_storage = pyo.Constraint(expr=model.s[0] == 0)

    # Write LP model file for documentation
    results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results", "single_building_results"))
    os.makedirs(results_dir, exist_ok=True)
    lp_file = os.path.join(results_dir, "heating_optimization_model.lp")
    model.write(lp_file, io_options={'symbolic_solver_labels': True})
    logger.info(f" LP model written to {lp_file}")

    # Solve with SCIP
    solver = SolverFactory('appsi_highs')
    if not solver.available():
        raise RuntimeError("SCIP solver is not available. Please install it (e.g., via conda: conda install -c conda-forge pyscipopt)")

    logger.info(" Solving with SCIP solver...")
    results = solver.solve(model, tee=True)

    # Check solution status
    if results.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise RuntimeError(f"SCIP did not find an optimal solution. Termination condition: {results.solver.termination_condition}")

    logger.info(f" Optimal solution found. Objective value: {pyo.value(model.obj):.2f}")

    # Write solution file
    sol_file = os.path.join(results_dir, "heating_optimization_solution.sol")
    with open(sol_file, 'w') as f:
        f.write("Waste Heat Heating Optimization Solution\n")
        f.write("="*50 + "\n")
        f.write(f"Objective value: {pyo.value(model.obj):.6f}\n\n")
        f.write("Variables:\n")
        for t in model.T:
            f.write(f"t={t}: u={pyo.value(model.u[t]):.6f}, a={pyo.value(model.a[t]):.6f}, "
                   f"ell={pyo.value(model.ell[t]):.6f}, s={pyo.value(model.s[t+1]):.6f}\n")
    logger.info(f" Solution written to {sol_file}")

    # Extract solution
    u = np.array([pyo.value(model.u[t]) for t in model.T])
    a = np.array([pyo.value(model.a[t]) for t in model.T])
    ell = np.array([pyo.value(model.ell[t]) for t in model.T])
    s = np.array([pyo.value(model.s[t]) for t in model.T_storage])

    # Derive charge and discharge from ℓ_t for backward compatibility
    charge = np.maximum(ell, 0.0)      # c_t = max(ℓ_t, 0)
    discharge = np.maximum(-ell, 0.0)  # d_t = max(-ℓ_t, 0)

    # Assemble results
    df = pd.DataFrame({
        "demand": Q_dem,
        "waste_heat_available": Q_waste,
        "use_direct": np.maximum(u - charge, 0.0),
        "charge": charge,
        "discharge": discharge,
        "storage_state": s[1:],  # s_t: storage state at END of timestep t
        "aux": a,
        "standing_loss": phi * s[:-1],  # standing loss computed from state
    })
    df["waste_heat_used_total"] = df["use_direct"] + df["discharge"]
    return df

# python
def _lp_cooling_scenario(
    waste_heat_cooling_df,
    idf_name,
    timeseries_base_building_load_df,
    storage_loss_frac_per_h: float = 0.02,
    storage_capacity_kWh: Optional[float] = None,
    alpha_th_to_cool: float = 1.0,
    charge_power_max: Optional[Union[float, Sequence[float]]] = None,
    discharge_power_max: Optional[Union[float, Sequence[float]]] = None,
) -> pd.DataFrame:
    """
    Run the cooling LP and write dispatch and storage summary artifacts.
    Mirrors the heating scenario: solves with a proportional standing loss and optional fixed capacity.

    Capacity behavior:
    - storage_capacity_kWh is None  => "auto": LP WITHOUT upper capacity bound (omit S upper bound).
    - storage_capacity_kWh is set   => "fixed": LP WITH that capacity bound.

    Power limits:
    - charge_power_max / discharge_power_max: max c_t / d_t per hour [kW or kWh/h].
      None => unbounded. Float => uniform. Sequence (len T) => time-varying.
    """
    # Input series
    waste_heat_th = pd.to_numeric(
        waste_heat_cooling_df["Waste Heat [kWh]"], errors="coerce"
    ).fillna(0.0)

    cooling_series = pd.to_numeric(
        timeseries_base_building_load_df["DistrictCooling:Facility [kWh](Hourly)"],
        errors="coerce"
    ).fillna(0.0)

    # Hygiene
    if (waste_heat_th < 0).any():
        logger.warning(" Negative waste-heat values clipped to 0.")
        waste_heat_th = waste_heat_th.clip(lower=0.0)
    if (cooling_series < 0).any():
        logger.warning(" Negative cooling-demand values clipped to 0.")
        cooling_series = cooling_series.clip(lower=0.0)

    # Capacity mode (align with heating)
    if storage_capacity_kWh is None:
        used_S_max = np.inf
        capacity_mode = "auto"
        S_bound_for_lp = None
    else:
        used_S_max = max(0.0, float(storage_capacity_kWh))
        capacity_mode = "fixed"
        S_bound_for_lp = used_S_max

    print(
        f"[INFO] Capacity mode: {capacity_mode}; "
        f"S_max used in LP: {used_S_max} kWh; "
        f"loss_frac={storage_loss_frac_per_h:.2%} per h; "
        f"alpha={alpha_th_to_cool:.3f} cool/th; "
        f"P_ch_max={charge_power_max}; P_dis_max={discharge_power_max}"
    )

    # Solve LP
    lp_df_cool = _optimize_waste_heat_cooling_lp(
        cooling_demand_series=cooling_series.values,
        waste_heat_series=waste_heat_th.values,
        storage_capacity_kWh=S_bound_for_lp,  # None => omit S upper bound
        storage_loss_frac_per_h=float(storage_loss_frac_per_h),
        alpha_th_to_cool=float(alpha_th_to_cool),
        charge_power_max=charge_power_max,
        discharge_power_max=discharge_power_max,
    )

    # Peak SOC and required powers
    max_storage_state_kWh = float(pd.to_numeric(lp_df_cool["storage_state_cool"], errors="coerce").fillna(0.0).max())
    req_charge_power_kW = float(pd.to_numeric(lp_df_cool["charge_cool"], errors="coerce").fillna(0.0).max())
    req_discharge_power_kW = float(pd.to_numeric(lp_df_cool["discharge_cool"], errors="coerce").fillna(0.0).max())

    # Calculate charging cycles from charge, discharge, and storage state
    charge_array = pd.to_numeric(lp_df_cool["charge_cool"], errors="coerce").fillna(0.0).values
    discharge_array = pd.to_numeric(lp_df_cool["discharge_cool"], errors="coerce").fillna(0.0).values
    storage_array = pd.to_numeric(lp_df_cool["storage_state_cool"], errors="coerce").fillna(0.0).values
    num_charging_cycles = _count_charging_cycles(charge_array, discharge_array, storage_array,
                                                  storage_capacity=S_bound_for_lp)

    logger.info(f" Max storage level (cooling) from LP: {max_storage_state_kWh:.2f} kWh")
    logger.info(f" Number of charging cycles: {num_charging_cycles}")
    if charge_power_max is None:
        logger.info(f" Required CHARGE power (from LP, Δt=1 h): {req_charge_power_kW:.1f} kW")
    if discharge_power_max is None:
        logger.info(f" Required DISCHARGE power (from LP, Δt=1 h): {req_discharge_power_kW:.1f} kW")

    # Date/Time
    if "Date/Time" in timeseries_base_building_load_df.columns and len(timeseries_base_building_load_df) >= len(lp_df_cool):
        dt_series = (
            timeseries_base_building_load_df["Date/Time"]
            .iloc[:len(lp_df_cool)]
            .astype(str)
            .str.strip()
            .reset_index(drop=True)
        )
        lp_df_cool.insert(0, "Date/Time", dt_series)
    else:
        date_range = pd.date_range(start="2002-01-01 00:00:00", periods=len(lp_df_cool), freq="H")
        lp_df_cool.insert(0, "Date/Time", date_range.strftime("%m/%d %H:%M:%S"))
    lp_df_cool["Date/Time"] = lp_df_cool["Date/Time"].str.replace("  ", " ", regex=False)

    # Persist
    results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results", "single_building_results"))
    plots_dir = os.path.join(results_dir)
    os.makedirs(plots_dir, exist_ok=True)

    out_csv_cool = os.path.join(plots_dir, f"{idf_name}_WH3_cool_dispatch.csv")
    lp_df_cool.to_csv(out_csv_cool, index=False)
    logger.info(f" LP dispatch (cooling) saved to {out_csv_cool}.")

    storage_summary_csv = os.path.join(plots_dir, f"{idf_name}_WH3_cool_storage_summary.csv")

    # Create transposed summary (parameters as rows)
    summary_data_cool = OrderedDict([
        ("capacity_mode", capacity_mode),
        ("input_storage_capacity_kWh", storage_capacity_kWh if storage_capacity_kWh is not None else "auto"),
        ("input_charge_power_max_kW", charge_power_max if charge_power_max is not None else "unbounded"),
        ("input_discharge_power_max_kW", discharge_power_max if discharge_power_max is not None else "unbounded"),
        ("input_storage_loss_frac_per_h", float(storage_loss_frac_per_h)),
        ("input_alpha_th_to_cool", float(alpha_th_to_cool)),
        ("S_max_used_in_LP_kWh", used_S_max),
        ("max_storage_state_kWh", round(max_storage_state_kWh, 2)),
        ("num_charging_cycles", num_charging_cycles),
        ("required_charge_power_kW", round(req_charge_power_kW, 1)),
        ("required_discharge_power_kW", round(req_discharge_power_kW, 1)),
    ])

    # Save as TRANSPOSED CSV
    df_transposed = pd.DataFrame.from_dict(
        summary_data_cool,
        orient='index',
        columns=['Value']
    )
    df_transposed.index.name = 'Parameter'
    df_transposed.to_csv(storage_summary_csv)

    logger.info(f" Storage summary (cooling) saved to {storage_summary_csv}.")
    logger.info(f" Charging cycles: {num_charging_cycles}")
    return lp_df_cool


def _optimize_waste_heat_cooling_lp(
    cooling_demand_series,
    waste_heat_series,
    storage_capacity_kWh: Optional[float] = None,
    storage_loss_frac_per_h: float = 0.0,
    alpha_th_to_cool: float = 1.0,
    charge_power_max: Optional[Union[float, Sequence[float]]] = None,
    discharge_power_max: Optional[Union[float, Sequence[float]]] = None,
) -> pd.DataFrame:
    """
    Cooling LP following lp_model.tex formulation (adapted for cooling).
    - Variables: u_t (cooling from waste heat), a_t (auxiliary), ℓ_t (storage flow), s_t (storage state)
    - ℓ_t > 0: charging; ℓ_t < 0: discharging
    - Storage dynamics: s_{t+1} = (1-φ) * s_t + ℓ_t
    - alpha: conversion factor thermal to cooling (e.g., COP)
    """
    # Ensure Pyomo is available
    if not _HAS_PYOMO:
        raise RuntimeError("Pyomo is not installed/available. Please run `pip install pyomo`.")

    # Input data
    Q_dem = np.asarray(cooling_demand_series, dtype=float)
    Q_waste_th_raw = np.asarray(waste_heat_series, dtype=float)
    T = int(len(Q_dem))
    if T != int(len(Q_waste_th_raw)):
        raise RuntimeError("Lengths of cooling demand and waste heat do not match.")

    # Hygiene
    if np.any(Q_dem < 0):
        Q_dem = np.where(Q_dem < 0, 0.0, Q_dem)
        logger.warning(" Negative cooling demand clipped to 0.")
    if np.any(Q_waste_th_raw < 0):
        logger.warning(" Negative waste heat clipped to 0.")
        Q_waste_th = np.where(Q_waste_th_raw < 0, 0.0, Q_waste_th_raw)
    else:
        Q_waste_th = Q_waste_th_raw

    # Convert thermal to cooling
    phi = max(0.0, float(storage_loss_frac_per_h))
    alpha = max(0.0, float(alpha_th_to_cool))
    Q_waste_cool = alpha * Q_waste_th
    S_max = None if storage_capacity_kWh is None else max(0.0, float(storage_capacity_kWh))

    # Power limits
    def _to_vector(limit, name: str):
        if limit is None:
            return None  # Will be handled as unbounded
        if np.isscalar(limit):
            v = float(limit)
            if v < 0:
                raise ValueError(f"{name} must be >= 0.")
            return np.full(T, v, dtype=float)
        arr = np.asarray(limit, dtype=float).reshape(-1)
        if len(arr) != T:
            raise ValueError(f"{name} length {len(arr)} does not match T={T}.")
        if np.any(arr < 0):
            raise ValueError(f"{name} contains negative values.")
        return arr

    C_bar_vec = _to_vector(charge_power_max, "charge_power_max")       # upper limit for ℓ_t (charging)
    D_bar_vec = _to_vector(discharge_power_max, "discharge_power_max") # lower limit -D̄ for ℓ_t (discharging)

    # Create Pyomo model
    model = pyo.ConcreteModel()

    # Sets
    model.T = pyo.RangeSet(0, T-1)  # Time steps 0 to T-1
    model.T_storage = pyo.RangeSet(0, T)  # Storage states from 0 to T

    # Variables
    # u_t: used cooling from waste heat
    model.u = pyo.Var(model.T, domain=pyo.NonNegativeReals, bounds=(0, None))

    # a_t: auxiliary cooling energy
    model.a = pyo.Var(model.T, domain=pyo.NonNegativeReals, bounds=(0, None))

    # ℓ_t: storage flow
    def ell_bounds(m, t):
        lb = -D_bar_vec[t] if D_bar_vec is not None else None
        ub = C_bar_vec[t] if C_bar_vec is not None else None
        return (lb, ub)
    model.ell = pyo.Var(model.T, domain=pyo.Reals, bounds=ell_bounds)

    # s_t: storage state
    def s_bounds(m, t):
        return (0, S_max) if S_max is not None else (0, None)
    model.s = pyo.Var(model.T_storage, domain=pyo.NonNegativeReals, bounds=s_bounds)

    # Objective: minimize sum of auxiliary cooling energy
    model.obj = pyo.Objective(expr=sum(model.a[t] for t in model.T), sense=pyo.minimize)

    # Constraints
    # (1) Demand balance: u_t + a_t = Q_dem_t + ℓ_t
    def demand_balance_rule(m, t):
        return m.u[t] + m.a[t] == Q_dem[t] + m.ell[t]
    model.demand_balance = pyo.Constraint(model.T, rule=demand_balance_rule)

    # (2) Cooling availability: u_t <= Q_waste_cool_t
    def cooling_limit_rule(m, t):
        return m.u[t] <= Q_waste_cool[t]
    model.cooling_limit = pyo.Constraint(model.T, rule=cooling_limit_rule)

    # (3) Storage dynamics: s_{t+1} = (1-φ) * s_t + ℓ_t
    def storage_dynamics_rule(m, t):
        return m.s[t+1] == (1.0 - phi) * m.s[t] + m.ell[t]
    model.storage_dynamics = pyo.Constraint(model.T, rule=storage_dynamics_rule)

    # (4) Initial storage state: s_0 = 0
    model.initial_storage = pyo.Constraint(expr=model.s[0] == 0)

    # Write LP model file
    results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results", "single_building_results"))
    os.makedirs(results_dir, exist_ok=True)
    lp_file = os.path.join(results_dir, "cooling_optimization_model.lp")
    model.write(lp_file, io_options={'symbolic_solver_labels': True})
    logger.info(f" LP model written to {lp_file}")

    # Solve with SCIP
    solver = SolverFactory('appsi_highs')
    if not solver.available():
        raise RuntimeError("SCIP solver is not available. Please install it (e.g., via conda: conda install -c conda-forge pyscipopt)")

    logger.info(" Solving with SCIP solver...")
    results = solver.solve(model, tee=True)

    # Check solution status
    if results.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise RuntimeError(f"SCIP did not find optimal solution. Termination condition: {results.solver.termination_condition}")

    logger.info(f" Optimal solution found. Objective value: {pyo.value(model.obj):.2f}")

    # Write solution file
    sol_file = os.path.join(results_dir, "cooling_optimization_solution.sol")
    with open(sol_file, 'w') as f:
        f.write("Waste Heat Cooling Optimization Solution\n")
        f.write("="*50 + "\n")
        f.write(f"Objective value: {pyo.value(model.obj):.6f}\n\n")
        f.write("Variables:\n")
        for t in model.T:
            f.write(f"t={t}: u={pyo.value(model.u[t]):.6f}, a={pyo.value(model.a[t]):.6f}, "
                   f"ell={pyo.value(model.ell[t]):.6f}, s={pyo.value(model.s[t+1]):.6f}\n")
    logger.info(f" Solution written to {sol_file}")

    # Extract solution
    u = np.array([pyo.value(model.u[t]) for t in model.T])
    a = np.array([pyo.value(model.a[t]) for t in model.T])
    ell = np.array([pyo.value(model.ell[t]) for t in model.T])
    s = np.array([pyo.value(model.s[t]) for t in model.T_storage])

    # Derive charge/discharge for backward compatibility
    charge = np.maximum(ell, 0.0)
    discharge = np.maximum(-ell, 0.0)

    # Assemble results
    df = pd.DataFrame({
        "cooling_demand": Q_dem,
        "waste_heat_available_th": Q_waste_th,
        "cooling_from_waste_direct": u,
        "charge_cool": charge,
        "discharge_cool": discharge,
        "storage_state_cool": s[1:],  # s_t: storage state at END of timestep t
        "aux_cool": a,
        "standing_loss": phi * s[:-1],
    })
    df["cooling_from_waste_total"] = df["cooling_from_waste_direct"] + df["discharge_cool"]
    if alpha > 0.0:
        df["waste_heat_used_th"] = (df["cooling_from_waste_direct"] + df["charge_cool"]) / alpha
    else:
        df["waste_heat_used_th"] = 0.0
    return df

