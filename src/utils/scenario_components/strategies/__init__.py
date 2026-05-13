"""Strategy pattern implementation for demand response scenarios.

This package contains base classes and specific strategy implementations
for different DR approaches (Internal Gains, Waste Heat, etc.).
"""

from src.utils.scenario_components.strategies.base_strategy import BaseStrategy
from .ig_strategies import IG1Strategy, IG2Strategy, IG3Strategy
from .wh_strategies import (
    WH1HeatStrategy, WH2HeatStrategy, WH4HeatStrategy, WH5HeatStrategy,
    WH1CoolStrategy, WH2CoolStrategy, WH4CoolStrategy, WH5CoolStrategy,
    HLCCalibrationStrategy, CLCCalibrationStrategy
)

__all__ = [
    'BaseStrategy',
    'IG1Strategy',
    'IG2Strategy',
    'IG3Strategy',
    'WH1HeatStrategy',
    'WH2HeatStrategy',
    'WH4HeatStrategy',
    'WH5HeatStrategy',
    'WH1CoolStrategy',
    'WH2CoolStrategy',
    'WH4CoolStrategy',
    'WH5CoolStrategy',
    'HLCCalibrationStrategy',
    'CLCCalibrationStrategy',
]

