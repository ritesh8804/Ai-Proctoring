import logging
import sys
from datetime import datetime

class MinimalFormatter(logging.Formatter):
    """Minimal formatter for essential logs only"""
    
    def format(self, record):
        if record.levelno >= logging.ERROR:
            return f"[{datetime.now().strftime('%H:%M:%S')}] {record.levelname}: {record.getMessage()}"
        return ""

def setup_minimal_logging():
    """Setup minimal logging - only errors and critical messages"""
    
    # Set root logger to ERROR level
    logging.getLogger().setLevel(logging.ERROR)
    
    # Configure specific loggers to reduce noise
    loggers_to_silence = [
        'uvicorn',
        'uvicorn.access',
        'uvicorn.error', 
        'fastapi',
        'websockets',
        'asyncio',
        'PIL',
        'matplotlib',
        'tensorflow',
        'mediapipe'
    ]
    
    for logger_name in loggers_to_silence:
        logging.getLogger(logger_name).setLevel(logging.CRITICAL)
    
    # Setup console handler with minimal formatter
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.ERROR)
    console_handler.setFormatter(MinimalFormatter())
    
    # Clear existing handlers and add minimal handler
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(console_handler)
    
    return root_logger

def log_violation(violation_type, description, severity='INFO'):
    """Log violations with minimal output"""
    if severity in ['ERROR', 'CRITICAL']:
        print(f"[VIOLATION] {violation_type}: {description}")

def log_system(message, level='INFO'):
    """Log system messages minimally"""
    if level in ['ERROR', 'CRITICAL']:
        print(f"[SYSTEM] {message}")