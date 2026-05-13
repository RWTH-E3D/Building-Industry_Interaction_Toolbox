"""
Sorting key utilities for KPI outputs.

This module provides a sorting function to order scenario results in a consistent manner
for Key Performance Indicator (KPI) reports and analyses.
"""


def _sorting_key(row, baseline_name: str) -> int:
    """
    Generate a sorting key for scenario rows in KPI outputs.

    This function assigns numeric sort keys to scenarios based on their type and configuration,
    ensuring a consistent ordering in reports:
    - Baseline scenario appears first (0)
    - Heating scenarios (waste heat scenarios 1-5) appear next (1-7)
    - Cooling scenarios (waste heat scenarios 1-5) follow (7-13)
    - All other scenarios appear last (99)

    Args:
        row: Dictionary-like object containing scenario data with a "Scenario" key.
        baseline_name: Name of the baseline scenario to be sorted first.

    Returns:
        int: Sorting key where lower values appear first in sorted output.
             - 0: Baseline scenario
             - 1-7: Heating scenarios (waste heat reference and levels 1-5)
             - 7-13: Cooling scenarios (waste heat reference and levels 1-5)
             - 99: Other/unknown scenarios

    Examples:
        >>> row = {"Scenario": "Baseline"}
        >>> _sorting_key(row, "Baseline")
        0
        >>> row = {"Scenario": "WH2_Heat"}
        >>> _sorting_key(row, "Baseline")
        3
    """
    s = str(row.get("Scenario", "")).strip().lower()
    baseline_lower = str(baseline_name).strip().lower()
    if s == baseline_lower:
        return 0

    if "heat" in s:
        if "wh_r_heat" in s:
            return 1
        if "wh1_heat" in s:
            return 2
        if "wh2_heat" in s:
            return 3
        if "wh3_heat" in s:
            return 4
        if "wh4_heat" in s:
            return 5
        if "wh5_heat" in s:
            return 6
        return 7

    if "cool" in s:
        if "wh_r_cool" in s:
            return 7
        if "wh1_cool" in s:
            return 8
        if "wh2_cool" in s:
            return 9
        if "wh3_cool" in s:
            return 10
        if "wh4_cool" in s:
            return 11
        if "wh5_cool" in s:
            return 12
        return 13

    return 99