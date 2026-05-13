"""This main script converts MOS weather files into CSV files."""

import logging

import hydra  # type: ignore
from omegaconf import DictConfig  # type: ignore

from src.utils.data_handling import MOSDataHandler


@hydra.main(config_path="../configs", config_name="main", version_base=None)
def convert_mos_file(cfg: DictConfig) -> None:
    """Converts a MOS file to a CSV file."""
    # Configure logging to use Hydra's log directory
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler()],
    )

    logging.info("Starting MOS file conversion process")
    logging.info(f"Experiment ID: {cfg.experiment_id}")

    try:
        # Log configuration details
        logging.info(f"Source directory: {cfg.mos_file_conversion.paths.source_dir}")
        logging.info(f"Target directory: {cfg.mos_file_conversion.paths.target_dir}")
        logging.info(f"Input file: {cfg.mos_file_conversion.paths.file_name}")
        logging.info(f"Time resolution: {cfg.mos_file_conversion.time_resolution}")

        # Initialize handler
        logging.info("Initializing MOSDataHandler")
        handler = MOSDataHandler(
            source_dir=cfg.mos_file_conversion.paths.source_dir,
            target_dir=cfg.mos_file_conversion.paths.target_dir,
            experiment_id=cfg.experiment_id,
            time_resolution=cfg.mos_file_conversion.time_resolution,
        )

        # Load MOS file
        logging.info("Loading MOS file")
        df = handler.load_mos(file_name=cfg.mos_file_conversion.paths.file_name)
        logging.info(f"Successfully loaded data with shape: {df.shape}")

        # Save CSV file
        output_file = cfg.mos_file_conversion.paths.file_name.replace(".mos", ".csv")
        logging.info(f"Saving data to CSV file: {output_file}")
        handler.save_csv(df=df, file_name=output_file)
        logging.info("File conversion completed successfully")

    except FileNotFoundError as e:
        logging.error(f"File not found error: {str(e)}")
        raise
    except Exception as e:
        logging.error(f"An error occurred during conversion: {str(e)}")
        raise
    finally:
        logging.info("MOS file conversion process ended")


if __name__ == "__main__":
    convert_mos_file()
