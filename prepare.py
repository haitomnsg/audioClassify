import csv
import os
import shutil
from typing import Dict, List, Tuple, Optional

# --- Configuration ---
# Set the threshold for dividing High/Low Valence and Arousal.
# 5.0 is the standard neutral point on a 9-point scale.
THRESHOLD = 5.0
FILENAME_OFFSET = 0  # Add a numeric offset to song_id when forming filename if needed
DRY_RUN = False      # If True, do not move files; just report intended moves

# Define the mood categories and their corresponding folder names
MOOD_CATEGORIES = {
    "HH": "1_Excited_Joyful",     # High Valence, High Arousal
    "LH": "2_Anxious_Tense",      # Low Valence, High Arousal
    "LL": "3_Sad_Depressed",      # Low Valence, Low Arousal
    "HL": "4_Relaxed_Calm",       # High Valence, Low Arousal
}

def categorize_song(valence_mean: float, arousal_mean: float) -> str:
    """
    Categorizes a song into one of four mood quadrants based on the V/A model.
    """
    valence_level = "H" if valence_mean >= THRESHOLD else "L"
    arousal_level = "H" if arousal_mean >= THRESHOLD else "L"
    
    # Combined key (e.g., "HH", "LH", "LL", "HL")
    mood_key = valence_level + arousal_level
    
    return MOOD_CATEGORIES.get(mood_key, "Unknown_Category")

def _normalize_header(name: str) -> str:
    return name.replace("\ufeff", "").strip().lower()

def _detect_delimiter_and_headers(csv_filepath: str) -> Tuple[str, List[str], Dict[str, str]]:
    """
    Detect the delimiter and return a DictReader along with a mapping
    from normalized header -> original header.
    """
    with open(csv_filepath, mode='r', newline='', encoding='utf-8') as f:
        sample = f.read(4096)
        f.seek(0)

        delimiter_candidates = [',', '\t', ';']
        detected_delim: Optional[str] = None

        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=delimiter_candidates)
            detected_delim = dialect.delimiter
        except Exception:
            # Fallback: try common delimiters in order
            for d in delimiter_candidates:
                # Peek header with this delimiter
                header_line = f.readline()
                f.seek(0)
                if d in header_line:
                    detected_delim = d
                    break
            if detected_delim is None:
                detected_delim = ','  # final fallback

        reader = csv.DictReader(f, delimiter=detected_delim)
        if not reader.fieldnames:
            raise ValueError("CSV appears to have no header row.")

        header_map: Dict[str, str] = {}
        for h in reader.fieldnames:
            header_map[_normalize_header(h)] = h

        return detected_delim, reader.fieldnames, header_map

def _find_column(header_map: Dict[str, str], preferred: List[str], contains_all: Optional[List[str]] = None) -> Optional[str]:
    """
    From header_map (normalized->original), find the original header name that matches
    one of the preferred normalized names, or contains all substrings in contains_all.
    Returns the original header name or None.
    """
    # Try exact preferred names first
    for key in preferred:
        norm = _normalize_header(key)
        if norm in header_map:
            return header_map[norm]

    # Try contains-all search
    if contains_all:
        for norm, orig in header_map.items():
            if all(substr in norm for substr in contains_all):
                return orig

    return None

def process_and_organize_music(csv_filepath: str, music_source_dir: str):
    """
    Reads the V/A data, determines the mood for each song,
    creates target folders, and moves the corresponding MP3 files.
    """
    
    # 1. Check if the music source directory exists
    if not os.path.isdir(music_source_dir):
        print(f"Error: Music directory not found at '{music_source_dir}'")
        return
    
    print(f"--- Starting Music Organization Process ---")
    print(f"Source Directory: {music_source_dir}")
    print(f"Using Valence/Arousal Threshold: {THRESHOLD}")

    # 2. Prepare the destination directory structure
    destination_base_dir = os.path.join(music_source_dir, "Organized_By_Mood")
    os.makedirs(destination_base_dir, exist_ok=True)
    
    mood_paths = {}
    for folder_name in MOOD_CATEGORIES.values():
        folder_path = os.path.join(destination_base_dir, folder_name)
        os.makedirs(folder_path, exist_ok=True)
        mood_paths[folder_name] = folder_path
        print(f"Created/Verified folder: {folder_name}")

    # 3. Read and process the CSV data
    processed_count = 0
    moved_count = 0
    
    try:
        detected_delim, fieldnames, header_map = _detect_delimiter_and_headers(csv_filepath)
        print(f"Detected CSV delimiter: '{detected_delim}'")

        # Resolve required columns with some flexibility
        song_key = _find_column(
            header_map,
            preferred=["song_id", "songid", "id", "song"],
        )
        valence_key = _find_column(
            header_map,
            preferred=["valence_mean", "valence"],
            contains_all=["valence", "mean"],
        )
        arousal_key = _find_column(
            header_map,
            preferred=["arousal_mean", "arousal"],
            contains_all=["arousal", "mean"],
        )

        missing = []
        if not song_key:
            missing.append("song_id")
        if not valence_key:
            missing.append("valence_mean")
        if not arousal_key:
            missing.append("arousal_mean")
        if missing:
            print("Error reading column in CSV: Missing required column(s): " + ", ".join(missing))
            print("Available columns:", ", ".join(fieldnames or []))
            return

        with open(csv_filepath, mode='r', newline='', encoding='utf-8') as file:
            reader = csv.DictReader(file, delimiter=detected_delim)
            
            for row in reader:
                try:
                    song_id = row[song_key].strip()
                    valence_mean = float(row[valence_key])
                    arousal_mean = float(row[arousal_key])

                    processed_count += 1

                    target_folder_name = categorize_song(valence_mean, arousal_mean)
                    target_dir = mood_paths.get(target_folder_name)

                    # Build filename with optional offset. If song_id not integer, fallback to raw.
                    try:
                        numeric_id = int(song_id)
                        source_filename = f"{numeric_id + FILENAME_OFFSET}.mp3"
                    except ValueError:
                        source_filename = f"{song_id}.mp3"
                    source_path = os.path.join(music_source_dir, source_filename)

                    if target_dir:
                        destination_path = os.path.join(target_dir, source_filename)

                        if os.path.exists(source_path):
                            if DRY_RUN:
                                print(f"[DRY-RUN] Would move {source_filename} -> '{target_folder_name}'")
                            else:
                                shutil.move(source_path, destination_path)
                                moved_count += 1
                                print(f"Moved {source_filename} to '{target_folder_name}'")
                        else:
                            print(f"Warning: File '{source_filename}' not found. Skipping.")
                    else:
                        print(f"Error: Unknown category '{target_folder_name}' for song ID {song_id}. Skipping.")

                except ValueError:
                    print(f"Error: valence_mean or arousal_mean is not a valid number in row: {row}. Skipping.")
                    continue
                except Exception as e:
                    print(f"An unexpected error occurred while processing song {row.get(song_key, '<unknown>')}: {e}")
                    continue

    except FileNotFoundError:
        print(f"Error: CSV file not found at '{csv_filepath}'.")
        return
    
    print(f"\n--- Process Complete ---")
    print(f"Songs data processed from CSV: {processed_count}")
    print(f"MP3 files successfully moved: {moved_count}")
    if DRY_RUN:
        print("Dry-run mode enabled: no files were actually moved.")
    try:
        available_audio = {os.path.splitext(f)[0] for f in os.listdir(music_source_dir) if f.lower().endswith('.mp3')}
        matched = sum(1 for f in available_audio if f.isdigit())
        print(f"Audio files present in source directory: {len(available_audio)}")
        if FILENAME_OFFSET != 0:
            print(f"Filename offset applied: {FILENAME_OFFSET}")
    except Exception:
        pass
    print(f"Organization finished in: {destination_base_dir}")


if __name__ == "__main__":
    # ----------------------------------------------------------------------
    # *** USER ACTION REQUIRED: SET YOUR FILE PATHS HERE ***
    # ----------------------------------------------------------------------
    
    # 1. Path to your CSV file (you need to save the data you provided into a file)
    CSV_FILE_PATH = "audioClassify/annotations_averaged_songs_1_2000.csv" 
    
    # 2. Path to the folder containing all your MP3 files (e.g., 'C:\MusicLibrary\Songs')
    # Use an absolute path or a path relative to where you run this script.
    MUSIC_DIRECTORY_PATH = "audioClassify/deam_audio" 
    
    # ----------------------------------------------------------------------
    
    # Call the main function to start the organization
    process_and_organize_music(CSV_FILE_PATH, MUSIC_DIRECTORY_PATH)