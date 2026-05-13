"""Thermal energy storage capacity and power calculations.

This module provides utilities for calculating thermal storage capacities
and charging/discharging power for water-based thermal energy storage systems.
"""


def capacity_kwh_from_liters(
    volume_liters: float,
    delta_T_K: float = 44.0,
    water_cp_kJ_per_kgK: float = 4.186,
    water_density_kg_per_l: float = 0.985,
) -> float:
    """Convert water storage volume to thermal capacity.

    Calculates the thermal energy storage capacity in kWh based on the
    volume of water and the temperature difference.

    Formula: E[kWh] = V[l] × rho[kg/l] × c_p[kJ/(kg·K)] × dT[K] / 3600

    Args:
        volume_liters: Volume of the storage tank in liters.
        delta_T_K: Temperature difference in Kelvin (default: 44.0).
        water_cp_kJ_per_kgK: Specific heat capacity of water in kJ/(kg·K) (default: 4.186).
        water_density_kg_per_l: Water density in kg/l (default: 0.985).

    Returns:
        Thermal capacity in kWh.
    """
    if volume_liters <= 0 or delta_T_K <= 0 or water_cp_kJ_per_kgK <= 0 or water_density_kg_per_l <= 0:
        return 0.0
    return float(volume_liters) * water_density_kg_per_l * water_cp_kJ_per_kgK * delta_T_K / 3600.0


def charging_discharging_power_kW(
    flow_rate_m3_per_h: float = None,
    flow_rate_l_per_min: float = None,
    delta_T_K: float = 44.0,
    water_cp_kJ_per_kgK: float = 4.186,
    water_density_kg_per_l: float = 0.985,
) -> dict:
    """Calculate charging and discharging power of thermal energy storage.

    Calculates thermal power based on flow rate and temperature difference.
    Either flow_rate_m3_per_h or flow_rate_l_per_min must be specified.

    Formula: P[kW] = V̇[l/s] × ρ[kg/l] × c_p[kJ/(kg·K)] × ΔT[K]

    Args:
        flow_rate_m3_per_h: Flow rate in m³/h (e.g., 2.45).
        flow_rate_l_per_min: Alternative flow rate in l/min (e.g., 41).
        delta_T_K: Temperature difference in Kelvin (default: 44.0).
        water_cp_kJ_per_kgK: Specific heat capacity of water in kJ/(kg·K) (default: 4.186).
        water_density_kg_per_l: Water density in kg/l (default: 0.985).

    Returns:
        Dictionary with keys:
            - flow_rate_m3_per_h: Flow rate in m³/h
            - flow_rate_l_per_min: Flow rate in l/min
            - flow_rate_l_per_s: Flow rate in l/s
            - charging_power_kW: Charging power in kW
            - discharging_power_kW: Discharging power in kW
            - delta_T_K: Temperature difference in K

    Raises:
        ValueError: If neither or both flow rates are specified, or if any parameter is non-positive.
    """
    # Convert flow rate to l/s (standard unit for calculation)
    if flow_rate_m3_per_h is not None:
        # m³/h → l/s: 1 m³/h = 1000 l/h = 1000/3600 l/s
        flow_rate_l_per_s = flow_rate_m3_per_h * 1000.0 / 3600.0
        flow_rate_m3_h = flow_rate_m3_per_h
        flow_rate_l_min = flow_rate_m3_per_h * 1000.0 / 60.0
    elif flow_rate_l_per_min is not None:
        # l/min → l/s: 1 l/min = 1/60 l/s
        flow_rate_l_per_s = flow_rate_l_per_min / 60.0
        flow_rate_l_min = flow_rate_l_per_min
        flow_rate_m3_h = flow_rate_l_per_min * 60.0 / 1000.0
    else:
        raise ValueError("Either flow_rate_m3_per_h or flow_rate_l_per_min must be specified.")

    # Validation
    if flow_rate_l_per_s <= 0 or delta_T_K <= 0 or water_cp_kJ_per_kgK <= 0 or water_density_kg_per_l <= 0:
        raise ValueError("All parameters must be positive.")

    # Calculate thermal power [kW]
    # P[kW] = V̇[l/s] × ρ[kg/l] × c_p[kJ/(kg*K)] × ΔT[K]
    # Unit check: [l/s] × [kg/l] × [kJ/(kg*K)] × [K] = [kJ/s] = [kW] ✓
    power_kW = flow_rate_l_per_s * water_density_kg_per_l * water_cp_kJ_per_kgK * delta_T_K

    return {
        'flow_rate_m3_per_h': flow_rate_m3_h,
        'flow_rate_l_per_min': flow_rate_l_min,
        'flow_rate_l_per_s': flow_rate_l_per_s,
        'charging_power_kW': power_kW,
        'discharging_power_kW': power_kW,  # C̄ = D̄ for typical TES
        'delta_T_K': delta_T_K,
    }


# Example: 4000 l with 10 K temperature difference
if __name__ == "__main__":
    print("=" * 70)
    print("TES Capacity and Power Calculations")
    print("=" * 70)

    # Example 1: Storage capacity from volume
    volume_liters = 4000
    delta_T_K = 44.0
    cap_4k = capacity_kwh_from_liters(volume_liters, delta_T_K=delta_T_K)
    print(f"\n1. Storage Capacity:")
    print(f"   Volume: {volume_liters} l")
    print(f"   ΔT: {delta_T_K} K")
    print(f"   S_max = {cap_4k:.2f} kWh")

    # Example 2: Charging/Discharging power from flow rate (m³/h)
    print(f"\n2. Charging/Discharging Power (from flow rate in m³/h):")
    flow_m3h = 2.45
    power_result_1 = charging_discharging_power_kW(
        flow_rate_m3_per_h=flow_m3h,
        delta_T_K=delta_T_K
    )
    print(f"   Flow: {flow_m3h} m³/h = {power_result_1['flow_rate_l_per_min']:.1f} l/min")
    print(f"   ΔT: {delta_T_K} K")
    print(f"   C̄ (Charging Power) = {power_result_1['charging_power_kW']:.2f} kW")
    print(f"   D̄ (Discharging Power) = {power_result_1['discharging_power_kW']:.2f} kW")

    # Example 3: Charging/Discharging power from flow rate (l/min)
    print(f"\n3. Charging/Discharging Power (from flow rate in l/min):")
    flow_lmin = 41
    power_result_2 = charging_discharging_power_kW(
        flow_rate_l_per_min=flow_lmin,
        delta_T_K=delta_T_K
    )
    print(f"   Flow: {flow_lmin} l/min = {power_result_2['flow_rate_m3_per_h']:.2f} m³/h")
    print(f"   ΔT: {delta_T_K} K")
    print(f"   C̄ (Charging Power) = {power_result_2['charging_power_kW']:.2f} kW")
    print(f"   D̄ (Discharging Power) = {power_result_2['discharging_power_kW']:.2f} kW")

    # Example 4: Complete TES characterization
    print(f"\n4. Complete TES Characterization:")
    print(f"   Storage Capacity S_max = {cap_4k:.2f} kWh")
    print(f"   Charging Power C̄ = {power_result_1['charging_power_kW']:.2f} kW")
    print(f"   Discharging Power D̄ = {power_result_1['discharging_power_kW']:.2f} kW")
    print(f"   → Full charge takes: {cap_4k / power_result_1['charging_power_kW']:.1f} hours")
    print(f"   → Full discharge takes: {cap_4k / power_result_1['discharging_power_kW']:.1f} hours")

    print("\nNote: These values can be used directly in the LP optimization:")
    print(f"  storage_capacity_kWh = {cap_4k:.2f}")
    print(f"  charge_power_max = {power_result_1['charging_power_kW']:.2f}")
    print(f"  discharge_power_max = {power_result_1['discharging_power_kW']:.2f}")
    print("=" * 70)
