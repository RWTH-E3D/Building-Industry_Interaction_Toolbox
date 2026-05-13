"""This script creates a backup of specified directories' contents, then deletes all files while keeping the folder structure intact."""

import os
import zipfile
import time
from tkinter import Tk, filedialog

# Define directories whose contents will be backed up and deleted, but the folders themselves remain
TARGET_DIRECTORIES = [
    "../models/single_building_scenario_storage/setpoint_scenarios",
    "../models/single_building_scenario_storage/internal_gains",
    "../models/single_building_scenario_storage/idf_scenarios",
    "../models/single_building_scenario_storage/eplus_output_files",
    "../results/single_building_results",
    "../results/single_building_results/scenario_plots",
]


def create_backup(backup_path: str, zip_filename: str) -> str:
    """Creates a zip archive containing all files from the target directories.

    Parameters:
        backup_path (str): The directory where the backup zip file will be stored.
        zip_filename (str): Name of the zip file without extension.

    Returns:
        str: Path to the created zip file.
    """
    zip_filepath = os.path.join(backup_path, f"{zip_filename}.zip")

    with zipfile.ZipFile(zip_filepath, "w", zipfile.ZIP_DEFLATED) as zipf:
        for target in TARGET_DIRECTORIES:
            abs_target = os.path.abspath(target)
            if os.path.exists(abs_target):
                if os.path.isdir(abs_target):
                    for root, _, files in os.walk(abs_target):
                        for file in files:
                            file_path = os.path.join(root, file)
                            arcname = os.path.relpath(
                                file_path, start=os.path.dirname(abs_target)
                            )
                            zipf.write(file_path, arcname)
                elif os.path.isfile(abs_target):
                    arcname = os.path.basename(abs_target)
                    zipf.write(abs_target, arcname)

    return zip_filepath


def delete_files_and_folders() -> None:
    """Deletes all files and subdirectories inside the target directories while keeping the folders themselves."""
    for target in TARGET_DIRECTORIES:
        abs_target = os.path.abspath(target)
        if os.path.exists(abs_target) and os.path.isdir(abs_target):
            for root, dirs, files in os.walk(abs_target, topdown=False):
                for file in files:
                    if file == ".gitkeep":
                        continue  # Skip .gitkeep files
                    file_path = os.path.join(root, file)
                    try:
                        os.remove(file_path)
                        print(f"Deleted file: {file_path}")
                    except Exception as e:
                        print(f"Could not delete file {file_path}: {e}")

                for dir_name in dirs:
                    dir_path = os.path.join(root, dir_name)
                    try:
                        os.rmdir(dir_path)
                        print(f"Deleted folder: {dir_path}")
                    except Exception as e:
                        print(f"Could not delete folder {dir_path}: {e}")
        else:
            print(f"Not found or not a directory, skipping: {abs_target}")


def main() -> None:
    """Main function to execute the backup and cleanup process."""
    print("=" * 80)
    print("CLEANUP TOOL - Directory Contents Backup & Delete")
    print("=" * 80)
    print("\nTarget directories:")
    for target in TARGET_DIRECTORIES:
        print(f"  - {target}")
    print()

    # Ask if user wants to create a backup
    create_backup_choice = input(
        "Do you want to create a backup before deleting? (yes/no) [yes]: "
    ).strip().lower()

    # Default to 'yes' if empty input
    if create_backup_choice == '':
        create_backup_choice = 'yes'

    if create_backup_choice in ['yes', 'y']:
        print("\nPlease choose a directory to save the backup ZIP file.")
        print("A file dialog window should appear - please check if it's behind other windows!")

        root = Tk()
        root.withdraw()
        root.wm_attributes('-topmost', 1)
        root.update()

        # Small delay to ensure window is ready
        time.sleep(0.1)

        backup_location = filedialog.askdirectory(
            title="Select Backup Location",
            parent=root
        )
        root.destroy()

        if not backup_location:
            print("No location selected. Aborting cleanup process.")
            return

        zip_filename = input(
            "Enter the name of the backup ZIP file (without .zip extension): "
        ).strip()

        if not zip_filename:
            print("Invalid filename. Aborting cleanup process.")
            return

        zip_path = create_backup(backup_location, zip_filename)
        print(f"\n✓ Backup created at: {zip_path}")

    elif create_backup_choice in ['no', 'n']:
        print("\n⚠ WARNING: No backup will be created!")
        confirm = input("Are you sure you want to proceed without backup? (yes/no): ").strip().lower()
        if confirm not in ['yes', 'y']:
            print("Cleanup process aborted.")
            return

    else:
        print(f"Invalid choice: '{create_backup_choice}'. Aborting cleanup process.")
        return

    # Final confirmation before deletion
    print("\n" + "=" * 80)
    final_confirm = input("Proceed with deletion? (yes/no): ").strip().lower()
    if final_confirm not in ['yes', 'y']:
        print("Cleanup process aborted.")
        return

    print("\nDeleting files and folders...")
    delete_files_and_folders()
    print("\n" + "=" * 80)
    print("✓ Cleanup completed successfully.")
    print("  Target directories remain, but their contents are deleted.")
    print("=" * 80)


if __name__ == "__main__":
    main()
