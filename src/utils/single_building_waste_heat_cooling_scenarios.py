"""Waste Heat Cooling Demand Response Scenario.

This implementation uses modular components and provides cooling-specific
waste heat utilization strategies.
"""

import os
import pandas as pd
from eppy.modeleditor import IDF
from pathlib import Path

# Scenario components
from src.utils.scenario_components import (
    SetpointManager,
    WasteHeatProcessor
)
from src.utils.scenario_components.strategies.wh_strategies import (
    get_strategy_instance,
    load_base_cooling_demand,
    calculate_cooling_peaks,
    estimate_clc
)

# KPI calculations
from src.utils.kpi_calculations import (
    calculate_scenario_kpis,
    calculate_timeseries_kpis
)

# Data handling
from src.utils.data_handling._relative_to_global_path import convert_relative_paths_in_csv
from src.utils.data_handling._sorting_key_kpis import _sorting_key

# EnergyPlus simulation utilities
from src.utils.eplus_simulation._add_output_idf import _add_output_idf
from src.utils.eplus_simulation._replace_idf_schedule_paths import replace_relative_through_global_path
from src.utils.eplus_simulation._find_eplus_files import _find_eplus_files


__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"
import logging

logger = logging.getLogger(__name__)



class WasteHeatCoolingScenario:
    """Cooling-specific waste heat demand response scenario.

    This class manages cooling DR strategies that utilize waste heat for cooling
    (e.g., through absorption chillers).
    """

    def __init__(
        self,
        idf_path: str,
        epw_path: str,
        idd_path: str,
        assignment_csv: str,
        waste_heat_cooling_csv: str = None,
        target_zone: dict = None,
        tes_cooling_params: dict = None,
        lp_cooling_enabled: bool = False,
        alpha_th_to_cool: float = 0.7
    ):
        """Initialize WasteHeatCoolingScenario.

        Args:
            idf_path: Path to IDF file
            epw_path: Path to weather file
            idd_path: Path to IDD file
            assignment_csv: Path to zone-setpoint assignment CSV
            waste_heat_cooling_csv: Path to cooling waste heat CSV
            target_zone: Target zone configuration
            tes_cooling_params: Thermal energy storage parameters for cooling
            lp_cooling_enabled: Enable LP optimization (WH3_cool)
            alpha_th_to_cool: Conversion factor thermal to cooling (COP)
        """
        self.idf_path = idf_path
        self.epw_path = epw_path
        self.idd_path = idd_path
        self.assignment_csv = assignment_csv
        self.target_zone = target_zone
        self.lp_cooling_enabled = lp_cooling_enabled
        self.alpha_th_to_cool = alpha_th_to_cool

        # Extract IDF name
        self.idf_name = Path(idf_path).stem

        # Convert relative paths in assignment CSV
        if assignment_csv:
            convert_relative_paths_in_csv(assignment_csv, assignment_csv)

        # Load assignment data
        self.assignment_df = pd.read_csv(assignment_csv) if assignment_csv else None

        # Initialize components
        self.setpoint_manager = SetpointManager(
            idf_name=self.idf_name,
            idf_path=str(Path(idf_path).parent),
            assignment_csv=self.assignment_df
        )

        self.wh_processor = WasteHeatProcessor(
            idf_name=self.idf_name,
            waste_heat_cooling_csv=waste_heat_cooling_csv,
            auto_load=True
        )

        # TES parameters
        if tes_cooling_params:
            self.storage_loss_frac_per_h = tes_cooling_params.get('storage_loss_frac_per_h', 0.02)
            self.storage_capacity_kWh = tes_cooling_params.get('storage_capacity_kWh', None)
            self.charge_power_max = tes_cooling_params.get('charge_power_max', None)
            self.discharge_power_max = tes_cooling_params.get('discharge_power_max', None)
        else:
            self.storage_loss_frac_per_h = 0.02
            self.storage_capacity_kWh = None
            self.charge_power_max = None
            self.discharge_power_max = None

        logger.info(f" WasteHeatCoolingScenario initialized for: {self.idf_name}")

    def get_available_strategies(self) -> list[str]:
        """Get list of available cooling strategies."""
        strategies = ['clc_cool', 'WH1_cool', 'WH2_cool', 'WH4_cool', 'WH5_cool']
        if self.lp_cooling_enabled:
            strategies.append('WH3_cool')
        return strategies

    def run_base_simulation(self) -> None:
        """Run base case simulation without any DR modifications."""
        logger.info(" Running base case simulation (no DR modifications)...")

        # Ensure absolute paths
        replace_relative_through_global_path(self.idf_path, self.idd_path)

        IDF.setiddname(self.idd_path)
        idf_model = IDF(self.idf_path, self.epw_path)
        _add_output_idf(idf_model)

        # Output directory
        base_output_directory = "../models/single_building_scenario_storage/eplus_output_files"
        output_dir = os.path.join(base_output_directory, self.idf_name)
        os.makedirs(output_dir, exist_ok=True)

        # Run simulation
        try:
            idf_model.run(output_directory=output_dir, readvars=True)
            logger.info(f" Base case simulation completed: {output_dir}")
        except Exception as e:
            logger.error(f" During base case simulation: {e}")
            raise

    def modify_strategy(self, strategy_type: str) -> str:
        """Modify IDF for a specific cooling DR strategy.

        Args:
            strategy_type: Strategy name (e.g., 'WH1_cool', 'WH2_cool', etc.)

        Returns:
            str: Path to modified IDF file
        """
        logger.info(f" Applying strategy: {strategy_type}")

        # Load IDF
        IDF.setiddname(self.idd_path)
        idf_model = IDF(self.idf_path, self.epw_path)
        _add_output_idf(idf_model)

        # Load base simulation data
        base_cooling_series = load_base_cooling_demand(self.idf_name)

        # Calculate peaks if needed
        weekly_peak_mask = None
        if strategy_type in ("WH4_cool", "WH5_cool"):
            weekly_peak_mask = calculate_cooling_peaks(
                self.idf_name,
                base_cooling_series,
                self.wh_processor,
                strategy_type
            )

        # Estimate CLC if needed
        clc = None
        if strategy_type in ("WH2_cool", "WH5_cool"):
            clc = estimate_clc(
                self.idf_name,
                base_cooling_series,
                self.modify_strategy,
                self.run_modified_simulation
            )

        # Get strategy instance
        strategy = get_strategy_instance(
            strategy_type,
            waste_heat_processor=self.wh_processor,
            base_cooling_series=base_cooling_series,
            weekly_peak_mask=weekly_peak_mask,
            load_coefficient=clc,
            alpha_th_to_cool=self.alpha_th_to_cool
        )

        # Load and modify cooling setpoints
        self.setpoint_manager.load_setpoints("Cooling")
        modified_setpoints = self.setpoint_manager.modify_setpoints(
            lambda zone, data, timestep: strategy.calculate_delta_t(zone, data, timestep)
        )

        # Save modified setpoints (returns Dict[zone, filepath])
        new_setpoint_files = self.setpoint_manager.save_modified_setpoints(
            modified_setpoints, strategy_type, "Cooling"
        )

        # Assign schedules to IDF
        self.setpoint_manager.assign_schedules_to_idf(
            idf_model, new_setpoint_files, strategy_type, "Cooling"
        )

        # Save modified IDF
        modified_idf_path = f"../models/single_building_scenario_storage/idf_scenarios/{self.idf_name}_{strategy_type}.idf"
        os.makedirs(os.path.dirname(modified_idf_path), exist_ok=True)
        idf_model.saveas(modified_idf_path)
        logger.info(f" Modified IDF saved: {modified_idf_path}")

        # Replace paths in modified IDF
        replace_relative_through_global_path(modified_idf_path, self.idd_path)

        logger.info(f" Modified IDF created: {modified_idf_path}")
        return modified_idf_path

    def run_modified_simulation(self, modified_idf_path: str) -> None:
        """Run EnergyPlus simulation with modified IDF.

        Args:
            modified_idf_path: Path to modified IDF file
        """
        logger.info(f" Running modified simulation: {modified_idf_path}")

        # Ensure absolute paths
        replace_relative_through_global_path(modified_idf_path, self.idd_path)

        # Setup IDF
        IDF.setiddname(self.idd_path)
        idf_model = IDF(modified_idf_path, self.epw_path)
        _add_output_idf(idf_model)

        # Output directory
        scenario_name = Path(modified_idf_path).stem
        base_output_directory = "../models/single_building_scenario_storage/eplus_output_files"
        output_dir = os.path.join(base_output_directory, scenario_name)
        os.makedirs(output_dir, exist_ok=True)

        # Run simulation
        try:
            idf_model.run(output_directory=output_dir, readvars=True)
            logger.info(f" Modified simulation completed: {output_dir}")
        except Exception as e:
            logger.error(f" During modified simulation: {e}")
            raise

    def run_lp_optimization(self) -> None:
        """Run LP optimization for WH3_cool scenario (if enabled).

        This must be called AFTER run_base_simulation() but BEFORE kpi_table_setup().
        The LP optimization uses base case simulation results to calculate optimal
        thermal energy storage dispatch for cooling.

        Results are saved as CSV files:
        - {idf_name}_WH3_cool_dispatch.csv: Hourly dispatch schedule
        - {idf_name}_WH3_cool_storage_summary.csv: Storage system summary
        """
        if not self.lp_cooling_enabled:
            logger.info(" LP optimization disabled - skipping WH3_cool scenario")
            return

        logger.info(" Running LP optimization for WH3_cool scenario...")
        logger.info(f"   Using base case results from: {self.idf_name}")

        try:
            from src.utils.scenario_components.strategies._optimization_lps import _lp_cooling_scenario
            from src.utils.eplus_simulation._find_eplus_files import _find_eplus_files

            # Find base case simulation results
            dict_eplusouts = _find_eplus_files()

            # Look for base case (idf_name without any strategy suffix)
            base_scenario_key = self.idf_name
            base_eplusout_path = None

            for scenario_key, (csv_path, htm_path, eplusout_path) in dict_eplusouts.items():
                if str(scenario_key) == base_scenario_key:
                    base_eplusout_path = eplusout_path
                    break

            if base_eplusout_path is None or not os.path.exists(base_eplusout_path):
                logger.error(f" Base case simulation results not found for: {base_scenario_key}")
                logger.error(f"   Expected to find eplusout.csv in eplus_output_files/{base_scenario_key}/")
                logger.error(f"   Please run base simulation first!")
                return

            logger.info(f"   Loading base case data from: {base_eplusout_path}")

            # Load and convert base case timeseries data (J to kWh)
            from src.utils.data_handling._unit_converter import _convert_j_to_kwh

            base_timeseries_df_raw = pd.read_csv(base_eplusout_path)
            base_timeseries_df = _convert_j_to_kwh(base_timeseries_df_raw)

            logger.info(f"   Converted energy data from Joule to kWh")

            # Run LP optimization using base case data
            logger.info(f"   Storage capacity: {self.storage_capacity_kWh} kWh")
            logger.info(f"   Charge power max: {self.charge_power_max} kW")
            logger.info(f"   Discharge power max: {self.discharge_power_max} kW")
            logger.info(f"   Storage loss: {self.storage_loss_frac_per_h*100:.1f}% per hour")
            logger.info(f"   Thermal to cooling conversion (COP): {self.alpha_th_to_cool}")

            _lp_cooling_scenario(
                waste_heat_cooling_df=self.wh_processor.waste_heat_cooling_df,
                idf_name=self.idf_name,
                timeseries_base_building_load_df=base_timeseries_df,
                storage_loss_frac_per_h=self.storage_loss_frac_per_h,
                storage_capacity_kWh=self.storage_capacity_kWh,
                alpha_th_to_cool=self.alpha_th_to_cool,
                charge_power_max=self.charge_power_max,
                discharge_power_max=self.discharge_power_max
            )

            logger.info(" ✓ LP optimization completed successfully")
            logger.info(f"   Results saved in: ../results/single_building_results/")
            logger.info(f"   - {self.idf_name}_WH3_cool_dispatch.csv")
            logger.info(f"   - {self.idf_name}_WH3_cool_storage_summary.csv")

        except Exception as e:
            logger.error(f" LP optimization failed: {e}")
            import traceback
            traceback.print_exc()
            logger.warning(" WH3_cool KPIs will not be available")

    def kpi_table_setup(self) -> str:
        """Generate KPI table for all cooling scenarios.

        IMPORTANT: run_lp_optimization() must be called BEFORE this method
        if LP optimization is enabled, so that WH3_cool results are available.

        Returns:
            str: Path to the generated KPI CSV file
        """
        logger.info(" Generating KPI table for cooling scenarios...")

        try:
            # Find all EnergyPlus output files
            dict_eplusouts = _find_eplus_files()

            # Filter out IG, clc, hlc scenarios - only cooling waste heat scenarios
            dict_eplusouts = {
                key: value
                for key, value in dict_eplusouts.items()
                if "IG" not in str(key) and "clc" not in str(key) and "hlc" not in str(key) and "heat" not in str(key).lower()
            }

            # Define column names for cooling scenarios
            columns = [
                "Scenario",
                "Total energy consumption [kWh]",
                "Total heating energy [kWh]",
                "Total cooling energy [kWh]",
                "Total Waste heat used [kWh]",
                "Total waste heat unused [kWh]",
                "Percentage of waste heat in facility total energy mix [%]",
                "Percentage of waste heat in facility energy need for heating [%]",
                "Percentage of waste heat in facility energy need for cooling [%]",
                "Percentage of waste heat unused [%]",
                "Percentage of waste heat used [%]",
                "Time Not Comfortable Based on Simple ASHRAE 55-2004 [h]",
            ]

            df_results = pd.DataFrame(columns=columns)
            results_dir = os.path.abspath(
                os.path.join(os.getcwd(), "..", "results/single_building_results")
            )
            os.makedirs(results_dir, exist_ok=True)

            # Process each scenario - unpack tuple (csv_path, htm_path, eplusout_path)
            for scenario, (csv_path, htm_path, eplusout_path) in dict_eplusouts.items():
                try:
                    # Calculate KPI data for the scenario
                    scenario_row_df = calculate_scenario_kpis(
                        scenario_name=scenario,
                        scenario_eplusmtr=csv_path,
                        scenario_htm=htm_path,
                        idf_name=self.idf_name,
                        waste_heat_heating_df=None,  # No heating for cooling scenario
                        waste_heat_cooling_df=self.wh_processor.waste_heat_cooling_df,
                        storage_loss_frac_per_h=self.storage_loss_frac_per_h,
                        storage_capacity_kWh=self.storage_capacity_kWh,
                        charge_power_max=self.charge_power_max,
                        discharge_power_max=self.discharge_power_max,
                        alpha_th_to_cool=self.alpha_th_to_cool
                    )

                    if scenario_row_df is not None and not scenario_row_df.empty:
                        # Convert to string and concatenate
                        # Note: For base scenario, this may include multiple rows (Base + WH3_cool)
                        df_results = pd.concat([df_results, scenario_row_df.astype(str)], ignore_index=True)
                        logger.info(f" Added {len(scenario_row_df)} KPI row(s) for {scenario}")
                    else:
                        logger.warning(f" No KPI rows for {scenario}.")
                        continue

                    # Calculate timeseries KPI data
                    csv_timeseries_path = os.path.join(results_dir, f"{scenario}_wh_analysis_data.csv")
                    timeseries_results_df = calculate_timeseries_kpis(
                        scenario_name=scenario,
                        eplusout_path=eplusout_path,
                        idf_name=self.idf_name,
                        waste_heat_cooling_df=self.wh_processor.waste_heat_cooling_df,
                        target_zone=self.target_zone
                    )

                    if timeseries_results_df is not None and not timeseries_results_df.empty:
                        timeseries_results_df.to_csv(csv_timeseries_path, index=False)
                        logger.info(f" Timeseries data saved for {scenario}")
                    else:
                        logger.info(f" Skipping timeseries save (empty) for {scenario}.")

                except Exception as e:
                    logger.error(f" Error processing scenario '{scenario}': {e}")
                    import traceback
                    traceback.print_exc()
                    continue

            # Sort DataFrame
            if not df_results.empty:
                try:
                    df_results["__order"] = df_results.apply(
                        lambda row: _sorting_key(row, self.idf_name), axis=1
                    )
                    df_results = (
                        df_results.sort_values(["__order", "Scenario"], na_position="last")
                        .drop(columns="__order")
                    )
                except Exception as e:
                    logger.warning(f" Sorting failed ({e}) -> Fallback alphabetically.")
                    df_results = df_results.sort_values(by="Scenario")

            # Merge WH3 dispatch CSV for LP cooling scenario if enabled
            try:
                results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results/single_building_results"))
                analysis_csv = os.path.join(results_dir, f"{self.idf_name}_wh_analysis_data.csv")
                dispatch_csv = os.path.join(results_dir, f"{self.idf_name}_WH3_cool_dispatch.csv")

                if os.path.exists(analysis_csv) and os.path.exists(dispatch_csv):
                    df_analysis = pd.read_csv(analysis_csv)
                    df_dispatch = pd.read_csv(dispatch_csv)

                    # Remove 'demand' column if present
                    demand_cols = [c for c in df_dispatch.columns if c.lower() == "demand"]
                    if demand_cols:
                        df_dispatch = df_dispatch.drop(columns=demand_cols)

                    # Remove duplicate columns
                    common_cols = set(df_analysis.columns) & set(df_dispatch.columns)
                    if "Date/Time" in common_cols:
                        common_cols.remove("Date/Time")
                    if common_cols:
                        logger.info(f" Removing {len(common_cols)} duplicate columns from dispatch")
                        df_dispatch = df_dispatch.drop(columns=list(common_cols))

                    # Merge on Date/Time
                    if "Date/Time" in df_analysis.columns and "Date/Time" in df_dispatch.columns:
                        merged_df = pd.merge(df_analysis, df_dispatch, on="Date/Time", how="outer")
                    else:
                        merged_df = pd.concat([df_analysis, df_dispatch], axis=1)

                    merged_path = os.path.join(results_dir, f"{self.idf_name}_WH3_cool_wh_analysis_data.csv")
                    merged_df.to_csv(merged_path, index=False)
                    logger.info(f" Combined Analysis/Dispatch CSV created: {merged_path}")
            except Exception as e:
                logger.warning(f" Error in CSV merge: {e}")

            # Save KPI results
            kpi_results_csv = os.path.join(results_dir, f"{self.idf_name}_cooling_kpis.csv")
            df_results.to_csv(kpi_results_csv, index=False)
            logger.info(f" KPI table saved to: {kpi_results_csv}")

            return kpi_results_csv

        except Exception as e:
            logger.error(f" Critical error in kpi_table_setup: {e}")
            import traceback
            traceback.print_exc()
            return ""

    def process_kpi_changes(self, input_csv: str) -> None:
        """Process KPI CSV and calculate percentage changes relative to base scenario.

        Args:
            input_csv: Path to the KPI results CSV file
        """
        logger.info(" Processing KPI changes for cooling scenarios...")

        if not os.path.exists(input_csv):
            logger.warning(f" KPI file not found: {input_csv}")
            return

        df = pd.read_csv(input_csv)

        # Remove columns that have "%" in their names or specified columns
        df_filtered = df.loc[:, ~df.columns.str.contains("%")]
        df_filtered = df_filtered.drop(
            columns=["Total Waste heat used [kWh]", "Total waste heat unused [kWh]"],
            errors="ignore",
        )

        # Convert data to numeric, coercing errors
        df_filtered.iloc[:, 1:] = df_filtered.iloc[:, 1:].apply(
            pd.to_numeric, errors="coerce"
        )

        # Determine baseline via scenario name (robust)
        baseline_label = f"{self.idf_name}"
        if "Scenario" in df_filtered.columns:
            baseline_mask = df_filtered["Scenario"] == baseline_label
            if baseline_mask.any():
                baseline_idx = df_filtered.index[baseline_mask][0]
            else:
                baseline_idx = df_filtered.index[0]
                df_filtered.at[baseline_idx, "Scenario"] = baseline_label
        else:
            baseline_idx = df_filtered.index[0]

        base_row = df_filtered.loc[baseline_idx].copy()  # Reference for percentage changes

        # Calculate percentage changes
        df_filtered.iloc[1:, 1:] = df_filtered.iloc[1:, 1:].apply(
            lambda col: (
                ((col - base_row[col.name]) / base_row[col.name]) * 100
                if base_row[col.name] != 0
                else col
            ),
            axis=0,
        )

        # Drop the first row (baseline)
        df_filtered = df_filtered.iloc[1:].reset_index(drop=True)

        # Rename columns by replacing '[kWh]' with 'change [%]'
        df_final = df_filtered.copy()
        df_final.columns = df_final.columns.str.replace(r"\[kWh\]", "change [%]", regex=True)
        df_final.columns = df_final.columns.str.replace(r"\[h\]", "change [%]", regex=True)
        df_final.columns = df_final.columns.str.replace(r"\[kW\]", "change [%]", regex=True)

        # Generate output file name
        base_name = os.path.splitext(input_csv)[0]
        output_file = f"{base_name}_changes.csv"

        # Save processed data to a new CSV file
        df_final.to_csv(output_file, index=False)
        logger.info(f" Processed CSV with percentage changes saved as: {output_file}")

