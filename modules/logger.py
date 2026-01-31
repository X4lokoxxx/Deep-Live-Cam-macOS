"""
Structured logging system for Deep-Live-Cam.

This module provides a centralized logging configuration using Python's
built-in logging module with structured output for better debugging and monitoring.
"""

import logging
import sys
from pathlib import Path
from typing import Optional
from datetime import datetime
import json


class StructuredFormatter(logging.Formatter):
    """Custom formatter that outputs structured JSON logs."""
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        # Add extra fields if present
        if hasattr(record, "extra_data"):
            log_data["extra"] = record.extra_data
        
        return json.dumps(log_data)


class ColoredConsoleFormatter(logging.Formatter):
    """Formatter with color support for console output."""
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
        'RESET': '\033[0m'        # Reset
    }
    
    def format(self, record: logging.LogRecord) -> str:
        # Add color to level name
        levelname = record.levelname
        if levelname in self.COLORS:
            record.levelname = f"{self.COLORS[levelname]}{levelname}{self.COLORS['RESET']}"
        
        # Format the message
        formatted = super().format(record)
        
        # Reset levelname for next use
        record.levelname = levelname
        
        return formatted


def setup_logger(
    name: str = "deep_live_cam",
    level: str = "INFO",
    log_dir: Optional[Path] = None,
    console_output: bool = True,
    file_output: bool = True,
    structured: bool = False
) -> logging.Logger:
    """
    Set up a logger with console and/or file handlers.
    
    Args:
        name: Logger name
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: Directory for log files (default: ./logs)
        console_output: Enable console output
        file_output: Enable file output
        structured: Use structured JSON format for file logs
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))
    
    # Remove existing handlers to avoid duplicates
    logger.handlers.clear()
    
    # Console handler
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, level.upper()))
        
        console_format = ColoredConsoleFormatter(
            fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_format)
        logger.addHandler(console_handler)
    
    # File handler
    if file_output:
        if log_dir is None:
            log_dir = Path("logs")
        
        log_dir.mkdir(parents=True, exist_ok=True)
        
        # Create log file with timestamp
        timestamp = datetime.now().strftime("%Y%m%d")
        log_file = log_dir / f"deep_live_cam_{timestamp}.log"
        
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(getattr(logging, level.upper()))
        
        if structured:
            file_format = StructuredFormatter()
        else:
            file_format = logging.Formatter(
                fmt='%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(funcName)s:%(lineno)d - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
        
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
    
    return logger


def get_logger(name: str = "deep_live_cam") -> logging.Logger:
    """
    Get or create a logger instance.
    
    Args:
        name: Logger name (typically module name)
    
    Returns:
        Logger instance
    """
    return logging.getLogger(name)


class LoggerAdapter(logging.LoggerAdapter):
    """
    Logger adapter that adds extra context to log messages.
    
    Usage:
        logger = LoggerAdapter(get_logger(), {"component": "face_swapper"})
        logger.info("Processing frame", extra_data={"frame_num": 42})
    """
    
    def process(self, msg, kwargs):
        # Add extra data to the record
        if "extra_data" in kwargs:
            extra_data = kwargs.pop("extra_data")
            if "extra" not in kwargs:
                kwargs["extra"] = {}
            kwargs["extra"]["extra_data"] = {**self.extra, **extra_data}
        else:
            if "extra" not in kwargs:
                kwargs["extra"] = {}
            kwargs["extra"]["extra_data"] = self.extra
        
        return msg, kwargs


# Performance logging utilities
class PerformanceLogger:
    """Context manager for logging performance metrics."""
    
    def __init__(self, logger: logging.Logger, operation: str):
        self.logger = logger
        self.operation = operation
        self.start_time = None
    
    def __enter__(self):
        self.start_time = datetime.now()
        self.logger.debug(f"Starting {self.operation}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = (datetime.now() - self.start_time).total_seconds()
        
        if exc_type is None:
            self.logger.info(
                f"Completed {self.operation}",
                extra={"extra_data": {"duration_seconds": duration}}
            )
        else:
            self.logger.error(
                f"Failed {self.operation}",
                extra={"extra_data": {"duration_seconds": duration, "error": str(exc_val)}}
            )
        
        return False  # Don't suppress exceptions


# Global logger instance (initialized on first import)
_default_logger: Optional[logging.Logger] = None


def init_logging(level: str = "INFO", log_dir: Optional[Path] = None) -> logging.Logger:
    """
    Initialize the global logging system.
    
    This should be called once at application startup.
    
    Args:
        level: Logging level
        log_dir: Directory for log files
    
    Returns:
        Configured logger instance
    """
    global _default_logger
    _default_logger = setup_logger(
        name="deep_live_cam",
        level=level,
        log_dir=log_dir,
        console_output=True,
        file_output=True,
        structured=False
    )
    return _default_logger


def get_default_logger() -> logging.Logger:
    """Get the default logger, initializing if necessary."""
    global _default_logger
    if _default_logger is None:
        _default_logger = init_logging()
    return _default_logger
