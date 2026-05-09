"""
DATA EXPORT & SERIALIZATION MODULE
----------------------------------
This module handles the serialization of the calculated routing paths into 
a standardized JSON format.
"""

import json
from typing import List, Dict, Any, Union, Optional

def export_shift_to_json(paths: Union[List[int], List[List[int]]], nodes: List[Dict[str, Any]], 
                         filename: str = "shift_output.json", metadata: Optional[Dict[str, Any]] = None) -> bool:
    """
    Exports the calculated shift paths to a formatted JSON file.

    Args:
        paths: A single path (list of node indices) or multiple paths (list of lists).
        nodes: The global dataset of train trips containing station and time details.
        filename: The target output file name (defaults to 'shift_output.json').
        metadata: Optional dictionary for tracking execution context (e.g., calculation time, scenario).

    Returns:
        True if the export was successful, False otherwise.
    """
    if not paths:
        print("Export Aborted: No valid paths provided.")
        return False

    # Input Normalization: 
    # If the engine returns a single 1D array (one path), we wrap it in a list.
    # This guarantees the downstream logic always processes a 2D array, 
    # preventing index boundary errors.
    normalized_paths = [paths] if isinstance(paths[0], int) else paths

    # Initialize the structured payload
    export_data = {
        "metadata": metadata or {},
        "generated_shifts": []
    }

    for path_idx, path in enumerate(normalized_paths):
        # Extracts only the essential passenger/driver information from the raw nodes.
        legs = [{
            "train_id": nodes[node_idx].get('train_id', 'N/A'),
            "departure": {
                "station": nodes[node_idx]['dep_station'],
                "time": nodes[node_idx]['dep_time']
            },
            "arrival": {
                "station": nodes[node_idx]['arr_station'],
                "time": nodes[node_idx]['arr_time']
            }
        } for node_idx in path]
        
        # Append the structured itinerary option
        export_data["generated_shifts"].append({
            "option_id": path_idx + 1,
            "total_segments": len(path),
            "legs": legs
        })

    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=4, ensure_ascii=False)
        print(f"[+] SUCCESS: JSON shift data exported to '{filename}'")
        return True
    except Exception as e:
        print(f"[-] ERROR: Failed to write JSON file. Details: {e}")
        return False