"""Base class for all demand response strategies.

This module defines the abstract interface that all DR strategies must implement,
ensuring consistent behavior across different strategy types.
"""

from abc import ABC, abstractmethod

__author__ = "Sonja Herzogenrath"
__contact__ = "herzogenrath@e3d.rwth-aachen.de"
__copyright__ = "(c)2024-2025, E3D - RWTH Aachen University"
__version__ = "0.2"
__ai_assistance__ = "Developed with assistance from GitHub Copilot (AI model: Claude Sonnet 4.5) for code refactoring, modularization, documentation, and best practices implementation"



class BaseStrategy(ABC):
    """Abstract base class for all demand response strategies.

    Each strategy must implement methods to:
    - Calculate temperature deltas based on strategy logic
    - Specify which schedule type (heating/cooling) to modify
    - Provide a description of the strategy

    Attributes:
        name (str): Unique identifier for the strategy (e.g., 'IG1', 'WH1_heat').
    """

    def __init__(self, name: str):
        """Initialize the base strategy.

        Args:
            name (str): Unique identifier for the strategy.
        """
        self.name = name

    @abstractmethod
    def calculate_delta_t(self, zone_name: str, data, timestep: int, **kwargs) -> float:
        """Calculate temperature delta for a given timestep.

        Args:
            zone_name (str): Name of the zone being modified.
            data (pd.DataFrame): Current setpoint data for the zone.
            timestep (int): Current timestep index (0-based).
            **kwargs: Additional parameters specific to the strategy.

        Returns:
            float: Temperature change in degrees Celsius (positive or negative).
        """
        pass

    @abstractmethod
    def get_schedule_type(self) -> str:
        """Return which schedule type to modify.

        Returns:
            str: Either 'Heating' or 'Cooling'.
        """
        pass

    @abstractmethod
    def get_description(self) -> str:
        """Return a human-readable description of the strategy.

        Returns:
            str: Description of what the strategy does.
        """
        pass

    def __str__(self) -> str:
        """String representation of the strategy."""
        return f"{self.name}: {self.get_description()}"

    def __repr__(self) -> str:
        """Detailed representation of the strategy."""
        return f"{self.__class__.__name__}(name='{self.name}')"

