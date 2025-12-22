"""
Centralized logging system for LCD Stats application.
Provides consistent logging across all modules.
"""
import logging
import sys
from typing import Optional
from pathlib import Path


class ColoredFormatter(logging.Formatter):
    """Custom formatter with color support for console output."""
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
        'RESET': '\033[0m'        # Reset
    }
    
    def format(self, record):
        # Add color to level name
        levelname = record.levelname
        if levelname in self.COLORS:
            record.levelname = f"{self.COLORS[levelname]}{levelname}{self.COLORS['RESET']}"
        
        # Format the message
        result = super().format(record)
        
        # Reset levelname for next use
        record.levelname = levelname
        
        return result


class AppLogger:
    """
    Application logger with module-specific prefixes.
    Provides consistent logging interface across the application.
    """
    
    _loggers = {}
    _initialized = False
    _log_level = logging.INFO
    
    @classmethod
    def setup(cls, level: int = logging.INFO, log_file: Optional[str] = None):
        """
        Initialize the logging system.
        
        Args:
            level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
            log_file: Optional file path for logging to file
        """
        if cls._initialized:
            return
        
        cls._log_level = level
        
        # Create logs directory if logging to file
        if log_file:
            log_path = Path(log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
        
        cls._initialized = True
    
    @classmethod
    def get_logger(cls, name: str) -> logging.Logger:
        """
        Get a logger for a specific module.
        
        Args:
            name: Module name (e.g., 'DataGatherer', 'ESP32', 'Weather')
            
        Returns:
            Configured logger instance
        """
        if not cls._initialized:
            cls.setup()
        
        if name in cls._loggers:
            return cls._loggers[name]
        
        # Create logger
        logger = logging.getLogger(f"lcdstats.{name}")
        logger.setLevel(cls._log_level)
        logger.propagate = False
        
        # Avoid duplicate handlers
        if not logger.handlers:
            # Console handler with colors
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(cls._log_level)
            
            # Format: [INFO] [DataGatherer] Message
            formatter = ColoredFormatter(
                fmt='[%(levelname)s] [%(name)s] %(message)s',
                datefmt='%H:%M:%S'
            )
            console_handler.setFormatter(formatter)
            logger.addHandler(console_handler)
        
        cls._loggers[name] = logger
        return logger
    
    @classmethod
    def set_level(cls, level: int):
        """
        Change logging level for all loggers.
        
        Args:
            level: New logging level
        """
        cls._log_level = level
        for logger in cls._loggers.values():
            logger.setLevel(level)
            for handler in logger.handlers:
                handler.setLevel(level)


# Convenience function for quick logger access
def get_logger(module_name: str) -> logging.Logger:
    """
    Get a logger for the specified module.
    
    Usage:
        from logger import get_logger
        logger = get_logger('DataGatherer')
        logger.info("Started data collection")
    
    Args:
        module_name: Name of the module (will be shown in logs)
        
    Returns:
        Logger instance
    """
    return AppLogger.get_logger(module_name)