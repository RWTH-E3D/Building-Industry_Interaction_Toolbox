"""This file facilitates the creation of an assignment file that maps heating and cooling setpoint CSV files to each thermal zone in the IDF model."""

import os
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Dict, List

import pandas as pd
from eppy.modeleditor import IDF


def read_idf_file(idf_file: str) -> List[str]:
    """Reads an IDF file and extracts all zone names.

    Parameters:
        idf_file (str): Path to the IDF file.

    Returns:
        List[str]: A list of zone names found in the IDF file.
    """
    IDF.setiddname("../../data/iddfiles/...")  # Set IDD file path
    idf = IDF(idf_file)
    return [zone.Name for zone in idf.idfobjects["ZONE"]]


def create_gui(zones: List[str], setpoint_folder: str) -> None:
    """Creates a GUI for selecting heating and cooling setpoint CSV files for each zone.

    Parameters:
        zones (List[str]): List of zone names.
        setpoint_folder (str): Path to the folder containing CSV files.
    """
    root = tk.Tk()
    root.title("Select Setpoint CSV Files")
    root.geometry("800x600")

    canvas = tk.Canvas(root)
    scrollbar = ttk.Scrollbar(root, orient="vertical", command=canvas.yview)
    scrollable_frame = ttk.Frame(canvas)

    scrollable_frame.bind(
        "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
    )
    canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)

    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    heating_vars: Dict[str, tk.StringVar] = {}
    cooling_vars: Dict[str, tk.StringVar] = {}

    csv_mapping: Dict[str, str] = {
        file: os.path.abspath(os.path.join(setpoint_folder, file))
        for file in os.listdir(setpoint_folder)
        if file.endswith(".csv")
    }

    zone_df = pd.DataFrame(
        columns=["Zone", "Heating_Setpoint_CSV", "Cooling_Setpoint_CSV"]
    )

    def select_file(csv_type: str, zone_name: str) -> str:
        return filedialog.askopenfilename(
            title=f"Select {csv_type} CSV for {zone_name}",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialdir=setpoint_folder,
        )

    for idx, zone in enumerate(zones):
        frame = ttk.Frame(scrollable_frame)
        frame.grid(row=idx, column=0, padx=10, pady=5, sticky="w")
        ttk.Label(frame, text=zone, width=25).grid(row=0, column=0, padx=5)

        heating_var = tk.StringVar()
        heating_vars[zone] = heating_var
        heating_dropdown = ttk.Combobox(
            frame,
            textvariable=heating_var,
            values=list(csv_mapping.keys()),
            state="readonly",
            width=40,
        )
        heating_dropdown.grid(row=0, column=1, padx=5)
        heating_dropdown.set("Select Heating CSV")

        cooling_var = tk.StringVar()
        cooling_vars[zone] = cooling_var
        cooling_dropdown = ttk.Combobox(
            frame,
            textvariable=cooling_var,
            values=list(csv_mapping.keys()),
            state="readonly",
            width=40,
        )
        cooling_dropdown.grid(row=0, column=2, padx=5)
        cooling_dropdown.set("Select Cooling CSV")

        ttk.Button(
            frame,
            text="Browse",
            command=lambda z=zone: heating_vars[z].set(
                os.path.basename(select_file("Heating", z))
            ),
        ).grid(row=1, column=1, padx=5)
        ttk.Button(
            frame,
            text="Browse",
            command=lambda z=zone: cooling_vars[z].set(
                os.path.basename(select_file("Cooling", z))
            ),
        ).grid(row=1, column=2, padx=5)

        zone_df = pd.concat(
            [
                zone_df,
                pd.DataFrame(
                    {
                        "Zone": [zone],
                        "Heating_Setpoint_CSV": [""],
                        "Cooling_Setpoint_CSV": [""],
                    }
                ),
            ],
            ignore_index=True,
        )

    def save_to_csv() -> None:
        for idx, zone in enumerate(zones):
            zone_df.at[idx, "Heating_Setpoint_CSV"] = csv_mapping.get(
                heating_vars[zone].get(), ""
            )
            zone_df.at[idx, "Cooling_Setpoint_CSV"] = csv_mapping.get(
                cooling_vars[zone].get(), ""
            )

        output_filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialdir=os.getcwd(),
            title="Save CSV",
        )
        if output_filename:
            zone_df.to_csv(output_filename, index=False)
            print(f"Data saved to {output_filename}")
            root.quit()

    ttk.Button(scrollable_frame, text="Save Selections", command=save_to_csv).grid(
        row=len(zones), column=0, columnspan=3, pady=20
    )
    root.mainloop()


# Example usage:
if __name__ == "__main__":
    idf_file_path: str = "../../data/idffiles/..."  # Example: Path to IDF file
    setpoint_folder: str = (
        "../../data/setpoint_schedules"  # Example: Path to CSV folder
    )
    zones: List[str] = read_idf_file(idf_file_path)  # Example: Read zones from IDF
    create_gui(zones, setpoint_folder)  # Example: Launch GUI
