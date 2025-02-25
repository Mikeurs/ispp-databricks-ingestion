"""Main module. Parses CLI arguments and start the process."""

import os
import logging
import argparse
import sys
import yaml
from ispp_databricks_ingest import encrypted
from ispp_databricks_ingest import si_logging
from ispp_databricks_ingest.orchestrator import orchestrate

logger = logging.getLogger("main")
VERSION = "1.0.2"


def main() -> None:
    """Entry point for the application.
    Parses arguments, sets up logging, starts the orchestrator."""
    parser = argparse.ArgumentParser(
        prog="ispp_databricks_ingest",
        description="An ETL process to support ispp databricks",
    )
    parser.add_argument(
        "environment",
        type=str,
        help="Environment to run in",
        choices=["workbench", "dev", "test", "prod"],
    )
    parser.add_argument(
        "--log",
        type=str,
        help="Log level, defaults to INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=VERSION,
    )
    args = parser.parse_args()

    # Load config
    config_path = os.path.abspath("config.yaml")
    with open(config_path, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)
    config = config[args.environment]

    # Load secrets
    secrets = encrypted.get_secrets("secrets", config["fernet_key"])
    secrets = secrets[args.environment]

    # Set up logging
    si_logging.setup(
        "ispp databricks Ingestion",
        dirpath=config["log_dir"],
        level=args.log,
        email_credentials=secrets["email_credentials"],
        email_recipients=config["email_recipients"],
    )

    logger.info(
        f"Process started with arguments: {','.join(sys.argv[1:])}. "
        f"Version {VERSION}. PID {os.getpid()}."
    )

    try:
        orchestrate(config, secrets)
    # pylint: disable=broad-exception-caught
    except Exception as e:
        logger.exception(e)
        logger.critical("An unrecoverable error occurred in the orchestrator.")
    else:
        logger.info("Run complete.")


if __name__ == "__main__":
    main()
