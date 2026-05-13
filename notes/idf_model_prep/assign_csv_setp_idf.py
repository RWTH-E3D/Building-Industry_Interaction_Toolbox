"""Updates thermostat setpoints in an EnergyPlus IDF file based on CSV schedules."""

import pandas as pd
from eppy.modeleditor import IDF

from src.utils import convert_relative_paths_in_csv


def thermostat_setpoints_assign_csv(
    idf_file_path: str, idd_file_path: str, csvs_for_zones: str
) -> None:
    """Updates thermostat setpoints in an EnergyPlus IDF file based on CSV schedules.

    This function reads an IDF (EnergyPlus input data file) and updates its thermostat setpoints
    by assigning schedules from a CSV file to the corresponding zones.

    Parameters:
        idf_file_path (str): Path to the IDF file.
        idd_file_path (str): Path to the IDD file (EnergyPlus data dictionary file).
        csvs_for_zones (str): Path to the CSV file containing zone-wise setpoint schedules.

    Returns:
        None
    """
    # Load the IDD file (EnergyPlus Input Data Dictionary)
    IDF.setiddname(idd_file_path)

    # Load the IDF file
    idf = IDF(idf_file_path)

    # Remove any existing SCHEDULE:FILE objects to prevent duplication
    idf.idfobjects["SCHEDULE:FILE"] = []

    # Check whether relative paths are given in the assignment csv and change to global paths
    convert_relative_paths_in_csv(csvs_for_zones, csvs_for_zones)

    # Read the CSV file containing zone-wise setpoint schedules
    setpoints_df = pd.read_csv(csvs_for_zones)

    # Iterate through each row in the CSV to assign heating and cooling setpoints
    for _, row in setpoints_df.iterrows():
        zone_name = row["Zone"]
        heating_csv = row["Heating_Setpoint_CSV"]
        cooling_csv = row["Cooling_Setpoint_CSV"]

        # Create a Schedule:File object for the heating setpoint
        heating_schedule = idf.newidfobject("SCHEDULE:FILE")
        heating_schedule.Name = f"{zone_name}_Heating_Setpoint_Schedule_CSV"
        heating_schedule.Schedule_Type_Limits_Name = "Temperature"
        heating_schedule.File_Name = heating_csv
        heating_schedule.Column_Number = 1  # Assuming data is in the first column
        heating_schedule.Rows_to_Skip_at_Top = 0
        heating_schedule.Number_of_Hours_of_Data = 8760  # One year of hourly data
        heating_schedule.Minutes_per_Item = 60  # One value per hour

        # Create a Schedule:File object for the cooling setpoint
        cooling_schedule = idf.newidfobject("SCHEDULE:FILE")
        cooling_schedule.Name = f"{zone_name}_Cooling_Setpoint_Schedule_CSV"
        cooling_schedule.Schedule_Type_Limits_Name = "Temperature"
        cooling_schedule.File_Name = cooling_csv
        cooling_schedule.Column_Number = 1
        cooling_schedule.Rows_to_Skip_at_Top = 0
        cooling_schedule.Number_of_Hours_of_Data = 8760
        cooling_schedule.Minutes_per_Item = 60

        # Find the ZoneControl:Thermostat object that matches the zone name
        control_1_name = None
        for zone_control in idf.idfobjects["ZONECONTROL:THERMOSTAT"]:
            if zone_control.Zone_or_ZoneList_Name == zone_name:
                control_1_name = zone_control.Control_1_Name
                break

        if not control_1_name:
            print(f"Warning: No ZoneControl:Thermostat found for zone '{zone_name}'")
            continue

        # Find and update the ThermostatSetpoint:DualSetpoint object
        for setpoint in idf.idfobjects["THERMOSTATSETPOINT:DUALSETPOINT"]:
            if setpoint.Name == control_1_name:
                setpoint.Heating_Setpoint_Temperature_Schedule_Name = (
                    heating_schedule.Name
                )
                setpoint.Cooling_Setpoint_Temperature_Schedule_Name = (
                    cooling_schedule.Name
                )
                print(f"Updated setpoints for {zone_name}")
                break
        else:
            print(
                f"Warning: No ThermostatSetpoint:DualSetpoint found for control '{control_1_name}'"
            )

    # Define output path for modified IDF file without duplicating .idf
    base_path = idf_file_path[:-4] if idf_file_path.lower().endswith(".idf") else idf_file_path
    modified_idf_path = f"{base_path}_modified.idf"

    # Save the updated IDF file
    idf.saveas(modified_idf_path, encoding="utf-8")

    print(f"Modified IDF file saved to {modified_idf_path}")


# thermostat_setpoints_assign_csv(r"..\data\single_building\idffiles\...", r"..\data\single_building\iddfiles\..", r"..\data\single_building\setpoint_schedules\...")
