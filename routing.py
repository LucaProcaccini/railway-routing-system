"""
ROUTING ORCHESTRATOR MODULE
---------------------------
This module acts as the central controller for the routing engine. It parses 
scenario configurations, determines relevant meal windows, and orchestrates 
the execution flow between pathfinding algorithms, validation logic, 
and graphical visualization.
"""

from datetime import timedelta
from typing import List, Dict, Any, Optional, Tuple, Union
from utils import parse_time
from algorithms import (
    find_earliest_arrival_path, 
    find_latest_departure_path, 
    find_path_with_multiple_breaks, 
    find_latest_departure_from_depot_with_breaks
)
from validation import validate_boundary_breaks, get_break_details, get_active_break_window
from visualization import plot_shift_gantt

def _format_time_str(td: timedelta) -> str:
    """
    Helper utility to format timedelta objects back to HH:MM strings safely.
    
    Args:
        td: timedelta object to format.
    Returns:
        Formatted HH:MM string.
    """
    total_seconds = int(td.total_seconds())
    hours = (total_seconds // 3600) % 24
    minutes = (total_seconds % 3600) // 60
    return f"{hours:02d}:{minutes:02d}"

def _get_eval_window(scenario: str, arrival_s: str, departure_t: str) -> Tuple[str, str]:
    """
    Calculates a dynamic 3-hour evaluation window for depot commutes.
    This ensures that when a driver is moving to or from a depot, the engine 
    scans a realistic time range to identify relevant meal windows.

    Args:
        scenario: The type of shift scenario.
        arrival_s: Planned start time at work station.
        departure_t: Planned end time at work station.
    Returns:
        A tuple of (start_time, end_time) strings.
    """
    if scenario == 'inizio_turno':
        end_dt = parse_time(departure_t)
        # 3-hour buffer before shift start to detect pre-shift meals
        start_dt = end_dt - timedelta(hours=3)
        start_str = "00:00" if start_dt.total_seconds() < 0 else _format_time_str(start_dt)
        return start_str, departure_t
        
    elif scenario == 'fine_turno':
        start_dt = parse_time(arrival_s)
        # 3-hour buffer after shift end to detect post-shift meals
        end_dt = start_dt + timedelta(hours=3)
        end_str = "23:59" if end_dt.total_seconds() >= 86400 else _format_time_str(end_dt)
        return arrival_s, end_str
        
    return arrival_s, departure_t

def print_path(path_name: str, path_indices: List[int], nodes: List[Dict[str, Any]], 
               constraints: Dict[str, Any], break_rules: Dict[str, Any], 
               is_intermediate: bool = False, window_key: Optional[str] = None, 
               requires_break: bool = True, allowed_windows: Optional[List[str]] = None) -> bool:
    """
    Orchestrates the terminal output, logistical validation, and Gantt generation 
    for a calculated path.

    Args:
        path_name: Description of the path.
        path_indices: The resulting list of train indices.
        nodes: Global train data.
        constraints: Shift timing and station constraints.
        break_rules: Break window definitions.
        is_intermediate: Flag for paths that took breaks between trains.
        window_key: Primary break window ID.
        requires_break: Boolean flag if the shift timeline actually needs a meal.
        allowed_windows: List of all windows that must be satisfied.

    Returns:
        True if the path is logistically valid, False otherwise.
    """
    print(f"\n--- {path_name} Path ---")
    if not path_indices:
        print(f"No valid {path_name} path found.")
        return False
        
    for idx in path_indices:
        train = nodes[idx]
        print(f"{train['train_id']}: {train['dep_station']} ({train['dep_time']}) -> {train['arr_station']} ({train['arr_time']})")
        
    print(f"\n--- {path_name} Break Validation ---")

    is_valid = False
    all_details = []

    # Scenario A: The shift is too short or timed such that no break is legally required
    if not requires_break:
        print("Success: No break required for this specific shift timing.")
        is_valid = True
    
    # Scenario B: Path was specifically calculated to include intermediate breaks
    elif is_intermediate:
        windows_to_check = allowed_windows if allowed_windows else ([window_key] if window_key else [])
        is_valid = True
        
        for wk in windows_to_check:
            det = get_break_details(
                path_indices, nodes, break_rules[wk], 
                break_rules['min_duration_minutes'], break_rules['enabled_stations'],
                constraints
            )
            if det:
                station, b_start, b_end, duration = det
                print(f"Success: Valid {wk.split('_')[0]} break taken at station {station}.")
                print(f"Details: Legal meal break from {b_start} to {b_end} ({duration} minutes).")
                all_details.append(det)
            else:
                print(f"Error: Could not explicitly locate the {wk.split('_')[0]} break in the path.")
                is_valid = False
    
    # Scenario C: Standard paths (P1/P2) where breaks are checked at boundary stations (S or T)
    else:
        windows_to_check = allowed_windows if allowed_windows else (
            [window_key] if window_key else ['lunch_window', 'dinner_window']
        )
        is_valid, message, fulfilled_windows = validate_boundary_breaks(
            path_indices, nodes, constraints, break_rules, allowed_windows=windows_to_check
        )
        print(message)
        
        if is_valid and fulfilled_windows:
            window_key = fulfilled_windows[0]
            for fw in fulfilled_windows:
                temp_det = get_break_details(
                    path_indices, nodes, break_rules[fw], 
                    break_rules['min_duration_minutes'], break_rules['enabled_stations'],
                    constraints
                )
                if temp_det:
                    _, b_start, b_end, duration = temp_det
                    print(f"Details: Legal meal break ({fw.split('_')[0]}) from {b_start} to {b_end} ({duration} minutes).")
                    all_details.append(temp_det)

    # Graphical visualization
    plot_shift_gantt(path_name, path_indices, nodes, break_rules, window_key, break_details=all_details)
        
    return is_valid

def run_routing_scenario(json_data: Dict[str, Any], nodes: List[Dict[str, Any]], 
                         graph: Dict[int, Any], reverse_graph: Dict[int, Any]) -> Optional[Union[List[int], List[List[int]]]]:
    """
    Main Orchestrator: Decides which algorithms to run based on the user-defined scenario.
    This function handles the 'Smart Localization' of meal windows and the fallback 
    logic from simple boundary validation to complex stateful Dijkstra searches.
    """
    constraints = json_data['shift_constraints']
    break_rules = json_data['break_rules']
    
    scenario = constraints.get('scenario', 'standard')
    depot_station = constraints.get('depot_station')
    S = constraints['start_station']
    arrival_at_S = constraints['arrival_at_S']
    T = constraints['end_station']
    departure_from_T = constraints['departure_from_T']
    min_dur = break_rules['min_duration_minutes']
    enabled = break_rules['enabled_stations']
    
    # Ensure depot is always a valid break station
    if depot_station and depot_station not in enabled:
        enabled.append(depot_station)
        
    # --- SMART WINDOW LOCALIZATION ---
    # Detect which meal windows are relevant based on the shift's temporal footprint
    eval_start, eval_end = _get_eval_window(scenario, arrival_at_S, departure_from_T)
    active_windows = get_active_break_window(eval_start, eval_end, break_rules)
    
    # For Depot commutes, we focus on the single most relevant meal window
    if scenario in ['inizio_turno', 'fine_turno'] and active_windows[0][1] != "NO_BREAK":
        active_windows = [active_windows[0]]
        
    requires_break = (active_windows[0][1] != "NO_BREAK")
    
    active_window_keys = []
    if requires_break:
        for w, b_name in active_windows:
            print(f"--- Automated Break Detection: {b_name} window active ({w[0]} - {w[1]}) ---")
            active_window_keys.append('lunch_window' if b_name == "LUNCH" else 'dinner_window')
    else:
        print("--- Automated Break Detection: NO BREAK REQUIRED for this commute ---")

    # --- ROUTING LOGIC: STANDARD SCENARIO ---
    if scenario == 'standard':
        print("\nExecuting STANDARD scenario (S -> T)...")
        # Step 1: Attempt standard Earliest Arrival and Latest Departure
        p1_indices = find_earliest_arrival_path(nodes, graph, S, arrival_at_S, T, departure_from_T)
        p1_valid = print_path("P1 (Earliest Arrival)", p1_indices, nodes, constraints, break_rules, requires_break=requires_break, allowed_windows=active_window_keys)
        
        p2_indices = find_latest_departure_path(nodes, reverse_graph, S, arrival_at_S, T, departure_from_T)
        p2_valid = print_path("P2 (Latest Departure)", p2_indices, nodes, constraints, break_rules, requires_break=requires_break, allowed_windows=active_window_keys)
        
        print("\n=========================================")
        if not requires_break:
            print("SYSTEM STATUS: Valid shift found. No breaks required by regulations.")
            return p1_indices
            
        if p1_valid or p2_valid:
            print("SYSTEM STATUS: Valid shift found at boundaries. No need to calculate intermediate breaks.")
            return p1_indices if p1_valid else p2_indices
            
        # Step 2: Fallback to Multi-Break Dijkstra if boundary checks fail
        print("SYSTEM STATUS: Boundary breaks failed. Calculating Multi-Break Intermediate path...")
        p_indices = find_path_with_multiple_breaks(nodes, graph, S, arrival_at_S, T, departure_from_T, active_windows, min_dur, enabled)
        
        primary_key = active_window_keys[0] if active_window_keys else None
        print_path("Multi-Break Intermediate Path", p_indices, nodes, constraints, break_rules, is_intermediate=True, window_key=primary_key, requires_break=requires_break, allowed_windows=active_window_keys)
        
        if not p_indices:
            print("\n!!! CRITICAL FAILURE: The schedule is impossible under current constraints. !!!")
            return None
        return [p_indices]
    
    # --- ROUTING LOGIC: PULL-OUT SCENARIO (Depot -> Work) ---
    elif scenario == 'inizio_turno':
        print(f"\nExecuting PULL-OUT scenario (Depot: {depot_station} -> Work: {T})...")
        
        temp_constraints = constraints.copy()
        temp_constraints.update({'start_station': depot_station, 'arrival_at_S': "00:00"})
        
        p2_indices = find_latest_departure_path(nodes, reverse_graph, depot_station, "00:00", T, departure_from_T)
        
        if p2_indices:
            # Dynamic re-evaluation based on actual train departure to avoid "phantom" breaks
            actual_dep = nodes[p2_indices[0]]['dep_time']
            actual_windows = get_active_break_window(actual_dep, departure_from_T, break_rules)
            
            actual_requires_break = (actual_windows[0][1] != "NO_BREAK")
            actual_window_keys = ['lunch_window' if b == "LUNCH" else 'dinner_window' for w, b in actual_windows] if actual_requires_break else []
            
            p2_valid = print_path("P2 Pull-Out (Latest Departure)", p2_indices, nodes, temp_constraints, break_rules, requires_break=actual_requires_break, allowed_windows=actual_window_keys)
            
            print("\n=========================================")
            if not actual_requires_break:
                print("SYSTEM STATUS: Valid commute found. Actual travel time requires no breaks.")
                return p2_indices

            if p2_valid:
                print("SYSTEM STATUS: Valid boundary break found at depot. No need for intermediate break.")
                return p2_indices
                
        # Fallback to stateful search for commute with break
        print("SYSTEM STATUS: Boundary break failed. Calculating Pull-Out with intermediate break...")
        path = find_latest_departure_from_depot_with_breaks(nodes, reverse_graph, depot_station, T, departure_from_T, active_windows, min_dur, enabled)
        
        primary_key = active_window_keys[0] if active_window_keys else None
        print_path("Pull-Out with Break", path, nodes, temp_constraints, break_rules, is_intermediate=True, window_key=primary_key, requires_break=requires_break, allowed_windows=active_window_keys)
        
        if not path: print("\n!!! CRITICAL FAILURE: The schedule is impossible under current constraints. !!!")
        return path

    # --- ROUTING LOGIC: PULL-IN SCENARIO (Work -> Depot) ---
    elif scenario == 'fine_turno':
        print(f"\nExecuting PULL-IN scenario (Work: {S} -> Depot: {depot_station})...")
        
        temp_constraints = constraints.copy()
        temp_constraints.update({'end_station': depot_station, 'departure_from_T': "23:59"})
        
        p1_indices = find_earliest_arrival_path(nodes, graph, S, arrival_at_S, depot_station, "23:59")
        
        if p1_indices:
            # Dynamic re-evaluation based on actual arrival to avoid phantom breaks
            actual_arr = nodes[p1_indices[-1]]['arr_time']
            actual_windows = get_active_break_window(arrival_at_S, actual_arr, break_rules)
            
            actual_requires_break = (actual_windows[0][1] != "NO_BREAK")
            actual_window_keys = ['lunch_window' if b == "LUNCH" else 'dinner_window' for w, b in actual_windows] if actual_requires_break else []
            
            p1_valid = print_path("P1 Pull-In (Earliest Arrival)", p1_indices, nodes, temp_constraints, break_rules, requires_break=actual_requires_break, allowed_windows=actual_window_keys)
            
            print("\n=========================================")
            if not actual_requires_break:
                print("SYSTEM STATUS: Valid commute found. Actual travel time requires no breaks.")
                return p1_indices

            if p1_valid:
                print("SYSTEM STATUS: Valid boundary break found at station/depot. No need for intermediate break.")
                return p1_indices
                
        # Fallback to stateful search for commute with break
        print("SYSTEM STATUS: Boundary break failed. Calculating Pull-In with intermediate break...")
        path = find_path_with_multiple_breaks(nodes, graph, S, arrival_at_S, depot_station, "23:59", active_windows, min_dur, enabled)
        
        primary_key = active_window_keys[0] if active_window_keys else None
        print_path("Pull-In with Break", path, nodes, temp_constraints, break_rules, is_intermediate=True, window_key=primary_key, requires_break=requires_break, allowed_windows=active_window_keys)
        
        if not path: print("\n!!! CRITICAL FAILURE: The schedule is impossible under current constraints. !!!")
        return path
        
    print(f"Error: Unknown scenario '{scenario}'.")
    return None