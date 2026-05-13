"""This script contains to processes heat demand calculations based on the reduced order 5r1c building model."""

import logging
from typing import Any, Dict, Optional

import hydra  # type: ignore
import numpy as np
import pandas as pd
from omegaconf import DictConfig  # type: ignore

from src.utils.building import Building
from src.utils.data_handling.data_handling import DataSetHandler
from src.utils.sun import get_solar_gains
from src.utils.solver import run_simulation
from src.utils.data_handling.data_aggregation import LoadAggregator
from src.utils.data_handling.data_variation import ProfileVariator
from src.degree_day_calculation import process_building_degree_day

def _prepare_weather_data(
    T_outdoor: pd.Series,
    rad_direct: pd.Series,
    rad_diffuse: pd.Series,
    building: Building,
    logger: logging.Logger
) -> Optional[Dict[str, Any]]:
    """Prepares weather data dictionary including oriented solar radiation for ROM simulation.

    This function takes raw weather time series (outdoor temperature, direct normal radiation - DNI,
    and diffuse horizontal radiation - DHI) and processes them for use in a Reduced Order Model (ROM) like the 5R1C
    model. It leverages the building's geographical location and envelope orientation (slope and azimuth angles) stored
    within the `Building` object.

    Args:
        T_outdoor (pd.Series): Time series of outdoor air temperature (°C).
        rad_direct (pd.Series): Time series of Direct Normal Irradiation (DNI) (W/m² or Wh/m²).
        rad_diffuse (pd.Series): Time series of Diffuse Horizontal Irradiation (DHI) (W/m² or Wh/m²).
        building (Building): The `Building` object instance containing geographical location (latitude, longitude,
            altitude), time zone, and envelope orientation angles (`beta`, `gamma`).
        logger (logging.Logger): Logger instance for logging messages and errors.

    Returns:
        Optional[Dict[str, Any]]: A dictionary containing the prepared weather data if successful, otherwise None.
            The dictionary includes:
            - 'T_outdoor': Original outdoor temperature Series.
            - 'T_supply': Supply air temperature Series (assumed equal to 'T_outdoor').
            - 'rad_direct': Cleaned (non-negative) direct normal radiation Series.
            - 'rad_diffuse': Cleaned (non-negative) diffuse horizontal radiation Series.
            - 'rad_sun': A dictionary containing time series (np.ndarray) of total incident solar radiation (W/m²) for
                key orientations:
                - 'south': Radiation on the south-facing surface(s).
                - 'west': Radiation on the west-facing surface(s).
                - 'north': Radiation on the north-facing surface(s).
                - 'east': Radiation on the east-facing surface(s).

    Note:
        - 'roof' is calculated but currently excluded from this dictionary.
    """
    try:
        # Build the initial weather dictionary
        num_timesteps = len(T_outdoor)
        if num_timesteps == 0:
            logger.error(f"Building {building.building_id}: Input weather data series are empty.")
            return None

        weather = {
            "T_outdoor": T_outdoor,
            "T_supply": T_outdoor, # Assumes supply temperature is equivalent to outdoor temperature
            "rad_direct": rad_direct,
            "rad_diffuse": rad_diffuse,
        }

        # Ensure no negative sun irradiation
        weather["rad_diffuse"] = np.maximum(0, weather["rad_diffuse"])
        weather["rad_direct"] = np.maximum(0, weather["rad_direct"])

        logger.debug(f"Building {building.building_id}: Calculating solar gains for {num_timesteps} timesteps.")

        # Calculate solar gains for the building using its orientation
        rad_sun = get_solar_gains(
            initial_time=0,
            time_discretization=3600,
            time_steps=num_timesteps,
            time_zone=building.time_zone,
            location=(building.latitude, building.longitude),
            altitude=building.altitude,
            beta=building.beta,                                         # Use building's slope angles [S, W, N, E, Roof]
            gamma=building.gamma,                                       # Use building's slope angles [S, W, N, E, Roof]
            beam=weather["rad_direct"],                                 # Pass DNI as beam
            diffuse=weather["rad_diffuse"],                             # Pass DHI as diffuse
            albedo=0.2,                                                 # Standard ground reflectance
        )

        # Check if the output dimensions match expectations
        if rad_sun.shape != (len(building.gamma), num_timesteps):
             logger.error(f"Building {building.building_id}: Mismatch in solar gain calculation output shape. "
                          f"Expected ({len(building.gamma)}, {num_timesteps}), Got {rad_sun.shape}")
             return None


        # Store solar gains per orientation needed by Zone.calculate_solar_gains
        # Indices correspond to building.gamma: 0=S, 1=W, 2=N, 3=E, 4=Roof
        # To exclude roof gains without causing a bug, pass the "roof" key with an array of zeros. This satisfies the
        # check in zone.py.
        weather["rad_sun"] = {
            "south": rad_sun[0, :],
            "west":  rad_sun[1, :],
            "north": rad_sun[2, :],
            "east":  rad_sun[3, :],
            "roof":  rad_sun[4, :] #np.zeros(num_timesteps) # Exclude roof gains by passing zeros otherwise use rad_sun[4, :]
        }
        logger.debug(f"Building {building.building_id}: Weather preparation successful.")

        return weather

    except Exception as e:
        logger.error(f"Building {building.building_id}: Failed during weather preparation/solar calculation. Error: {e}", exc_info=True)
        return None

def _run_fallback_degree_day(
    building_id: str,
    building_params: pd.Series,
    df_weather: pd.DataFrame,
    df_building_stock: pd.DataFrame,
    cfg: DictConfig,                    # Pass main config
    logger: logging.Logger
) -> Optional[pd.DataFrame]:
    """Attempts to run a degree-day calculation as a fallback method for a single building.

    This function is invoked when the primary Reduced Order Model (ROM) simulation fails for a building. It utilizes a
    simpler degree-day based approach (`process_building_degree_day`) to estimate the hourly heating demand.

    Args:
        building_id (str): The unique identifier for the building being processed.
        building_params (pd.Series): A Series containing specific parameters for the building required by the degree-day
            method.
        df_weather (pd.DataFrame): A DataFrame containing the time series weather data (e.g., outdoor temperature) for
            the simulation period.
        df_building_stock (pd.DataFrame): A DataFrame representing the broader building stock.
        cfg (DictConfig): The main Hydra configuration object containing settings for both the ROM and the fallback
            degree-day calculation (e.g., column names, calculation parameters, variation settings).
        logger (logging.Logger): Logger instance for logging messages, warnings, and errors.

    Returns:
        Optional[pd.DataFrame]: A DataFrame containing the adapted hourly load results if the fallback calculation is
            successful. The DataFrame includes:
            - 'outdoor_temperature': Copied from the fallback results.
            - 'heat_load': The calculated hourly heating demand (kW), ensured to be non-negative.
            - 'cooling_load': Set to 0.0 for all timesteps.
            - 'operative_temperature', 'mass_temperature', 'air_temperature',
              'surface_temperature': Placeholder columns filled with np.nan.
            Returns None if the fallback calculation fails or encounters an error.
    """
    logger.warning(f"Building {building_id}: ROM calculation failed. Attempting fallback degree day based "
                   f"calculation...")
    try:
        # Call the degree-day processing function
        fallback_results = process_building_degree_day(
            building_params=building_params,
            building_id=building_id,
            weather_data=df_weather, # Use the already loaded weather data
            building_stock=df_building_stock, # Use the already loaded stock data
            # Get config values specifically from the degree_day_calculation section
            outdoor_temperature_column=cfg.rom_calculation.columns.outdoor_temperature,
            use_peak_optimization=cfg.rom_calculation.calculation.degree_day_calculation.use_peak_optimization,
            peak_tolerance=cfg.rom_calculation.calculation.degree_day_calculation.peak_tolerance,
            max_iterations=cfg.rom_calculation.calculation.degree_day_calculation.max_iterations,
            temperature_step=cfg.rom_calculation.calculation.degree_day_calculation.temperature_step,
            use_load_variation=cfg.rom_calculation.variation.use_load_variation,
            max_shift_hours=cfg.rom_calculation.variation.max_shift_hours,
            logger=logger,
        )

        if fallback_results is None:
            logger.error(f"Building {building_id}: Degree-Day fallback calculation failed.")
            return None

        logger.info(f"Building {building_id}: Degree-Day fallback calculation successful.")

        # --- Adapt Fallback Results to ROM Output Structure ---
        # Expected columns for aggregation: 'heat_load', 'cooling_load'
        # Fallback provides: 'heat_load' (heating only), 'outdoor_temperature', 'degree_days'
        adapted_results = pd.DataFrame(index=fallback_results.index)
        adapted_results['outdoor_temperature'] = fallback_results['outdoor_temperature']
        adapted_results['heat_load'] = fallback_results['heat_load'] # This is heating load (kW)
        adapted_results['cooling_load'] = 0.0 # Degree-day method doesn't calculate cooling
        # Add placeholder columns for temps if needed for consistent structure, using NaN
        adapted_results['operative_temperature'] = np.nan
        adapted_results['mass_temperature'] = np.nan
        adapted_results['air_temperature'] = np.nan
        adapted_results['surface_temperature'] = np.nan

        # Ensure heat_load is non-negative
        adapted_results['heat_load'] = np.maximum(0, adapted_results['heat_load'])

        return adapted_results

    except KeyError as e:
         logger.error(f"Building {building_id}: Fallback failed. Missing key in config or data: {e}", exc_info=True)
         return None
    except Exception as e:
        logger.error(f"Building {building_id}: An unexpected error occurred during fallback calculation: {e}", exc_info=True)
        return None

@hydra.main(config_path="../configs", config_name="main", version_base=None)
def main(cfg: DictConfig) -> None:
    """Main function to process 5r1c reduced order model calculations."""
    # Setup logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    # Initialize DataSetHandler
    dataset_handler = DataSetHandler(
        source_dir=cfg.rom_calculation.paths.source_dir,
        target_dir=cfg.rom_calculation.paths.target_dir,
        experiment_id=cfg.experiment_id,
    )
    # Initialize ProfileVariator
    profile_variator = ProfileVariator(logger=logger)
    try:
        # Load input data
        logger.info("Loading weather data...")
        df_weather = dataset_handler.load_csv(file_name=cfg.rom_calculation.subpaths.weather)

        num_timesteps = len(df_weather)
        logger.info(f"Weather data loaded with {num_timesteps} timesteps.")
        if num_timesteps != 8760:
             logger.warning(f"Weather data has {num_timesteps} timesteps, expected 8760 for annual simulation.")

        logger.info("Loading building parameters...")
        df_building_params = dataset_handler.load_csv(file_name=cfg.rom_calculation.subpaths.building_params)

        logger.info("Loading building stock data...")
        df_building_stock = dataset_handler.load_csv(file_name=cfg.rom_calculation.subpaths.building_stock)

        logger.info("Loading archetype building component definitions...")
        dict_archetype_component_definitions = dataset_handler.load_json(
            file_name=cfg.rom_calculation.subpaths.archetype_component_definitions)

        logger.info("Loading archetype building component fractions...")
        dict_archetype_component_fractions = dataset_handler.load_json(
            file_name=cfg.rom_calculation.subpaths.archetype_component_fractions)

        logger.info("Loading building element material data...")
        dict_materials = dataset_handler.load_json(file_name=cfg.rom_calculation.subpaths.materials)

        logger.info("Loading usage zone conditions data...")
        dict_usage_zone_conditions = dataset_handler.load_json(
            file_name=cfg.rom_calculation.subpaths.usage_zone_conditions)

        logger.info("Loading usage zone fraction data...")
        dict_usage_zone_fractions = dataset_handler.load_json(
            file_name=cfg.rom_calculation.subpaths.usage_zone_fractions)

        # Dictionary to store results DataFrames for aggregation
        building_results_dfs: Dict[str, pd.DataFrame] = {}

        # Process each building
        logger.info("\n" + "=" * 80 + "\nStarting building processing\n" + "=" * 80)
        for building_id, building_params in df_building_params.iterrows():
            building_id = str(building_id)
            logger.info("\n" + "-" * 80)
            logger.info(f"Processing building {building_id}")

            rom_failed = False
            results_df = None # Initialize results df for this building

            try:
                # --- ROM parameterization steps ---
                # Initialize building object with metadata from building_params
                logger.debug(f"Building {building_id}: Starting ROM parameterization...")
                building = Building(
                    building_id=building_id,
                    country=building_params["country"],
                    longitude=building_params["longitude"],
                    latitude=building_params["latitude"],
                    altitude=building_params["altitude"],
                    time_zone=building_params["time_zone"],
                    category=building_params["category"],
                    archetype=building_params["archetype"],
                    refurbishment=building_params["refurbishment"],
                    year_of_construction=int(building_params["year_of_construction"]),
                    number_of_floors=int(building_params["number_of_floors"]),
                    floor_height=float(building_params["floor_height"]),
                    building_foot_print=float(building_params["building_foot_print"]),
                )
                # Create building envelope components matching building age and archetype
                building.create_envelope_components(
                    component_data=dict_archetype_component_definitions,
                    material_data=dict_materials,
                )
                if not building.envelope_components or not any(k.startswith("OuterWall") for k in
                                                               building.envelope_components):
                     raise ValueError("Essential envelope components (e.g., OuterWall) missing after creation.")
                # Create building geometry matching archetype envelope component surface area fractions
                building.create_geometry(
                    component_fractions=dict_archetype_component_fractions
                )
                if not building.total_component_areas:
                     raise ValueError("Building geometry calculation resulted in no areas.")
                # Create Zones and calculate zone parameters
                building.create_zones(
                    usage_zone_fractions=dict_usage_zone_fractions,
                    usage_zone_conditions=dict_usage_zone_conditions,
                    use_simplified_capacity=cfg.rom_calculation.calculation.get('use_simplified_capacity', False),
                    building_class_for_simple_capacity=cfg.rom_calculation.calculation.get('building_class', 2)
                )
                if not building.zones:
                     raise ValueError("No thermal zones were created for the building.")

                logger.debug(f"Building {building_id}: ROM parameterization successful.")

                # --- ROM profile calculation steps ---
                # Prepare weather data
                weather = _prepare_weather_data(
                    T_outdoor=df_weather[cfg.rom_calculation.columns.outdoor_temperature],
                    rad_direct=df_weather[
                        cfg.rom_calculation.columns.direct_normal_radiation
                    ],
                    rad_diffuse=df_weather[
                        cfg.rom_calculation.columns.diffuse_horizontal_radiation
                    ],
                    building=building,
                    logger=logger
                )
                if weather is None:
                    raise ValueError("Weather data preparation failed.")
                # Calculate Solar Gains for each zone
                oriented_radiation_data = weather.get('rad_sun')
                if oriented_radiation_data is None:
                     raise ValueError("'rad_sun' missing from prepared weather data.")

                # Calculate usage profiles and solar gains for each zone
                all_zone_inputs_ready = True
                for zone_id, zone in building.zones.items():
                    try:
                        zone.calculate_usage_profiles(num_timesteps=num_timesteps) # Removed year
                        zone.calculate_solar_gains(
                            num_timesteps=num_timesteps,
                            oriented_radiation=oriented_radiation_data
                        )
                        if (zone.total_internal_gains is None or
                            zone.solar_gains is None or
                            zone.H_ve is None or
                            zone.T_set_heating is None or
                            zone.T_set_cooling is None):
                             raise ValueError("Missing required profiles.")

                    except Exception as zone_e:
                             logger.error(
                                 f"Building {building_id}, Zone '{zone_id}': Failed profile/solar calc. "
                                 f"Error: {zone_e}", exc_info=True)
                             all_zone_inputs_ready = False
                             break  # Stop processing zones for this building

                if not all_zone_inputs_ready:
                    raise ValueError("Profile/solar calculation failed for one or more zones.")

                logger.debug(f"Building {building_id}: ROM profile calculations successful.")

                # --- ROM simulation step ---
                logger.info(f"Building {building_id}: Starting ROM simulation for {len(building.zones)} zones.")

                # Get common inputs
                T_e = weather['T_outdoor'].to_numpy()
                T_sup = weather['T_supply'].to_numpy()
                T_m_init = cfg.rom_calculation.calculation.get('initial_mass_temperature', 20.0)

                # Store results for this building
                # Aggregate building totals directly for the main results DataFrame
                building_total_Q_H = np.zeros(num_timesteps)
                building_total_Q_C = np.zeros(num_timesteps)
                # Optional: Store average temperatures if needed
                building_avg_T_op = np.zeros(num_timesteps)
                building_avg_T_m = np.zeros(num_timesteps)
                building_avg_T_i = np.zeros(num_timesteps)
                building_avg_T_s = np.zeros(num_timesteps)
                total_zone_area_simulated = 0.0  # For weighted average temps

                simulation_successful = True
                for zone_id, zone in building.zones.items():
                    try:
                        # Run the 5R1C simulation for the zone
                        zone_results = run_simulation(
                            zone=zone,
                            T_e=T_e,
                            T_sup=T_sup,
                            T_m_init=T_m_init
                        )

                        # Aggregate building totals
                        building_total_Q_H += zone_results['Q_H'] # (W)
                        building_total_Q_C += zone_results['Q_C'] # (W)

                        # Aggregate weighted average temperatures (using zone floor area A_f)
                        zone_area = zone.A_f
                        if zone_area > 1e-6:
                            building_avg_T_op += zone_results['T_op'] * zone_area
                            building_avg_T_m += zone_results['T_m'] * zone_area
                            building_avg_T_i += zone_results['T_i'] * zone_area
                            building_avg_T_s += zone_results['T_s'] * zone_area
                            total_zone_area_simulated += zone_area
                    except Exception as sim_e:
                        logger.error(f"Building {building_id}, Zone '{zone_id}': ROM Simulation failed. "
                                     f"Error: {sim_e}", exc_info=True)
                        simulation_successful = False
                        break  # Stop simulating zones for this building

                if not simulation_successful:
                    raise ValueError("ROM simulation failed for one or more zones.")

                # Finalize weighted average temperatures
                if total_zone_area_simulated > 1e-6:
                    building_avg_T_op /= total_zone_area_simulated
                    building_avg_T_m /= total_zone_area_simulated
                    building_avg_T_i /= total_zone_area_simulated
                    building_avg_T_s /= total_zone_area_simulated
                else:
                    logger.warning(f"Building {building_id}: Total simulated zone area is zero or negative. Average "
                                   f"temperatures set to NaN.")
                    building_avg_T_op.fill(np.nan)
                    building_avg_T_m.fill(np.nan)
                    building_avg_T_i.fill(np.nan)
                    building_avg_T_s.fill(np.nan)

                # --- Create ROM results DataFrame ---
                results_df = pd.DataFrame({
                    'outdoor_temperature': T_e,
                    'heat_load': building_total_Q_H / 1000.0, # (kW)
                    'cooling_load': building_total_Q_C / 1000.0, # (kW)
                    'operative_temperature': building_avg_T_op,
                    'mass_temperature': building_avg_T_m,
                    'air_temperature': building_avg_T_i,
                    'surface_temperature': building_avg_T_s
                }, index=df_weather.index)

                logger.info(f"Building {building_id}: ROM calculation successful.")

                # --- Apply load variation setting to ROM results DataFrame ---
                use_load_variation = cfg.rom_calculation.variation.get('use_load_variation', False)
                max_shift_hours = cfg.rom_calculation.variation.get('max_shift_hours', 0)

                if use_load_variation and max_shift_hours > 0:
                    logger.info(
                        f"Applying load variation (max shift: {max_shift_hours}h) for building {building_id} "
                        f"(ROM results).")
                    # Use the pre-instantiated variator
                    # IMPORTANT: apply_time_shift returns the modified DataFrame
                    results_df = profile_variator.apply_time_shift(
                        profile=results_df,
                        building_id=building_id,
                        max_shift_hours=max_shift_hours
                    )
                elif use_load_variation:
                    logger.debug(
                        f"Load variation enabled but max_shift_hours is 0 or less for building {building_id}. "
                        f"No shift applied.")

            except Exception as e:
                logger.error(f"Building {building_id}: Failed during ROM processing step. Error: {e}",
                             exc_info=True)
                rom_failed = True

            # --- Fallback logic using degree day based method ---
            if rom_failed:
                if df_building_stock is not None: # Check if stock data was loaded for fallback
                     results_df = _run_fallback_degree_day(
                         building_id=building_id,
                         building_params=building_params,
                         df_weather=df_weather,
                         df_building_stock=df_building_stock,
                         cfg=cfg,
                         logger=logger
                     )
                else:
                     logger.error(f"Building {building_id}: ROM failed, but cannot run fallback degree day based "
                                  f"calculation because building stock data is missing.")
                     results_df = None # Ensure results_df is None if fallback isn't possible


            # --- Results Saving & Aggregation Prep ---
            if results_df is not None:
                # Save individual building results (optional, could be disabled via config)
                save_individual = cfg.rom_calculation.get('save_individual_results', True)
                if save_individual:
                    method_used = "degree_day_fallback" if rom_failed else "rom"
                    output_filename = f"{building_id}_{method_used}_results.csv"
                    logger.info(f"Saving results for building {building_id} ({method_used}) to {output_filename}.")
                    try:
                        dataset_handler.save_csv(results_df, output_filename)
                    except Exception as e:
                         logger.error(f"Building {building_id}: Failed to save results file {output_filename}. "
                                      f"Error: {e}", exc_info=True)

                # Store DataFrame for aggregation (always store if calculation was successful, ROM or fallback)
                building_results_dfs[building_id] = results_df

                # Log summary energy values
                total_bldg_QH_kWh = np.sum(results_df['heat_load'])  # (kWh)
                total_bldg_QC_kWh = np.sum(results_df['cooling_load']) # (kWh)
                logger.info(f"Building {building_id}: Aggregated Results - Total Q_H: {total_bldg_QH_kWh:.1f} kWh, "
                            f"Total Q_C: {total_bldg_QC_kWh:.1f} kWh.")

            else:
                logger.warning(f"Skipping results saving and aggregation for building {building_id} due to processing "
                               f"errors (ROM and Fallback failed or not possible).")

        logger.info("\n" + "=" * 80 + "\nFinished processing all buildings.\n" + "=" * 80)

        # --- Aggregation Step ---
        # Perform aggregation if enabled in config and results were generated
        if cfg.rom_calculation.aggregation.get('use_load_aggregation', False) and building_results_dfs:
            logger.info("\n" + "=" * 80 + "\nStarting load aggregation\n" + "=" * 80)

            # Check if building stock data is available for relevant methods
            aggregation_method = cfg.rom_calculation.aggregation.get('method', 'simple')
            if aggregation_method in ['by_category', 'by_archetype'] and df_building_stock is None:
                logger.error(
                    f"Cannot perform aggregation '{aggregation_method}' because building stock data was not loaded.")
            else:
                try:
                    aggregator = LoadAggregator(
                        target_dir=dataset_handler.target_dir, logger=logger
                    )
                    # Perform aggregation based on selected method
                    if aggregation_method == "simple":
                        logger.info("Performing simple load aggregation...")
                        aggregated_results = aggregator.aggregate_simple(building_results_dfs)
                        aggregator.save_aggregated_results(aggregated_results, aggregation_method)
                    elif aggregation_method == "by_category":
                        logger.info("Performing load aggregation by building category...")
                        # Pass df_building_params which contains category info per building_id
                        aggregated_results = aggregator.aggregate_by_category(
                            building_results_dfs, df_building_params
                        )
                        aggregator.save_aggregated_results(aggregated_results, aggregation_method)
                    elif aggregation_method == "by_archetype":
                        logger.info("Performing load aggregation by building archetype...")
                        # Pass df_building_params which contains archetype info per building_id
                        aggregated_results = aggregator.aggregate_by_archetype(
                            building_results_dfs, df_building_params
                        )
                        aggregator.save_aggregated_results(aggregated_results, aggregation_method)
                    else:
                        logger.warning(f"Unknown aggregation method specified in config: {aggregation_method}")

                except Exception as e:
                    logger.error(f"An error occurred during aggregation: {e}", exc_info=True)

        elif cfg.rom_calculation.aggregation.get('use_load_aggregation', False) and not building_results_dfs:
            logger.warning(
                "Load aggregation was enabled, but no building results were successfully generated to aggregate.")

    except FileNotFoundError as e:
        logger.error(f"Input file not found: {e}. Please check paths in configuration.")
    except KeyError as e:
        logger.error(
            f"Missing expected column or key in input data or configuration: {e}. Please check input files and config.")
    except Exception as e:
        logger.error(f"An unexpected error occurred during the main process: {str(e)}", exc_info=True)

    finally:
        logger.info("\n" + "=" * 80 + "\nROM calculation script finished.\n" + "=" * 80)

if __name__ == "__main__":
    main()
