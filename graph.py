"""
GRAPH CONSTRUCTION MODULE
-------------------------
This module transforms a flat list of train schedules into directed adjacency lists 
(graphs) optimized for fast traversal..
"""

from collections import defaultdict
from typing import List, Dict, Any, Tuple
from datetime import timedelta
from utils import parse_time

def _prepare_graph_data(nodes: List[Dict[str, Any]]) -> Tuple[Dict[str, List[int]], List[Dict[str, timedelta]]]:
    """
    Pre-processes the raw train nodes to extract spatial indexes and temporal cache.
   
    Args:
        nodes: The raw list of train dictionaries.

    Returns:
        A tuple containing:
        - departures_by_station: A dictionary mapping 'StationName' -> [list of train indices].
        - parsed_times: A flat list of pre-parsed timedelta objects for quick access.
    """
    departures_by_station = defaultdict(list)
    parsed_times = []

    for i, train in enumerate(nodes):
        # Build spatial index: Group node indices by their physical departure station
        departures_by_station[train['dep_station']].append(i)
        
        # Build temporal cache: Storing in a flat list synchronized with 'nodes' indexing
        parsed_times.append({
            'arr': parse_time(train['arr_time']),
            'dep': parse_time(train['dep_time'])
        })
        
    return departures_by_station, parsed_times


def build_connection_graph(nodes: List[Dict[str, Any]]) -> Dict[int, List[Dict[str, Any]]]:
    """
    Builds a forward-directed temporal graph for standard Dijkstra traversal.
    Nodes in this graph are train trips.
    Edges represent valid transfers: a passenger arriving on Train A can physically 
    transfer to Train B if Train B departs from the same station after Train A arrives.

    Args:
        nodes: The raw list of train dictionaries.

    Returns:
        An adjacency list mapping a train index to a list of reachable subsequent trains
        and the associated waiting time.
    """
    graph = defaultdict(list)
    departures_by_station, parsed_times = _prepare_graph_data(nodes)
    
    for i, current_train in enumerate(nodes):
        arr_st = current_train['arr_station']
        arr_time = parsed_times[i]['arr']
        
        # Spatial filtering: Only look at trains departing from where the current train arrives.
        # .get() safely returns an empty list if the station is a true terminal (no departures).
        for j in departures_by_station.get(arr_st, []):
            dep_time = parsed_times[j]['dep']
            
            # Temporal filtering: The connecting train must depart AFTER we arrive
            if dep_time >= arr_time:
                wait_time = (dep_time - arr_time).total_seconds() / 60.0
                
                # Append the valid edge to the adjacency list
                graph[i].append({
                    'next_node_idx': j,
                    'next_train_id': nodes[j]['train_id'],
                    'wait_time_minutes': wait_time
                })
                
    return dict(graph)


def build_reverse_connection_graph(nodes: List[Dict[str, Any]]) -> Dict[int, List[int]]:
    """
    Builds a reverse-directed temporal graph for backward searching.
    This is essential for the 'Latest Departure' (P2) algorithms and Pull-out scenarios.
    Instead of mapping "Where can I go from here?", it maps "Which trains could have 
    brought me here?".

    Args:
        nodes: The raw list of train dictionaries.

    Returns:
        An adjacency list mapping a train index to a list of preceding train indices.
    """
    reverse_graph = defaultdict(list)
    departures_by_station, parsed_times = _prepare_graph_data(nodes)
    
    for i, prev_train in enumerate(nodes):
        arr_st = prev_train['arr_station']
        arr_time = parsed_times[i]['arr']
        
        # Scan connections at the arrival station
        for j in departures_by_station.get(arr_st, []):
            dep_time = parsed_times[j]['dep']
            
            # Valid backward connection: Train 'i' arrives before Train 'j' departs.
            # Therefore, Train 'i' is a valid predecessor to Train 'j'.
            if arr_time <= dep_time:
                reverse_graph[j].append(i)
                
    return dict(reverse_graph)