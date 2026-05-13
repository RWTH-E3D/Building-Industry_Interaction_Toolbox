"""This script contains functions to assess potential industrial process heat usage for district heating."""

import glob
import logging
import os
from typing import Tuple

import hydra  # type: ignore
import numpy as np
import pandas as pd
from omegaconf import DictConfig  # type: ignore

from src.utils.data_handling.data_handling import DataSetHandler
from src.utils.plotting.visualize_results import TimeseriesDiagram


def assign_season(ts_index: pd.DatetimeIndex, mode: str) -> pd.Series:
    """Assigns a season (winter, summer, transitional) to each timestamp based on the mode.

    Args:
        ts_index (pd.DatetimeIndex): The DatetimeIndex of the DataFrame.
        mode (str): The seasonal mode, "southern" or "northern".

    Returns:
        pd.Series: A Series with the season for each timestamp.
    """
    months = ts_index.month

    if mode.lower() == "southern":
        winter = {12, 1, 2}
        summer = {5, 6, 7, 8, 9}
        trans = {3, 4, 10, 11}
    else:  # northern (default)
        winter = {11, 12, 1, 2, 3}
        summer = {6, 7, 8}
        trans = {4, 5, 9, 10}

    season = pd.Series(index=ts_index, dtype="object")
    season[months.isin(list(winter))] = "winter"
    season[months.isin(list(summer))] = "summer"
    season[months.isin(list(trans))] = "transitional"

    return season


def calculate_district_heat_kpis(
        df: pd.DataFrame,
        heat_load_column: str,
        industrial_process_heat_column: str,
        season_mode: str = "northern",
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Calculates KPIs for district heating analysis.

    Processes time series data to compute various Key Performance Indicators (KPIs) for district heating analysis,
    including heat loads and coverage percentages on cumulative, monthly, and seasonal basis.

    Args:
        df (pd.DataFrame): DataFrame containing the time series data.
        heat_load_column (str): Name of the column containing heat load data.
        industrial_process_heat_column (str): Name of the column containing industrial process heat data.
        season_mode (str): Seasonal definition ("northern" or "southern"). Defaults to "northern".

    Returns:
        A tuple of (cumulative_energy_df, monthly_df, seasonal_df):
            cumulative_energy_df (pd.Dataframe): DataFrame containing overall energy KPIs.
            monthly_df (pd.DataFrame): DataFrame containing monthly KPIs.
            seasonal_df (pd.DataFrame): DataFrame containing seasonal KPIs.
    """
    # Extract month from timestamp for monthly calculations
    df["month"] = df.index.month

    # Base Series Definition
    q_dem = df[heat_load_column]
    q_waste = df[industrial_process_heat_column]
    q_util = pd.Series(
        np.minimum(q_dem.values, q_waste.values),
        index=df.index,
        name="utilizable heat",
    )

    # Cumulative Energy Analysis
    # Calculate cumulative totals
    sum_dem = q_dem.sum()
    sum_waste = q_waste.sum()
    sum_util = q_util.sum()

    # Calculate intersection (surplus/deficit)
    deficit_surplus = q_waste - q_dem
    cum_deficit_surplus = deficit_surplus.sum()

    # Demand coverage
    f_cov = (sum_util / sum_dem * 100) if sum_dem > 0 else 0.0

    # Waste heat curtailment
    f_curt = (1.0 - (sum_util / sum_waste)) * 100 if sum_waste > 0 else 0.0

    # Heat multiplier
    M = pd.Series(index=df.index, dtype=float)
    mask_w = q_waste > 0
    M[mask_w] = q_dem[mask_w] / q_waste[mask_w]
    M[~mask_w & (q_dem > 0)] = float("inf")
    M[q_dem == 0] = 0.0

    M_median = float(M[mask_w].median()) if mask_w.any() else np.nan
    M_p95 = float(M[mask_w].quantile(0.95)) if mask_w.any() else np.nan
    M_max = float(M[mask_w].max()) if mask_w.any() else (float('inf') if (q_dem > 0).any() else 0.0)

    # Monthly Energy Analysis
    # Calculate monthly cumulative values
    monthly_heat_load = q_dem.groupby(df["month"]).sum()
    monthly_industrial_process_heat = q_waste.groupby(df["month"]).sum()
    monthly_util = q_util.groupby(df["month"]).sum()

    # Calculate monthly intersection (surplus/deficit)
    monthly_deficit_surplus = deficit_surplus.groupby(df["month"]).sum()

    # Calculate monthly demand coverage
    monthly_f_cov = monthly_util.combine(
        monthly_heat_load, lambda u, d: (u / d * 100) if d > 0 else 0.0
    )

    # Calculate monthly curtailment
    monthly_f_curt = monthly_util.combine(
        monthly_industrial_process_heat,
        lambda u, w: (1.0 - (u / w)) * 100 if w > 0 else 0.0,
    )

    # Calculate monthly heat multipliers
    monthly_M_median = M.where(mask_w).groupby(df["month"]).median()
    monthly_M_p95 = M.where(mask_w).groupby(df["month"]).quantile(0.95)
    monthly_M_max = M.where(mask_w).groupby(df["month"]).max()

    # Seasonal analysis
    df["season"] = assign_season(df.index, mode=season_mode)

    seasonal_heat_load = q_dem.groupby(df["season"]).sum()
    seasonal_waste = q_waste.groupby(df["season"]).sum()
    seasonal_util = q_util.groupby(df["season"]).sum()

    seasonal_f_cov = seasonal_util.combine(
        seasonal_heat_load, lambda u, d: (u / d * 100) if d > 0 else 0.0
    )
    seasonal_f_curt = seasonal_util.combine(
        seasonal_waste, lambda u, w: (1 - u / w) * 100 if w > 0 else 0.0
    )

    seasonal_M_median = M.where(mask_w).groupby(df["season"]).median()
    seasonal_M_p95 = M.where(mask_w).groupby(df["season"]).quantile(0.95)
    seasonal_M_max = M.where(mask_w).groupby(df["season"]).max()

    # Create cumulative energy results DataFrame (kWh metrics)
    cumulative_energy_df = pd.DataFrame(
        {
            "Metric": [
                "Heat Load",
                "Industrial Process Heat",
                "Utilizable Waste Heat",
                "Deficit/Surplus",
                "Demand Coverage",
                "Waste Heat Curtailment",
                "Heat Multiplier (median)",
                "Heat Multiplier (p95)",
                "Heat Multiplier (max)",
            ],
            "Value": [
                sum_dem,
                sum_waste,
                sum_util,
                cum_deficit_surplus,
                f_cov,
                f_curt,
                M_median,
                M_p95,
                M_max,
            ],
            "Unit": ["kWh", "kWh", "kWh", "kWh", "%", "%", "-", "-", "-"],
        }
    )

    # Create monthly results DataFrame
    monthly_df = pd.DataFrame(
        {
            "Heat Load - kWh": monthly_heat_load,
            "industrial_process Heat - kWh": monthly_industrial_process_heat,
            "Utilizable Heat - kWh": monthly_util,
            "Deficit/Surplus - kWh": monthly_deficit_surplus,
            "Demand Coverage - %": monthly_f_cov,
            "Waste Heat Curtailment - %": monthly_f_curt,
            "Heat Multiplier (median) -": monthly_M_median,
            "Heat Multiplier (p95) -": monthly_M_p95,
            "Heat Multiplier (max) -": monthly_M_max,
        }
    )

    # Create seasonal results DataFrame
    seasonal_df = pd.DataFrame(
        {
            "Heat Load - kWh": seasonal_heat_load,
            "industrial_process Heat - kWh": seasonal_waste,
            "Utilizable Heat - kWh": seasonal_util,
            "Demand Coverage - %": seasonal_f_cov,
            "Waste Heat Curtailment - %": seasonal_f_curt,
            "Heat Multiplier (median) -": seasonal_M_median,
            "Heat Multiplier (p95) -": seasonal_M_p95,
            "Heat Multiplier (max) -": seasonal_M_max,
        }
    )
    # Reorder index for consistent output
    season_order = ["winter", "summer", "transitional"]
    seasonal_df = seasonal_df.reindex([s for s in season_order if s in seasonal_df.index])

    return cumulative_energy_df, monthly_df, seasonal_df


@hydra.main(config_path="../configs", config_name="main", version_base=None)
def main(cfg: DictConfig) -> None:
    """Main function to process degree day calculations."""
    # Setup logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    logger.info("Starting data processing")

    if "pattern" in cfg.district_building_analysis.files:
        # Process data in multiple files mode
        file_pattern = os.path.join(
            cfg.district_building_analysis.paths.source_dir,
            cfg.district_building_analysis.files.pattern,
        )
        files = [os.path.basename(f) for f in glob.glob(file_pattern)]
        logger.info(
            f"Running in multiple files mode, found {len(files)} files matching pattern: "
            f"{cfg.district_building_analysis.files.pattern}"
        )
    else:
        # Process data in single file mode
        files = [cfg.district_building_analysis.files.source_file]
        logger.info("Running in single file mode")

    # Define the offset based on the problem description
    HOURS_OFFSET = 23
    EXPECTED_LENGTH = 8760

    # Get season_mode from config, default to "northern" if not present
    season_mode = cfg.district_building_analysis.get("kpis", {}).get("season_mode", "northern")
    logger.info(f"Using seasonal aggregation mode: {season_mode}")

    # Process each file
    for file in files:
        try:
            # Update config with current file
            cfg.district_building_analysis.file = file
            logger.info(f"{'=' * 100}")
            logger.info(
                f"Processing dataset {os.path.join(cfg.district_building_analysis.paths.source_dir, file)}..."
            )

            # Determine identifier from filename
            identifier = file.replace("aggregated_", "").replace(".csv", "")

            # Initialize DataSetHandlers
            dsh_district = DataSetHandler(
                source_dir=cfg.district_building_analysis.paths.source_dir,
                target_dir=cfg.district_building_analysis.paths.target_dir,
                experiment_id=os.path.join(cfg.experiment_id, identifier),
            )
            dsh_industrial_process = DataSetHandler(
                source_dir=cfg.district_building_analysis.paths.industrial_process_heat_source_dir,
            )

            # Initialize plotting
            plots_dir = os.path.join(
                dsh_district.target_dir,
                "plots",
            )
            timeseries_diagram = TimeseriesDiagram()

            logger.info("Loading district heat demand timeseries data...")
            df_district_raw = dsh_district.load_csv(file_name=file)

            if "timestamp" in df_district_raw.columns:
                df_district_raw.index = pd.to_datetime(df_district_raw["timestamp"])
                logger.info("Created DatetimeIndex from 'timestamp' column.")
            else:
                # Fallback/warning if 'timestamp' column is missing
                logger.warning("No 'timestamp' column found. Attempting to convert existing index to DatetimeIndex.")
                df_district_raw.index = pd.to_datetime(df_district_raw.index)

            logger.info("Loading industrial process heat timeseries data...")
            df_industrial_process_heat_raw = dsh_industrial_process.load_csv(
                file_name=cfg.district_building_analysis.industrial_process_heat_file
            )

            # Data Validation and Alignment
            logger.info("Validating and aligning timeseries data...")

            # 1. Check initial lengths
            if len(df_district_raw) != EXPECTED_LENGTH:
                logger.warning(f"District heat file '{file}' has length {len(df_district_raw)}, expected "
                               f"{EXPECTED_LENGTH}. Skipping alignment adjustments based on length, but check data.")
            if len(df_industrial_process_heat_raw) != EXPECTED_LENGTH:
                logger.warning(f"Industrial process heat file "
                               f"'{cfg.district_building_analysis.industrial_process_heat_file}' has length "
                               f"{len(df_industrial_process_heat_raw)}, expected {EXPECTED_LENGTH}. Skipping alignment"
                               f" adjustments based on length, but check data.")

            # 2. Apply the slicing based on the calculated offset
            df_district_aligned = df_district_raw.iloc[:-HOURS_OFFSET]
            df_industrial_process_heat_aligned = df_industrial_process_heat_raw.iloc[HOURS_OFFSET:]

            # 3. Verify aligned lengths
            if len(df_district_aligned) != len(df_industrial_process_heat_aligned):
                logger.error(
                    f"Aligned data lengths do not match! "
                    f"District: {len(df_district_aligned)}, "
                    f"Industrial: {len(df_industrial_process_heat_aligned)}. "
                    f"Cannot proceed with file {file}."
                )
                continue

            final_length = len(df_district_aligned)
            logger.info(f"Timeseries aligned. Original length: {EXPECTED_LENGTH} (if matched), Aligned length: "
                        f"{final_length}")

            # Combine Aligned Data
            logger.info("Combining aligned timeseries data...")
            industrial_heat_col = cfg.district_building_analysis.columns.industrial_process_heat_column
            district_heat_col = "heat_load"

            df_analysis = pd.DataFrame(index=df_district_aligned.index)
            df_analysis["industrial process heat"] = df_industrial_process_heat_aligned[industrial_heat_col].values
            df_analysis[f"heat demand {identifier}"] = df_district_aligned[district_heat_col].values

            # Perform Calculations
            logger.info(f"Calculating district heat KPIs for {identifier}...")
            # Pass the aligned DataFrame and season_mode to the KPI function
            cumulative_energy_df, monthly_df, seasonal_df = (
                calculate_district_heat_kpis(
                    df=df_analysis,
                    heat_load_column=f"heat demand {identifier}",
                    industrial_process_heat_column="industrial process heat",
                    season_mode=season_mode,  # Pass config value
                )
            )

            # Save Results
            logger.info(f"Saving district heat KPIs for {identifier}...")
            dsh_district.save_csv(
                df=cumulative_energy_df,
                file_name="kpis_yearly.csv",
            )
            dsh_district.save_csv(
                df=monthly_df, file_name="kpis_monthly.csv"
            )
            # Save seasonal DataFrame
            dsh_district.save_csv(
                df=seasonal_df, file_name="kpis_seasonal.csv"
            )

            # Create Plots
            logger.info(f"Creating district heat comparison plots for {identifier}...")
            timeseries_diagram.plot_heat_comparison_timeseries(
                df=df_analysis,
                heat_load_column=f"heat demand {identifier}",
                industrial_process_heat_column="industrial process heat",
                output_dir=plots_dir,
                filename_prefix="timeseries",
                title_prefix=f"District Heat Analysis - {identifier} (Aligned)",
            )

            logger.info(f"Creating district heat KPI plots for {identifier}...")
            timeseries_diagram.plot_heat_kpi_bars(
                cumulative_energy_df=cumulative_energy_df,
                monthly_df=monthly_df,
                output_dir=plots_dir,
                filename_prefix="bar_kpis",
                title_prefix=f"District Heat Analysis - {identifier}",
            )

            logger.info(f"Processing for file {file} complete!")

        except FileNotFoundError as e:
            logger.error(f"File not found during processing of '{file}': {e}")
        except KeyError as e:
            logger.error(f"Missing expected column in file '{file}' or related industrial file: {e}")
        except Exception as e:
            logger.error(f"An unexpected error occurred processing file {file}: {str(e)}",
                         exc_info=True)
            logger.info(f"Skipping file {file} due to error.")

        logger.info("All file processing finished.")


if __name__ == "__main__":
    main()
