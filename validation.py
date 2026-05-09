"""
VALIDATION MODULE - LOGISTICAL CONSTRAINT CHECKER
-------------------------------------------------
This module provides utility functions to validate meal break constraints
against train shift timelines. It handles time intersections, boundary 
validation at stations, and dynamic prioritization of meal windows.
"""

from datetime import timedelta
from typing import List, Tuple, Dict, Any, Optional
from utils import parse_time

def format_timedelta(td: timedelta) -> str:
    """
    Converts a timedelta object back to a standard HH:MM string format.
    
    Args:
        td: The timedelta object to format.
    Returns:
        A string formatted as 'HH:MM'.
    """
    total_seconds = int(td.total_seconds())
    hours = (total_seconds // 3600) % 24
    minutes = (total_seconds % 3600) // 60
    return f"{hours:02d}:{minutes:02d}"

def check_break_overlap(wait_start: timedelta, wait_end: timedelta, 
                        window_start: timedelta, window_end: timedelta, 
                        min_duration: int) -> bool:
    """
    Determines if the intersection between a waiting period and a meal window 
    satisfies the minimum duration requirement.
    This is the core logic used to validate if a driver can legally eat during 
    a specific gap in the schedule.

    Args:
        wait_start: Start of the driver's idle/waiting time.
        wait_end: End of the driver's idle/waiting time.
        window_start: Start of the legal meal window (e.g., Lunch start).
        window_end: End of the legal meal window (e.g., Lunch end).
        min_duration: Minimum required minutes for a valid break.

    Returns:
        True if the overlapping duration is >= min_duration, False otherwise.
    """
    # Calculate the intersection of the two intervals
    overlap_start = max(wait_start, window_start)
    overlap_end = min(wait_end, window_end)
    
    if overlap_end > overlap_start:
        overlap_minutes = (overlap_end - overlap_start).total_seconds() / 60.0
        return overlap_minutes >= min_duration
        
    return False

def validate_boundary_breaks(path_indices: List[int], nodes: List[Dict[str, Any]], 
                             constraints: Dict[str, Any], break_rules: Dict[str, Any],
                             allowed_windows: List[str]) -> Tuple[bool, str, List[str]]:
    """
    Validates if a specific path allows for mandatory breaks at the terminal stations.
    This function implements an 'AND' logic: the path is considered valid only if 
    ALL windows listed in 'allowed_windows' are satisfied either at the start 
    station (S) or the end station (T).

    Args:
        path_indices: List of train indices in the current path.
        nodes: Global list of train trips.
        constraints: Dictionary containing shift start/end stations and times.
        break_rules: Rules defining meal windows and enabled stations.
        allowed_windows: Keys of the meal windows that must be satisfied.

    Returns:
        A tuple (is_valid, status_message, list_of_fulfilled_windows).
    """
    if not path_indices:
        return False, "No path provided.", []

    S = constraints['start_station']
    T = constraints['end_station']
    shift_start = parse_time(constraints['arrival_at_S'])
    shift_end = parse_time(constraints['departure_from_T'])
    
    min_duration = break_rules['min_duration_minutes']
    enabled_stations = break_rules['enabled_stations']
    
    first_train = nodes[path_indices[0]]
    last_train = nodes[path_indices[-1]]
    
    fulfilled_windows = []
    
    for win_key in allowed_windows:
        w_start, w_end = map(parse_time, break_rules[win_key])
        found_for_this_window = False
        
        # 1. Check for break fulfillment at the Start Station (S)
        if S in enabled_stations:
            dep_time_first = parse_time(first_train['dep_time'])
            if check_break_overlap(shift_start, dep_time_first, w_start, w_end, min_duration):
                fulfilled_windows.append(win_key)
                found_for_this_window = True
                
        # 2. Check for break fulfillment at the End Station (T) 
        # (Only checked if the specific window wasn't already satisfied at S)
        if not found_for_this_window and T in enabled_stations:
            arr_time_last = parse_time(last_train['arr_time'])
            if check_break_overlap(arr_time_last, shift_end, w_start, w_end, min_duration):
                fulfilled_windows.append(win_key)

    # Boolean logic: all requested windows must be present in the fulfilled list
    is_valid = len(fulfilled_windows) == len(allowed_windows)
    
    if is_valid:
        return True, "Success: All required breaks satisfied at boundaries.", fulfilled_windows
    
    return False, f"Failure: {len(fulfilled_windows)}/{len(allowed_windows)} required breaks possible at boundaries.", fulfilled_windows

def get_break_details(path_indices: List[int], nodes: List[Dict[str, Any]], 
                      break_window: List[str], min_duration: int, 
                      enabled_stations: List[str], constraints: Dict[str, Any]) -> Optional[Tuple[str, str, str, int]]:
    """
    Identifies the exact spatial and temporal coordinates of a taken break.
    This function is crucial for the UI/Gantt component, as it converts 
    a logical 'True' (break taken) into specific data (Station, Start, End, Duration).

    Args:
        path_indices: Path node indices.
        nodes: Train data.
        break_window: The [start, end] time strings for the window.
        min_duration: Min minutes required.
        enabled_stations: List of stations allowing breaks.
        constraints: Shift constraints.

    Returns:
        A tuple (station_name, start_time_str, end_time_str, duration_mins) or None.
    """
    window_start, window_end = map(parse_time, break_window)

    def extract_overlap(w_start: timedelta, w_end: timedelta) -> Tuple[str, str, int]:
        """Internal helper to calculate and format exact overlap timestamps."""
        overlap_start = max(w_start, window_start)
        overlap_end = min(w_end, window_end)
        wait_mins = int((overlap_end - overlap_start).total_seconds() / 60)
        return format_timedelta(overlap_start), format_timedelta(overlap_end), wait_mins

    # 1. Search BEFORE the first train (Shift Start/Depot)
    first_train = nodes[path_indices[0]]
    shift_start = parse_time(constraints['arrival_at_S'])
    first_dep = parse_time(first_train['dep_time'])

    if first_train['dep_station'] in enabled_stations and first_dep >= shift_start:
        if check_break_overlap(shift_start, first_dep, window_start, window_end, min_duration):
            b_start, b_end, wait_mins = extract_overlap(shift_start, first_dep)
            return first_train['dep_station'], b_start, b_end, wait_mins

    # 2. Search DURING intermediate transfers (Train changes or station waits)
    for i in range(len(path_indices) - 1):
        curr_train = nodes[path_indices[i]]
        next_train = nodes[path_indices[i+1]]
        station = curr_train['arr_station']

        if station in enabled_stations:
            arr = parse_time(curr_train['arr_time'])
            dep = parse_time(next_train['dep_time'])
            if check_break_overlap(arr, dep, window_start, window_end, min_duration):
                b_start, b_end, wait_mins = extract_overlap(arr, dep)
                return station, b_start, b_end, wait_mins

    # 3. Search AFTER the last train (Shift End/Depot arrival)
    last_train = nodes[path_indices[-1]]
    shift_end = parse_time(constraints['departure_from_T'])
    last_arr = parse_time(last_train['arr_time'])

    if last_train['arr_station'] in enabled_stations and shift_end >= last_arr:
        if check_break_overlap(last_arr, shift_end, window_start, window_end, min_duration):
            b_start, b_end, wait_mins = extract_overlap(last_arr, shift_end)
            return last_train['arr_station'], b_start, b_end, wait_mins

    return None

def get_active_break_window(shift_start_str: str, shift_end_str: str, break_rules: Dict[str, Any]) -> List[Tuple[Optional[List[str]], str]]:
    """
    Identifies which meal windows overlap with the current shift and prioritizes them.
    The function calculates the duration of the intersection between the shift 
    and each meal window. It then sorts the windows by overlap duration (descending). 
    This ensures the algorithm focuses on the most significant meal for the given shift.

    Args:
        shift_start_str: Start time of the shift (HH:MM).
        shift_end_str: End time of the shift (HH:MM).
        break_rules: Rules containing lunch and dinner definitions.

    Returns:
        A list of active window objects (([start, end], name)) sorted by relevance.
    """
    shift_start = parse_time(shift_start_str)
    shift_end = parse_time(shift_end_str)
    
    windows = [
        (break_rules['lunch_window'], "LUNCH"),
        (break_rules['dinner_window'], "DINNER")
    ]
    
    active_windows = []
    for window_times, window_name in windows:
        w_start, w_end = map(parse_time, window_times)
        
        # Calculate intersection
        overlap_start = max(shift_start, w_start)
        overlap_end = min(shift_end, w_end)
        overlap_sec = (overlap_end - overlap_start).total_seconds()
        
        if overlap_sec > 0:
            active_windows.append(((window_times, window_name), overlap_sec))
            
    # Case: No overlap found (short shifts or unusual hours)
    if not active_windows:
        return [(None, "NO_BREAK")]
        
    # Priority sorting: Most relevant meal (largest overlap) first
    active_windows.sort(key=lambda x: x[1], reverse=True)
    return [item[0] for item in active_windows]