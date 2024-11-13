import os
import sys
from typing import Optional
import loguru
from dotenv import load_dotenv

load_dotenv()


def setup_logger(
    microservice_name="Tab_Backend",
    user_id=0,
    team_id=0,
    initial_level="INFO",
    transaction_id=None,
):
    my_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "Microservice: <cyan>{extra[microservice_name]}</cyan> | "
        "File: <cyan>{file}:{line}</cyan> | "
        "Class: <cyan>{module}</cyan> | "
        "Function: <cyan>{function}</cyan> | "
        "User ID: <cyan>{extra[user_id]}</cyan> | "
        "Team ID: <cyan>{extra[team_id]}</cyan> | "
        "Transaction ID: <cyan>{extra[transaction_id]}</cyan> | "
        "Exception: <cyan>{exception}</cyan> | "
        "Message: <cyan>{message}</cyan>"
    )

    logger = loguru.logger.bind(
        microservice_name=microservice_name,
        user_id=user_id,
        team_id=team_id,
        transaction_id=transaction_id,
    )

    logger.remove()

    # Add a rotating file sink that rotates at midnight
    logger.add(
        "logs/app_{time:YYYY-MM-DD}.log",
        rotation="00:00",  # Rotate at midnight
        retention="10 days",
        level=initial_level,
        format=my_format,
        serialize=True,
    )

    # Add another rotating file sink that rotates by file size
    logger.add(
        "logs/app_{time:YYYY-MM-DD}.log",
        rotation="50 MB",  # Rotate when file size reaches 50 MB
        retention="10 days",
        level=initial_level,
        format=my_format,
        serialize=True,
    )

    # Add a console sink for immediate output
    logger.add(
        sys.stderr,
        level=initial_level,
        format=my_format,
    )

    return logger


def get_logger(transaction_id: Optional[str] = "0"):
    log_level = os.getenv("LOG_LEVEL", "INFO")
    return setup_logger(
        initial_level=log_level,
        transaction_id=transaction_id
    )


def add_context_filter(
    logger, microservice_name="", user_id=0, team_id=0, transaction_id=0
):
    return logger.bind(
        microservice_name=microservice_name,
        user_id=user_id,
        team_id=team_id,
        transaction_id=transaction_id,
    )
