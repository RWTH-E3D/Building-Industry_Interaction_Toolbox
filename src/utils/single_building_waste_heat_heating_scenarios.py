"""Waste Heat Heating Demand Response Scenario.

This implementation uses ONLY modular components and does NOT inherit from
DemandResponseScenario. This makes it truly independent and much more maintainable.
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
    load_base_heating_demand,
    calculate_heating_peaks,
    estimate_hlc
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

# Plotting modules
from src.utils.plotting.plot_config import (
    is_plot_enabled,
    get_enabled_plots,
    print_plot_status
)
from src.utils.plotting.plot_bar_charts_single_building import process_file as create_bar_charts
from src.utils.plotting.plot_timeseries_single_building import main as create_timeseries
from src.utils.plotting.plot_peakshaving_single_building import process_wh4_wh5_scenarios as create_peakshaving_plots
from src.utils.plotting.plot_tes_operation_single_building import main as create_storage_plots


__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"

import logging

logger = logging.getLogger(__name__)



class WasteHeatHeatingScenario:
    """Waste heat heating demand response scenario.

    This class handles demand response scenarios for waste heat utilization in heating mode.
    It is completely independent and does NOT inherit from DemandResponseScenario.

    Uses modular components:
    - WasteHeatProcessor: Manages waste heat data loading and processing
    - SetpointManager: Handles temperature setpoint schedules
    - Strategy classes: WH1-WH5 heating strategies (variable setpoints, peak shaving, LP optimization)
    - Peak calculator: For WH4/WH5 weekly peak identification
    - HLC estimator: For WH2/WH5 variable setpoint calculation

    No inheritance = Better testability, maintainability, and modularity!
    """


    def __init__(
        self,
        idf_path: str,
        epw_path: str,
        idd_path: str,
        assignment_csv: str,
        waste_heat_heating_csv: str,
        target_zone: dict = None,
        tes_heating_params: dict = None,
        lp_heating_enabled: bool = False
    ):
        """Initialize standalone heating scenario.

        Args:
            idf_path: Path to IDF file
            epw_path: Path to weather file
            idd_path: Path to IDD file
            assignment_csv: Path to zone assignment CSV
            waste_heat_heating_csv: Path to heating waste heat CSV
            target_zone: Optional target zone configuration
            tes_heating_params: Optional thermal storage parameters
            lp_heating_enabled: Enable LP optimization (WH3_heat)
        """

        # Get project root directory (2 levels up from this file: src/utils/)
        current_file = Path(__file__).resolve()
        project_root = current_file.parent.parent.parent  # Go up from src/utils/ to project root
        configs_dir = project_root / 'configs'  # Config directory

        # Helper to resolve paths correctly
        # Paths in config are relative to configs/ directory
        def resolve_path(path: str) -> str:
            if path is None:
                return None
            if os.path.isabs(path):
                return path
            # Resolve relative paths from configs_dir (not project_root!)
            return str((configs_dir / path).resolve())

        # Convert relative paths to absolute paths
        self.idf_path = resolve_path(idf_path)
        self.epw_path = resolve_path(epw_path)
        self.idd_path = resolve_path(idd_path)
        self.assignment_csv = resolve_path(assignment_csv)
        self.waste_heat_heating_csv = resolve_path(waste_heat_heating_csv)

        # Extract IDF name
        self.idf_name = Path(idf_path).stem

        # Configuration
        self.target_zone = target_zone
        self.tes_heating_params = tes_heating_params
        self.lp_heating_enabled = lp_heating_enabled

        # Extract TES parameters for LP optimization
        if tes_heating_params:
            self.storage_capacity_kWh = tes_heating_params.get('storage_capacity_kWh')
            self.charge_power_max = tes_heating_params.get('charge_power_max')
            self.discharge_power_max = tes_heating_params.get('discharge_power_max')
            self.storage_loss_frac_per_h = tes_heating_params.get('storage_loss_frac_per_h', 0.0006)
            self.delta_T_K = tes_heating_params.get('delta_T_K', 44.0)
        else:
            self.storage_capacity_kWh = None
            self.charge_power_max = None
            self.discharge_power_max = None
            self.storage_loss_frac_per_h = 0.0006
            self.delta_T_K = 20.0

        # Initialize modular components
        # Only auto-load if waste heat CSV is provided
        self.wh_processor = WasteHeatProcessor(
            self.idf_name,
            waste_heat_heating_csv=self.waste_heat_heating_csv,  # Already resolved (can be None)
            waste_heat_cooling_csv=None,
            auto_load=bool(self.waste_heat_heating_csv)  # Only auto-load if CSV exists
        )

        # Load assignment CSV as DataFrame
        convert_relative_paths_in_csv(self.assignment_csv, self.assignment_csv)
        assignment_data = pd.read_csv(self.assignment_csv)

        self.setpoint_manager = SetpointManager(
            idf_name=self.idf_name,
            idf_path=self.idf_path,
            assignment_csv=assignment_data
        )

        logger.info(f" Standalone Heating Scenario initialized: {self.idf_name}")

    def get_available_strategies(self) -> list[str]:
        """Get list of available heating strategies."""
        strategies = ['hlc_heat', 'WH1_heat', 'WH2_heat', 'WH4_heat', 'WH5_heat']
        if self.lp_heating_enabled:
            strategies.append('WH3_heat')
        return strategies

    def run_base_simulation(self) -> None:
        """Run the base case simulation."""
        logger.info(f" Running base case simulation for {self.idf_name}...")

        # Ensure absolute paths
        replace_relative_through_global_path(self.idf_path, self.idd_path)

        # Setup IDF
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
            logger.error(f" During simulation: {e}")
            raise

    def modify_strategy(self, strategy_type: str) -> str:
        """Modify IDF for a heating strategy using modular components.

        Args:
            strategy_type: Name of heating strategy (e.g., 'WH2_heat')

        Returns:
            Path to modified IDF file
        """
        if 'cool' in strategy_type.lower():
            raise ValueError(
                f"[ERROR] Cooling strategy '{strategy_type}' not supported. "
                f"Use StandaloneCoolingScenario instead."
            )

        logger.info(f" Modifying strategy: {strategy_type} (Standalone)")

        # Setup IDF
        IDF.setiddname(self.idd_path)
        idf_model = IDF(self.idf_path, self.epw_path)
        _add_output_idf(idf_model)

        # Load base simulation data
        base_heating_series = load_base_heating_demand(self.idf_name)

        # Calculate peaks if needed
        weekly_peak_mask = None
        if strategy_type in ("WH4_heat", "WH5_heat"):
            weekly_peak_mask = calculate_heating_peaks(
                self.idf_name,
                base_heating_series,
                self.wh_processor,
                strategy_type
            )

        # Estimate HLC if needed
        hlc = None
        if strategy_type in ("WH2_heat", "WH5_heat"):
            hlc = estimate_hlc(
                self.idf_name,
                base_heating_series,
                self.modify_strategy,
                self.run_modified_simulation
            )

        # Get strategy instance
        strategy = get_strategy_instance(
            strategy_type,
            waste_heat_processor=self.wh_processor,
            base_heating_series=base_heating_series,
            hlc=hlc,
            weekly_peak_mask=weekly_peak_mask
        )

        # Load setpoints
        self.setpoint_manager.load_setpoints("Heating")

        # Modify setpoints using strategy
        logger.info(f" Applying strategy: {strategy.get_description()}")
        modified_setpoints = self.setpoint_manager.modify_setpoints(
            lambda zone, data, t: strategy.calculate_delta_t(zone, data, t)
        )

        # Save modified setpoints
        new_setpoint_files = self.setpoint_manager.save_modified_setpoints(
            modified_setpoints, strategy_type, "Heating"
        )

        # Assign schedules to IDF
        self.setpoint_manager.assign_schedules_to_idf(
            idf_model, new_setpoint_files, strategy_type, "Heating"
        )

        # Save modified IDF
        modified_idf_path = f"../models/single_building_scenario_storage/idf_scenarios/{self.idf_name}_{strategy_type}.idf"
        os.makedirs(os.path.dirname(modified_idf_path), exist_ok=True)
        idf_model.saveas(modified_idf_path)
        logger.info(f" Modified IDF saved: {modified_idf_path}")

        return modified_idf_path

    def run_modified_simulation(self, modified_idf_path: str) -> None:
        """Run simulation with modified IDF."""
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
        """Run LP optimization for WH3_heat scenario (if enabled).

        This must be called AFTER run_base_simulation() but BEFORE kpi_table_setup().
        The LP optimization uses base case simulation results to calculate optimal
        thermal energy storage dispatch.

        Results are saved as CSV files:
        - {idf_name}_WH3_heat_dispatch.csv: Hourly dispatch schedule
        - {idf_name}_WH3_heat_storage_summary.csv: Storage system summary
        """
        if not self.lp_heating_enabled:
            logger.info(" LP optimization disabled - skipping WH3_heat scenario")
            return

        logger.info(" Running LP optimization for WH3_heat scenario...")
        logger.info(f"   Using base case results from: {self.idf_name}")

        try:
            from src.utils.scenario_components.strategies._optimization_lps import _lp_heating_scenario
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

            _lp_heating_scenario(
                waste_heat_heating_df=self.wh_processor.waste_heat_heating_df,
                idf_name=self.idf_name,
                timeseries_base_building_load_df=base_timeseries_df,
                storage_capacity_kWh=self.storage_capacity_kWh,
                charge_power_max=self.charge_power_max,
                discharge_power_max=self.discharge_power_max,
                storage_loss_frac_per_h=self.storage_loss_frac_per_h,
                delta_T_K=self.delta_T_K
            )

            logger.info(" ✓ LP optimization completed successfully")
            logger.info(f"   Results saved in: ../results/single_building_results/")
            logger.info(f"   - {self.idf_name}_WH3_heat_dispatch.csv")
            logger.info(f"   - {self.idf_name}_WH3_heat_storage_summary.csv")

        except Exception as e:
            logger.error(f" LP optimization failed: {e}")
            import traceback
            traceback.print_exc()
            logger.warning(" WH3_heat KPIs will not be available")

    def kpi_table_setup(self) -> str:
        """Generate KPI table for all heating scenarios.

        IMPORTANT: run_lp_optimization() must be called BEFORE this method
        if LP optimization is enabled, so that WH3_heat results are available.

        Returns:
            str: Path to the generated KPI CSV file
        """
        logger.info(" Generating KPI table for heating scenarios...")

        # Find all EnergyPlus output files
        dict_eplusouts = _find_eplus_files()

        # Define column names for heating scenarios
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

        # Initialize empty DataFrame
        df_results = pd.DataFrame(columns=columns).astype(str)

        try:
            dict_eplusouts = _find_eplus_files()

            # Filter out IG, clc, hlc scenarios - only heating waste heat scenarios
            dict_eplusouts = {
                key: value
                for key, value in dict_eplusouts.items()
                if "IG" not in str(key) and "clc" not in str(key) and "hlc" not in str(key) and "cool" not in str(key).lower()
            }

            for scenario, (csv_path, htm_path, eplusout_path) in dict_eplusouts.items():
                try:
                    # Ensure results directory exists
                    results_dir = os.path.abspath(
                        os.path.join(os.getcwd(), "..", "results/single_building_results")
                    )
                    os.makedirs(results_dir, exist_ok=True)

                    # Calculate KPI data for the scenario
                    scenario_row_df = calculate_scenario_kpis(
                        scenario_name=scenario,
                        scenario_eplusmtr=csv_path,
                        scenario_htm=htm_path,
                        idf_name=self.idf_name,
                        waste_heat_heating_df=self.wh_processor.waste_heat_heating_df,
                        waste_heat_cooling_df=self.wh_processor.waste_heat_cooling_df,
                        storage_loss_frac_per_h=self.storage_loss_frac_per_h,
                        storage_capacity_kWh=self.storage_capacity_kWh,
                        charge_power_max=self.charge_power_max,
                        discharge_power_max=self.discharge_power_max,
                        delta_T_K=self.delta_T_K
                    )
                    if scenario_row_df is not None and not scenario_row_df.empty:
                        df_results = pd.concat([df_results, scenario_row_df.astype(str)], ignore_index=True)
                    else:
                        logger.warning(f" No KPI rows for {scenario}.")
                        continue

                    # Calculate timeseries KPI data
                    csv_timeseries_path = os.path.join(results_dir, f"{scenario}_wh_analysis_data.csv")
                    timeseries_results_df = calculate_timeseries_kpis(
                        scenario_name=scenario,
                        eplusout_path=eplusout_path,
                        idf_name=self.idf_name,
                        waste_heat_heating_df=self.wh_processor.waste_heat_heating_df,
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

            # Merge WH3 dispatch CSV for LP heating scenario if enabled
            try:
                results_dir = os.path.abspath(os.path.join(os.getcwd(), "..", "results/single_building_results"))
                analysis_csv = os.path.join(results_dir, f"{self.idf_name}_wh_analysis_data.csv")
                dispatch_csv = os.path.join(results_dir, f"{self.idf_name}_WH3_heat_dispatch.csv")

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

                    merged_path = os.path.join(results_dir, f"{self.idf_name}_WH3_heat_wh_analysis_data.csv")
                    merged_df.to_csv(merged_path, index=False)
                    logger.info(f" Combined Analysis/Dispatch CSV created: {merged_path}")
            except Exception as e:
                logger.warning(f" Error in CSV merge: {e}")

            # Save KPI results
            csv_path_kpi_results = f"../results/single_building_results/{self.idf_name}_heating_kpis.csv"
            df_results.to_csv(csv_path_kpi_results, index=False)
            logger.info(f" KPI table saved: {csv_path_kpi_results}")

            return csv_path_kpi_results

        except Exception as e:
            logger.error(f" Critical error in kpi_tables_setup: {e}")
            import traceback
            traceback.print_exc()
            return ""

    def process_kpi_changes(self, input_csv: str) -> None:
        """Process KPI CSV and calculate percentage changes relative to base scenario.

        Args:
            input_csv: Path to the KPI results CSV file
        """
        logger.info(" Processing KPI changes for heating scenarios...")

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

    def generate_all_plots(self) -> None:
        """Generate all visualization plots for heating scenarios."""
        from pathlib import Path

        logger.info("\n" + "="*80)
        logger.info("STARTING PLOT GENERATION FOR HEATING SCENARIOS")
        logger.info("="*80 + "\n")

        results_dir = Path("../results/single_building_results")


        # Print plot configuration status
        print_plot_status()

        # 1. Generate bar charts for KPI results (PDF)
        if is_plot_enabled("bar_charts_all"):
            logger.info("\n Step 1/4: Generating bar charts for KPI results (PDF)...")
            try:
                kpi_results_csv = results_dir / f"{self.idf_name}_heating_kpis.csv"
                kpi_changes_csv = results_dir / f"{self.idf_name}_heating_kpis_changes.csv"

                bar_plots_dir = results_dir / "bar_plots"
                bar_plots_dir.mkdir(parents=True, exist_ok=True)

                if kpi_results_csv.exists():
                    create_bar_charts(str(kpi_results_csv), str(bar_plots_dir), "pdf")
                    logger.info(f"[SUCCESS] Bar charts created in {bar_plots_dir}")

                if kpi_changes_csv.exists():
                    create_bar_charts(str(kpi_changes_csv), str(bar_plots_dir), "pdf")
                    logger.info(f"[SUCCESS] Bar charts for changes created in {bar_plots_dir}")
            except Exception as e:
                logger.error(f" Failed to create bar charts: {e}")
                import traceback
                traceback.print_exc()
        else:
            logger.info("\n Step 1/4: Skipping bar charts (disabled in plot_config)")

        # 2. Generate timeseries plots
        if get_enabled_plots(category="timeseries"):
            logger.info("\n Step 2/4: Generating timeseries plots...")
            try:
                create_timeseries()
                logger.info("[SUCCESS] Timeseries plots created")
            except Exception as e:
                logger.error(f" Failed to create timeseries plots: {e}")
                import traceback
                traceback.print_exc()
        else:
            logger.info("\n Step 2/4: Skipping timeseries plots (all disabled in plot_config)")

        # 3. Generate peak shaving plots (for WH4/WH5 scenarios)
        if get_enabled_plots(category="peakshaving"):
            logger.info("\n Step 3/4: Generating peak shaving plots...")
            try:
                create_peakshaving_plots()
                logger.info("[SUCCESS] Peak shaving plots created")
            except Exception as e:
                logger.error(f" Failed to create peak shaving plots: {e}")
                import traceback
                traceback.print_exc()
        else:
            logger.info("\n Step 3/4: Skipping peak shaving plots (all disabled in plot_config)")

        # 4. Generate storage operation plots (for WH3 scenarios)
        if get_enabled_plots(category="tes"):
            logger.info("\n Step 4/4: Generating storage operation plots...")
            try:
                create_storage_plots()
                logger.info("[SUCCESS] Storage operation plots created")
            except Exception as e:
                logger.error(f" Failed to create storage operation plots: {e}")
                import traceback
                traceback.print_exc()
        else:
            logger.info("\n Step 4/4: Skipping storage operation plots (all disabled in plot_config)")

        # 5. Generate comprehensive legends
        logger.info("\n Step 5/5: Generating comprehensive legends...")
        try:
            from src.utils.plotting.create_comprehensive_legend import (
                create_comprehensive_legend_wh,
                create_comprehensive_legend_ig
            )

            legends_dir = results_dir / "legends"
            legends_dir.mkdir(parents=True, exist_ok=True)

            # Create waste heat legend
            wh_legend_path = legends_dir / "comprehensive_legend_wh.html"
            create_comprehensive_legend_wh(wh_legend_path)
            logger.info(f"[SUCCESS] Waste heat legend created: {wh_legend_path}")

            # Create internal gains legend
            ig_legend_path = legends_dir / "comprehensive_legend_ig.html"
            create_comprehensive_legend_ig(ig_legend_path)
            logger.info(f"[SUCCESS] Internal gains legend created: {ig_legend_path}")

        except Exception as e:
            logger.error(f" Failed to create legends: {e}")
            import traceback
            traceback.print_exc()

        logger.info("\n" + "="*80)
        logger.info("PLOT GENERATION COMPLETED FOR HEATING SCENARIOS")
        logger.info("="*80 + "\n")



