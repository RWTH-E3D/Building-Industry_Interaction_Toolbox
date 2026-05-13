"""Helper functions for calculating weekly peak demand periods.

This module provides utilities for identifying peak demand periods in energy time series,
used by peak shaving strategies (WH4/WH5).
"""

import numpy as np
import pandas as pd

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"


import logging

logger = logging.getLogger(__name__)



def calculate_weekly_peak_mask(
    demand_series: pd.Series,
    waste_heat_series: pd.Series,
    percentile: float = 0.95
) -> tuple[pd.Series, np.ndarray]:
    """Calculate boolean mask indicating weekly peak demand periods.

    This function identifies timesteps that represent peak demand within each week,
    using auxiliary energy (demand - waste heat) as the metric.

    Args:
        demand_series (pd.Series): Time series of energy demand [kWh].
        waste_heat_series (pd.Series): Time series of available waste heat [kWh].
        percentile (float, optional): Percentile threshold for peak identification.
                                     Default is 0.95 (95th percentile).

    Returns:
        tuple: (peak_mask, clip_levels)
            - peak_mask (pd.Series): Boolean series indicating peak timesteps.
            - clip_levels (np.ndarray): Clip level thresholds for each timestep.

    Example:
        >>> heating_peaks, levels = calculate_weekly_peak_mask(
        ...     base_heating_series, waste_heat_df['Waste Heat [kWh]']
        ... )
        >>> # Use peak_mask in WH4/WH5 strategies
    """
    # Calculate auxiliary energy (demand minus waste heat, non-negative)
    aux_energy = (demand_series - waste_heat_series).clip(lower=0)
    n = len(aux_energy)

    # Initialize outputs
    peak_mask = pd.Series(False, index=aux_energy.index)
    clip_levels = np.zeros(n)

    # Skip first 24 hours to ensure complete weeks
    if n <= 24:
        return peak_mask, clip_levels

    # Process from hour 25 onwards
    tail = aux_energy.iloc[24:].reset_index(drop=True)
    week_idx = np.arange(len(tail)) // 168  # 168 hours per week

    mask_tail = np.zeros(len(tail), dtype=bool)

    # Process each week
    for w in np.unique(week_idx):
        week_mask = (week_idx == w)
        week_vals = tail[week_mask]

        if week_vals.empty:
            continue

        # Calculate weekly threshold
        week_quantile = week_vals.quantile(percentile)

        # Mark peaks in this week
        mask_tail[week_mask] = week_vals >= week_quantile

        # Store clip levels (map back to original indices)
        original_indices = np.where(week_mask)[0] + 24
        clip_levels[original_indices] = week_quantile

    # Apply mask to original series (starting from hour 25)
    peak_mask.iloc[24:] = mask_tail

    return peak_mask, clip_levels


def save_peak_analysis(
    idf_name: str,
    strategy_type: str,
    date_time: pd.Series,
    waste_heat: pd.Series,
    base_demand: pd.Series,
    aux_energy: pd.Series,
    clip_levels: np.ndarray,
    peak_mask: pd.Series
) -> str:
    """Save peak analysis results to CSV file.

    Args:
        idf_name (str): Name of the IDF model.
        strategy_type (str): Strategy name (e.g., 'WH4_heat').
        date_time (pd.Series): Date/time column.
        waste_heat (pd.Series): Waste heat availability [kWh].
        base_demand (pd.Series): Base case demand [kWh].
        aux_energy (pd.Series): Auxiliary energy (demand - waste heat) [kWh].
        clip_levels (np.ndarray): Weekly clip level thresholds.
        peak_mask (pd.Series): Boolean mask of peak timesteps.

    Returns:
        str: Path to saved CSV file.
    """
    # Determine energy type from strategy name
    energy_type = "Heating" if "heat" in strategy_type else "Cooling"

    # Create DataFrame
    df_peaks = pd.DataFrame({
        "Date/Time": date_time.values[:len(waste_heat)],
        "Waste Heat [kWh]": waste_heat.values[:len(waste_heat)],
        f"Base Case {energy_type} Energy [kWh]": base_demand.values[:len(waste_heat)],
        f"Base Case Aux Energy [kWh]": aux_energy.values[:len(waste_heat)],
        "Weekly Clip Level [kWh]": clip_levels[:len(waste_heat)],
        "Is Weekly Peak": peak_mask.values[:len(waste_heat)].astype(int)
    })

    # Save to CSV
    output_path = f"../results/single_building_results/{idf_name}_weekly_peaks_{strategy_type}.csv"
    df_peaks.to_csv(output_path, index=False)

    logger.info(f" Weekly peak analysis saved to {output_path}")
    return output_path


def estimate_load_coefficient(
    base_demand_series: pd.Series,
    plus1k_demand_series: pd.Series
) -> float:
    """Estimate load coefficient (HLC or CLC) from base and +1K scenarios.

    The load coefficient represents the change in energy demand per degree
    of setpoint change [kWh/K].

    Args:
        base_demand_series (pd.Series): Energy demand from base simulation [kWh].
        plus1k_demand_series (pd.Series): Energy demand from +1K simulation [kWh].

    Returns:
        float: Estimated load coefficient [kWh/K], or None if invalid.

    Raises:
        ValueError: If insufficient data points for estimation.
    """
    n = min(len(base_demand_series), len(plus1k_demand_series))

    if n < 50:
        raise ValueError(
            f"Too few points to estimate load coefficient ({n} < 50)."
        )

    # Calculate delta (difference between +1K and base)
    delta = (plus1k_demand_series.iloc[:n] - base_demand_series.iloc[:n]).to_numpy()

    # Mean delta represents the load coefficient
    coefficient = float(np.mean(delta))

    if coefficient <= 0:
        logger.warning(f" Invalid load coefficient: {coefficient:.3f} kWh/K")
        return None

    logger.info(f" Estimated load coefficient: {coefficient:.3f} kWh/K")
    return coefficient

