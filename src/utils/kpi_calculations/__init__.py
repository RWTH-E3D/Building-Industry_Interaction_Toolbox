"""KPI calculation utilities for building energy scenarios."""

from src.utils.kpi_calculations.base_energy_kpis import calculate_base_energy_kpis
from src.utils.kpi_calculations.internal_gains_kpis import (
    calculate_internal_gains_kpis,
    create_internal_gains_scenario_row
)
from src.utils.kpi_calculations.waste_heat_kpis import (
    calculate_waste_heat_heating_kpis,
    calculate_waste_heat_cooling_kpis,
    adjust_building_load_with_waste_heat,
    calculate_scenario_kpis,
    calculate_timeseries_kpis
)
from src.utils.kpi_calculations.whref_scenario_rows import (
    create_whref_heat_scenario_row,
    create_whref_cool_scenario_row
)
from src.utils.kpi_calculations.lp_scenario_kpis import (
    calculate_lp_heating_scenario,
    calculate_lp_cooling_scenario
)

__all__ = [
    "calculate_base_energy_kpis",
    "calculate_internal_gains_kpis",
    "create_internal_gains_scenario_row",
    "calculate_waste_heat_heating_kpis",
    "calculate_waste_heat_cooling_kpis",
    "adjust_building_load_with_waste_heat",
    "calculate_scenario_kpis",
    "calculate_timeseries_kpis",
    "create_whref_heat_scenario_row",
    "create_whref_cool_scenario_row",
    "calculate_lp_heating_scenario",
    "calculate_lp_cooling_scenario",
]



