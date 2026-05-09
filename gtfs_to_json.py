"""
GTFS DATA PIPELINE & ETL MODULE
-------------------------------
This script acts as the Extract, Transform, Load (ETL) pipeline. It parses raw 
General Transit Feed Specification (GTFS) text files and compiles them into a 
highly optimized JSON graph topology used by the routing algorithms.
"""
import json
import pandas as pd
import os
import sys

# --- CONFIGURATION & DEFAULT CONSTRAINTS ---
TARGET_ROUTES = ["S4", "RE_54", "S1", "S13"] 
START_STATION = "Como Lago" 
END_STATION = "Varese"
DEPOT_STATION = "Milano Centrale"

# Strategically selected major hubs equipped with facilities for legal driver breaks
ENABLED_BREAK_STATIONS = [
    "Milano Cadorna", "Milano Centrale", "Saronno", "Treviglio", "Monza", "Lodi", "Pavia", "Brescia"
]

DATA_DIR = './data/trenord_gtfs'
OUTPUT_FILE = 'trenord_routing_input.json'

def main():
    print("[1/5] Loading Trenord GTFS data (Optimized memory footprint)...")
    
    try:
        # RAM OPTIMIZATION: 'stop_times.txt' can easily exceed millions of rows.
        # By explicitly defining 'usecols', we drastically reduce the memory footprint
        stops_df = pd.read_csv(os.path.join(DATA_DIR, 'stops.txt'), dtype=str, usecols=['stop_id', 'stop_name'])
        trips_df = pd.read_csv(os.path.join(DATA_DIR, 'trips.txt'), dtype=str, usecols=['trip_id', 'route_id', 'trip_short_name'])
        stop_times_df = pd.read_csv(os.path.join(DATA_DIR, 'stop_times.txt'), dtype=str, usecols=['trip_id', 'stop_id', 'arrival_time', 'departure_time', 'stop_sequence'])
    except FileNotFoundError as e:
        print(f"Error: Could not find GTFS files. Make sure they are extracted in {DATA_DIR}\nDetails: {e}")
        sys.exit(1)

    print("[2/5] Filtering and Merging datasets...")
    # Optional: Un-comment the next line to strictly filter by TARGET_ROUTES
    # trips_df = trips_df[trips_df['route_id'].isin(TARGET_ROUTES)]
    
    # Relational Database logic applied to Pandas DataFrames
    merged_df = pd.merge(stop_times_df, trips_df, on='trip_id', how='inner')
    merged_df = pd.merge(merged_df, stops_df, on='stop_id', how='inner')

    # Enforce strict sequential ordering. This is fundamentally required before 
    # applying any vectorized shifting logic to prevent mixing data from different trains.
    merged_df['stop_sequence'] = pd.to_numeric(merged_df['stop_sequence'])
    merged_df.sort_values(by=['trip_id', 'stop_sequence'], inplace=True)

    print("[3/5] Building N-1 route segments using blazing fast vectorization...")
    
    # VECTORIZED SHIFTING:
    # Instead of iterating row-by-row to find the "next" station, we shift the 
    # columns UP by 1 within each specific train trip. This instantly creates 
    # a physical travel segment (Departure Station -> Arrival Station).
    merged_df['next_stop_name'] = merged_df.groupby('trip_id')['stop_name'].shift(-1)
    merged_df['next_arr_time'] = merged_df.groupby('trip_id')['arrival_time'].shift(-1)

    # The last stop of every trip will naturally yield a NaN 'next_stop' after the shift.
    # We drop these terminal rows as they do not represent a drivable segment.
    segments_df = merged_df.dropna(subset=['next_stop_name']).copy()
    
    # FAST STRING SLICING:
    # GTFS standard provides time as HH:MM:SS. We truncate to HH:MM using vectorized string operations.
    segments_df['dep_time_fmt'] = segments_df['departure_time'].astype(str).str.slice(0, 5)
    segments_df['arr_time_fmt'] = segments_df['next_arr_time'].astype(str).str.slice(0, 5)
    
    # Standardize the Train ID nomenclature
    if 'trip_short_name' in segments_df.columns:
        segments_df['train_id'] = "TN" + segments_df['trip_short_name'].fillna(segments_df['trip_id'])
    else:
        segments_df['train_id'] = "TN" + segments_df['trip_id']

    # Projection: Keep only the necessary attributes and standardize column names
    export_df = segments_df[['train_id', 'stop_name', 'dep_time_fmt', 'next_stop_name', 'arr_time_fmt']].rename(columns={
        'stop_name': 'dep_station',
        'dep_time_fmt': 'dep_time',
        'next_stop_name': 'arr_station',
        'arr_time_fmt': 'arr_time'
    })

    print("[4/5] Converting DataFrames to JSON structure...")
    # Convert the processed DataFrame into a native Python dictionary structure at C-level speed
    all_segments = export_df.to_dict(orient='records')
    
    print(f"      -> Successfully generated {len(all_segments)} train segments.")

    # Assemble the final JSON payload comprising logistical rules and the timetable topology
    final_json = {
        "shift_constraints": {
            "scenario": "standard",
            "depot_station": DEPOT_STATION,
            "start_station": START_STATION,
            "arrival_at_S": "11:00",  
            "end_station": END_STATION,
            "departure_from_T": "16:00" 
        },
        "break_rules": {
            "lunch_window": ["11:00", "15:00"],
            "dinner_window": ["18:00", "22:00"],
            "min_duration_minutes": 30,
            "enabled_stations": ENABLED_BREAK_STATIONS
        },
        "timetable": all_segments
    }

    print(f"[5/5] Saving configuration to {OUTPUT_FILE}...")
    try:
        # Export with UTF-8 to preserve Italian station names and prevent ASCII conversion errors
        with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
            json.dump(final_json, f, indent=4, ensure_ascii=False)
        print("\n[+] SUCCESS: Your local network is optimized and ready to be routed!")
    except Exception as e:
        print(f"\n[-] ERROR: Failed to save JSON file. Details: {e}")

if __name__ == "__main__":
    main()