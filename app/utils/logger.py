import sys
import os
import threading
from loguru import logger as loguru_logger
from contextvars import ContextVar
from dotenv import load_dotenv

load_dotenv()


# Context variables for request-scoped logging
transaction_context = ContextVar("transaction_id", default="")
user_context = ContextVar("user_id", default="")


class ContextPreservingLogger:
    """Logger wrapper that preserves the original caller's context"""

    def __init__(self, logger):
        self._logger = logger

    def _wrap_with_context(self, level: str, *args, **kwargs):
        # Capture context variables at call time, not when thread runs
        try:
            transaction_id = transaction_context.get()
            user_id = user_context.get()
        except LookupError:
            transaction_id = ""
            user_id = ""

        # Format message from args
        if len(args) > 0:
            if len(args) == 1:
                message = args[0]
            else:
                try:
                    message = args[0] % args[1:] if len(args) > 1 else args[0]
                except (TypeError, ValueError):
                    message = " ".join(str(arg) for arg in args)
        else:
            message = ""

        # Process structured logging data efficiently
        extra_data = kwargs.pop("extra", {}) if "extra" in kwargs else {}
        team_id = kwargs.pop("team_id", "") if "team_id" in kwargs else ""

        # Create a copy of kwargs to avoid thread safety issues
        kwargs_copy = kwargs.copy() if kwargs else {}

        # Define the actual logging function to run in a thread
        def do_logging():
            try:
                # Create a new bound logger with all context
                contextual_logger = self._logger.bind(
                    transaction_id=transaction_id,
                    user_id=user_id,
                    team_id=team_id,
                    **extra_data,
                )

                # Get and call the appropriate logging method
                log_method = getattr(contextual_logger, level.lower())
                log_method(message, **kwargs_copy)
            except Exception as e:
                # Failsafe for any errors in the logging thread
                # Print to stderr directly as a last resort
                print(f"Error in logging thread: {e}", file=sys.stderr)

        # Start a daemon thread for logging
        # Daemon threads don't prevent the program from exiting
        thread = threading.Thread(target=do_logging, daemon=True)
        thread.start()

    def info(self, *args, **kwargs):
        self._wrap_with_context("INFO", *args, **kwargs)

    def error(self, *args, **kwargs):
        self._wrap_with_context("ERROR", *args, **kwargs)

    def warning(self, *args, **kwargs):
        self._wrap_with_context("WARNING", *args, **kwargs)

    def debug(self, *args, **kwargs):
        self._wrap_with_context("DEBUG", *args, **kwargs)


class LoggerManager:
    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not LoggerManager._initialized:
            self._setup_logger()
            LoggerManager._initialized = True

    @staticmethod
    def _setup_logger(initial_level=None):
        # Use LOG_LEVEL environment variable if available, otherwise default to INFO
        if initial_level is None:
            #TODO: change logging level to INFO
            initial_level = os.getenv("LOG_LEVEL", "DEBUG")

        my_format = (
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "Microservice: <cyan>Cockpit-GenAI-Restrc-Query</cyan> | "
            "Transaction ID: <cyan>{extra[transaction_id]}</cyan> | "
            "User ID: <cyan>{extra[user_id]}</cyan> | "
            "Team ID: <cyan>{extra[team_id]}</cyan> | "
            "Exception: <cyan>{exception}</cyan> | "
            "Message: <cyan>{message}</cyan>"
        )

        # Remove default logger
        loguru_logger.remove()

        # Only add file handler if KEYVAULT_ENV is not an empty string
        keyvault_env = os.getenv("KEYVAULT_ENV", "")
        if keyvault_env != "":
            # Add file handler with both time and size based rotation
            loguru_logger.add(
                "logs/app_{time:YYYY-MM-DD}.log",
                rotation="50 MB",  # Rotate at 50MB
                retention="10 days",
                level=initial_level,
                format=my_format,
                serialize=True,
                enqueue=True,  # Thread-safe logging
                backtrace=True,
                diagnose=True,
                catch=True,  # Catch errors within logging to prevent app crashes
            )

        # Add console handler
        loguru_logger.add(
            sys.stderr,
            level=initial_level,
            format=my_format,
            enqueue=True,
            catch=True,  # Catch errors within logging to prevent app crashes
        )

    def get_logger(self):
        return ContextPreservingLogger(loguru_logger)


# Global logger instance
logger_manager = LoggerManager()


def get_logger():
    return logger_manager.get_logger()
