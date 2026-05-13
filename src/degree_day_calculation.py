"""This script contains functions to processes heat demand calculations based on the degree day method."""

import logging
from typing import Optional, Tuple

import hydra  # type: ignore
import numpy as np
import pandas as pd
from omegaconf import DictConfig  # type: ignore
from pandas import DataFrame

from src.utils.data_handling.data_aggregation import LoadAggregator
from src.utils.data_handling.data_handling import DataSetHandler
from src.utils.data_handling.data_variation import ProfileVariator


def _check_basic_parameters(
    building: pd.Series, building_stock: pd.DataFrame, logger: logging.Logger
) -> Optional[pd.DataFrame]:
    """Check basic building parameters and return matching records from stock.

    Filters the building_stock DataFrame based on the country, category, and archetype specified in the input building
    Series.

    Args:
        building (pd.Series): A Series containing the parameters of the specific building, must include 'country',
            'category', 'archetype'.
        building_stock (pd.DataFrame): DataFrame containing data for various building archetypes and their parameters.
            Must include columns 'country', 'category', 'archetype'.
        logger (logging.Logger): Logger instance for logging information and warnings.

    Returns:
        Optional[pd.DataFrame]: A DataFrame containing the rows from building_stock that match the basic parameters of
            the input building. Returns None if no matches are found or if essential columns are missing.
    """
    try:
        basic_condition = (
            (building_stock["country"] == building["country"])
            & (building_stock["category"] == building["category"])
            & (building_stock["archetype"] == building["archetype"])
        )
        basic_matches = building_stock[basic_condition]
        if len(basic_matches) == 0:
            logger.warning(
                f"No archetype matches found in building_stock for:\n"
                f"Country: {building['country']}, Category: {building['category']}, Archetype: {building['archetype']}"
            )
            return None
        logger.info(f"Found {len(basic_matches)} archetype matches in building_stock")
        return basic_matches
    except KeyError as e:
        logger.error(f"Missing expected column in building_stock or building_params for matching: {e}")
        return None

def _check_year_match(year: int, lower_bound: str, upper_bound: str, logger: logging.Logger) -> bool:
    """Check if a year falls within the given lower and upper bounds.

    Handles cases where bounds are specified as 'none' or are NaN. Logs errors if year or bounds cannot be converted to
    integers.

    Args:
        year (int): The construction year to check.
        lower_bound (str): The lower bound of the construction year range (as a string, e.g., '1980', 'none').
        upper_bound (str): The upper bound of the construction year range (as a string, e.g., '1990', 'none').
        logger (logging.Logger): Logger instance for logging potential conversion errors.

    Returns:
        bool: True if the year is within the valid bounds (inclusive), False otherwise or if bounds are
            invalid/conversion fails.
    """
    try:
        # Handle 'none' strings or potential NaN values
        has_lower = lower_bound != "none" and pd.notna(lower_bound)
        has_upper = upper_bound != "none" and pd.notna(upper_bound)

        if not has_lower and not has_upper:
            return False # No valid bounds defined

        year_int = int(year)
        lower_int = int(lower_bound) if has_lower else -float('inf')
        upper_int = int(upper_bound) if has_upper else float('inf')

        return lower_int <= year_int <= upper_int

    except (ValueError, TypeError) as e:
        # Log error if conversion fails
        logger.error(f"Error converting year bounds ('{lower_bound}', '{upper_bound}') or year '{year}' to int: {e}")
        return False

def _filter_by_year(
    basic_matches: pd.DataFrame, year: int, logger: logging.Logger
) -> Optional[pd.DataFrame]:
    """Filter DataFrame matches based on the building's construction year.

    Iterates through the provided DataFrame of basic matches and keeps only those rows where the building's
    construction year falls within the 'year_of_construction_low' and 'year_of_construction_up' range defined in that
    row.

    Args:
        basic_matches (pd.DataFrame): A DataFrame containing potential matches from the building stock, already
            filtered by basic parameters. Must contain 'year_of_construction_low' and 'year_of_construction_up' columns.
        year (int): The construction year of the building being processed.
        logger (logging.Logger): Logger instance for logging information and warnings.

    Returns:
        Optional[pd.DataFrame]: A DataFrame containing the subset of basic_matches where the construction year fits the
            range. Returns None if no year matches are found.
    """
    year_mask = pd.Series(False, index=basic_matches.index)
    valid_ranges = []

    for idx, row in basic_matches.iterrows():
        lb = row.get("year_of_construction_low", "none")
        ub = row.get("year_of_construction_up", "none")
        valid_ranges.append(f"{lb}-{ub}")
        # Pass logger to _check_year_match
        if _check_year_match(year, str(lb), str(ub), logger): # Ensure bounds are strings
            year_mask[idx] = True

    matching_records = basic_matches[year_mask]

    logger.info(f"Found {len(matching_records)} matches after year filtering for year {year}")
    if len(matching_records) == 0:
        logger.warning(
            f"Building year {year} didn't match any ranges in building stock data.\n"
            f"Available ranges for archetype: {', '.join(valid_ranges)}"
        )
        return None
    return matching_records

def get_building_parameters(
    building: pd.Series, building_stock: pd.DataFrame, logger: logging.Logger
) -> Optional[Tuple[float, float, float, float]]:
    """Get specific heating parameters from building stock data for a building.

    Finds matching records in the building_stock based on the building's country, category, archetype, and construction
    year. Extracts key heating parameters from the first matching record found.

    Args:
        building (pd.Series): A Series containing the parameters of the specific building, including 'country',
            'category', 'archetype', and 'year_of_construction'.
        building_stock (pd.DataFrame): DataFrame containing data for various building archetypes, including 'country',
            'category', 'archetype', 'year_of_construction_low', 'year_of_construction_up', 'specific_heat_load',
            'full_load_hours', 'base_temperature', and 'room_temperature_setpoint'.
        logger (logging.Logger): Logger instance for logging information, warnings, and errors.

    Returns:
        Optional[Tuple[float, float, float, float]]: A tuple containing:
            - specific_heat_load (float): Specific annual heat load (e.g., kWh/m²/a).
            - full_load_hours (float): Annual full load hours (h/a). Can be np.nan.
            - T_base (float): Base temperature for degree days (°C).
            - T_set (float): Room temperature setpoint (°C).
            Returns None if no matching record is found or if required parameters are missing or invalid.
    """
    try:
        # Check basic parameters
        basic_matches = _check_basic_parameters(building, building_stock, logger)
        if basic_matches is None:
            return None

        # Filter by year
        year = int(building["year_of_construction"])
        matching_records = _filter_by_year(basic_matches, year, logger)
        if matching_records is None:
            return None

        # Take the first match if multiple exist
        stock_params = matching_records.iloc[0]

        logger.info(
            f"Matched building (year {year}) to stock parameters:\n"
            f"  Year range: {stock_params['year_of_construction_low']} - {stock_params['year_of_construction_up']}\n"
            f"  Specific Heat Load: {stock_params['specific_heat_load']}\n"
            f"  Full Load Hours: {stock_params['full_load_hours']}\n"
            f"  Base Temperature: {stock_params['base_temperature']}\n"
            f"  Setpoint: {stock_params['room_temperature_setpoint']}"
        )

        # Extract and ensure types
        spec_heat_load = float(stock_params["specific_heat_load"])
        # Handle potential NaN before float conversion
        flh_val = stock_params["full_load_hours"]
        full_load_hours = float(flh_val) if pd.notna(flh_val) else np.nan
        t_base = float(stock_params["base_temperature"])
        t_set = float(stock_params["room_temperature_setpoint"])

        return spec_heat_load, full_load_hours, t_base, t_set

    except KeyError as e:
        logger.error(f"Missing expected column for parameter extraction: {e}")
        return None
    except Exception as e:
        logger.error(f"Error processing building parameters: {e}", exc_info=True)
        return None

def calculate_degree_days(
    T_outdoor: pd.Series, T_base: float, T_set: float
) -> pd.Series:
    """Calculate heating degree days for each timestep.

    Degree days are calculated as max(0, T_set - T_outdoor) only when T_outdoor is below T_base. Otherwise, degree days
    are 0. Handles non-numeric values in T_outdoor by treating them as NaN and yielding 0 degree days.

    Args:
        T_outdoor (pd.Series): Time series of outdoor temperatures (°C).
        T_base (float): The base temperature (°C). Heating is considered only when T_outdoor is below T_base.
        T_set (float): The target indoor room temperature setpoint (°C).

    Returns:
        pd.Series: A time series of calculated degree days (°C·timestep), with the same index as T_outdoor.
    """
    # Ensure T_outdoor is numeric, coercing errors to NaN
    T_outdoor_numeric = pd.to_numeric(T_outdoor, errors='coerce')
    # Calculate degree days, handling potential NaNs from coercion
    degree_days = np.where(
        (T_outdoor_numeric < T_base) & pd.notna(T_outdoor_numeric), # Only calculate where T_outdoor is valid and below T_base
        np.maximum(0, T_set - T_outdoor_numeric),
        0
    )
    return pd.Series(degree_days, index=T_outdoor.index)

def calculate_heat_load(
    degree_days: pd.Series, specific_heat_load: float, net_leased_area: float, logger: logging.Logger
) -> pd.Series:
    """Calculate average heat load (Power in kW) based on degree days.

    Distributes the total annual heat demand (calculated from specific heat load and area) over the year proportionally
    to the degree days in each timestep. Assumes the input degree_days represents hourly timesteps.

    Args:
        degree_days (pd.Series): Time series of degree days (°C · timestep).
        specific_heat_load (float): Annual specific heat load per unit area (e.g., kWh/m²/a).
        net_leased_area (float): The net leased area of the building (e.g., m²).
        logger (logging.Logger): Logger instance for logging warnings.

    Returns:
        pd.Series: A time series representing the average heat load (power) in kilowatts (kW) for each timestep, with
            the same index as degree_days. Returns a series of zeros if inputs are invalid or annual degree days are
            zero.
    """
    if net_leased_area <= 0 or specific_heat_load < 0:
        logger.warning(f"Invalid input: Net area ({net_leased_area}) or specific heat load ({specific_heat_load}). "
                       f"Returning zero load.")
        return pd.Series(0.0, index=degree_days.index)

    annual_degree_days = degree_days.sum()
    if annual_degree_days <= 1e-6:
        logger.info("Annual degree days zero/near-zero. Setting heat load to zero.")
        return pd.Series(0.0, index=degree_days.index)

    # Annual heat load in kWh/a
    annual_heat_load_kwh = specific_heat_load * net_leased_area

    # Calculate average heat load as power in kW for each timestep
    # Assumes hourly timesteps: Energy_kWh_in_hour = (degree_days[t] / annual_degree_days) * annual_heat_load_kwh
    # Power_kW_during_hour = Energy_kWh_in_hour / 1 hour
    # So, Power_kW = (degree_days[t] / annual_degree_days) * annual_heat_load_kwh
    heat_load_kw = (degree_days / annual_degree_days) * annual_heat_load_kwh

    if heat_load_kw.isnull().any():
        logger.warning("NaN values detected in heat load calculation. Filling with 0.")
        heat_load_kw = heat_load_kw.fillna(0)

    # Ensure output is float
    return pd.Series(heat_load_kw, index=degree_days.index, dtype=float)

def calculate_target_peak_load(
    specific_heat_load: float, full_load_hours: float, net_leased_area: float
) -> float:
    """Calculate the target peak heat load (Power in kW).

    Calculates the theoretical peak heating power based on the total annual heat demand and the equivalent full load
    hours.

    Args:
        specific_heat_load (float): Annual specific heat load per unit area (e.g., kWh/m²/a).
        full_load_hours (float): Annual equivalent full load hours (h/a). Can be NaN.
        net_leased_area (float): The net leased area of the building (e.g., m²).

    Returns:
        float: The calculated target peak heat load in kilowatts (kW). Returns np.nan if full_load_hours,
            net_leased_area are non-positive or if specific_heat_load is negative, or if full_load_hours is NaN.
    """
    if pd.isna(full_load_hours) or full_load_hours <= 0 or net_leased_area <= 0 or specific_heat_load < 0:
        return np.nan # Cannot calculate target peak
    annual_demand_kwh = specific_heat_load * net_leased_area  # kWh/a
    peak_load_kw = annual_demand_kwh / full_load_hours  # kW
    return peak_load_kw

def optimize_room_temperature_setpoint(
    T_outdoor: pd.Series,
    T_base: float,
    T_set_initial: float,
    specific_heat_load: float,
    full_load_hours: float,
    net_leased_area: float,
    peak_tolerance: float,
    max_iterations: int,
    temperature_step: float,
    logger: logging.Logger,
) -> float:
    """Iteratively optimize room temperature setpoint to match target peak load.

    Adjusts the room temperature setpoint (T_set) iteratively to align the maximum calculated heat load
    (peak power in kW) from the degree-day model with a target peak load derived from the building's full load hours.
    The optimization stops when the deviation is within the tolerance or the maximum number of iterations is reached.

    Args:
        T_outdoor (pd.Series): Time series of outdoor temperatures (°C).
        T_base (float): Base temperature for degree day calculation (°C).
        T_set_initial (float): Initial guess for the room temperature setpoint (°C).
        specific_heat_load (float): Annual specific heat load (e.g., kWh/m²/a).
        full_load_hours (float): Annual full load hours (h/a). Used to calculate the target peak load.
        net_leased_area (float): Net leased area of the building (e.g., m²).
        peak_tolerance (float): The maximum allowed relative deviation between calculated peak load and target peak load
            (e.g., 0.05 for 5%).
        max_iterations (int): Maximum number of iterations allowed for optimization.
        temperature_step (float): The amount (°C) by which T_set is adjusted in each iteration.
        logger (logging.Logger): Logger instance for logging optimization progress.

    Returns:
        float: The optimized room temperature setpoint (°C). Returns the initial T_set if optimization cannot be
            performed (e.g., invalid full_load_hours results in NaN target peak). If optimization does not converge,
            returns the T_set value that yielded the lowest deviation found during the iterations.
    """
    # Target peak is now in kW
    target_peak_kw = calculate_target_peak_load(specific_heat_load, full_load_hours, net_leased_area)

    if pd.isna(target_peak_kw):
        logger.warning("Cannot perform peak optimization (invalid full_load_hours). Using initial T_set.")
        return T_set_initial

    T_set = T_set_initial
    iteration = 0
    best_deviation = float("inf")
    best_T_set = T_set

    logger.info(f"Starting optimization with target peak load: {target_peak_kw:.2f} kW")
    logger.info(f"Initial conditions: T_set={T_set:.2f}°C, T_base={T_base:.2f}°C")

    while iteration < max_iterations:
        degree_days = calculate_degree_days(T_outdoor, T_base, T_set)
        # Heat load is now calculated in kW
        heat_load_kw = calculate_heat_load(
            degree_days,
            specific_heat_load,
            net_leased_area,
            logger
        )
        # Calculated peak is now in kW
        calculated_peak_kw = heat_load_kw.max()

        if pd.isna(calculated_peak_kw):
             logger.warning(f"Iteration {iteration}: Calculated peak is NaN. Stopping optimization.")
             break

        # Compare peaks in kW
        if target_peak_kw <= 1e-6: # Use kW threshold
             deviation = 0.0 if calculated_peak_kw <= 1e-6 else float('inf')
             logger.info(f"Iteration {iteration}: Target peak is zero.")
        else:
             deviation = abs(calculated_peak_kw - target_peak_kw) / target_peak_kw

        logger.info(
            f"Iteration {iteration}: "
            f"T_set={T_set:.2f}°C, "
            f"Peak={calculated_peak_kw:.2f}kW, " # Log kW
            f"Target={target_peak_kw:.2f}kW, " # Log kW
            f"Deviation={deviation:.1%}"
        )

        if deviation < best_deviation:
            best_deviation = deviation
            best_T_set = T_set
            logger.info(f"New best result: T_set={best_T_set:.2f}°C, deviation {best_deviation:.1%}")

        if deviation <= peak_tolerance:
            logger.info(f"Optimization successful after {iteration} iterations. Final T_set={T_set:.2f}°C")
            return T_set

        old_T_set = T_set
        if calculated_peak_kw > target_peak_kw:
            # Peak is TOO HIGH. Increase T_set to REDUCE the peak ratio.
            T_set += temperature_step
            adjustment_direction = "increasing"
        elif calculated_peak_kw < target_peak_kw:
            # Peak is TOO LOW. Decrease T_set to INCREASE the peak ratio.
            T_set -= temperature_step
            adjustment_direction = "decreasing"
        else:
             # Peaks match exactly
             logger.info(f"Iteration {iteration}: Calculated peak matches target exactly.")
             adjustment_direction = "none"
             break # Exit loop

        logger.info(f"Adjusting T_set ({adjustment_direction}): {old_T_set:.2f}°C -> {T_set:.2f}°C")
        iteration += 1

    logger.warning(
        f"Optimization did not converge within {max_iterations} iterations. "
        f"Using best result (T_set={best_T_set:.2f}°C) with deviation {best_deviation:.1%}"
    )
    return best_T_set

def process_building_degree_day( # Renamed function
    building_params: pd.Series, # Changed from 'building' to avoid confusion
    building_id: str,
    weather_data: pd.DataFrame,
    building_stock: pd.DataFrame,
    # Pass config values directly
    outdoor_temperature_column: str,
    use_peak_optimization: bool,
    peak_tolerance: float,
    max_iterations: int,
    temperature_step: float,
    use_load_variation: bool, # Added variation config
    max_shift_hours: int,     # Added variation config
    logger: logging.Logger,
) -> Optional[DataFrame]:
    """Processes degree-day based heat demand calculation for a single building.

    This function orchestrates the retrieval of building parameters, optional optimization of the room temperature
    setpoint, calculation of degree days and the resulting heat load profile (in kW), and optional application of load
    profile time shifting variation.

    Args:
        building_params (pd.Series): Parameters for the specific building, including 'country', 'category', 'archetype',
            'year_of_construction', 'building_foot_print', 'number_of_floors'.
        building_id (str): Unique identifier for the building.
        weather_data (pd.DataFrame): DataFrame containing time series weather data, including the outdoor temperature
            column. Must have a datetime index.
        building_stock (pd.DataFrame): DataFrame containing parameters for various building archetypes.
        outdoor_temperature_column (str): The name of the column in weather_data containing outdoor temperature values
            (°C).
        use_peak_optimization (bool): If True, perform room temperature setpoint optimization to match target peak load.
        peak_tolerance (float): Tolerance for peak optimization (relative error).
        max_iterations (int): Maximum iterations for optimization.
        temperature_step (float): Temperature adjustment step (°C) for optimization.
        use_load_variation (bool): If True, apply random time shifting to the calculated heat load profile.
        max_shift_hours (int): Maximum number of hours (positive or negative) to shift the profile if use_load_variation
            is True.
        logger (logging.Logger): Logger instance for logging messages.

    Returns:
        Optional[pd.DataFrame]: A DataFrame containing the calculated time series results ('outdoor_temperature',
            'degree_days', 'heat_load' in kW) indexed by datetime. Returns None if any critical step fails (e.g.,
            parameter retrieval, area calculation).
    """
    logger.info(f"Processing Degree-Day calculation for building {building_id}")
    try:
        # 1. Get building parameters from stock data
        params = get_building_parameters(
            building=building_params, # Pass the specific building's parameters
            building_stock=building_stock,
            logger=logger
        )
        if params is None:
            logger.error(f"Building {building_id}: Could not retrieve degree-day parameters from stock.")
            return None

        specific_heat_load, full_load_hours, T_base, T_set = params

        # Calculate Net Leased Area (A) needed for calculations
        try:
            net_leased_area = float(building_params["building_foot_print"]) * int(building_params["number_of_floors"])
            if net_leased_area <= 0:
                raise ValueError("Calculated net_leased_area is non-positive.")
        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Building {building_id}: Invalid parameters for area calculation (building_foot_print, "
                         f"number_of_floors). Error: {e}")
            return None

        # 2. Perform Optimization (if applicable)
        T_outdoor_series = weather_data[outdoor_temperature_column]
        if use_peak_optimization and pd.notna(full_load_hours) and full_load_hours > 0:
            logger.info(f"Using peak load optimization for building {building_id}")
            T_set = optimize_room_temperature_setpoint(
                T_outdoor=T_outdoor_series,
                T_base=T_base,
                T_set_initial=T_set,
                specific_heat_load=specific_heat_load,
                full_load_hours=full_load_hours,
                net_leased_area=net_leased_area,
                peak_tolerance=peak_tolerance,
                max_iterations=max_iterations,
                temperature_step=temperature_step,
                logger=logger,
            )
        elif use_peak_optimization:
            logger.warning(f"Peak optimization requested but full_load_hours ({full_load_hours}) is invalid. Using "
                           f"default T_set.")

        # 3. Calculate Degree Days and Heat Load
        logger.debug(f"Calculating degree days with T_base={T_base}, T_set={T_set}")
        degree_days = calculate_degree_days(
            T_outdoor=T_outdoor_series, T_base=T_base, T_set=T_set
        )
        logger.debug(f"Calculating heat load with spec_load={specific_heat_load}, area={net_leased_area}")
        heat_load_kw = calculate_heat_load(
            degree_days=degree_days,
            specific_heat_load=specific_heat_load,
            net_leased_area=net_leased_area,
            logger=logger
        )

        # 4. Create results DataFrame
        results = pd.DataFrame(
            {
                "outdoor_temperature": T_outdoor_series,
                "degree_days": degree_days, # Keep degree days if useful
                "heat_load": heat_load_kw, # Power in Watts
            },
            index=weather_data.index
        )

        # 5. Apply time shift variation if enabled
        if use_load_variation and max_shift_hours > 0:
            logger.info(f"Applying load variation (max shift: {max_shift_hours}h) for building {building_id}")
            # Need a ProfileVariator instance - create one here or pass logger?
            # Creating one here is simpler for importability.
            profile_variator = ProfileVariator(logger)
            results = profile_variator.apply_time_shift(
                profile=results, building_id=building_id, max_shift_hours=max_shift_hours
            )
        elif use_load_variation:
             logger.debug(f"Load variation enabled but max_shift_hours is 0 for building {building_id}.")


        logger.info(f"Degree-Day calculation successful for building {building_id}")
        return results

    except KeyError as e:
         logger.error(f"Building {building_id}: Missing expected column during processing: {e}")
         return None
    except Exception as e:
        logger.error(f"Building {building_id}: Unexpected error during degree-day processing: {e}", exc_info=True)
        return None

@hydra.main(config_path="../configs", config_name="main", version_base=None)
def main(cfg: DictConfig) -> None:
    """Main function to process degree day calculations when run standalone."""
    # Setup logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    # Initialize DataSetHandler
    # Use specific degree_day_calculation paths from config
    dataset_handler = DataSetHandler(
        source_dir=cfg.degree_day_calculation.paths.source_dir,
        target_dir=cfg.degree_day_calculation.paths.target_dir,
        experiment_id=cfg.experiment_id,
    )

    try:
        # Load input data
        logger.info("Loading weather data...")
        weather_data = dataset_handler.load_csv(
            cfg.degree_day_calculation.subpaths.weather
        )
        outdoor_temp_col_dd = cfg.degree_day_calculation.columns.outdoor_temperature # Specific column name

        logger.info("Loading building parameters...")
        building_params_df = dataset_handler.load_csv( # Renamed variable
            cfg.degree_day_calculation.subpaths.building_params,
        )

        logger.info("Loading building stock data...")
        building_stock = dataset_handler.load_csv(
            cfg.degree_day_calculation.subpaths.building_stock
        )

        # Dictionary to store all building results
        building_results = {}

        # Process each building
        logger.info("\n" + "=" * 80 + "\nStarting building processing (Standalone Degree-Day)\n" + "=" * 80)
        for building_id, building_p in building_params_df.iterrows(): # Use renamed variable
            building_id = str(building_id) # Ensure string ID
            logger.info("\n" + "-" * 80)
            logger.info(f"Processing building {building_id}")

            # Call the refactored processing function
            results = process_building_degree_day(
                building_params=building_p, # Pass the row Series
                building_id=building_id,
                weather_data=weather_data,
                building_stock=building_stock,
                # Get config values from the degree_day_calculation section
                outdoor_temperature_column=outdoor_temp_col_dd,
                use_peak_optimization=cfg.degree_day_calculation.calculation.use_peak_optimization,
                peak_tolerance=cfg.degree_day_calculation.calculation.peak_tolerance,
                max_iterations=cfg.degree_day_calculation.calculation.max_iterations,
                temperature_step=cfg.degree_day_calculation.calculation.temperature_step,
                use_load_variation=cfg.degree_day_calculation.variation.use_load_variation,
                max_shift_hours=cfg.degree_day_calculation.variation.max_shift_hours,
                logger=logger,
            )

            # Save individual building results if processing was successful
            if results is not None:
                output_filename = f"{building_id}_results.csv"
                logger.info(f"Saving results to {output_filename}")
                dataset_handler.save_csv(results, output_filename)
                building_results[building_id] = results
            else:
                logger.warning(
                    f"Skipping output for building {building_id} due to processing errors."
                )

        # Perform aggregation if enabled
        if (
            cfg.degree_day_calculation.aggregation.use_load_aggregation
            and building_results
        ):
            logger.info("\n" + "=" * 80 + "\nStarting load aggregation (Standalone Degree-Day)\n" + "=" * 80)

            aggregator = LoadAggregator(
                target_dir=dataset_handler.target_dir, logger=logger
            )
            # Perform aggregation based on selected method
            method = cfg.degree_day_calculation.aggregation.method
            if method == "simple":
                logger.info("Performing simple load aggregation...")
                aggregated_results = aggregator.aggregate_simple(building_results)
                aggregator.save_aggregated_results(aggregated_results, method)
            elif method == "by_category":
                logger.info("Performing load aggregation by building category...")
                aggregated_results = aggregator.aggregate_by_category(
                    building_results, building_params_df # Pass original params df
                )
                aggregator.save_aggregated_results(aggregated_results, method)
            elif method == "by_archetype":
                logger.info("Performing load aggregation by building archetype...")
                aggregated_results = aggregator.aggregate_by_archetype(
                    building_results, building_params_df # Pass original params df
                )
                aggregator.save_aggregated_results(aggregated_results, method)
            else:
                logger.warning(f"Unknown aggregation method: {method}")

        logger.info("\n" + "=" * 80 + "\nProcessing complete (Standalone Degree-Day)!\n" + "=" * 80)

    except FileNotFoundError as e:
        logger.error(f"Input file not found: {e}. Please check paths in configuration.")
    except Exception as e:
        logger.error(f"An error occurred: {str(e)}", exc_info=True)


if __name__ == "__main__":
    main()
