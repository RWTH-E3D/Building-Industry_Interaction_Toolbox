import os

from eppy.modeleditor import IDF
import logging

logger = logging.getLogger(__name__)



def replace_relative_through_global_path(
    idf_file_path: str, idd_file_path: str
) -> None:
    """Replaces relative file paths in an EnergyPlus IDF file with absolute paths based on the project directory.

    Args:
        idf_file_path (str): Path to the IDF file.
        idd_file_path (str): Path to the IDD file required to parse the IDF.

    Raises:
        FileNotFoundError: If the IDF or IDD file does not exist.
        ValueError: If the IDF file does not contain any 'SCHEDULE:FILE' objects.
    """
    # Validate file existence
    if not os.path.isfile(idf_file_path):
        raise FileNotFoundError(f"IDF file not found: {idf_file_path}")
    if not os.path.isfile(idd_file_path):
        raise FileNotFoundError(f"IDD file not found: {idd_file_path}")

    # Load the IDD file
    IDF.setiddname(idd_file_path)

    # Convert IDF file path to absolute path
    idf_file_absolute = os.path.abspath(idf_file_path)

    # Determine the base project directory (three levels up from the IDF file location)
    project_base_dir = os.path.abspath(os.path.join(idf_file_absolute, "../../.."))
    print(
        f"[INFO] Project Base Directory: {project_base_dir}"
    )  # Debugging line to verify

    # Load the IDF file
    idf = IDF(idf_file_absolute)

    # Ensure 'SCHEDULE:FILE' objects exist in the IDF file
    if "SCHEDULE:FILE" not in idf.idfobjects:
        raise ValueError("[WARNING] No 'SCHEDULE:FILE' objects found in the IDF file.")

    # Iterate over schedule file objects and update paths
    for obj in idf.idfobjects["SCHEDULE:FILE"]:
        schedule_file_relative = (
            obj.File_Name.strip()
        )  # Remove spaces or trailing slashes
        schedule_file_relative = os.path.normpath(
            schedule_file_relative
        )  # Normalize path

        # Convert relative paths to absolute
        if not os.path.isabs(schedule_file_relative):
            schedule_file_absolute = os.path.abspath(
                os.path.join(project_base_dir, schedule_file_relative)
            )
            obj.File_Name = schedule_file_absolute  # Assign corrected absolute path

    logger.info(" Relative paths in idf file were replaced by global paths.")
    # Save the modified IDF file
    idf.saveas(idf_file_absolute, encoding="utf-8")
