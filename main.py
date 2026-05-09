"""
SYSTEM ENTRY POINT - ROUTING ENGINE CLI
---------------------------------------
This module serves as the central executable for the Train Routing Engine.
It acts as the highest-level orchestrator, tying together data ingestion, 
graph topology construction, algorithmic routing, and data export.
"""

import sys
from utils import load_network_data
from graph import build_connection_graph, build_reverse_connection_graph
from routing import run_routing_scenario
from export import export_shift_to_json

# Default configuration paths. In a production environment, 
# these could be parsed via argparse for CLI execution.
INPUT_FILE = 'trenord_routing_input.json'
OUTPUT_FILE = 'exported_shift.json'

def main():
    # ---------------------------------------------------------
    # STEP 1: Data Ingestion & Schema Validation (Fail-Fast)
    # ---------------------------------------------------------
    try:
        data = load_network_data(INPUT_FILE)
    except FileNotFoundError:
        print(f"Error: Could not find the input file '{INPUT_FILE}'.")
        print("Please run 'gtfs_to_json.py' first to generate the network topology.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: Failed to load data. Details: {e}")
        sys.exit(1)
    
    required_keys = {'timetable', 'shift_constraints', 'break_rules'}
    if not required_keys.issubset(data.keys()):
        print(f"Error: Invalid JSON format. Missing one of the required root keys: {required_keys}")
        sys.exit(1)

    # ---------------------------------------------------------
    # STEP 2: Graph Initialization
    # ---------------------------------------------------------
    nodes = data['timetable']
    
    # Pre-compute both forward and reverse graphs in memory.
    forward_graph = build_connection_graph(nodes)
    reverse_graph = build_reverse_connection_graph(nodes)
    
    # ---------------------------------------------------------
    # STEP 3: Context Extraction & CLI UI Setup
    # ---------------------------------------------------------
    constraints = data['shift_constraints']
    scenario_type = constraints.get('scenario', 'standard').upper()
    S = constraints.get('start_station', 'N/A')
    T = constraints.get('end_station', 'N/A')
    depot = constraints.get('depot_station', 'N/A')

    start_time = constraints.get('arrival_at_S', '00:00')
    end_time = constraints.get('departure_from_T', '23:59')
    if scenario_type == 'STANDARD' and start_time >= end_time:
        print("\n=========================================")
        print(f"The start time ({start_time}) is later than or equal to the end time ({end_time}).")
        print("SYSTEM STATUS: Routing aborted. Invalid time window.")
        print("=========================================\n")
        sys.exit(1)
    
    # Render a clear header for operational visibility
    print("=========================================")
    print(f"ROUTING ENGINE - SCENARIO: {scenario_type}")
    
    if scenario_type == 'STANDARD':
        print(f"Shift: {S} ({constraints.get('arrival_at_S')}) -> {T} ({constraints.get('departure_from_T')})")
    elif scenario_type == 'INIZIO_TURNO':
        print(f"Pull-Out: Depot {depot} -> Shift Start {T} ({constraints.get('departure_from_T')})")
    elif scenario_type == 'FINE_TURNO':
        print(f"Pull-In: Shift End {S} ({constraints.get('arrival_at_S')}) -> Depot {depot}")
    else:
        print(f"Unknown scenario: {scenario_type}")
    print("=========================================\n")
    
    # ---------------------------------------------------------
    # STEP 4: Execution Engine
    # ---------------------------------------------------------
    # Pass control to the routing module which evaluates constraints, 
    # selects the proper algorithm, and triggers the Gantt visualization.
    best_path = run_routing_scenario(data, nodes, forward_graph, reverse_graph)
    
    # ---------------------------------------------------------
    # STEP 5: Artifact Export & Teardown
    # ---------------------------------------------------------
    if best_path:
        scenario_meta = {
            "scenario_type": scenario_type.lower(),
            "depot": depot,
            "shift_start": constraints.get('arrival_at_S', 'N/A'),
            "shift_end": constraints.get('departure_from_T', 'N/A')
        }
        
        export_shift_to_json(best_path, nodes, filename=OUTPUT_FILE, metadata=scenario_meta)
        
    print("\n=========================================")

if __name__ == "__main__":
    main()