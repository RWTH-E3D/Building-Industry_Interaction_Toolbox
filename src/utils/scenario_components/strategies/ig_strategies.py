"""Internal Gains demand response strategies.

This module implements specific DR strategies that respond to internal gains
from production equipment. Each strategy adjusts temperature setpoints based
on production activity levels.
"""

from src.utils.scenario_components.strategies.base_strategy import BaseStrategy

__author__ = "Sonja Herzogenrath"
__contact___ = "herzogenrath@e3d.rwth.aachen.de"
__copyright__ = "(c)2024-2025, E3D - Institute of Energy Efficiency and Sustainable Building, RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 3.5) for code refactoring, modularization, documentation, and best practices implementation"


class IG1Strategy(BaseStrategy):
    """IG1 Strategy: Increase heating setpoints when internal gains are present.

    This strategy raises heating setpoints by 2°C during timesteps when production
    internal gains exceed zero, allowing the building to utilize waste heat from
    production processes.
    """

    def __init__(self, internal_gains_processor):
        """Initialize IG1 strategy.

        Args:
            internal_gains_processor: InternalGainsProcessor instance with loaded data.
        """
        super().__init__("IG1")
        self.ig_processor = internal_gains_processor

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta based on internal gains presence.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: +2.0°C if internal gains > 0, otherwise 0.0°C.
        """
        gains = self.ig_processor.get_gains_at_timestep(timestep)
        return 2.0 if gains > 0 else 0.0

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Heating"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Increase heating setpoints by 2°C if internal gains production > 0"


class IG2Strategy(BaseStrategy):
    """IG2 Strategy: Increase cooling setpoints when internal gains are present.

    This strategy raises cooling setpoints by 2°C during timesteps when production
    internal gains exceed zero, reducing cooling energy consumption by allowing
    higher indoor temperatures during production periods.
    """

    def __init__(self, internal_gains_processor):
        """Initialize IG2 strategy.

        Args:
            internal_gains_processor: InternalGainsProcessor instance with loaded data.
        """
        super().__init__("IG2")
        self.ig_processor = internal_gains_processor

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta based on internal gains presence.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: +2.0°C if internal gains > 0, otherwise 0.0°C.
        """
        gains = self.ig_processor.get_gains_at_timestep(timestep)
        return 2.0 if gains > 0 else 0.0

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Cooling"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Increase cooling setpoints by 2°C if internal gains production > 0"


class IG3Strategy(BaseStrategy):
    """IG3 Strategy: Decrease heating setpoints when internal gains are present.

    This strategy lowers heating setpoints by 2°C during timesteps when production
    internal gains exceed zero, reducing heating energy consumption by utilizing
    the internal gains from production.
    """

    def __init__(self, internal_gains_processor):
        """Initialize IG3 strategy.

        Args:
            internal_gains_processor: InternalGainsProcessor instance with loaded data.
        """
        super().__init__("IG3")
        self.ig_processor = internal_gains_processor

    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta based on internal gains presence.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Not used in this strategy.

        Returns:
            float: -2.0°C if internal gains > 0, otherwise 0.0°C.
        """
        gains = self.ig_processor.get_gains_at_timestep(timestep)
        return -2.0 if gains > 0 else 0.0

    def get_schedule_type(self) -> str:
        """Return schedule type to modify."""
        return "Heating"

    def get_description(self) -> str:
        """Return strategy description."""
        return "Decrease heating setpoints by 2°C if internal gains production > 0"


def get_strategy_instance(strategy_name: str, internal_gains_processor):
    """Factory function to get strategy instance by name.

    Args:
        strategy_name (str): Name of the strategy ('IG1', 'IG2', 'IG3').
        internal_gains_processor: InternalGainsProcessor instance with loaded data.

    Returns:
        BaseStrategy: Instance of the requested strategy.

    Raises:
        ValueError: If strategy_name is not recognized.
    """
    strategies = {
        'IG1': IG1Strategy,
        'IG2': IG2Strategy,
        'IG3': IG3Strategy,
    }

    if strategy_name not in strategies:
        raise ValueError(
            f"Invalid strategy type: {strategy_name}. Must be one of {list(strategies.keys())}"
        )

    return strategies[strategy_name](internal_gains_processor)

