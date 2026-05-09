"""
CORE ALGORITHMS MODULE - TRAIN ROUTING ENGINE
----------------------------------------------
This module implements advanced pathfinding algorithms based on Dijkstra's 
to solve train routing problems with complex logistical constraints, 
such as mandatory meal breaks and multi-state tracking.
"""

import heapq
from typing import List, Dict, Any, Optional, Tuple
from datetime import timedelta
from validation import check_break_overlap
from utils import parse_time

def find_earliest_arrival_path(nodes: List[Dict[str, Any]], graph: Dict[int, List[Dict[str, Any]]], 
                               start_station: str, start_time_str: str, 
                               end_station: str, end_time_str: str) -> Optional[List[int]]:
    """
    Finds the P1 (Earliest Arrival Time) path using a modified Dijkstra's algorithm.
    
    The algorithm prioritizes reaching the destination as early as possible. 
    In the event of a tie in arrival time, it selects the path that departs 
    the latest from the origin to minimize total travel duration.

    Args:
        nodes: List of train trip dictionaries.
        graph: Adjacency list representing train connections.
        start_station: The name of the departure station.
        start_time_str: Earliest allowed departure time (HH:MM).
        end_station: The name of the destination station.
        end_time_str: Latest allowed arrival time (HH:MM).

    Returns:
        A list of node indices representing the optimal path, or None if no path exists.
    """
    start_time = parse_time(start_time_str)
    end_time = parse_time(end_time_str)
    
    pq = [] # Priority queue stores (arrival_time, negative_departure_time, node_index)
    best_costs = {} # Tracks the best (arrival, -departure) cost found for each node
    prev_nodes = {} # Stores pointers to rebuild the path
    
    # 1. Initialization: Identify all valid first trains departing from the start station
    for i, train in enumerate(nodes):
        if train['dep_station'] == start_station:
            dep_time = parse_time(train['dep_time'])
            arr_time = parse_time(train['arr_time'])
            
            if dep_time >= start_time and arr_time <= end_time:
                # Cost is a tuple: (Arrival Time, Negative Departure) for tie-breaking
                cost = (arr_time.total_seconds(), -dep_time.total_seconds())
                heapq.heappush(pq, (cost[0], cost[1], i))
                best_costs[i] = cost
                prev_nodes[i] = None
                
    # 2. Dijkstra's Exploration
    while pq:
        current_arr_sec, neg_initial_dep_sec, current_node_idx = heapq.heappop(pq)
        current_train = nodes[current_node_idx]
        
        # Termination condition: destination reached
        if current_train['arr_station'] == end_station:
            path_indices = []
            curr = current_node_idx
            while curr is not None:
                path_indices.append(curr)
                curr = prev_nodes.get(curr)
            return path_indices[::-1] # Reverse to get chronological order
            
        # Explore subsequent train connections
        for edge in graph.get(current_node_idx, []):
            next_idx = edge['next_node_idx']
            next_train = nodes[next_idx]
            next_arr_time = parse_time(next_train['arr_time'])
            
            # Prune paths exceeding the shift window
            if next_arr_time > end_time:
                continue
                
            next_arr_sec = next_arr_time.total_seconds()
            new_cost = (next_arr_sec, neg_initial_dep_sec)
            
            # Standard Dijkstra relaxation
            if next_idx not in best_costs or new_cost < best_costs[next_idx]:
                best_costs[next_idx] = new_cost
                prev_nodes[next_idx] = current_node_idx
                heapq.heappush(pq, (new_cost[0], new_cost[1], next_idx))
                
    return None

def find_latest_departure_path(nodes: List[Dict[str, Any]], reverse_graph: Dict[int, List[int]], 
                               start_station: str, start_time_str: str, 
                               end_station: str, end_time_str: str) -> Optional[List[int]]:
    """
    Finds the P2 (Latest Departure Time) path using a reverse Dijkstra approach.
    
    This algorithm starts from the destination and works backwards toward the origin.
    It prioritizes departing as late as possible from the start station.

    Args:
        nodes: List of train trip dictionaries.
        reverse_graph: Adjacency list representing backward train connections.
        start_station: The name of the departure station.
        start_time_str: Earliest allowed departure time (HH:MM).
        end_station: The name of the destination station.
        end_time_str: Latest allowed arrival time (HH:MM).

    Returns:
        A list of node indices representing the optimal path (S -> T).
    """
    start_time = parse_time(start_time_str)
    end_time = parse_time(end_time_str)
    
    pq = [] # Stores (-departure_time, arrival_time, node_index)
    best_costs = {}
    prev_nodes = {}
    
    # 1. Initialization: Find all trains arriving at the destination T within time limits
    for i, train in enumerate(nodes):
        if train['arr_station'] == end_station:
            arr_time = parse_time(train['arr_time'])
            if arr_time <= end_time:
                dep_time = parse_time(train['dep_time'])
                # Negative dep_time ensures that later departures are popped first from the min-heap
                cost = (-dep_time.total_seconds(), arr_time.total_seconds())
                heapq.heappush(pq, (cost[0], cost[1], i))
                best_costs[i] = cost
                prev_nodes[i] = None
                
    # 2. Backward Exploration through the reverse graph
    while pq:
        neg_dep_curr, arr_T_sec, curr_idx = heapq.heappop(pq)
        current_train = nodes[curr_idx]
        
        # Check if we successfully reached the start station S
        if current_train['dep_station'] == start_station and parse_time(current_train['dep_time']) >= start_time:
            path_indices = []
            curr = curr_idx
            while curr is not None:
                path_indices.append(curr)
                curr = prev_nodes.get(curr)
            # No reverse needed as we traced from destination back to origin
            return path_indices 
            
        for prev_idx in reverse_graph.get(curr_idx, []):
            prev_train = nodes[prev_idx]
            prev_dep = parse_time(prev_train['dep_time'])
            
            new_cost = (-prev_dep.total_seconds(), arr_T_sec)
            
            if prev_idx not in best_costs or new_cost < best_costs[prev_idx]:
                best_costs[prev_idx] = new_cost
                prev_nodes[prev_idx] = curr_idx
                heapq.heappush(pq, (new_cost[0], new_cost[1], prev_idx))
                
    return None

def find_path_with_multiple_breaks(nodes: List[Dict[str, Any]], graph: Dict[int, List[Dict[str, Any]]], 
                                   start_station: str, start_time_str: str, end_station: str, end_time_str: str, 
                                   active_windows: List[Tuple[List[str], str]], min_duration: int, 
                                   enabled_stations: List[str]) -> Optional[List[int]]:
    """
    Implements a Multi-Break Stateful Dijkstra to find a path fulfilling all meal requirements.
    
    The state is represented by a tuple (node_index, break_state_tuple), where 
    break_state_tuple is a tuple of booleans tracking which specific break windows 
    have been satisfied.

    Args:
        nodes: Train data.
        graph: Connection graph.
        start_station: origin.
        start_time_str: availability at origin.
        end_station: target destination.
        end_time_str: shift deadline.
        active_windows: List of required break times and names.
        min_duration: minimum minutes for a valid break.
        enabled_stations: list of stations where breaks are allowed.

    Returns:
        List of train indices representing the path, or None.
    """
    start_time = parse_time(start_time_str)
    end_time = parse_time(end_time_str)
    
    # Pre-parse break windows into timedelta for efficient overlap calculation
    parsed_windows = []
    for w_times, w_name in active_windows:
        parsed_windows.append((parse_time(w_times[0]), parse_time(w_times[1])))
        
    num_breaks = len(parsed_windows)
    initial_breaks = tuple([False] * num_breaks) # State: (False, False, ...)
    
    pq = [] 
    best_costs = {} # Keyed by (node_index, state_tuple)
    prev_nodes = {}
    
    # 1. Initialization: Check for breaks possible at the start station before the first train
    for i, train in enumerate(nodes):
        if train['dep_station'] == start_station:
            dep_time = parse_time(train['dep_time'])
            arr_time = parse_time(train['arr_time'])
            
            if dep_time >= start_time and arr_time <= end_time:
                current_breaks = list(initial_breaks)
                
                # Check for boundary break fulfillment at the start station S
                if start_station in enabled_stations:
                    for b_idx, (w_start, w_end) in enumerate(parsed_windows):
                        if check_break_overlap(start_time, dep_time, w_start, w_end, min_duration):
                            current_breaks[b_idx] = True
                            
                state_breaks = tuple(current_breaks)
                state = (i, state_breaks)
                cost = (arr_time.total_seconds(), -dep_time.total_seconds())
                
                heapq.heappush(pq, (cost[0], cost[1], i, state_breaks))
                best_costs[state] = cost
                prev_nodes[state] = None
                
    # 2. Stateful Exploration
    while pq:
        current_arr_sec, neg_initial_dep_sec, current_node_idx, current_breaks = heapq.heappop(pq)
        current_train = nodes[current_node_idx]
        current_state = (current_node_idx, current_breaks)
        
        # Check if we reached the destination T
        if current_train['arr_station'] == end_station:
            final_breaks = list(current_breaks)
            
            # Post-Arrival Validation: Check if remaining breaks can be taken at destination T
            if end_station in enabled_stations:
                arr = parse_time(current_train['arr_time'])
                for b_idx, (w_start, w_end) in enumerate(parsed_windows):
                    if not final_breaks[b_idx]:
                        if check_break_overlap(arr, end_time, w_start, w_end, min_duration):
                            final_breaks[b_idx] = True
                            
            # Path is valid only if ALL boolean states are True
            if all(final_breaks):
                path_indices = []
                curr = current_state
                while curr is not None:
                    path_indices.append(curr[0])
                    curr = prev_nodes.get(curr)
                return path_indices[::-1]
                
        # Traverse neighbors
        for edge in graph.get(current_node_idx, []):
            next_idx = edge['next_node_idx']
            next_train = nodes[next_idx]
            transfer_station = current_train['arr_station']
            
            next_arr_time = parse_time(next_train['arr_time'])
            if next_arr_time > end_time:
                continue
                
            # Option A: No break taken during this transfer
            possible_next_breaks = [list(current_breaks)]
            
            # Option B: Attempt to fulfill any missing breaks at the current transfer station
            if transfer_station in enabled_stations:
                current_arr = parse_time(current_train['arr_time'])
                next_dep = parse_time(next_train['dep_time'])
                
                for b_idx, (w_start, w_end) in enumerate(parsed_windows):
                    if not current_breaks[b_idx]: # Process only if break state is still False
                        if check_break_overlap(current_arr, next_dep, w_start, w_end, min_duration):
                            # Fork a new state where this break is marked as True
                            new_breaks = list(current_breaks)
                            new_breaks[b_idx] = True
                            possible_next_breaks.append(new_breaks)
                            
            next_arr_sec = next_arr_time.total_seconds()
            new_cost = (next_arr_sec, neg_initial_dep_sec)
                
            # Process all resulting states (original state + any newly satisfied break states)
            for next_breaks_list in possible_next_breaks:
                next_breaks_tuple = tuple(next_breaks_list)
                next_state = (next_idx, next_breaks_tuple)
                
                if next_state not in best_costs or new_cost < best_costs[next_state]:
                    best_costs[next_state] = new_cost
                    prev_nodes[next_state] = current_state
                    heapq.heappush(pq, (new_cost[0], new_cost[1], next_idx, next_breaks_tuple))
                    
    return None

def find_latest_departure_from_depot_with_breaks(nodes: List[Dict[str, Any]], reverse_graph: Dict[int, List[int]], 
                                                 depot_station: str, end_station: str, end_time_str: str, 
                                                 active_windows: List[Tuple[List[str], str]], min_duration: int, 
                                                 enabled_stations: List[str]) -> Optional[List[int]]:
    """
    Reverse Multi-Break Stateful Dijkstra for 'Pull-out' scenarios (Depot -> Work).
    
    This algorithm optimizes the driver's commute from the Depot to the work-start station.
    It maximizes the departure time from the Depot (to avoid unnecessary early starts) 
    while ensuring all mandatory meal breaks are satisfied. The search is performed 
    backwards through the temporal graph to efficiently find the latest possible 
    connection that fulfills all constraints.

    Args:
        nodes: List of train trip dictionaries containing schedule and station data.
        reverse_graph: Adjacency list representing backward temporal connections between trains.
        depot_station: The name of the starting depot station.
        end_station: The name of the destination station where the actual work shift begins.
        end_time_str: The required arrival time at the end_station (HH:MM).
        active_windows: A list of required break windows, each as ([start, end], label).
        min_duration: The minimum duration in minutes required for a break to be valid.
        enabled_stations: List of station names where the driver is permitted to take a break.

    Returns:
        A list of node indices representing the optimal chronological path (Depot -> Work),
        or None.
    """
    end_time = parse_time(end_time_str)
    
    # Pre-parse break windows into timedelta objects for high-performance overlap validation
    parsed_windows = []
    for w_times, w_name in active_windows:
        parsed_windows.append((parse_time(w_times[0]), parse_time(w_times[1])))
        
    num_breaks = len(parsed_windows)
    initial_breaks = tuple([False] * num_breaks) # Initial boolean state for all required breaks
    
    pq = [] # Min-heap stores (-departure_from_depot, arrival_at_destination, current_node, break_state)
    best_costs = {} # Tracks optimal costs for each (node, state) pair to prune the search tree
    prev_nodes = {} # Pointers used to reconstruct the path after reaching the goal
    
    # 1. Initialization: Find trains arriving at the work-start station before the deadline
    for i, train in enumerate(nodes):
        if train['arr_station'] == end_station:
            arr_time = parse_time(train['arr_time'])
            if arr_time <= end_time:
                dep_time = parse_time(train['dep_time'])
                current_breaks = list(initial_breaks)
                
                # Check if meal breaks can be taken at the destination station AFTER arrival but BEFORE the actual work shift starts
                if end_station in enabled_stations:
                    for b_idx, (w_start, w_end) in enumerate(parsed_windows):
                        if check_break_overlap(arr_time, end_time, w_start, w_end, min_duration):
                            current_breaks[b_idx] = True
                            
                state_breaks = tuple(current_breaks)
                state = (i, state_breaks)
                # Cost prioritization: Maximize departure (-dep_time), then minimize arrival
                cost = (-dep_time.total_seconds(), arr_time.total_seconds())
                
                heapq.heappush(pq, (cost[0], cost[1], i, state_breaks))
                best_costs[state] = cost
                prev_nodes[state] = None
                
    # 2. Reverse Stateful Exploration: Backtracking from work-start towards the Depot
    while pq:
        neg_dep_sec, arr_sec, curr_idx, current_breaks = heapq.heappop(pq)
        current_train = nodes[curr_idx]
        current_state = (curr_idx, current_breaks)
        
        # SUCCESS CONDITION: The path has successfully reached the Depot station
        if current_train['dep_station'] == depot_station:
            dep_time = parse_time(current_train['dep_time'])
            final_breaks = list(current_breaks)
            
            # Final Boundary Check: Fulfill remaining breaks at the Depot before the first train departs
            # Note: The depot is considered an enabled station by default in this scenario
            for b_idx, (w_start, w_end) in enumerate(parsed_windows):
                if not final_breaks[b_idx]:
                    actual_end = min(w_end, dep_time)
                    if actual_end > w_start:
                        available_mins = (actual_end - w_start).total_seconds() / 60.0
                        if available_mins >= min_duration:
                            final_breaks[b_idx] = True
            
            # Path is only returned if ALL required break booleans are True
            if all(final_breaks):
                path_indices = []
                curr = current_state
                while curr is not None:
                    path_indices.append(curr[0])
                    curr = prev_nodes.get(curr)
                # Reverse graph trace naturally returns chronological order; no further reversal needed
                return path_indices 
                
        # Traverse backward connections (preceding trains)
        for prev_idx in reverse_graph.get(curr_idx, []):
            prev_train = nodes[prev_idx]
            transfer_station = current_train['dep_station']
            
            # Scenario 1: Transitioning between trains without taking a meal break
            possible_next_breaks = [list(current_breaks)]
            
            # Scenario 2: Attempting to satisfy a missing break during this specific transfer
            if transfer_station in enabled_stations:
                prev_arr = parse_time(prev_train['arr_time'])
                curr_dep = parse_time(current_train['dep_time'])
                
                for b_idx, (w_start, w_end) in enumerate(parsed_windows):
                    if not current_breaks[b_idx]:
                        if check_break_overlap(prev_arr, curr_dep, w_start, w_end, min_duration):
                            # Fork a new state representing the fulfillment of this break
                            new_breaks = list(current_breaks)
                            new_breaks[b_idx] = True
                            possible_next_breaks.append(new_breaks)
                            
            prev_dep = parse_time(prev_train['dep_time'])
            new_cost = (-prev_dep.total_seconds(), arr_sec)
            
            # Branch into all possible resulting states (Standard or newly satisfied breaks)
            for next_breaks_list in possible_next_breaks:
                next_breaks_tuple = tuple(next_breaks_list)
                next_state = (prev_idx, next_breaks_tuple)
                
                # State-based relaxation: check if this state at this node is better than previously found
                if next_state not in best_costs or new_cost < best_costs[next_state]:
                    best_costs[next_state] = new_cost
                    prev_nodes[next_state] = current_state
                    heapq.heappush(pq, (new_cost[0], new_cost[1], prev_idx, next_breaks_tuple))
                    
    return None