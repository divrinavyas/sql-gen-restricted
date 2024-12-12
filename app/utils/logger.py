import os
import sys
from loguru import logger as loguru_logger
from contextvars import ContextVar
from dotenv import load_dotenv
from typing import Dict, Any, Optional

load_dotenv()


def get_caller_context(skip_modules: Optional[list] = None) -> Dict[str, Any]:
    """
    Get the context of the original caller by skipping specified modules.

    Args:
        skip_modules: List of module names to skip when looking for the caller
    """
    if skip_modules is None:
        skip_modules = ["logging_middleware", "context_preserving_logger"]

    frame = sys._getframe(1)
    try:
        while frame:
            module_name = frame.f_globals.get("__name__", "")
            if not any(skip in module_name for skip in skip_modules):
                return {
                    "file": frame.f_code.co_filename,
                    "function": frame.f_code.co_name,
                    "module": module_name,
                    "line": frame.f_lineno,
                }
            frame = frame.f_back
    finally:
        del frame

    return {"file": "unknown", "function": "unknown", "module": "unknown", "line": 0}


# Context variables for request-scoped logging
transaction_context = ContextVar("transaction_id", default=None)
user_context = ContextVar("user_id", default=0)


class ContextPreservingLogger:
    """Logger wrapper that preserves the original caller's context"""

    def __init__(self, logger):
        self._logger = logger

    def _wrap_with_context(self, level: str, *args, **kwargs):
        # Get request context
        try:
            # Get the context from the actual caller
            context = get_caller_context()
            transaction_id = transaction_context.get()
            user_id = user_context.get()
        except LookupError:
            transaction_id = ""
            user_id = ""

        if len(args) == 1:
            message = args[0]
        elif len(args) > 1:
            try:
                message = args[0] % args[1:] if len(args) > 1 else args[0]
            except TypeError:
                # Fallback to string formatting if % formatting fails
                message = " ".join(str(arg) for arg in args)
        else:
            message = ""

        # Create a new bound logger with all context
        contextual_logger = self._logger.bind(
            file=context["file"],
            function=context["function"],
            module=context["module"],
            line=context["line"],
            transaction_id=transaction_id,
            user_id=user_id,
            team_id=kwargs.get("team_id", ""),
        )

        # Get and call the appropriate logging method
        log_method = getattr(contextual_logger, level.lower())
        log_method(message, **kwargs)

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

    def _setup_logger(self, initial_level="INFO"):
        log_level = os.getenv("LOG_LEVEL", "INFO")
        my_format = (
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "Microservice: <cyan>Tab_Rstrct_SQLExec</cyan> | "
            "File: <cyan>{extra[file]}:{extra[line]}</cyan> | "
            "Class: <cyan>{extra[module]}</cyan> | "
            "Function: <cyan>{extra[function]}</cyan> | "
            "Transaction ID: <cyan>{extra[transaction_id]}</cyan> | "
            "User ID: <cyan>{extra[user_id]}</cyan> | "
            "Team ID: <cyan>{extra[team_id]}</cyan> | "
            "Exception: <cyan>{exception}</cyan> | "
            "Message: <cyan>{message}</cyan>"
        )

        # Remove default logger
        loguru_logger.remove()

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
        )

        # Add console handler
        loguru_logger.add(
            sys.stderr,
            level=initial_level,
            format=my_format,
            enqueue=True,
        )

    def get_logger(self):
        return ContextPreservingLogger(loguru_logger)


# Global logger instance
logger_manager = LoggerManager()


def get_logger():
    return logger_manager.get_logger()
