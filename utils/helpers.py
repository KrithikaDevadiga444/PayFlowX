import re
import uuid
import logging
import os
import json
from logging.handlers import RotatingFileHandler

# Define log file path in workspace directory
LOG_FILE_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'payflowx.log'))

class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            log_record.update(record.extra_data)
        return json.dumps(log_record)

# Create custom logger
logger = logging.getLogger("PayFlowX")
logger.setLevel(logging.INFO)

# Setup handlers if not already configured
if not logger.handlers:
    formatter = JsonFormatter()

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler
    try:
        file_handler = RotatingFileHandler(LOG_FILE_PATH, maxBytes=10*1024*1024, backupCount=5)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        print(f"Failed to initialize file logger: {e}")

def log_structured(level: str, message: str, extra_data: dict = None):
    """
    Log a structured event using the custom JSON formatter.
    """
    if extra_data is None:
        extra_data = {}
    extra = {"extra_data": extra_data}
    lvl = level.lower()
    if lvl == 'info':
        logger.info(message, extra=extra)
    elif lvl == 'warning':
        logger.warning(message, extra=extra)
    elif lvl == 'error':
        logger.error(message, extra=extra)
    else:
        logger.debug(message, extra=extra)

def generate_id(prefix: str) -> str:
    """
    Generates a unique prefixed ID.
    Examples:
        generate_id('tx') -> 'tx_f47ac10b-58cc-4372-a567-0e02b2c3d479'
        generate_id('rf') -> 'rf_e2b9c811-f2a4-92ef-...'
    """
    unique_suffix = str(uuid.uuid4())
    return f"{prefix}_{unique_suffix}"

def is_valid_email(email: str) -> bool:
    """Validates email format using regex."""
    if not email:
        return False
    pattern = r'^[\w\.-]+@[\w\.-]+\.\w+$'
    return bool(re.match(pattern, email))

def is_valid_card(card_number: str) -> bool:
    """
    Checks if card number is valid using the Luhn Algorithm.
    Useful for QA/Testing verification endpoints.
    """
    # Remove whitespace/hyphens
    card_number = re.sub(r'\D', '', card_number)
    if not card_number or not (13 <= len(card_number) <= 19):
        return False
        
    total = 0
    num_digits = len(card_number)
    oddeven = num_digits & 1
    
    for count in range(num_digits):
        digit = int(card_number[count])
        if not ((count & 1) ^ oddeven):
            digit = digit * 2
            if digit > 9:
                digit = digit - 9
        total += digit
        
    return (total % 10) == 0

def clean_request_data(data: dict) -> dict:
    """Strip string whitespace recursively from request data dictionary."""
    if not isinstance(data, dict):
        return data
    return {k: (v.strip() if isinstance(v, str) else clean_request_data(v) if isinstance(v, dict) else v) for k, v in data.items()}
