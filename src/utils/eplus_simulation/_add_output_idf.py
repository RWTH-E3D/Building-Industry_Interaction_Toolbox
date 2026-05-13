from eppy.modeleditor import IDF
import logging

logger = logging.getLogger(__name__)



def _add_output_idf(idf_model: IDF) -> None:
    """Adds necessary `Output:Meter` and `Output:Variable` objects to the IDF model to capture energy consumption data.

    This function ensures that EnergyPlus captures key heating and cooling metrics by adding specific meters
    and variables to the IDF model. It also enables CSV output for ease of data extraction.

    Args:
        idf_model (eppy.modeleditor.IDF): The IDF model object to which the output meters and variables are added.

    Returns:
        None

    Raises:
        AttributeError: If the provided `idf_model` object does not support required IDF modifications.
    """
    try:
        # Create Output:Meter for DistrictCooling:Facility
        cooling_meter = idf_model.newidfobject("OUTPUT:METER")
        cooling_meter.Key_Name = "DistrictCooling:Facility"
        cooling_meter.Reporting_Frequency = "Hourly"

        # Create Output:Meter for DistrictHeatingWater:Facility
        heating_meter = idf_model.newidfobject("OUTPUT:METER")
        heating_meter.Key_Name = "DistrictHeatingWater:Facility"
        heating_meter.Reporting_Frequency = "Hourly"

        # Create Output:Meter for "Electricity: Facility"
        electricity_meter = idf_model.newidfobject("OUTPUT:METER")
        electricity_meter.Key_Name = "Electricity:Facility"
        electricity_meter.Reporting_Frequency = "Hourly"

        # Define and add validated Output:Variable objects
        variable_names = [
            "Surface Heat Storage Energy",
            "Electric Equipment Total Heating Energy",
            "Gas Equipment Total Heating Energy",
            "Electric Equipment Electricity Energy",
            "Gas Equipment NaturalGas Energy",
            "Zone Air Temperature",
            "Zone Thermostat Cooling Setpoint Temperature",
            "Zone Thermostat Heating Setpoint Temperature",
            "Site Outdoor Air Drybulb Temperature",
        ]

        for variable_name in variable_names:
            output_variable = idf_model.newidfobject("OUTPUT:VARIABLE")
            output_variable.Key_Value = "*"
            output_variable.Variable_Name = variable_name
            output_variable.Reporting_Frequency = "Hourly"

        # Ensure OutputControl:Files object exists and is set up correctly
        output_control = idf_model.idfobjects.get("OUTPUTCONTROL:FILES")

        if not output_control:
            # If it doesn't exist, create a new one
            output_control = idf_model.newidfobject("OUTPUTCONTROL:FILES")
        # Enable CSV output
        output_control.Output_CSV = "Yes"

        print(
            "[INFO] Output meters and variables added successfully. OutputControl:Files updated!"
        )

    except AttributeError as e:
        raise AttributeError("[ERROR] Invalid IDF model object.") from e
