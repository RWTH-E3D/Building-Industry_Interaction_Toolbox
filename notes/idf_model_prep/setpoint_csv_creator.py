"""EnergyPlus setpoint schedule CSV generator.

This module creates 8760-hour CSV files with temperature setpoints
for EnergyPlus simulations, supporting different schedules for
weekdays and weekends.
"""

import csv
from datetime import datetime, timedelta


def create_setpoint_csv(
    usage_temp: int, outside_temp: int, output_filename: str
) -> None:
    """Create a CSV file for EnergyPlus with heating or cooling setpoints.

    Creates setpoints based on a usage schedule (5:00 - 22:00 usage time)
    for weekdays, with outside temperature for weekends and non-usage hours.

    Args:
        usage_temp: Temperature during usage time (5 - 22 o'clock).
        outside_temp: Temperature outside usage time (22 - 5 o'clock).
        output_filename: Name of the CSV output file.
    """

    def get_setpoint_temperature(hour_number: int) -> int:
        """Determine the setpoint temperature based on day and time of day.

        Args:
            hour_number: Hour number from start of year (1-8760).

        Returns:
            Temperature setpoint for this hour.
        """
        hour = (hour_number - 1) % 24  # Calculates the hour of the day (0-23)
        day_index = ((hour_number - 1) // 24) % 7  # Calculates the day (0 = Sunday, 6 = Saturday)

        # Weekend = Saturday (6) or Sunday (0) -> non-usage time
        if day_index in [0, 6]:  # Sunday or Saturday
            return outside_temp

        # Weekdays (Monday to Friday) -> Usage from 5:00 to 22:00
        return usage_temp if (4 <= hour <= 21) else outside_temp

    # Generate 8760 hours for one year
    rows = [[get_setpoint_temperature(hour_number)] for hour_number in range(1, 8761)]

    # Save CSV file
    with open(f'../../data/setpoint_schedules/{output_filename}', 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerows(rows)

    print(f"CSV file '{output_filename}' was successfully created.")


def create_setpoint_csv(
    weekday_schedule: list | None = None,
    weekend_schedule: list | None = None,
    output_filename: str = "cooling_setpoints_energyplus_schedule.csv",
) -> None:
    """Create a CSV file for EnergyPlus with custom schedules.

    Creates cooling setpoints based on custom schedules for weekdays and weekends.

    Args:
        weekday_schedule: List of tuples specifying (start_hour, end_hour, temperature)
            for weekdays (Monday to Friday). Example: [(0, 5, 16), (6, 22, 20), (23, 23, 16)]
        weekend_schedule: List of tuples specifying (start_hour, end_hour, temperature)
            for weekends (Saturday and Sunday). Example: [(0, 23, 16)]
        output_filename: Name of the output CSV file
            (default: 'cooling_setpoints_energyplus_schedule.csv').
    """

    def get_setpoint_temperature(current_datetime: datetime) -> int:
        """Determine the setpoint temperature based on the current date and time.

        Args:
            current_datetime: Current datetime object.

        Returns:
            Temperature setpoint for this datetime.
        """
        weekday = current_datetime.weekday()  # 0 = Monday, 6 = Sunday
        hour = current_datetime.hour

        # Choose the correct schedule based on whether it's a weekday or weekend
        schedule = weekend_schedule if weekday in [5, 6] else weekday_schedule

        # Default to 23 degrees for weekdays and 26 degrees for weekends if no schedule is provided
        if not schedule:
            return 25 if weekday in [0, 1, 2, 3, 4] else 28

        # Iterate over the schedule to find the matching interval
        for (start_hour, end_hour, temperature) in schedule:
            if start_hour <= hour <= end_hour:
                return temperature

        # Fallback temperature if no match is found (this shouldn't happen if schedules are well-defined)
        return 25 if weekday in [0, 1, 2, 3, 4] else 28

    # Use default schedules if none are provided
    if weekday_schedule is None:
        weekday_schedule = [(0, 23, 25)]  # Always 23°C for weekdays (Mon-Fri)
    if weekend_schedule is None:
        weekend_schedule = [(0, 23, 28)]  # Always 26°C for weekends (Sat-Sun)

    # Start of the year
    start_datetime = datetime(year=2024, month=1, day=1)

    # Prepare data for CSV
    rows = []
    for hour_number in range(1, 8761):  # Total hours in a non-leap year (1 to 8760)
        current_datetime = start_datetime + timedelta(hours=hour_number - 1)
        setpoint = get_setpoint_temperature(current_datetime)
        rows.append([setpoint])  # Each row contains just the setpoint temperature for the hour

    # Write to CSV file (in EnergyPlus Schedule:File format)
    with open(f'../../data/setpoint_schedules/{output_filename}', 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)

        # Writing the hourly setpoint data, one value per row
        writer.writerows(rows)

    print(f"CSV file '{output_filename}' created successfully.")
