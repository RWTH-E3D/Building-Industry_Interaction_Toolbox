"""Waste heat KPI calculations for heating and cooling scenarios.

This module provides functions for calculating waste heat utilization KPIs.
"""

import os
import numpy as np
import pandas as pd

from src.utils.data_handling._unit_converter import _convert_j_to_kwh
from .base_energy_kpis import calculate_base_energy_kpis
from .whref_scenario_rows import create_whref_heat_scenario_row, create_whref_cool_scenario_row
from .lp_scenario_kpis import calculate_lp_heating_scenario, calculate_lp_cooling_scenario


__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"

import logging

logger = logging.getLogger(__name__)



def calculate_waste_heat_heating_kpis(
    adjust_building_load_func,
    scenario_eplusmtr: str,
    total_energy_consumption: float,
    total_heating_energy: float,
    total_waste_heat_heating: float
) -> dict:
    """Calculate waste heat heating KPIs.

    Args:
        adjust_building_load_func: Function to adjust building load with waste heat.
        scenario_eplusmtr: Path to the EnergyPlus meter output CSV file.
        total_energy_consumption: Total energy consumption in kWh.
        total_heating_energy: Total heating energy in kWh.
        total_waste_heat_heating: Total available waste heat for heating in kWh.

    Returns:
        Dictionary with waste heat heating KPIs containing:
        - total_energy_with_waste_heat: Total energy with waste heat in kWh
        - total_heating_with_waste_heat: Heating energy with waste heat in kWh
        - total_waste_heat_used: Waste heat used in kWh
        - total_waste_heat_unused: Waste heat unused in kWh
    """
    df_heating_load_with_waste_heat_usage = adjust_building_load_func(
        "heating", scenario_eplusmtr
    )
    total_heating_with_waste_heat = df_heating_load_with_waste_heat_usage[
        "DistrictHeatingWater:Facility [kWh](Hourly)"
    ].sum()
    total_energy_with_waste_heat_heating = (
        total_energy_consumption
        - total_heating_energy
        + total_heating_with_waste_heat
    )
    total_waste_heat_heating_used = (
        total_heating_energy - total_heating_with_waste_heat
    )
    total_waste_heat_heating_unused = (
        total_waste_heat_heating - total_waste_heat_heating_used
    )

    return {
        "total_energy_with_waste_heat": total_energy_with_waste_heat_heating,
        "total_heating_with_waste_heat": total_heating_with_waste_heat,
        "total_waste_heat_used": total_waste_heat_heating_used,
        "total_waste_heat_unused": total_waste_heat_heating_unused,
    }


def calculate_waste_heat_cooling_kpis(
    adjust_building_load_func,
    scenario_eplusmtr: str,
    total_energy_consumption: float,
    total_cooling_energy: float,
    total_waste_heat_cooling: float
) -> dict:
    """Calculate waste heat cooling KPIs.

    Args:
        adjust_building_load_func: Function to adjust building load with waste heat.
        scenario_eplusmtr: Path to the EnergyPlus meter output CSV file.
        total_energy_consumption: Total energy consumption in kWh.
        total_cooling_energy: Total cooling energy in kWh.
        total_waste_heat_cooling: Total available waste heat for cooling in kWh.

    Returns:
        Dictionary with waste heat cooling KPIs containing:
        - total_energy_with_waste_heat: Total energy with waste heat in kWh
        - total_cooling_with_waste_heat: Cooling energy with waste heat in kWh
        - total_waste_heat_used: Waste heat used in kWh
        - total_waste_heat_unused: Waste heat unused in kWh
    """
    df_cooling_load_with_waste_heat_usage = adjust_building_load_func(
        "cooling", scenario_eplusmtr
    )
    total_cooling_with_waste_heat = df_cooling_load_with_waste_heat_usage[
        "DistrictCooling:Facility [kWh](Hourly)"
    ].sum()
    total_energy_with_waste_heat_cooling = (
        total_energy_consumption
        - total_cooling_energy
        + total_cooling_with_waste_heat
    )
    total_waste_heat_cooling_used = (
        total_cooling_energy - total_cooling_with_waste_heat
    )
    total_waste_heat_cooling_unused = (
        total_waste_heat_cooling - total_waste_heat_cooling_used
    )

    return {
        "total_energy_with_waste_heat": total_energy_with_waste_heat_cooling,
        "total_cooling_with_waste_heat": total_cooling_with_waste_heat,
        "total_waste_heat_used": total_waste_heat_cooling_used,
        "total_waste_heat_unused": total_waste_heat_cooling_unused,
    }


def adjust_building_load_with_waste_heat(
    waste_heat_usage_mode: str,
    eplusmtr_csv: str,
    waste_heat_heating_df: pd.DataFrame = None,
    waste_heat_cooling_df: pd.DataFrame = None
) -> pd.DataFrame:
    """Adjust building heating or cooling load based on waste heat availability.

    This function calculates the actual auxiliary energy needed after subtracting
    available waste heat from the building load, timestep by timestep.

    Args:
        waste_heat_usage_mode: Either "heating" or "cooling"
        eplusmtr_csv: Path to the EnergyPlus output CSV file
        waste_heat_heating_df: DataFrame with heating waste heat data (required if mode='heating')
        waste_heat_cooling_df: DataFrame with cooling waste heat data (required if mode='cooling')

    Returns:
        pd.DataFrame: Adjusted building load with waste heat subtracted

    Raises:
        ValueError: If invalid waste_heat_usage_mode is provided
    """
    # Load and convert EnergyPlus output
    eplusmtr_df = pd.read_csv(eplusmtr_csv, header=0)
    timeseries_building_load_df = _convert_j_to_kwh(eplusmtr_df)

    # Define column names
    heating_load_column_name = "DistrictHeatingWater:Facility [kWh](Hourly)"
    cooling_load_column_name = "DistrictCooling:Facility [kWh](Hourly)"

    # Select mode and waste heat data
    if waste_heat_usage_mode == "heating":
        load_column_name = heating_load_column_name
        waste_heat_df = waste_heat_heating_df
    elif waste_heat_usage_mode == "cooling":
        load_column_name = cooling_load_column_name
        waste_heat_df = waste_heat_cooling_df
    else:
        raise ValueError(
            f"[ERROR] Invalid waste_heat_usage_mode: {waste_heat_usage_mode}. "
            f"Must be 'heating' or 'cooling'."
        )

    # Check if waste heat data exists
    if waste_heat_df is None:
        print(
            f"[WARNING] No waste heat data available for {waste_heat_usage_mode}. "
            f"Returning unadjusted load."
        )
        return (
            timeseries_building_load_df[[load_column_name]]
            if load_column_name in timeseries_building_load_df.columns
            else None
        )

    # Check if load column exists
    if load_column_name not in timeseries_building_load_df.columns:
        print(
            f"[WARNING] Column '{load_column_name}' not found in EnergyPlus output. "
            f"No adjustment made."
        )
        return None

    # Create adjusted load DataFrame
    adjusted_load = timeseries_building_load_df[[load_column_name]].copy()

    # Adjust load timestep by timestep
    waste_heat_col = waste_heat_df.iloc[:, 1]  # Second column contains waste heat values

    for idx in range(min(len(waste_heat_df), len(adjusted_load))):
        waste_heat_availability = waste_heat_col.iloc[idx]
        current_load = adjusted_load.iloc[idx, 0]

        # Apply waste heat subtraction
        if waste_heat_availability >= current_load:
            # Waste heat covers entire load
            adjusted_load.iloc[idx, 0] = 0.0
        else:
            # Subtract available waste heat from load
            adjusted_load.iloc[idx, 0] = current_load - waste_heat_availability

    return adjusted_load


def calculate_scenario_kpis(
    scenario_name: str,
    scenario_eplusmtr: str,
    scenario_htm: str,
    idf_name: str,
    waste_heat_heating_df: pd.DataFrame,
    waste_heat_cooling_df: pd.DataFrame,
    storage_loss_frac_per_h: float,
    storage_capacity_kWh: float,
    charge_power_max: float,
    discharge_power_max: float,
    delta_T_K: float = None,
    alpha_th_to_cool: float = None
) -> pd.DataFrame:
    """Calculate KPIs for a heating/cooling scenario.

    Args:
        scenario_name: Name of the scenario
        scenario_eplusmtr: Path to EnergyPlus meter CSV file
        scenario_htm: Path to EnergyPlus HTML report
        idf_name: IDF model name
        waste_heat_heating_df: Waste heat heating DataFrame
        waste_heat_cooling_df: Waste heat cooling DataFrame
        storage_loss_frac_per_h: Storage loss fraction per hour
        storage_capacity_kWh: Storage capacity in kWh
        charge_power_max: Maximum charge power
        discharge_power_max: Maximum discharge power
        delta_T_K: Temperature difference in K (for heating)
        alpha_th_to_cool: Conversion factor thermal to cooling (for cooling)


    Returns:
        DataFrame with calculated KPIs
    """
    # Calculate base energy KPIs
    base_kpis = calculate_base_energy_kpis(scenario_htm, waste_heat_heating_df, waste_heat_cooling_df)
    total_energy_consumption = base_kpis["total_energy_consumption"]
    total_heating_energy = base_kpis["total_heating_energy"]
    total_cooling_energy = base_kpis["total_cooling_energy"]
    time_not_comfortable = base_kpis["time_not_comfortable"]
    total_waste_heat_heating = base_kpis["total_waste_heat_heating"]
    total_waste_heat_cooling = base_kpis["total_waste_heat_cooling"]

    eplusmtr_df = pd.read_csv(scenario_eplusmtr, header=0)
    timeseries_base_building_load_df = _convert_j_to_kwh(eplusmtr_df)

    if scenario_name == idf_name:
        # Base scenario - calculate both heating and cooling KPIs if data available

        # Heating KPIs
        wh_heating_kpis = None
        if waste_heat_heating_df is not None:
            wh_heating_kpis = calculate_waste_heat_heating_kpis(
                lambda heat_type, path: adjust_building_load_with_waste_heat(
                    heat_type, path, waste_heat_heating_df, waste_heat_cooling_df
                ),
                scenario_eplusmtr,
                total_energy_consumption,
                total_heating_energy,
                total_waste_heat_heating
            )

        # Cooling KPIs
        wh_cooling_kpis = None
        if waste_heat_cooling_df is not None:
            wh_cooling_kpis = calculate_waste_heat_cooling_kpis(
                lambda heat_type, path: adjust_building_load_with_waste_heat(
                    heat_type, path, waste_heat_heating_df, waste_heat_cooling_df
                ),
                scenario_eplusmtr,
                total_energy_consumption,
                total_cooling_energy,
                total_waste_heat_cooling
            )

        # Base scenario row

        base_scenario_row = {
            "Scenario": f"{scenario_name}",
            "Total energy consumption [kWh]": total_energy_consumption,
            "Total heating energy [kWh]": total_heating_energy,
            "Total cooling energy [kWh]": total_cooling_energy,
            "Total Waste heat used [kWh]": 0,
            "Total waste heat unused [kWh]": f"heating: {total_waste_heat_heating}, cooling: {total_waste_heat_cooling}",
            "Percentage of waste heat in facility total energy mix [%]": 0,
            "Percentage of waste heat in facility energy need for heating [%]": 0,
            "Percentage of waste heat in facility energy need for cooling [%]": 0,
            "Percentage of waste heat unused [%]": 100,
            "Percentage of waste heat used [%]": 0,
            "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
        }

        scenario_rows = [base_scenario_row]

        # Add heating waste heat scenario row
        if waste_heat_heating_df is not None and wh_heating_kpis is not None:
            waste_heat_heating_scenario_row = create_whref_heat_scenario_row(
                scenario_name,
                wh_heating_kpis,
                total_cooling_energy,
                total_energy_consumption,
                total_heating_energy,
                total_waste_heat_heating,
                time_not_comfortable
            )
            scenario_rows.append(waste_heat_heating_scenario_row)

            # Add LP heating scenario if enabled
            lp_heating_scenario_row = calculate_lp_heating_scenario(
                scenario_name,
                waste_heat_heating_df,
                idf_name,
                timeseries_base_building_load_df,
                storage_loss_frac_per_h,
                storage_capacity_kWh,
                charge_power_max,
                discharge_power_max,
                delta_T_K,
                total_energy_consumption,
                total_heating_energy,
                total_cooling_energy,
                total_waste_heat_heating,
                time_not_comfortable
            )
            scenario_rows.append(lp_heating_scenario_row)

        # Add cooling waste heat scenario row and LP cooling scenario if enabled
        if waste_heat_cooling_df is not None and wh_cooling_kpis is not None:
            # Add cooling waste heat scenario row (NO_WH_R_cool)
            waste_heat_cooling_scenario_row = create_whref_cool_scenario_row(
                scenario_name,
                wh_cooling_kpis,
                total_heating_energy,
                total_energy_consumption,
                total_cooling_energy,
                total_waste_heat_cooling,
                time_not_comfortable
            )
            scenario_rows.append(waste_heat_cooling_scenario_row)
            logger.debug(f" Added waste heat cooling scenario row: {waste_heat_cooling_scenario_row['Scenario']}")

            logger.debug(f" Adding LP cooling scenario for base scenario {scenario_name}")
            # Add LP cooling scenario (NO_WH3_cool)
            lp_cooling_scenario_row = calculate_lp_cooling_scenario(
                scenario_name,
                waste_heat_cooling_df,
                idf_name,
                timeseries_base_building_load_df,
                storage_loss_frac_per_h,
                storage_capacity_kWh,
                alpha_th_to_cool,
                charge_power_max,
                discharge_power_max,
                total_energy_consumption,
                total_heating_energy,
                total_cooling_energy,
                total_waste_heat_cooling,
                time_not_comfortable
            )
            scenario_rows.append(lp_cooling_scenario_row)

        return pd.DataFrame(scenario_rows)

    else:
        # DR scenarios (WH1, WH2, WH4, WH5)
        if "WH3" in scenario_name:
            logger.info(f" Skipping {scenario_name} - handled by LP optimization.")
            return pd.DataFrame()

        if "heat" in scenario_name and "hlc" not in scenario_name:
            # Adjust building load with waste heat
            df_heating_load_with_waste_heat = adjust_building_load_with_waste_heat(
                "heating", scenario_eplusmtr, waste_heat_heating_df, waste_heat_cooling_df
            )

            if df_heating_load_with_waste_heat is None:
                logger.warning(f" Could not adjust load for {scenario_name}")
                return pd.DataFrame()

            load_col = "DistrictHeatingWater:Facility [kWh](Hourly)"
            total_heating_with_waste_heat = df_heating_load_with_waste_heat[load_col].sum()

            total_energy_with_waste_heat = (
                total_energy_consumption - total_heating_energy + total_heating_with_waste_heat
            )

            total_waste_heat_used = total_heating_energy - total_heating_with_waste_heat
            total_waste_heat_unused = total_waste_heat_heating - total_waste_heat_used

            scenario_row = {
                "Scenario": scenario_name,
                "Total energy consumption [kWh]": total_energy_with_waste_heat,
                "Total heating energy [kWh]": total_heating_with_waste_heat,
                "Total cooling energy [kWh]": total_cooling_energy,
                "Total Waste heat used [kWh]": total_waste_heat_used,
                "Total waste heat unused [kWh]": total_waste_heat_unused,
                "Percentage of waste heat in facility total energy mix [%]": (
                    total_waste_heat_used / total_energy_consumption
                ) * 100 if total_energy_consumption > 0 else 0,
                "Percentage of waste heat in facility energy need for heating [%]": (
                    total_waste_heat_used / total_heating_energy
                ) * 100 if total_heating_energy > 0 else 0,
                "Percentage of waste heat in facility energy need for cooling [%]": 0,
                "Percentage of waste heat unused [%]": (
                    total_waste_heat_unused / total_waste_heat_heating
                ) * 100 if total_waste_heat_heating > 0 else 0,
                "Percentage of waste heat used [%]": (
                    1 - (total_waste_heat_unused / total_waste_heat_heating)
                ) * 100 if total_waste_heat_heating > 0 else 0,
                "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
            }

            return pd.DataFrame([scenario_row])

        elif "cool" in scenario_name and "clc" not in scenario_name:
            # Adjust building cooling load with waste heat
            df_cooling_load_with_waste_heat = adjust_building_load_with_waste_heat(
                "cooling", scenario_eplusmtr, waste_heat_heating_df, waste_heat_cooling_df
            )

            if df_cooling_load_with_waste_heat is None:
                logger.warning(f" Could not adjust cooling load for {scenario_name}")
                return pd.DataFrame()

            load_col = "DistrictCooling:Facility [kWh](Hourly)"
            total_cooling_with_waste_heat = df_cooling_load_with_waste_heat[load_col].sum()

            total_energy_with_waste_heat = (
                total_energy_consumption - total_cooling_energy + total_cooling_with_waste_heat
            )

            total_waste_heat_used = total_cooling_energy - total_cooling_with_waste_heat
            total_waste_heat_unused = total_waste_heat_cooling - total_waste_heat_used

            scenario_row = {
                "Scenario": scenario_name,
                "Total energy consumption [kWh]": total_energy_with_waste_heat,
                "Total heating energy [kWh]": total_heating_energy,
                "Total cooling energy [kWh]": total_cooling_with_waste_heat,
                "Total Waste heat used [kWh]": total_waste_heat_used,
                "Total waste heat unused [kWh]": total_waste_heat_unused,
                "Percentage of waste heat in facility total energy mix [%]": (
                    total_waste_heat_used / total_energy_consumption
                ) * 100 if total_energy_consumption > 0 else 0,
                "Percentage of waste heat in facility energy need for heating [%]": 0,
                "Percentage of waste heat in facility energy need for cooling [%]": (
                    total_waste_heat_used / total_cooling_energy
                ) * 100 if total_cooling_energy > 0 else 0,
                "Percentage of waste heat unused [%]": (
                    total_waste_heat_unused / total_waste_heat_cooling
                ) * 100 if total_waste_heat_cooling > 0 else 0,
                "Percentage of waste heat used [%]": (
                    1 - (total_waste_heat_unused / total_waste_heat_cooling)
                ) * 100 if total_waste_heat_cooling > 0 else 0,
                "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]": time_not_comfortable,
            }

            return pd.DataFrame([scenario_row])

        return pd.DataFrame()


def calculate_timeseries_kpis(
    scenario_name: str,
    eplusout_path: str,
    idf_name: str,
    waste_heat_heating_df: pd.DataFrame = None,
    waste_heat_cooling_df: pd.DataFrame = None,
    target_zone: dict = None
) -> pd.DataFrame:
    """Calculate timeseries KPI data for visualization.

    Args:
        scenario_name: Name of the scenario
        eplusout_path: Path to EnergyPlus output CSV file (eplusout.csv)
        idf_name: IDF model name
        waste_heat_heating_df: Waste heat heating DataFrame
        waste_heat_cooling_df: Waste heat cooling DataFrame
        target_zone: Target zone configuration

    Returns:
        DataFrame with timeseries KPI data including temperatures, energy, and waste heat
    """
    try:
        if not os.path.exists(eplusout_path):
            logger.warning(f" EnergyPlus output not found: {eplusout_path}")
            return pd.DataFrame()

        # Read EnergyPlus output
        eplusout_df = pd.read_csv(eplusout_path, header=0)
        wh_qualitative_df = eplusout_df.copy()

        # Add surface heat storage if available
        surface_heat_storage_columns = [
            col for col in wh_qualitative_df.columns
            if "Surface Heat Storage Energy" in col
        ]
        if surface_heat_storage_columns:
            wh_qualitative_df["Total_Surface_Heat_Storage_Energy [J]"] = (
                wh_qualitative_df[surface_heat_storage_columns].sum(axis=1)
            )

        # Add waste heat heating data if available
        if waste_heat_heating_df is not None:
            heating_vals = waste_heat_heating_df.iloc[:, 1].to_numpy()
            if len(heating_vals) < len(wh_qualitative_df):
                heating_vals = np.concatenate([
                    heating_vals,
                    np.zeros(len(wh_qualitative_df) - len(heating_vals))
                ])
            else:
                heating_vals = heating_vals[:len(wh_qualitative_df)]
            wh_qualitative_df["Waste Heat Heating [kWh]"] = heating_vals

        # Add waste heat cooling data if available
        if waste_heat_cooling_df is not None:
            cooling_vals = waste_heat_cooling_df.iloc[:, 1].to_numpy()
            if len(cooling_vals) < len(wh_qualitative_df):
                cooling_vals = np.concatenate([
                    cooling_vals,
                    np.zeros(len(wh_qualitative_df) - len(cooling_vals))
                ])
            else:
                cooling_vals = cooling_vals[:len(wh_qualitative_df)]
            wh_qualitative_df["Waste Heat Cooling [kWh]"] = cooling_vals

        # Get target zone information
        production_zones = []
        if target_zone and 'zone' in target_zone:
            production_zones = [target_zone['zone']]
            logger.info(f" Target zone identified: {production_zones[0]}")

        # Select relevant zone columns
        zone_cols = []
        for z in production_zones:
            candidates = [
                f"{z}:Zone Air Temperature [C](Hourly)",
                f"{z}:Zone Thermostat Heating Setpoint Temperature [C](Hourly)",
                f"{z}:Zone Thermostat Cooling Setpoint Temperature [C](Hourly)",
            ]
            for c in candidates:
                if c in wh_qualitative_df.columns:
                    zone_cols.append(c)

        # Find outdoor temperature
        ext_candidates = [
            "Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)",
            "Environment:Site Outdoor Air Drybulb Temperature [C]",
        ]
        ext_cols = [c for c in ext_candidates if c in wh_qualitative_df.columns]

        # Build list of columns to keep
        keep_cols = []
        keep_cols.extend(ext_cols)
        keep_cols.extend(zone_cols)

        for c in [
            "DistrictHeatingWater:Facility [J](Hourly)",
            "DistrictCooling:Facility [J](Hourly)",
            "Total_Surface_Heat_Storage_Energy [J]",
            "Waste Heat Heating [kWh]",
            "Waste Heat Cooling [kWh]",
            "Date/Time"
        ]:
            if c in wh_qualitative_df.columns and c not in keep_cols:
                keep_cols.append(c)

        if keep_cols:
            wh_qualitative_df = wh_qualitative_df[keep_cols]

        # Convert [J] columns to [kWh]
        j_cols = [
            "DistrictHeatingWater:Facility [J](Hourly)",
            "DistrictCooling:Facility [J](Hourly)",
            "Total_Surface_Heat_Storage_Energy [J]",
        ]
        j_cols = [c for c in j_cols if c in wh_qualitative_df.columns]

        if j_cols:
            converted = _convert_j_to_kwh(wh_qualitative_df[j_cols].copy())
            wh_qualitative_df = wh_qualitative_df.drop(columns=j_cols)
            for c in converted.columns:
                wh_qualitative_df[c] = converted[c]

        # Clean Date/Time column if present
        if "Date/Time" in wh_qualitative_df.columns:
            logger.debug(f" Cleaning Date/Time column...")
            wh_qualitative_df["Date/Time"] = (
                wh_qualitative_df["Date/Time"]
                .str.strip()
                .str.replace("  ", " ")  # Fix double spaces
            )

            # Ensure Date/Time is first column
            wh_qualitative_df = wh_qualitative_df[
                ["Date/Time"] + [c for c in wh_qualitative_df.columns if c != "Date/Time"]
            ]
        else:
            logger.warning(f" No Date/Time column found in output")

        # Add peak information for WH4 and WH5 scenarios (heating or cooling)
        if (scenario_name.endswith("WH4_heat") or scenario_name.endswith("WH5_heat") or
            scenario_name.endswith("WH4_cool") or scenario_name.endswith("WH5_cool")):
            logger.debug(f" Processing peak information for {scenario_name}...")
            results_dir = os.path.abspath(
                os.path.join(os.getcwd(), "..", "results/single_building_results")
            )

            # Extract strategy name
            if "WH4_heat" in scenario_name:
                strategy = "WH4_heat"
            elif "WH5_heat" in scenario_name:
                strategy = "WH5_heat"
            elif "WH4_cool" in scenario_name:
                strategy = "WH4_cool"
            else:
                strategy = "WH5_cool"

            peaks_csv_path = os.path.join(results_dir, f"{idf_name}_weekly_peaks_{strategy}.csv")

            if os.path.exists(peaks_csv_path):
                logger.info(f"Loading weekly peaks data from {peaks_csv_path}")
                df_peaks = pd.read_csv(peaks_csv_path)

                logger.debug(f"wh_qualitative_df length: {len(wh_qualitative_df)}, df_peaks length: {len(df_peaks)}")
                logger.debug(f"Columns in df_peaks: {list(df_peaks.columns)}")

                # Append all columns from weekly_peaks CSV except Date/Time
                n_rows = len(wh_qualitative_df)

                for col in df_peaks.columns:
                    if col != "Date/Time":
                        # Handle length mismatch
                        if len(df_peaks) >= n_rows:
                            wh_qualitative_df[col] = df_peaks[col].values[:n_rows]
                        else:
                            # If peaks df is shorter, pad with NaN
                            col_values = df_peaks[col].values
                            padded_values = np.concatenate([
                                col_values,
                                np.full(n_rows - len(col_values), np.nan)
                            ])
                            wh_qualitative_df[col] = padded_values
                        logger.debug(f"Added column '{col}' to wh_qualitative_df")

                logger.info(f"Successfully appended {len([c for c in df_peaks.columns if c != 'Date/Time'])} columns from weekly peaks data")
            else:
                print(f"[WARNING] Weekly peaks CSV not found at {peaks_csv_path}. "
                      f"Peak columns will not be added.")

        print(f"[DEBUG] Timeseries KPI calculation completed: "
              f"{len(wh_qualitative_df)} rows, {len(wh_qualitative_df.columns)} columns")
        logger.debug(f" Final columns: {list(wh_qualitative_df.columns)}")

        if len(wh_qualitative_df) == 0:
            logger.warning(f" Resulting DataFrame is empty for {scenario_name}")

        return wh_qualitative_df

    except Exception as e:
        logger.error(f" Failed to calculate timeseries KPIs for {scenario_name}")
        logger.error(f" Error type: {type(e).__name__}")
        logger.error(f" Error message: {e}")
        logger.error(f" Full traceback:")
        import traceback
        traceback.print_exc()
        return pd.DataFrame()

