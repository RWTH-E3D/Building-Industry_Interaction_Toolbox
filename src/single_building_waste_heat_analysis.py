"""Run multiple demand response strategies for utilizing waste heat from sources like cooling water or exhaust gases.

This script configures DemandResponseScenarios using the modular structure,
executes several DR strategy modifications, and generates KPI tables and visualization plots.

The script automatically determines whether to use WasteHeatHeatingScenario or
WasteHeatCoolingScenario based on the configuration and enabled strategies.
"""

import logging
from pathlib import Path
from typing import Dict, List
import hydra
from omegaconf import DictConfig, OmegaConf

# Direct imports - no factory needed
from src.utils.single_building_waste_heat_heating_scenarios import WasteHeatHeatingScenario
from src.utils.single_building_waste_heat_cooling_scenarios import WasteHeatCoolingScenario

# Type alias for demand response scenario
DemandResponseScenario = WasteHeatHeatingScenario | WasteHeatCoolingScenario

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - Institute of Energy Efficiency and Sustainable Building, RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"

# Configure logging
logger = logging.getLogger(__name__)


# =====================================
# DR Strategy Definitions
# =====================================

# To disable a strategy, set "enabled": False
# To enable a strategy, set "enabled": True
# You cannot enable both heating and cooling strategies simultaneously
# Note:
# If all DR strategies are disabled (enabled=False), only the base case
# simulation is checked, and then KPI analysis and plotting are performed
# on existing results.

DR_STRATEGIES = [
    # Heating strategies
    {
        "name": "WH1_heat",
        "type": "heating",
        "description": "Increase heating setpoints by 2°C if waste heat > baseline heating demand",
        "enabled": False
    },
    {
        "name": "WH2_heat",
        "type": "heating",
        "description": "Increase heating setpoint to max +2K if waste heat > baseline heating demand, so additional energy ≤ available waste heat",
        "enabled": True
    },
    {
        "name": "WH3_heat",
        "type": "heating",
        "description": "LP-optimized waste heat utilization with thermal energy storage for heating",
        "enabled": True
    },
    {
        "name": "WH4_heat",
        "type": "heating",
        "description": "Shave weekly peaks (95%-percentile) in auxiliary heating by temporary setpoint relaxation -2K",
        "enabled": False
    },
    {
        "name": "WH5_heat",
        "type": "heating",
        "description": "Shave weekly peaks (95%-percentile) by max -2K setpoint relaxation until waste heat fully utilized",
        "enabled": True
    },
    # Cooling strategies
    {
        "name": "WH1_cool",
        "type": "cooling",
        "description": "Decrease cooling setpoints by 2°C if waste heat > baseline cooling demand",
        "enabled": False
    },
    {
        "name": "WH2_cool",
        "type": "cooling",
        "description": "Decrease cooling setpoint to max -2K if waste heat > baseline cooling demand, so additional energy ≤ available waste heat",
        "enabled": False
    },
    {
        "name": "WH3_cool",
        "type": "cooling",
        "description": "LP-optimized waste heat utilization with thermal energy storage for cooling",
        "enabled": False
    },
    {
        "name": "WH4_cool",
        "type": "cooling",
        "description": "Shave weekly peaks (95%-percentile) in auxiliary cooling by temporary setpoint relaxation +2K",
        "enabled": False
    },
    {
        "name": "WH5_cool",
        "type": "cooling",
        "description": "Shave weekly peaks (95%-percentile) by max +2K setpoint relaxation until waste heat fully utilized",
        "enabled": False
    },
]


# =====================================
# Helper Functions
# =====================================

def _determine_scenario_type(cfg: DictConfig, strategies: List[Dict]) -> str:
    """
    Determine which type of scenario to create based on configuration.

    Args:
        cfg: Hydra configuration object
        strategies: List of enabled strategies

    Returns:
        str: 'heating', 'cooling', or 'combined'
    """
    # Check configuration for waste heat data
    has_heating_data = OmegaConf.select(
        cfg,
        "single_building_waste_heat_analysis.waste_heat_potential.waste_heat_heating_csv",
        default=None
    ) is not None
    has_cooling_data = OmegaConf.select(
        cfg,
        "single_building_waste_heat_analysis.waste_heat_potential.waste_heat_cooling_csv",
        default=None
    ) is not None

    # Check which strategies are enabled
    heating_strategies = [s for s in strategies if s.get("enabled") and "heat" in s["name"]]
    cooling_strategies = [s for s in strategies if s.get("enabled") and "cool" in s["name"]]

    logger.info(f"Configuration check: heating_data={has_heating_data}, cooling_data={has_cooling_data}")
    logger.info(f"Enabled strategies: {len(heating_strategies)} heating, {len(cooling_strategies)} cooling")

    # Determine scenario type
    if heating_strategies and cooling_strategies:
        logger.info("Detected: Combined heating + cooling scenario")
        return 'combined'
    elif heating_strategies and not cooling_strategies:
        logger.info("Detected: Heating-only scenario")
        return 'heating'
    elif cooling_strategies and not heating_strategies:
        logger.info("Detected: Cooling-only scenario")
        return 'cooling'
    else:
        # No strategies enabled - analysis-only mode
        logger.info("Detected: Analysis-only mode (no DR strategies enabled)")
        logger.info("Will analyze existing simulation results only")

        # Determine which data files are available for analysis
        if has_heating_data and has_cooling_data:
            return 'combined'
        elif has_heating_data:
            return 'heating'
        elif has_cooling_data:
            return 'cooling'
        else:
            logger.error("No waste heat data configured and no strategies enabled")
            raise ValueError(
                "No scenarios enabled and no waste heat data configured. "
                "Please provide at least waste heat data OR enable DR strategies."
            )


def initialize_facility(cfg: DictConfig) -> DemandResponseScenario:
    """
    Initialize the appropriate DemandResponseScenario from configuration.

    Automatically selects HeatingWasteHeatScenario, CoolingDemandResponseScenario,
    or combined scenario based on configuration and enabled strategies.

    Args:
        cfg: Hydra configuration object

    Returns:
        DemandResponseScenario: Initialized facility object (Heating, Cooling, or Combined)
    """
    logger.info("Initializing DemandResponseScenario from configuration...")

    try:
        # Determine which type of scenario to create
        scenario_type = _determine_scenario_type(cfg, DR_STRATEGIES)

        # Check if WH3 strategies are enabled
        lp_heating_enabled = any(
            s.get("name") == "WH3_heat" and s.get("enabled", False)
            for s in DR_STRATEGIES
        )
        lp_cooling_enabled = any(
            s.get("name") == "WH3_cool" and s.get("enabled", False)
            for s in DR_STRATEGIES
        )

        logger.info(f"LP optimization: heating={'enabled' if lp_heating_enabled else 'disabled'}, "
                   f"cooling={'enabled' if lp_cooling_enabled else 'disabled'}")

        # Extract common parameters
        idf_path = cfg.single_building_waste_heat_analysis.eplus_model_files.idf_path
        epw_path = cfg.single_building_waste_heat_analysis.eplus_model_files.epw_path
        idd_path = cfg.single_building_waste_heat_analysis.eplus_model_files.idd_path
        assignment_csv = cfg.single_building_waste_heat_analysis.eplus_model_files.assignment_csv
        target_zone = OmegaConf.select(cfg, "single_building_waste_heat_analysis.target_zone", default=None)

        # Create scenario based on type
        if scenario_type == 'heating':
            logger.info("Creating WasteHeatHeatingScenario...")
            facility = WasteHeatHeatingScenario(
                idf_path=idf_path,
                epw_path=epw_path,
                idd_path=idd_path,
                assignment_csv=assignment_csv,
                waste_heat_heating_csv=OmegaConf.select(
                    cfg,
                    "single_building_waste_heat_analysis.waste_heat_potential.waste_heat_heating_csv",
                    default=None
                ),
                target_zone=target_zone,
                tes_heating_params=OmegaConf.select(
                    cfg,
                    "single_building_waste_heat_analysis.thermal_energy_storage.heating",
                    default=None
                ),
                lp_heating_enabled=lp_heating_enabled
            )
            logger.info(f"✓ WasteHeatHeatingScenario created: {facility.idf_name}")

        elif scenario_type == 'cooling':
            logger.info("Creating WasteHeatCoolingScenario...")
            facility = WasteHeatCoolingScenario(
                idf_path=idf_path,
                epw_path=epw_path,
                idd_path=idd_path,
                assignment_csv=assignment_csv,
                waste_heat_cooling_csv=OmegaConf.select(
                    cfg,
                    "single_building_waste_heat_analysis.waste_heat_potential.waste_heat_cooling_csv",
                    default=None
                ),
                target_zone=target_zone,
                tes_cooling_params=OmegaConf.select(
                    cfg,
                    "single_building_waste_heat_analysis.thermal_energy_storage.cooling",
                    default=None
                ),
                lp_cooling_enabled=lp_cooling_enabled,
                alpha_th_to_cool=OmegaConf.select(
                    cfg,
                    "single_building_waste_heat_analysis.waste_heat_potential.alpha_th_to_cool",
                    default=0.7
                )
            )
            logger.info(f"✓ WasteHeatCoolingScenario created: {facility.idf_name}")

        else:  # combined
            logger.error("Combined scenarios are not supported")
            raise NotImplementedError(
                "Combined heating+cooling scenarios are not supported. "
                "Please run heating and cooling scenarios separately."
            )

        # Log available strategies
        if hasattr(facility, 'get_available_strategies'):
            available = facility.get_available_strategies()
            logger.info(f"Available strategies: {', '.join(available)}")

        return facility

    except Exception as e:
        logger.error(f"Failed to initialize facility: {e}")
        raise


def check_and_run_base_simulation(facility: DemandResponseScenario) -> None:
    """
    Check if base case simulation exists, run if necessary.

    Args:
        facility: DemandResponseScenario object
    """
    base_output_path = Path(f"../models/single_building_scenario_storage/eplus_output_files/{facility.idf_name}/eplustbl.htm")

    if base_output_path.exists():
        logger.info(f"Base case simulation already exists: {base_output_path}")
        logger.info("Skipping base case simulation")
    else:
        logger.info(f"Base case simulation not found: {base_output_path}")
        logger.info("Running base case simulation...")
        try:
            facility.run_base_simulation()
            logger.info("Base case simulation completed successfully")
        except Exception as e:
            logger.error(f"Base case simulation failed: {e}")
            raise


def run_dr_strategies(facility: DemandResponseScenario, strategies: List[Dict]) -> None:
    """
    Execute all enabled DR strategies sequentially.

    Args:
        facility: DemandResponseScenario object
        strategies: List of strategy dictionaries with name, type, description, and enabled flag
    """
    # Filter only enabled strategies
    enabled_strategies = [s for s in strategies if s.get("enabled", True)]
    disabled_strategies = [s for s in strategies if not s.get("enabled", True)]

    logger.info(f"Total strategies: {len(strategies)}")
    logger.info(f"Enabled strategies: {len(enabled_strategies)}")
    logger.info(f"Disabled strategies: {len(disabled_strategies)}")

    if disabled_strategies:
        disabled_names = [s["name"] for s in disabled_strategies]
        logger.info(f"Skipping disabled strategies: {', '.join(disabled_names)}")

    if not enabled_strategies:
        logger.warning("No strategies enabled - skipping DR strategy execution")
        return

    logger.info(f"Starting execution of {len(enabled_strategies)} enabled DR strategies...")

    # List all enabled strategies
    logger.info("Enabled strategies to execute:")
    for i, strategy in enumerate(enabled_strategies, 1):
        logger.info(f"  [{i}] {strategy['name']} - {strategy['description']}")

    successful = 0
    failed = 0
    skipped = 0

    for i, strategy in enumerate(enabled_strategies, 1):
        strategy_name = strategy["name"]
        strategy_type = strategy["type"]
        description = strategy["description"]

        logger.info("")
        logger.info("="*80)
        logger.info(f"[{i}/{len(enabled_strategies)}] Executing strategy: {strategy_name}")
        logger.info("="*80)
        logger.info(f"Type: {strategy_type}")
        logger.info(f"Description: {description}")

        # Skip WH3 strategies - they use LP optimization on base case data, no new simulation needed
        if "WH3" in strategy_name:
            logger.info(f"→ Skipping simulation for '{strategy_name}' - LP optimization uses base case results")
            logger.info(f"  (KPIs will be calculated during kpi_table_setup)")
            skipped += 1
            successful += 1
            continue

        try:
            logger.info(f"→ Step 1: Modifying IDF for strategy '{strategy_name}'...")
            modified_idf = facility.modify_strategy(strategy_name)
            logger.info(f"  ✓ IDF modified: {modified_idf}")

            logger.info(f"→ Step 2: Running simulation for strategy '{strategy_name}'...")
            facility.run_modified_simulation(modified_idf)
            logger.info(f"  ✓ Simulation completed successfully")

            logger.info(f"✓ Successfully completed strategy '{strategy_name}'")
            successful += 1

        except Exception as e:
            logger.error(f"✗ Failed to execute strategy '{strategy_name}': {e}")
            logger.error(f"  Error type: {type(e).__name__}")
            import traceback
            logger.error(f"  Traceback: {traceback.format_exc()}")
            failed += 1
            # Continue with next strategy instead of failing completely
            continue

    logger.info("")
    logger.info("="*80)
    logger.info("DR STRATEGIES EXECUTION SUMMARY")
    logger.info("="*80)
    logger.info(f"Total: {len(enabled_strategies)} strategies")
    logger.info(f"  ✓ Successful: {successful} ({successful-skipped} simulations + {skipped} LP)")
    logger.info(f"  ✗ Failed: {failed}")
    logger.info("="*80)

    if failed > 0:
        logger.warning(f"⚠ {failed} strategies failed - check logs above for details")


def generate_kpi_analysis(facility: DemandResponseScenario) -> None:
    """
    Generate KPI tables and percentage changes analysis.

    IMPORTANT: For heating scenarios, run_lp_optimization() must be called
    BEFORE this function if LP optimization is enabled.

    Args:
        facility: DemandResponseScenario object
    """
    logger.info("Generating KPI and percentage changes tables...")

    try:
        kpi_tables = facility.kpi_table_setup()
        facility.process_kpi_changes(kpi_tables)
        logger.info("KPI analysis completed successfully")

    except Exception as e:
        logger.error(f"Failed to generate KPI analysis: {e}")
        raise


def run_lp_optimization(facility: DemandResponseScenario) -> None:
    """
    Run LP optimization for WH3 scenarios (if enabled).

    This step runs the Linear Programming optimization for thermal energy
    storage scenarios. It must be called AFTER the base simulation and
    BEFORE the KPI analysis.

    Supports both heating and cooling scenarios:
    - WasteHeatHeatingScenario: WH3_heat (thermal storage for heating)
    - WasteHeatCoolingScenario: WH3_cool (thermal storage for cooling)

    Args:
        facility: DemandResponseScenario object
    """
    from src.utils.single_building_waste_heat_heating_scenarios import WasteHeatHeatingScenario
    from src.utils.single_building_waste_heat_cooling_scenarios import WasteHeatCoolingScenario

    if isinstance(facility, WasteHeatHeatingScenario):
        logger.info("Running LP optimization for heating scenarios...")

        try:
            facility.run_lp_optimization()
            logger.info("LP optimization (heating) completed successfully")

        except Exception as e:
            logger.error(f"Failed to run LP optimization (heating): {e}")
            raise

    elif isinstance(facility, WasteHeatCoolingScenario):
        logger.info("Running LP optimization for cooling scenarios...")

        try:
            facility.run_lp_optimization()
            logger.info("LP optimization (cooling) completed successfully")

        except Exception as e:
            logger.error(f"Failed to run LP optimization (cooling): {e}")
            raise
    else:
        logger.info("Skipping LP optimization - not a waste heat scenario")


def generate_visualization_plots(facility: DemandResponseScenario) -> None:
    """
    Generate all visualization plots for waste heat analysis scenarios.

    Note: Plots are only generated for heating scenarios, not cooling scenarios.

    Args:
        facility: DemandResponseScenario object
    """
    # Check if this is a heating scenario
    from src.utils.single_building_waste_heat_heating_scenarios import WasteHeatHeatingScenario

    if isinstance(facility, WasteHeatHeatingScenario):
        logger.info("Generating visualization plots for heating scenarios...")

        try:
            facility.generate_all_plots()
            logger.info("All visualization plots generated successfully")

        except Exception as e:
            logger.error(f"Failed to generate visualization plots: {e}")
            raise
    else:
        logger.info("Skipping plot generation - plots are only generated for heating scenarios")


# =====================================
# Main Execution
# =====================================


def run_analysis_only_mode(cfg: DictConfig) -> None:
    """
    Run analysis-only mode: Generate KPI tables and plots from existing results.

    This mode is used when all DR strategies are disabled. It directly calls
    the KPI and plotting functions from WasteHeatHeatingScenario without
    creating a facility object or running simulations.

    Args:
        cfg: Hydra configuration object
    """
    logger.info("="*80)
    logger.info("ANALYSIS-ONLY MODE")
    logger.info("="*80)
    logger.info("Generating KPI tables and plots from existing simulation results...")
    logger.info("No new simulations will be run.")

    try:
        # Import the scenario class to use its methods
        from src.utils.single_building_waste_heat_heating_scenarios import WasteHeatHeatingScenario
        import os
        from pathlib import Path

        # Extract necessary parameters
        idf_path = cfg.single_building_waste_heat_analysis.eplus_model_files.idf_path
        idf_name = Path(idf_path).stem

        # Create a minimal scenario instance just for using its methods
        logger.info(f"\n[STEP 1/2] Setting up analysis for: {idf_name}")

        facility = WasteHeatHeatingScenario(
            idf_path=idf_path,
            epw_path=cfg.single_building_waste_heat_analysis.eplus_model_files.epw_path,
            idd_path=cfg.single_building_waste_heat_analysis.eplus_model_files.idd_path,
            assignment_csv=cfg.single_building_waste_heat_analysis.eplus_model_files.assignment_csv,
            waste_heat_heating_csv=OmegaConf.select(
                cfg,
                "single_building_waste_heat_analysis.waste_heat_potential.waste_heat_heating_csv",
                default=None
            ),
            target_zone=OmegaConf.select(cfg, "single_building_waste_heat_analysis.target_zone", default=None),
            tes_heating_params=OmegaConf.select(
                cfg,
                "single_building_waste_heat_analysis.thermal_energy_storage.heating",
                default=None
            ),
            lp_heating_enabled=False  # No LP optimization in analysis-only mode
        )

        logger.info("✓ Analysis environment initialized")

        # Step 1: Generate KPI tables from existing results
        logger.info("\n[STEP 1/2] Generating KPI tables from existing results...")
        kpi_csv = facility.kpi_table_setup()

        if kpi_csv and os.path.exists(kpi_csv):
            logger.info(f"✓ KPI table generated: {kpi_csv}")

            # Generate percentage changes
            facility.process_kpi_changes(kpi_csv)
            logger.info("✓ KPI percentage changes calculated")
        else:
            logger.warning("⚠ No KPI results generated - check if simulation results exist")

        # Step 2: Generate plots
        logger.info("\n[STEP 2/2] Generating visualization plots...")
        facility.generate_all_plots()
        logger.info("✓ Plots generated")

        logger.info("\n" + "="*80)
        logger.info("ANALYSIS-ONLY MODE COMPLETED SUCCESSFULLY")
        logger.info("="*80)

    except Exception as e:
        logger.error("\n" + "="*80)
        logger.error(f"ANALYSIS-ONLY MODE FAILED: {e}")
        logger.error("="*80)
        import traceback
        traceback.print_exc()
        raise


@hydra.main(config_path="../configs", config_name="main", version_base=None)
def main(cfg: DictConfig) -> None:
    """
    Main entry point for waste heat demand response analysis.

    Workflow:
        - If DR strategies enabled: Full simulation workflow
        - If all DR strategies disabled: Analysis-only mode (KPI + Plots only)

    Args:
        cfg: Hydra configuration object
    """
    logger.info("="*80)
    logger.info("WASTE HEAT DEMAND RESPONSE ANALYSIS")
    logger.info("="*80)

    try:
        # Check if any DR strategy is enabled
        any_strategy_enabled = any(s.get("enabled", True) for s in DR_STRATEGIES)

        if not any_strategy_enabled:
            logger.info("\n" + "⚠"*40)
            logger.info("ALL DR STRATEGIES ARE DISABLED")
            logger.info("Activating: ANALYSIS-ONLY MODE")
            logger.info("No simulations will be run - only KPI tables and plots")
            logger.info("⚠"*40 + "\n")

            # Run analysis-only mode
            run_analysis_only_mode(cfg)
            return  # Exit after analysis-only mode

        # Normal mode: DR strategies enabled
        logger.info("\nMode: FULL SIMULATION & ANALYSIS")
        logger.info(f"Enabled strategies: {sum(1 for s in DR_STRATEGIES if s.get('enabled', True))}")

        # Step 1: Initialize facility
        logger.info("\n[STEP 1/6] Initializing facility...")
        facility = initialize_facility(cfg)

        # Step 2: Run base case simulation
        logger.info("\n[STEP 2/6] Checking base case simulation...")
        check_and_run_base_simulation(facility)

        # Step 3: Execute DR strategies
        logger.info("\n[STEP 3/6] Executing DR strategies...")
        run_dr_strategies(facility, DR_STRATEGIES)

        # Step 3.5: Run LP optimization (WH3 scenarios)
        logger.info("\n[STEP 3.5/6] Running LP optimization...")
        run_lp_optimization(facility)

        # Step 4: Generate KPI analysis
        logger.info("\n[STEP 4/6] Generating KPI analysis...")
        generate_kpi_analysis(facility)

        # Step 5: Create visualization plots
        logger.info("\n[STEP 5/6] Creating visualization plots...")
        generate_visualization_plots(facility)

        logger.info("\n" + "="*80)
        logger.info("ANALYSIS COMPLETED SUCCESSFULLY")
        logger.info("="*80)

    except Exception as e:
        logger.error("\n" + "="*80)
        logger.error(f"ANALYSIS FAILED: {e}")
        logger.error("="*80)
        raise


if __name__ == "__main__":
    main()
