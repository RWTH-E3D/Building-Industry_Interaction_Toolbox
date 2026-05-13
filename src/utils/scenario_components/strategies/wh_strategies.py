"""Waste Heat demand response strategies.

This module implements specific DR strategies that respond to waste heat availability
from industrial processes. Each strategy adjusts temperature setpoints based on
waste heat levels and building energy demands.
"""

import os
import logging

import pandas as pd
from src.utils.scenario_components.strategies.base_strategy import BaseStrategy
from src.utils.data_handling._unit_converter import _convert_j_to_kwh
from src.utils.scenario_components import (
    calculate_weekly_peak_mask,
    estimate_load_coefficient,
    save_peak_analysis
)

logger = logging.getLogger(__name__)

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"

class WH1HeatStrategy(BaseStrategy):
    """WH1_heat Strategy: Increase heating setpoints when waste heat exceeds demand.

    This strategy raises heating setpoints by 2°C during timesteps when waste heat
    availability exceeds the base heating demand, reducing auxiliary heating needs.
    """

    def __init__(self, waste_heat_processor, base_heating_series):
        """Initialize WH1_heat strategy.

        Args:
            waste_heat_processor: WasteHeatProcessor instance with loaded heating data.
            base_heating_series: pd.Series with base case heating demand [kWh].
        """
        super().__init__("WH1_heat")
        self.wh_processor = waste_heat_processor
        self.base_heating_series = base_heating_series

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta based on waste heat vs. heating demand.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: +2.0°C if waste heat > heating demand, otherwise 0.0°C.
        """
        waste_heat = self.wh_processor.get_waste_heat_at_timestep(timestep, 'heating')
        base_heating = self.base_heating_series.iloc[timestep]

        return 2.0 if waste_heat > base_heating else 0.0

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Heating"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Increase heating setpoints by 2°C if waste heat > heating demand"


class WH2HeatStrategy(BaseStrategy):
    """WH2_heat Strategy: Variable heating setpoint increase based on HLC.

    This strategy calculates variable setpoint adjustments using the Heating Load
    Coefficient (HLC), providing more granular control than fixed adjustments.
    """

    def __init__(self, waste_heat_processor, base_heating_series, hlc):
        """Initialize WH2_heat strategy.

        Args:
            waste_heat_processor: WasteHeatProcessor instance with loaded heating data.
            base_heating_series: pd.Series with base case heating demand [kWh].
            hlc (float): Heating Load Coefficient [kWh/K].
        """
        super().__init__("WH2_heat")
        self.wh_processor = waste_heat_processor
        self.base_heating_series = base_heating_series
        self.hlc = hlc

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate variable temperature delta using HLC.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: Temperature change in °C, limited to [0, 2].
        """
        waste_heat = self.wh_processor.get_waste_heat_at_timestep(timestep, 'heating')
        base_heating = self.base_heating_series.iloc[timestep]

        if waste_heat <= base_heating or not self.hlc:
            return 0.0

        # Calculate deltaT based on HLC, limit to [0, 2]
        delta_t = (waste_heat - base_heating) / self.hlc
        return float(min(max(delta_t, 0), 2))

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Heating"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Variable heating setpoint increase based on HLC (0-2°C)"


class WH4HeatStrategy(BaseStrategy):
    """WH4_heat Strategy: Decrease heating setpoints during weekly peaks.

    This strategy reduces heating setpoints by 2°C during weekly peak demand periods,
    enabling peak shaving and demand charge reduction.
    """

    def __init__(self, weekly_peak_mask):
        """Initialize WH4_heat strategy.

        Args:
            weekly_peak_mask: pd.Series boolean mask indicating weekly peak timesteps.
        """
        super().__init__("WH4_heat")
        self.weekly_peak_mask = weekly_peak_mask

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta for peak shaving.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: -2.0°C during peaks, otherwise 0.0°C.
        """
        is_peak = self.weekly_peak_mask.iloc[timestep]
        return -2.0 if is_peak else 0.0

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Heating"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Decrease heating setpoints by 2°C during weekly peaks"


class WH5HeatStrategy(BaseStrategy):
    """WH5_heat Strategy: Variable heating decrease during peaks based on HLC.

    Combines peak shaving with HLC-based variable adjustments for optimized
    demand reduction during peak periods.
    """

    def __init__(self, waste_heat_processor, base_heating_series, hlc, weekly_peak_mask):
        """Initialize WH5_heat strategy.

        Args:
            waste_heat_processor: WasteHeatProcessor instance with loaded heating data.
            base_heating_series: pd.Series with base case heating demand [kWh].
            hlc (float): Heating Load Coefficient [kWh/K].
            weekly_peak_mask: pd.Series boolean mask indicating weekly peak timesteps.
        """
        super().__init__("WH5_heat")
        self.wh_processor = waste_heat_processor
        self.base_heating_series = base_heating_series
        self.hlc = hlc
        self.weekly_peak_mask = weekly_peak_mask

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate variable temperature delta during peaks.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: Temperature change in °C (negative), limited to [-2, 0].
        """
        is_peak = self.weekly_peak_mask.iloc[timestep]

        if not is_peak:
            return 0.0

        waste_heat = self.wh_processor.get_waste_heat_at_timestep(timestep, 'heating')
        base_heating = self.base_heating_series.iloc[timestep]

        if waste_heat >= base_heating or not self.hlc:
            return 0.0

        # Calculate negative deltaT, limit to [-2, 0]
        delta_t = (base_heating - waste_heat) / self.hlc
        return -float(min(max(delta_t, 0), 2))

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Heating"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Variable heating decrease (0-2°C) during weekly peaks based on HLC"


class WH1CoolStrategy(BaseStrategy):
    """WH1_cool Strategy: Decrease cooling setpoints when waste heat exceeds demand.

    This strategy lowers cooling setpoints by 2°C when waste heat availability
    exceeds cooling demand, enabling free cooling from waste heat.
    """

    def __init__(self, waste_heat_processor, base_cooling_series):
        """Initialize WH1_cool strategy.

        Args:
            waste_heat_processor: WasteHeatProcessor instance with loaded cooling data.
            base_cooling_series: pd.Series with base case cooling demand [kWh].
        """
        super().__init__("WH1_cool")
        self.wh_processor = waste_heat_processor
        self.base_cooling_series = base_cooling_series

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta based on waste heat vs. cooling demand.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: -2.0°C if waste heat > cooling demand, otherwise 0.0°C.
        """
        waste_heat = self.wh_processor.get_waste_heat_at_timestep(timestep, 'cooling')
        base_cooling = self.base_cooling_series.iloc[timestep]

        return -2.0 if waste_heat > base_cooling else 0.0

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Cooling"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Decrease cooling setpoints by 2°C if waste heat > cooling demand"


class WH2CoolStrategy(BaseStrategy):
    """WH2_cool Strategy: Variable cooling setpoint decrease based on CLC.

    Uses Cooling Load Coefficient (CLC) for granular cooling setpoint adjustments
    based on waste heat availability.
    """

    def __init__(self, waste_heat_processor, base_cooling_series, clc):
        """Initialize WH2_cool strategy.

        Args:
            waste_heat_processor: WasteHeatProcessor instance with loaded cooling data.
            base_cooling_series: pd.Series with base case cooling demand [kWh].
            clc (float): Cooling Load Coefficient [kWh/K].
        """
        super().__init__("WH2_cool")
        self.wh_processor = waste_heat_processor
        self.base_cooling_series = base_cooling_series
        self.clc = clc

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate variable temperature delta using CLC.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: Temperature change in °C (negative), limited to [-2, 0].
        """
        waste_heat = self.wh_processor.get_waste_heat_at_timestep(timestep, 'cooling')
        base_cooling = self.base_cooling_series.iloc[timestep]

        if waste_heat <= base_cooling or not self.clc:
            return 0.0

        # Calculate negative deltaT, limit to [-2, 0]
        delta_t = (waste_heat - base_cooling) / self.clc
        return -float(min(max(delta_t, 0), 2))

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Cooling"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Variable cooling setpoint decrease based on CLC (0-2°C)"


class WH4CoolStrategy(BaseStrategy):
    """WH4_cool Strategy: Increase cooling setpoints during weekly peaks.

    Raises cooling setpoints by 2°C during peak demand periods to reduce
    peak cooling loads and associated costs.
    """

    def __init__(self, weekly_peak_mask):
        """Initialize WH4_cool strategy.

        Args:
            weekly_peak_mask: pd.Series boolean mask indicating weekly peak timesteps.
        """
        super().__init__("WH4_cool")
        self.weekly_peak_mask = weekly_peak_mask

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta for peak shaving.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: +2.0°C during peaks, otherwise 0.0°C.
        """
        is_peak = self.weekly_peak_mask.iloc[timestep]
        return 2.0 if is_peak else 0.0

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Cooling"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Increase cooling setpoints by 2°C during weekly peaks"


class WH5CoolStrategy(BaseStrategy):
    """WH5_cool Strategy: Variable cooling increase during peaks based on CLC.

    Combines peak shaving with CLC-based variable adjustments for optimized
    cooling demand reduction during peak periods.
    """

    def __init__(self, waste_heat_processor, base_cooling_series, clc, weekly_peak_mask):
        """Initialize WH5_cool strategy.

        Args:
            waste_heat_processor: WasteHeatProcessor instance with loaded cooling data.
            base_cooling_series: pd.Series with base case cooling demand [kWh].
            clc (float): Cooling Load Coefficient [kWh/K].
            weekly_peak_mask: pd.Series boolean mask indicating weekly peak timesteps.
        """
        super().__init__("WH5_cool")
        self.wh_processor = waste_heat_processor
        self.base_cooling_series = base_cooling_series
        self.clc = clc
        self.weekly_peak_mask = weekly_peak_mask

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate variable temperature delta during peaks.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: Temperature change in °C (positive), limited to [0, 2].
        """
        is_peak = self.weekly_peak_mask.iloc[timestep]

        if not is_peak:
            return 0.0

        waste_heat = self.wh_processor.get_waste_heat_at_timestep(timestep, 'cooling')
        base_cooling = self.base_cooling_series.iloc[timestep]

        if waste_heat >= base_cooling or not self.clc:
            return 0.0

        # Calculate positive deltaT, limit to [0, 2]
        delta_t = (base_cooling - waste_heat) / self.clc
        return float(min(max(delta_t, 0), 2))

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Cooling"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Variable cooling increase (0-2°C) during weekly peaks based on CLC"


class HLCCalibrationStrategy(BaseStrategy):
    """hlc_heat Strategy: Constant +1K heating setpoint for HLC calibration."""

    def __init__(self):
        super().__init__("hlc_heat")

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        return 1.0

    def get_schedule_type(self) -> str:
        return "Heating"

    def get_description(self) -> str:
        return "Constant +1K heating setpoint for HLC calibration"


class CLCCalibrationStrategy(BaseStrategy):
    """clc_cool Strategy: Constant -1K cooling setpoint for CLC calibration."""

    def __init__(self):
        super().__init__("clc_cool")

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        return -1.0

    def get_schedule_type(self) -> str:
        return "Cooling"

    def get_description(self) -> str:
        return "Constant -1K cooling setpoint for CLC calibration"


def get_strategy_instance(strategy_name: str, **kwargs):
    """Factory function to get waste heat strategy instance by name.

    Args:
        strategy_name (str): Name of the strategy (e.g., 'WH1_heat', 'WH2_cool').
        **kwargs: Strategy-specific parameters:
            - waste_heat_processor: WasteHeatProcessor instance
            - base_heating_series: pd.Series for heating strategies
            - base_cooling_series: pd.Series for cooling strategies
            - hlc: float for HLC-based heating strategies (or use load_coefficient)
            - clc: float for CLC-based cooling strategies (or use load_coefficient)
            - load_coefficient: float - automatically mapped to hlc or clc based on strategy type
            - weekly_peak_mask: pd.Series for peak shaving strategies

    Returns:
        BaseStrategy: Instance of the requested strategy.

    Raises:
        ValueError: If strategy_name is not recognized or required kwargs missing.
    """
    strategies = {
        'hlc_heat': (HLCCalibrationStrategy, []),
        'WH1_heat': (WH1HeatStrategy, ['waste_heat_processor', 'base_heating_series']),
        'WH2_heat': (WH2HeatStrategy, ['waste_heat_processor', 'base_heating_series', 'hlc']),
        'WH4_heat': (WH4HeatStrategy, ['weekly_peak_mask']),
        'WH5_heat': (WH5HeatStrategy, ['waste_heat_processor', 'base_heating_series', 'hlc', 'weekly_peak_mask']),
        'clc_cool': (CLCCalibrationStrategy, []),
        'WH1_cool': (WH1CoolStrategy, ['waste_heat_processor', 'base_cooling_series']),
        'WH2_cool': (WH2CoolStrategy, ['waste_heat_processor', 'base_cooling_series', 'clc']),
        'WH4_cool': (WH4CoolStrategy, ['weekly_peak_mask']),
        'WH5_cool': (WH5CoolStrategy, ['waste_heat_processor', 'base_cooling_series', 'clc', 'weekly_peak_mask']),
    }

    if strategy_name not in strategies:
        raise ValueError(
            f"Invalid strategy type: {strategy_name}. Must be one of {list(strategies.keys())}"
        )

    strategy_class, required_params = strategies[strategy_name]

    # Map load_coefficient to clc or hlc based on strategy type
    if 'load_coefficient' in kwargs:
        if 'cool' in strategy_name.lower() and 'clc' in required_params:
            kwargs['clc'] = kwargs['load_coefficient']
        elif 'heat' in strategy_name.lower() and 'hlc' in required_params:
            kwargs['hlc'] = kwargs['load_coefficient']

    # Check required parameters
    missing_params = [p for p in required_params if p not in kwargs]
    if missing_params:
        raise ValueError(
            f"Missing required parameters for {strategy_name}: {missing_params}"
        )

    # Extract only the required parameters
    strategy_kwargs = {k: kwargs[k] for k in required_params}

    return strategy_class(**strategy_kwargs)


# ============================================================================
# Helper Functions for Waste Heat Strategies
# ============================================================================

def load_base_heating_demand(idf_name: str) -> pd.Series:
    """Load base heating demand from simulation results.

    Args:
        idf_name: Name of the IDF model

    Returns:
        pd.Series: Base case heating demand [kWh]

    Raises:
        KeyError: If heating column not found in simulation output
    """
    base_output = f"../models/single_building_scenario_storage/eplus_output_files/{idf_name}/eplusout.csv"
    df = pd.read_csv(base_output)

    heating_col = "DistrictHeatingWater:Facility [J](Hourly)"
    if heating_col not in df.columns:
        raise KeyError(f"Column {heating_col} not found in base simulation output")

    heating_series = _convert_j_to_kwh(df[[heating_col]].copy()).iloc[:, 0]
    return heating_series


def calculate_heating_peaks(
    idf_name: str,
    base_heating_series: pd.Series,
    waste_heat_processor,
    strategy_type: str
) -> pd.Series:
    """Calculate weekly heating peaks for WH4/WH5 strategies.

    Args:
        idf_name: Name of the IDF model
        base_heating_series: Base case heating demand
        waste_heat_processor: WasteHeatProcessor instance with loaded heating data
        strategy_type: Name of the strategy (e.g., 'WH5_heat')

    Returns:
        pd.Series: Boolean mask indicating weekly peak timesteps
    """
    # Ensure waste heat data is loaded
    if waste_heat_processor.waste_heat_heating_df is None:
        waste_heat_processor.load_waste_heat_data('heating')

    waste_heat_series = waste_heat_processor.waste_heat_heating_df['Waste Heat [kWh]']

    weekly_peak_mask, clip_levels = calculate_weekly_peak_mask(
        base_heating_series, waste_heat_series
    )

    # Save peak analysis with correct strategy name
    aux_energy = (base_heating_series - waste_heat_series).clip(lower=0)
    base_df = pd.read_csv(
        f"../models/single_building_scenario_storage/eplus_output_files/{idf_name}/eplusout.csv"
    )

    save_peak_analysis(
        idf_name, strategy_type,
        base_df["Date/Time"],
        waste_heat_series, base_heating_series, aux_energy,
        clip_levels, weekly_peak_mask
    )

    return weekly_peak_mask


def estimate_hlc(
    idf_name: str,
    base_heating_series: pd.Series,
    modify_strategy_func,
    run_simulation_func
) -> float:
    """Estimate Heating Load Coefficient from calibration run.

    Args:
        idf_name: Name of the IDF model
        base_heating_series: Base case heating demand [kWh]
        modify_strategy_func: Function to modify IDF for hlc_heat strategy
        run_simulation_func: Function to run modified simulation

    Returns:
        float: Heating Load Coefficient [kWh/K]
    """
    # Ensure hlc_heat simulation exists
    hlc_output = f"../models/single_building_scenario_storage/eplus_output_files/{idf_name}_hlc_heat/eplusout.csv"

    if not os.path.exists(hlc_output):
        logger.info(" Running hlc_heat calibration simulation...")
        hlc_idf = modify_strategy_func('hlc_heat')
        run_simulation_func(hlc_idf)

    # Load +1K heating demand
    hlc_df = pd.read_csv(hlc_output)
    heating_col = "DistrictHeatingWater:Facility [J](Hourly)"
    plus1k_series = _convert_j_to_kwh(hlc_df[[heating_col]].copy()).iloc[:, 0]

    # Estimate HLC
    hlc = estimate_load_coefficient(base_heating_series, plus1k_series)
    logger.info(f" Estimated HLC: {hlc:.3f} kWh/K")

    return hlc


def load_base_cooling_demand(idf_name: str) -> pd.Series:
    """Load base cooling demand from simulation results.

    Args:
        idf_name: Name of the IDF model

    Returns:
        pd.Series: Base case cooling demand [kWh]

    Raises:
        KeyError: If cooling column not found in simulation output
    """
    base_output = f"../models/single_building_scenario_storage/eplus_output_files/{idf_name}/eplusout.csv"
    df = pd.read_csv(base_output)

    cooling_col = "DistrictCooling:Facility [J](Hourly)"
    if cooling_col not in df.columns:
        raise KeyError(f"Column {cooling_col} not found in base simulation output")

    cooling_series = _convert_j_to_kwh(df[[cooling_col]].copy()).iloc[:, 0]
    return cooling_series


def calculate_cooling_peaks(
    idf_name: str,
    base_cooling_series: pd.Series,
    waste_heat_processor,
    strategy_type: str
) -> pd.Series:
    """Calculate weekly cooling peaks for WH4/WH5 strategies.

    Args:
        idf_name: Name of the IDF model
        base_cooling_series: Base case cooling demand
        waste_heat_processor: WasteHeatProcessor instance with loaded cooling data
        strategy_type: Name of the strategy (e.g., 'WH5_cool')

    Returns:
        pd.Series: Boolean mask indicating weekly peak timesteps
    """
    # Ensure waste heat data is loaded
    if waste_heat_processor.waste_heat_cooling_df is None:
        waste_heat_processor.load_waste_heat_data('cooling')

    waste_heat_series = waste_heat_processor.waste_heat_cooling_df['Waste Heat [kWh]']

    weekly_peak_mask, clip_levels = calculate_weekly_peak_mask(
        base_cooling_series, waste_heat_series
    )

    # Save peak analysis with correct strategy name
    aux_energy = (base_cooling_series - waste_heat_series).clip(lower=0)
    base_df = pd.read_csv(
        f"../models/single_building_scenario_storage/eplus_output_files/{idf_name}/eplusout.csv"
    )

    save_peak_analysis(
        idf_name, strategy_type,
        base_df["Date/Time"],
        waste_heat_series, base_cooling_series, aux_energy,
        clip_levels, weekly_peak_mask
    )

    return weekly_peak_mask


def estimate_clc(
    idf_name: str,
    base_cooling_series: pd.Series,
    modify_strategy_func,
    run_simulation_func
) -> float:
    """Estimate Cooling Load Coefficient from calibration run.

    Args:
        idf_name: Name of the IDF model
        base_cooling_series: Base case cooling demand [kWh]
        modify_strategy_func: Function to modify IDF for clc_cool strategy
        run_simulation_func: Function to run modified simulation

    Returns:
        float: Cooling Load Coefficient [kWh/K]
    """
    # Ensure clc_cool simulation exists
    clc_output = f"../models/single_building_scenario_storage/eplus_output_files/{idf_name}_clc_cool/eplusout.csv"

    if not os.path.exists(clc_output):
        logger.info(" Running clc_cool calibration simulation...")
        clc_idf = modify_strategy_func('clc_cool')
        run_simulation_func(clc_idf)

    # Load -1K cooling demand
    clc_df = pd.read_csv(clc_output)
    cooling_col = "DistrictCooling:Facility [J](Hourly)"
    minus1k_series = _convert_j_to_kwh(clc_df[[cooling_col]].copy()).iloc[:, 0]

    # Estimate CLC
    clc = estimate_load_coefficient(base_cooling_series, minus1k_series)
    logger.info(f" Estimated CLC: {clc:.3f} kWh/K")

    return clc


