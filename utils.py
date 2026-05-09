"""
UTILITIES MODULE - CORE HELPERS
-------------------------------
This module provides shared, low-level utility functions used across the 
entire routing engine. It handles data ingestion and standardized 
temporal conversions to ensure robust mathematical operations on time.
"""

import json
from datetime import timedelta
from typing import Dict, Any

def parse_time(time_str: str) -> timedelta:
    """
    Converts a standard HH:MM time string into a Python timedelta object.
    
    Args:
        time_str: A string representing time in 'HH:MM' format.

    Returns:
        A datetime.timedelta object representing the exact duration from midnight.
        Returns an empty timedelta (0 seconds) if the input string is empty.
    """
    # Safety check for missing or malformed data in the JSON/GTFS source
    if not time_str:
        return timedelta()
        
    # Extract hours and minutes
    h, m = map(int, time_str.split(':'))
    
    # timedelta inherently calculates overflow (e.g., 25:30 becomes 1 day, 1 hr, 30 mins)
    return timedelta(hours=h, minutes=m)

def load_network_data(filepath: str) -> Dict[str, Any]:
    """
    Ingests the JSON configuration file containing the railway topology, 
    shift constraints, and break rules.
    Strictly enforces UTF-8 encoding during the file read operation. 
    This is critical for processing Italian railway datasets, ensuring 
    that station names with special characters or accents (e.g., 'Città Studi') 
    do not trigger decoding errors during graph traversal or visualization.

    Args:
        filepath: The relative or absolute path to the JSON data file.

    Returns:
        A dictionary containing the parsed JSON data.
    """
    with open(filepath, 'r', encoding='utf-8') as file:
        return json.load(file)