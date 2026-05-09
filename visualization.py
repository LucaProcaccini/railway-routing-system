"""
VISUALIZATION MODULE - SHIFT GANTT CHART GENERATOR
--------------------------------------------------
This module is responsible for rendering the calculated train paths and 
associated meal breaks into a clear, chronological Gantt chart using Matplotlib.
It features dynamic X-axis scaling and intelligent temporal gap-filling to 
handle multiple overlapping shift events.
"""

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple, Union

def plot_shift_gantt(path_name: str, path_indices: List[int], nodes: List[Dict[str, Any]], 
                     break_rules: Dict[str, Any], window_key: Optional[str] = None, 
                     break_details: Optional[Union[Tuple[str, str, str, int], List[Tuple[str, str, str, int]]]] = None) -> None:
    """
    Generates and displays a Gantt chart visualizing the driver's shift timeline.
    The function dynamically calculates the X-axis milestones to eliminate empty 
    temporal space. It also supports rendering multiple breaks (e.g., both Lunch 
    and Dinner) by subdividing waiting gaps between trains into precise functional blocks.

    Args:
        path_name: Title of the chart (e.g., 'P1', 'Multi-Break Intermediate').
        path_indices: Ordered list of train node indices representing the path.
        nodes: Global dataset of train trips.
        break_rules: Dictionary containing rules (not strictly used for drawing, but kept for context).
        window_key: Legacy parameter for primary window (optional).
        break_details: A single tuple or a list of tuples containing exact break 
                       coordinates: (station_name, start_time_str, end_time_str, duration_mins).
    """
    if not path_indices:
        return

    fig, ax = plt.subplots(figsize=(14, 4))
    
    # Matplotlib requires full datetime objects (Year-Month-Day HH:MM:SS) to plot time series.
    # Since our GTFS data only provides HH:MM, we anchor everything to a "dummy" date.
    dummy_date = datetime.now().date()
    
    def parse_to_dt(time_str: str) -> datetime:
        """
        Internal helper: Converts an HH:MM string into a matplotlib-friendly datetime.
        Safely handles overflow past midnight (e.g., 25:30 -> 01:30 of the next day).
        """
        h, m = map(int, time_str.split(':'))
        days = h // 24 
        h = h % 24
        return datetime.combine(dummy_date, datetime.min.time()) + timedelta(days=days, hours=h, minutes=m)

    blocks = [] # List to store rendering instructions: (start_dt, duration_timedelta, color_hex, label)
    milestone_timestamps = set() # Stores unique timestamps to strictly format the X-axis ticks
    
    # Normalize break_details input into a uniform list of datetime tuples for easier processing
    parsed_breaks = []
    if break_details:
        # Check if a single tuple was passed instead of a list
        if isinstance(break_details, tuple) and len(break_details) == 4:
            break_list = [break_details]
        else:
            break_list = break_details
            
        for det in break_list:
            _, b_start_str, b_end_str, _ = det
            b_start_dt = parse_to_dt(b_start_str)
            b_end_dt = parse_to_dt(b_end_str)
            parsed_breaks.append((b_start_dt, b_end_dt))
            
            # Ensure the break boundaries are explicitly marked on the X-axis
            milestone_timestamps.update([b_start_dt, b_end_dt])

    def fill_gap(gap_start: datetime, gap_end: datetime, default_color: str, default_label: str):
        """
        Subdivides a temporal gap (e.g., waiting at a station) into distinct graphical blocks.
        If any meal breaks fall within this gap, it 'carves out' a green block for the break
        and fills the remaining time with the default waiting/transfer color.
        """
        # Isolate breaks that fit entirely within this specific gap
        breaks_in_gap = [b for b in parsed_breaks if b[0] >= gap_start and b[1] <= gap_end]
        breaks_in_gap.sort(key=lambda x: x[0]) # Ensure chronological order
        
        curr_time = gap_start
        for b_start, b_end in breaks_in_gap:
            # Draw standard wait time BEFORE the break
            if curr_time < b_start:
                blocks.append((curr_time, b_start - curr_time, default_color, default_label))
                
            # Draw the actual meal break (Green)
            blocks.append((b_start, b_end - b_start, '#2ecc71', "Pausa Pasto"))
            curr_time = b_end
            
        # Draw remaining standard wait time AFTER the breaks are completed
        if curr_time < gap_end:
            blocks.append((curr_time, gap_end - curr_time, default_color, default_label))

    # --- CHRONOLOGICAL PATH PARSING ---

    # 1. Parse breaks BEFORE the first train (Common in 'Pull-out' from Depot scenarios)
    first_dep_dt = parse_to_dt(nodes[path_indices[0]]['dep_time'])
    pre_breaks = [b for b in parsed_breaks if b[1] <= first_dep_dt]
    if pre_breaks:
        earliest_start = min([b[0] for b in pre_breaks])
        fill_gap(earliest_start, first_dep_dt, '#95a5a6', "Attesa")
        milestone_timestamps.add(earliest_start)

    # 2. Parse the main path to create Driving, Waiting, Transfer, and intermediate Break blocks
    for i in range(len(path_indices)):
        curr_train = nodes[path_indices[i]]
        dep_dt = parse_to_dt(curr_train['dep_time'])
        arr_dt = parse_to_dt(curr_train['arr_time'])
        
        milestone_timestamps.add(dep_dt)
        if i == len(path_indices) - 1:
            milestone_timestamps.add(arr_dt) # Mark the final arrival
            
        # Add the Driving block (Blue)
        blocks.append((dep_dt, arr_dt - dep_dt, '#3498db', "In marcia"))
        
        # Add the Waiting/Transfer gaps between current and next train
        if i < len(path_indices) - 1:
            next_train = nodes[path_indices[i+1]]
            next_dep_dt = parse_to_dt(next_train['dep_time'])
            
            # Differentiate visually between staying on the same train vs. changing trains
            is_train_change = curr_train['train_id'] != next_train['train_id']
            base_color = '#e74c3c' if is_train_change else '#95a5a6' # Red for change, Grey for wait
            base_label = "Cambio Treno" if is_train_change else "Attesa"
            
            fill_gap(arr_dt, next_dep_dt, base_color, base_label)

    # 3. Parse breaks AFTER the last train (Common in 'Pull-in' to Depot scenarios)
    last_arr_dt = parse_to_dt(nodes[path_indices[-1]]['arr_time'])
    post_breaks = [b for b in parsed_breaks if b[0] >= last_arr_dt]
    if post_breaks:
        latest_end = max([b[1] for b in post_breaks])
        fill_gap(last_arr_dt, latest_end, '#95a5a6', "Attesa")
        milestone_timestamps.add(latest_end)

    # --- RENDERING ENGINE ---
    
    y_level, y_height = 10, 5 # Standardized vertical positioning for a 1D Gantt
    labels_added = set() # Tracks legend entries to prevent duplicates

    for start, duration, color, label in blocks:
        start_num = mdates.date2num(start)
        duration_num = mdates.date2num(start + duration) - start_num
        
        bar_kwargs = {'facecolors': color}
        if label not in labels_added:
            bar_kwargs['label'] = label
            labels_added.add(label)
            
        # Draw the physical rectangle on the chart
        ax.broken_barh([(start_num, duration_num)], (y_level, y_height), **bar_kwargs)
            
        # Add a text label inside the block specifically for meal breaks > 10 minutes
        if duration.total_seconds() > 600 and color == '#2ecc71':
            center_x = start_num + (duration_num / 2)
            break_mins = int(duration.total_seconds() / 60)
            ax.text(center_x, y_level + (y_height / 2), f"{break_mins} min", 
                    ha='center', va='center', color='white', fontsize=10, fontweight='bold')

    # --- X-AXIS AND CHART FORMATTING ---
    
    # Force the X-axis to only display ticks at exact train departures, arrivals, and break edges
    ax.set_xticks(sorted(list(milestone_timestamps)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
    
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right", rotation_mode="anchor", fontsize=9)
    
    ax.set_ylim(5, 20)
    ax.set_yticks([]) # Hide Y-axis as this is a single-timeline chart
    ax.set_xlabel('Ora Locale')
    ax.set_title(path_name)
    
    # Place legend outside the main plot area to prevent overlapping with bars
    ax.legend(loc='upper right', bbox_to_anchor=(1.15, 1))
    ax.grid(True, axis='x', linestyle=':', color='gray', alpha=0.7)
    
    plt.tight_layout()
    plt.show()